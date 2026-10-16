from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, quote_plus, urlsplit

import pytest

from project_health.application import analysis, platform_analysis
from project_health.ingestion import platform_collector as collector
from project_health.ingestion.platform_collector import PlatformApiError, PlatformRestClient
from project_health.pipeline import run_batch_pipeline


_TOKEN = "sample session token +/secret"
_BODY_MARKER = "private response body marker"


class _JsonResponse:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None):
        self._body = body
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


def _json_response(value, headers: dict[str, str] | None = None) -> _JsonResponse:
    return _JsonResponse(json.dumps(value).encode("utf-8"), headers)


def _plan(max_pages: int) -> SimpleNamespace:
    return SimpleNamespace(
        platform="gitee",
        instance_id="gitee.com",
        instance_url="https://gitee.com",
        repositories=("acme/demo",),
        since="2026-10-11",
        until="2026-10-11",
        per_page=2,
        max_pages=max_pages,
    )


def _install_batch(monkeypatch, *, scenario: str, credential: str | None):
    clients = []

    class FakeRegistry:
        def __init__(self, *args):
            pass

        def check_plan(self, plan):
            return {}

        def token(self, platform, instance_id=None):
            return credential

    class FakeTransport(PlatformRestClient):
        def __init__(self, *, platform, instance_url, token, cancel_requested=None):
            self.requests = []
            self.waits = []
            is_budget_case = scenario == "wait_budget"
            super().__init__(
                platform=platform,
                instance_url=instance_url,
                token=token,
                cancel_requested=cancel_requested,
                max_retries=1 if is_budget_case else 0,
                retry_wait_budget=119 if is_budget_case else None,
                sleep=self.waits.append,
            )
            self._opener.open = self._respond
            clients.append(self)

        def _respond(self, request, timeout):
            self.requests.append(request)
            parsed = urlsplit(request.full_url)
            params = parse_qs(parsed.query)
            if parsed.path.endswith("/repos/acme/demo"):
                status = {
                    "unauthorized": 401,
                    "forbidden": 403,
                    "not_found": 404,
                    "wait_budget": 429,
                }.get(scenario)
                if status is not None:
                    headers = {"Retry-After": "120"} if scenario == "wait_budget" else {}
                    raise HTTPError(
                        request.full_url,
                        status,
                        _BODY_MARKER + " " + _TOKEN,
                        headers,
                        BytesIO((_BODY_MARKER + " " + _TOKEN).encode("utf-8")),
                    )
                return _json_response(
                    {
                        "id": 77,
                        "full_name": "acme/demo",
                        "visibility": "public",
                        "default_branch": "main",
                        "issues_enabled": True,
                        "pull_requests_enabled": True,
                    }
                )

            is_open_issues = (
                parsed.path.endswith("/issues") and params.get("state") == ["open"]
            )
            if scenario == "resource_forbidden" and is_open_issues:
                raise HTTPError(
                    request.full_url,
                    403,
                    _BODY_MARKER + " " + _TOKEN,
                    {},
                    BytesIO((_BODY_MARKER + " " + _TOKEN).encode("utf-8")),
                )
            if scenario == "page_limit" and is_open_issues:
                return _json_response(
                    [
                        {"id": 101, "state": "open", "created_at": "2026-10-11T02:00:00Z"},
                        {"id": 100, "state": "open", "created_at": "2026-10-11T01:00:00Z"},
                    ]
                )
            return _json_response([])

    monkeypatch.setattr(platform_analysis, "PlatformRegistry", FakeRegistry)
    monkeypatch.setattr(collector, "PlatformRestClient", FakeTransport)
    return clients


def _run_batch(
    monkeypatch,
    tmp_path: Path,
    *,
    scenario: str,
    credential: str | None,
    max_pages: int = 8,
    omit_partial_error: bool = False,
):
    clients = _install_batch(monkeypatch, scenario=scenario, credential=credential)
    raw_root = tmp_path / "raw"
    batch_dir = platform_analysis.collect_platform_batch(
        _plan(max_pages), raw_root, token=credential
    )
    manifest_path = batch_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if omit_partial_error:
        for item in manifest["items"]:
            item.pop("error_type", None)
            item.pop("error", None)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report_path = run_batch_pipeline(
        batch_dir / "manifest.json",
        raw_root=raw_root,
        processed_root=tmp_path / "processed",
        curated_root=tmp_path / "curated",
        report_file=tmp_path / "report.json",
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    result = analysis._build_result(manifest, report, report_path)
    return manifest, raw_root, clients, report, result


def _assert_secret_free(value) -> None:
    serialized = json.dumps(value, ensure_ascii=False)
    for secret in (_TOKEN, quote(_TOKEN, safe=""), quote_plus(_TOKEN, safe=""), _BODY_MARKER):
        assert secret not in serialized


def test_missing_platform_token_fails_the_task_with_a_session_action(tmp_path, monkeypatch):
    manifest, _raw_root, clients, _report, result = _run_batch(
        monkeypatch, tmp_path, scenario="ok", credential=None
    )

    assert manifest["status"] == "failed"
    assert manifest["items"][0]["status"] == "failed"
    assert result.status == "failed"
    assert result.items[0].status == "failed"
    assert "session token" in result.items[0].errors[0].message.casefold()
    assert "session token" in manifest["items"][0]["error"].casefold()
    assert "set" in manifest["items"][0]["error"].casefold()
    assert clients == []
    _assert_secret_free(manifest)


@pytest.mark.parametrize(
    ("scenario", "status", "message_fragments"),
    [
        ("unauthorized", 401, ("HTTP 401", "token", "instance")),
        ("forbidden", 403, ("HTTP 403", "permission", "retry")),
        ("not_found", 404, ("HTTP 404", "missing", "hidden", "cannot distinguish")),
    ],
)
def test_http_auth_and_not_found_failures_are_ambiguous_safe_and_actionable(
    tmp_path, monkeypatch, scenario, status, message_fragments
):
    manifest, _raw_root, clients, _report, result = _run_batch(
        monkeypatch, tmp_path, scenario=scenario, credential=_TOKEN
    )

    assert manifest["status"] == "failed"
    assert manifest["items"][0]["status"] == "failed"
    assert result.status == "failed"
    assert result.items[0].status == "failed"
    message = manifest["items"][0]["error"]
    assert f"HTTP {status}" in message
    assert all(fragment.casefold() in message.casefold() for fragment in message_fragments)
    assert result.items[0].errors[0].message == message
    assert clients[0].requests
    assert parse_qs(urlsplit(clients[0].requests[0].full_url).query)["access_token"] == [_TOKEN]
    assert "https://" not in message
    _assert_secret_free(manifest)
    with pytest.raises(PlatformApiError) as raised:
        clients[0].get_json("repos/acme/demo")
    assert raised.value.status == status


def test_server_wait_budget_keeps_status_and_never_retries_early(tmp_path, monkeypatch):
    manifest, _raw_root, clients, _report, result = _run_batch(
        monkeypatch, tmp_path, scenario="wait_budget", credential=_TOKEN
    )

    assert manifest["status"] == "failed"
    assert result.status == "failed"
    assert result.items[0].status == "failed"
    item = manifest["items"][0]
    assert item["status"] == "failed"
    assert "HTTP 429" in item["error"]
    assert "per-request" in item["error"]
    assert "retry later" in item["error"].casefold()
    assert len(clients[0].requests) == 1
    assert clients[0].waits == []
    _assert_secret_free(manifest)
    with pytest.raises(PlatformApiError) as raised:
        clients[0].get_json("repos/acme/demo")
    assert raised.value.status == 429
    assert "HTTP 429" in str(raised.value)


@pytest.mark.parametrize(
    ("scenario", "max_pages", "expected_reason"),
    [
        ("resource_forbidden", 8, "HTTP 403"),
        ("page_limit", 1, "pagination limit reached before the last page (1)"),
    ],
)
def test_resource_denial_and_page_cap_remain_partial_and_metrics_null(
    tmp_path, monkeypatch, scenario, max_pages, expected_reason
):
    batch, raw_root, clients, report, result = _run_batch(
        monkeypatch,
        tmp_path,
        scenario=scenario,
        credential=_TOKEN,
        max_pages=max_pages,
    )

    assert batch["status"] == "partial_failure"
    assert result.collection_status == "partial_failure"
    assert result.status == "partial_failure"
    assert result.items[0].status == "partial_failure"
    item = batch["items"][0]
    assert item["status"] == "partial_failure"
    assert item["error_type"] == "PartialCollectionError"
    assert expected_reason.casefold() in item["error"].casefold()
    assert result.items[0].errors
    collection_error = result.items[0].errors[0]
    assert collection_error.stage == "source_collection"
    assert collection_error.error_type == "PartialCollectionError"
    assert collection_error.message == item["error"]
    assert expected_reason.casefold() in collection_error.message.casefold()
    assert "http://" not in collection_error.message.casefold()
    assert "https://" not in collection_error.message.casefold()
    assert str(tmp_path).casefold() not in collection_error.message.casefold()
    raw_run = raw_root / item["run_directory"]
    raw_manifest = json.loads((raw_run / "manifest.json").read_text(encoding="utf-8"))
    issues = raw_manifest["resources"]["issues"]
    assert raw_manifest["status"] == "partial_failure"
    assert issues["status"] == "incomplete"
    assert issues["end_reached"] is False
    assert expected_reason.casefold() in issues["reason"].casefold()
    assert issues["state_requests"]["open"]["status"] == "incomplete"
    if scenario == "resource_forbidden":
        assert "verify the token permissions" in issues["reason"].casefold()
    else:
        assert "increase max_pages and retry" in issues["reason"].casefold()
        assert "increase max_pages and retry" in collection_error.message.casefold()
    if scenario == "resource_forbidden":
        assert "verify the token permissions" in collection_error.message.casefold()
    assert report["input_status"] == "partial_failure"
    assert report["items"][0]["status"] == "partial_failure"
    assert report["items"][0]["errors"][0]["stage"] == "source_collection"
    totals = report["items"][0]["metrics"]["totals"]
    assert totals["issue_opened_count"] is None
    assert totals["issue_closed_count"] is None
    assert totals["commit_count"] == 0
    _assert_secret_free(batch)
    _assert_secret_free([error.to_dict() for error in result.items[0].errors])
    _assert_secret_free(report["items"][0]["errors"])
    assert clients[0].requests


def test_legacy_v2_partial_batch_without_error_still_runs_without_source_error(
    tmp_path, monkeypatch
):
    batch, _raw_root, _clients, report, result = _run_batch(
        monkeypatch,
        tmp_path,
        scenario="resource_forbidden",
        credential=_TOKEN,
        omit_partial_error=True,
    )

    assert batch["items"][0]["status"] == "partial_failure"
    assert "error" not in batch["items"][0]
    assert "error_type" not in batch["items"][0]
    assert report["items"][0]["status"] == "partial_failure"
    assert report["items"][0]["errors"] == []
    assert result.status == "partial_failure"
    assert result.items[0].errors == ()
