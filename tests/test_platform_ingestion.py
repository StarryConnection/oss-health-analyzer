from __future__ import annotations

import json
import ssl
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, quote_plus, urlsplit
from urllib.request import Request

import pytest

from project_health.ingestion import platform_collector as collector
from project_health.ingestion.platform_collector import (
    PlatformApiError,
    PlatformCollectionCancelled,
    PlatformRestClient,
    collect_platform_repository,
)
from project_health.platforms import repository_identity
from project_health.processing.normalizer import process_run


def _config(output_dir: Path, *, since: str = "2026-10-11", until: str = "2026-10-11", max_pages: int = 5):
    return SimpleNamespace(
        since=since,
        until=until,
        output_dir=output_dir,
        per_page=2,
        max_pages=max_pages,
    )


class FakeClient:
    payloads: dict[tuple[str, tuple[tuple[str, str], ...]], list[dict]] = {}
    page_payloads: dict[tuple[str, tuple[tuple[str, str], ...], int], list[dict]] = {}
    details: dict[str, dict] = {}
    failures: set[tuple[str, str | None]] = set()
    page_counts: dict[tuple[str, str | None], int] = {}
    requests: list[tuple[str, dict]] = []

    def __init__(self, *, platform, instance_url, token, cancel_requested=None):
        self.platform = platform
        self.api_url = instance_url.rstrip("/") + ("/api/v5" if platform == "gitee" else "/api/v4")

    def get_json(self, path, *, params=None):
        self.requests.append((path, dict(params or {})))
        return self.details[path]

    def paginate(self, path, *, params, max_pages, on_request=None, on_page=None, created_since=None):
        self.requests.append((path, dict(params)))
        # Existing payload fixtures model endpoint content, not the new server
        # optimization. Keep full params in requests for contract assertions.
        fixture_params = {k: v for k, v in params.items() if k not in {
            "since", "until", "created_after", "created_before", "order_by", "sort", "direction"
        }}
        spec = (path, tuple(sorted((str(k), str(v)) for k, v in fixture_params.items())))
        state = str(params.get("state")) if "state" in params else None
        if (path, state) in self.failures:
            if on_request:
                on_request(1)
            raise PlatformApiError("test endpoint failure", status=503)
        page_count = self.page_counts.get((path, state), 1)
        for page in range(1, min(page_count, max_pages) + 1):
            if on_request:
                on_request(page)
            if on_page:
                on_page(page)
        paged_specs = {key[:2] for key in self.page_payloads}
        if spec in paged_specs:
            for page in range(1, min(page_count, max_pages) + 1):
                yield from self.page_payloads.get((*spec, page), [])
        else:
            yield from self.payloads.get(spec, [])
        if page_count > max_pages:
            raise PlatformApiError(f"pagination limit reached before the last page ({max_pages})")


@pytest.fixture(autouse=True)
def fake_rest_client(monkeypatch):
    FakeClient.payloads = {}
    FakeClient.page_payloads = {}
    FakeClient.details = {}
    FakeClient.failures = set()
    FakeClient.page_counts = {}
    FakeClient.requests = []
    monkeypatch.setattr(collector, "PlatformRestClient", FakeClient)
    yield


def _payload_key(path: str, **params: object) -> tuple[str, tuple[tuple[str, str], ...]]:
    return path, tuple(sorted((str(key), str(value)) for key, value in params.items()))


def _records(run_dir: Path, filename: str) -> list[dict]:
    path = run_dir / filename
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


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


@pytest.mark.parametrize(
    ("retry_after", "attempt", "expected"),
    [
        ("120", 0, 120.0),
        ("0", 0, 0.0),
        (None, 0, 1.0),
        ("not-a-date", 2, 4.0),
        ("-1", 1, 2.0),
        ("1.5", 0, 1.0),
    ],
)
def test_retry_after_delay_seconds_and_fallback_cases(retry_after, attempt, expected):
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
    )

    headers = {} if retry_after is None else {"Retry-After": retry_after}
    assert client._retry_delay(headers, attempt) == expected


def test_retry_after_http_date_uses_injected_clock_and_past_dates_are_immediate():
    now = datetime(2026, 10, 12, 10, 0, tzinfo=timezone.utc)
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
        wall_clock=lambda: now,
    )
    future = format_datetime(now + timedelta(seconds=120), usegmt=True)
    past = format_datetime(now - timedelta(seconds=1), usegmt=True)

    assert client._retry_delay({"Retry-After": future}, 0) == 120.0
    assert client._retry_delay({"Retry-After": past}, 0) == 0.0


def test_retry_after_wait_is_not_capped_and_attempts_remain_bounded(monkeypatch):
    state = {"now": 0.0}
    delays: list[float] = []

    def fake_sleep(seconds):
        delays.append(seconds)
        state["now"] += seconds

    monkeypatch.setattr(collector.time_module, "monotonic", lambda: state["now"])
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="rate-limit-token",
        max_retries=2,
        sleep=fake_sleep,
    )
    attempts = []

    def rate_limited(request, timeout):
        attempts.append(request)
        raise HTTPError(
            request.full_url,
            429,
            "rate limited",
            {"Retry-After": "120"},
            BytesIO(b""),
        )

    client._opener.open = rate_limited
    with pytest.raises(PlatformApiError) as raised:
        client.get_json("projects/1")

    assert raised.value.status == 429
    assert len(attempts) == 3
    assert sum(delays) == 240.0
    assert set(delays) == {0.25}
    assert "rate-limit-token" not in str(raised.value)


def test_retry_wait_cancellation_stops_sleep_and_prevents_next_attempt(monkeypatch):
    state = {"now": 0.0, "cancel": False}
    delays: list[float] = []

    def fake_sleep(seconds):
        delays.append(seconds)
        state["now"] += seconds
        state["cancel"] = True

    monkeypatch.setattr(collector.time_module, "monotonic", lambda: state["now"])
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
        max_retries=2,
        sleep=fake_sleep,
        cancel_requested=lambda: state["cancel"],
    )
    attempts = []

    def rate_limited(request, timeout):
        attempts.append(request)
        raise HTTPError(request.full_url, 429, "rate limited", {"Retry-After": "120"}, BytesIO(b""))

    client._opener.open = rate_limited
    with pytest.raises(PlatformCollectionCancelled, match="cancelled"):
        client.get_json("projects/1")

    assert delays == [0.25]
    assert len(attempts) == 1


def test_retry_wait_budget_fails_before_an_over_budget_sleep_or_retry():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
        max_retries=2,
        retry_wait_budget=119,
    )
    attempts = []
    delays: list[float] = []
    client._wait = delays.append

    def rate_limited(request, timeout):
        attempts.append(request)
        raise HTTPError(
            request.full_url,
            429,
            "rate limited",
            {"Retry-After": "120"},
            BytesIO(b""),
        )

    client._opener.open = rate_limited

    with pytest.raises(PlatformApiError, match="per-request retry-wait budget") as raised:
        client.get_json("projects/1")

    assert "token" not in str(raised.value)
    assert len(attempts) == 1
    assert delays == []


def test_retry_wait_budget_tracks_cumulative_delay_for_each_request():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
        max_retries=3,
        retry_wait_budget=50,
    )
    attempts = []
    delays: list[float] = []
    client._wait = delays.append

    def progressively_rate_limited(request, timeout):
        attempts.append(request)
        delay = "30" if len(attempts) == 1 else "21"
        raise HTTPError(
            request.full_url,
            429,
            "rate limited",
            {"Retry-After": delay},
            BytesIO(b""),
        )

    client._opener.open = progressively_rate_limited
    with pytest.raises(PlatformApiError, match="per-request retry-wait budget"):
        client.get_json("projects/1")

    assert len(attempts) == 2
    assert delays == [30.0]


def test_gitee_collects_all_states_and_filters_committed_dates_with_window(tmp_path):
    repo = "acme/demo"
    root = "repos/acme/demo"
    detail = {
        "id": 27,
        "full_name": repo,
        "visibility": "public",
        "default_branch": "main",
        "issues_enabled": True,
        "pull_requests_enabled": True,
    }
    FakeClient.details[f"{root}"] = detail
    FakeClient.payloads[_payload_key(f"{root}/commits", per_page=2, page=1, sha="main")] = [
        {"sha": "inside", "commit": {"author": {"date": "2026-10-11T00:00:00Z"}, "committer": {"date": "2026-10-12T00:00:00Z"}}},
        {"sha": "outside", "commit": {"author": {"date": "2026-10-10T23:59:59Z"}, "committer": {"date": "2026-10-11T09:00:00Z"}}},
    ]
    for state in ("open", "progressing", "closed", "rejected"):
        FakeClient.payloads[_payload_key(f"{root}/issues", per_page=2, page=1, state=state)] = [
            {"id": 30 + len(state), "state": state, "created_at": "2026-10-11T10:00:00Z", "user": {"id": 900}},
        ]
    for identifier, state in enumerate(("open", "closed", "merged"), start=51):
        FakeClient.payloads[_payload_key(f"{root}/pulls", per_page=2, page=1, state=state)] = [
            {"id": identifier, "state": state, "created_at": "2026-10-11T11:00:00Z", "user": {"id": 901}},
        ]
    FakeClient.payloads[_payload_key(f"{root}/contributors", per_page=2, page=1)] = [{"id": 902, "login": "contributor"}]
    FakeClient.payloads[_payload_key(f"{root}/releases", per_page=2, page=1)] = [
        {"id": 70, "published_at": "2026-10-12T00:00:00Z", "created_at": "2026-10-11T00:00:00Z"},
        {"id": 71, "published_at": "2026-10-11T00:00:00Z"},
    ]

    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitee",
        instance_url="https://gitee.com",
        repo=repo,
        token="gitee-test-token",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    assert run_dir.parent.name == repository_identity("gitee", "https://gitee.com", "27", repo)["repository_id"]
    assert manifest["schema_version"] == 2
    assert manifest["status"] == "success"
    assert manifest["repository_identity"]["remote_id"] == "27"
    assert [row["sha"] for row in _records(run_dir, "commits.jsonl")] == ["outside"]
    assert manifest["commit_time_basis"] == "committed_at"
    assert manifest["resources"]["commits"]["time_field"] == "commit.committer.date"
    assert len(_records(run_dir, "issues.jsonl")) == 4
    assert len(_records(run_dir, "pull_requests.jsonl")) == 3
    assert len(_records(run_dir, "contributors.jsonl")) == 1
    assert [row["id"] for row in _records(run_dir, "releases.jsonl")] == [71]
    assert manifest["resources"]["issues"]["state_requests"].keys() == {"open", "progressing", "closed", "rejected"}
    assert manifest["resources"]["pull_requests"]["state_requests"].keys() == {"open", "closed", "merged"}
    assert manifest["resources"]["issues"]["requests"] == 4
    assert manifest["resources"]["issues"]["pages"] == 4
    commit_params = next(params for path, params in FakeClient.requests if path.endswith("/commits"))
    assert commit_params["since"] == "2026-10-11T00:00:00Z"
    assert commit_params["until"] == "2026-10-12T00:00:00Z"
    assert all(params["sort"] == "created" and params["direction"] == "desc"
               for path, params in FakeClient.requests if path.endswith(("/issues", "/pulls")))


def test_gitlab_encodes_full_group_path_then_uses_numeric_project_id(tmp_path):
    requested_path = "group/subgroup/demo"
    detail_path = "projects/group%2Fsubgroup%2Fdemo"
    project_root = "projects/314"
    FakeClient.details[detail_path] = {
        "id": 314,
        "path_with_namespace": requested_path,
        "visibility": "internal",
        "default_branch": "main",
        "issues_enabled": False,
        "merge_requests_enabled": True,
        "releases_access_level": "disabled",
    }
    FakeClient.payloads[_payload_key(f"{project_root}/repository/commits", per_page=2, page=1, ref_name="main")] = [
        {"id": "authored-in-window", "authored_date": "2026-10-11T23:59:59Z", "committed_date": "2026-10-12T00:00:00Z"},
        {"id": "committed-in-window", "authored_date": "2026-10-10T23:59:59Z", "committed_date": "2026-10-11T00:00:00Z"},
    ]
    FakeClient.payloads[_payload_key(f"{project_root}/repository/contributors", per_page=2, page=1)] = [{"id": 315}]

    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitlab",
        instance_url="https://git.example.org",
        repo=requested_path,
        token="gitlab-test-token",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    resource_paths = {path for path, _ in FakeClient.requests}

    assert detail_path in resource_paths
    assert f"{project_root}/repository/commits" in resource_paths
    assert f"{project_root}/issues" not in resource_paths
    assert f"{project_root}/merge_requests" in resource_paths
    assert f"{project_root}/releases" not in resource_paths
    assert [record["id"] for record in _records(run_dir, "commits.jsonl")] == ["committed-in-window"]
    assert manifest["commit_time_basis"] == "committed_at"
    assert manifest["resources"]["commits"]["time_field"] == "committed_date"
    assert manifest["resources"]["issues"]["status"] == "unavailable"
    assert manifest["resources"]["releases"]["status"] == "unavailable"
    assert manifest["resources"]["pull_requests"]["state_requests"]["all"]["status"] == "complete"
    assert all(path == detail_path or path.startswith("projects/314/") for path, _ in FakeClient.requests)


def test_gitlab_native_contributors_and_releases_deduplicate_without_ids(tmp_path):
    repo = "group/native"
    detail_path = "projects/group%2Fnative"
    project_root = "projects/321"
    FakeClient.details[detail_path] = {
        "id": 321,
        "path_with_namespace": repo,
        "visibility": "public",
        "default_branch": "main",
        "issues_enabled": False,
        "merge_requests_enabled": False,
    }
    FakeClient.payloads[
        _payload_key(f"{project_root}/repository/commits", per_page=2, page=1, ref_name="main")
    ] = []
    contributors_path = f"{project_root}/repository/contributors"
    releases_path = f"{project_root}/releases"
    contributors_params = _payload_key(contributors_path, per_page=2, page=1)[1]
    releases_params = _payload_key(releases_path, per_page=2, page=1)[1]
    contributor = {
        "name": "Example Author",
        "email": "AUTHOR@example.org",
        "commits": 4,
        "additions": 12,
        "deletions": 3,
    }
    release = {
        "tag_name": "v1.2.3",
        "name": "v1.2.3",
        "released_at": "2026-10-11T00:00:00Z",
    }
    for path, params, record in (
        (contributors_path, contributors_params, contributor),
        (releases_path, releases_params, release),
    ):
        FakeClient.page_counts[(path, None)] = 2
        FakeClient.page_payloads[(path, params, 1)] = [record]
        FakeClient.page_payloads[(path, params, 2)] = [dict(record)]

    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitlab",
        instance_url="https://git.example.org",
        repo=repo,
        token="gitlab-test-token",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    for resource in ("contributors", "releases"):
        stats = manifest["resources"][resource]
        assert stats["status"] == "complete"
        assert stats["requests"] == stats["pages"] == 2
        assert stats["fetched"] == 2
        assert stats["written"] == 1
        assert stats["skipped"] == 1
        assert stats["end_reached"] is True
    assert _records(run_dir, "contributors.jsonl") == [contributor]
    assert _records(run_dir, "releases.jsonl") == [release]

    processed_dir = process_run(run_dir, tmp_path / "processed")
    normalized_contributors = _records(processed_dir, "contributors.jsonl")
    normalized_releases = _records(processed_dir, "releases.jsonl")
    assert len(normalized_contributors) == 1
    assert normalized_contributors[0]["actor_login"] is None
    assert len(normalized_releases) == 1
    assert normalized_releases[0]["tag_name"] == "v1.2.3"


@pytest.mark.parametrize(
    ("resource", "record"),
    [
        ("releases", {"name": "missing-tag", "released_at": "2026-10-11T12:00:00Z"}),
        ("contributors", {"commits": 3, "additions": 1, "deletions": 0}),
    ],
)
def test_gitlab_record_without_resource_specific_dedupe_key_is_incomplete(
    tmp_path, resource, record
):
    repo = "group/missing-key"
    detail_path = "projects/group%2Fmissing-key"
    project_root = "projects/322"
    FakeClient.details[detail_path] = {
        "id": 322,
        "path_with_namespace": repo,
        "visibility": "private",
        "default_branch": None,
        "empty_repo": True,
        "issues_enabled": False,
        "merge_requests_enabled": False,
    }
    endpoint = (
        f"{project_root}/repository/contributors"
        if resource == "contributors"
        else f"{project_root}/releases"
    )
    FakeClient.payloads[_payload_key(endpoint, per_page=2, page=1)] = [record]

    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitlab",
        instance_url="https://git.example.org",
        repo=repo,
        token="gitlab-test-token",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    stats = manifest["resources"][resource]

    assert stats["status"] == "incomplete"
    assert "no stable identity for deduplication" in stats["reason"]
    filename = "contributors.jsonl" if resource == "contributors" else "releases.jsonl"
    assert _records(run_dir, filename) == [record]


def test_platform_errors_keep_partial_rows_and_mark_resource_incomplete(tmp_path):
    repo_root = "repos/acme/demo"
    FakeClient.details[repo_root] = {
        "id": 28,
        "full_name": "acme/demo",
        "visibility": "public",
        "default_branch": "main",
        "issues_enabled": True,
        "pull_requests_enabled": False,
    }
    FakeClient.payloads[_payload_key(f"{repo_root}/commits", per_page=2, page=1, sha="main")] = []
    FakeClient.payloads[_payload_key(f"{repo_root}/issues", per_page=2, page=1, state="open")] = [
        {"id": 1, "created_at": "2026-10-11T08:00:00Z"},
    ]
    FakeClient.failures.add((f"{repo_root}/issues", "progressing"))

    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitee",
        instance_url="https://gitee.com",
        repo="acme/demo",
        token="token-value",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["status"] == "partial_failure"
    assert manifest["resources"]["issues"]["status"] == "incomplete"
    assert manifest["resources"]["issues"]["state_requests"]["progressing"]["requests"] == 1
    assert manifest["resources"]["issues"]["state_requests"]["progressing"]["end_reached"] is False
    assert len(_records(run_dir, "issues.jsonl")) == 1
    assert manifest["resources"]["pull_requests"]["status"] == "unavailable"


def test_empty_repository_records_zero_commits_as_complete(tmp_path):
    repo_root = "projects/22"
    detail_path = "projects/group%2Fempty"
    FakeClient.details[detail_path] = {
        "id": 22,
        "path_with_namespace": "group/empty",
        "default_branch": None,
        "empty_repo": True,
        "visibility": "private",
        "issues_enabled": True,
        "merge_requests_enabled": True,
    }
    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitlab",
        instance_url="https://git.example.org",
        repo="group/empty",
        token="token-value",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    assert f"{repo_root}/repository/commits" not in {path for path, _ in FakeClient.requests}
    assert manifest["resources"]["commits"]["status"] == "complete"
    assert manifest["resources"]["commits"]["written"] == 0
    assert (run_dir / "commits.jsonl").read_text(encoding="utf-8") == ""


def test_missing_default_branch_without_explicit_empty_flag_is_incomplete(tmp_path):
    detail_path = "projects/group%2Funknown-empty"
    FakeClient.details[detail_path] = {
        "id": 23,
        "path_with_namespace": "group/unknown-empty",
        "default_branch": None,
        "visibility": "private",
        "issues_enabled": False,
        "merge_requests_enabled": False,
        "releases_access_level": "disabled",
    }

    run_dir = collect_platform_repository(
        _config(tmp_path),
        platform="gitlab",
        instance_url="https://git.example.org",
        repo="group/unknown-empty",
        token="token-value",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    commit_requests = [path for path, _ in FakeClient.requests if path.endswith("/repository/commits")]

    assert commit_requests == []
    assert manifest["status"] == "partial_failure"
    assert manifest["resources"]["commits"]["status"] == "incomplete"
    assert "emptiness is not confirmed" in manifest["resources"]["commits"]["reason"]
    assert manifest["resources"]["commits"]["state_requests"]["default_branch"]["pages"] == 0
    assert (run_dir / "commits.jsonl").read_text(encoding="utf-8") == ""


def test_resource_page_budget_is_shared_across_state_requests(tmp_path):
    repo_root = "repos/acme/demo"
    FakeClient.details[repo_root] = {
        "id": 29,
        "full_name": "acme/demo",
        "visibility": "public",
        "default_branch": "main",
        "issues_enabled": True,
        "pull_requests_enabled": True,
    }
    FakeClient.page_counts[(f"{repo_root}/issues", "open")] = 3
    run_dir = collect_platform_repository(
        _config(tmp_path, max_pages=2),
        platform="gitee",
        instance_url="https://gitee.com",
        repo="acme/demo",
        token="token-value",
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    issues = manifest["resources"]["issues"]
    pulls = manifest["resources"]["pull_requests"]

    assert manifest["status"] == "partial_failure"
    assert issues["status"] == "incomplete"
    assert issues["requests"] == issues["pages"] == 2
    assert issues["state_requests"]["open"]["requests"] == 2
    assert issues["state_requests"]["open"]["status"] == "incomplete"
    assert issues["state_requests"]["progressing"]["requests"] == 0
    assert issues["state_requests"]["progressing"]["pages"] == 0
    assert "not requested" in issues["state_requests"]["progressing"]["reason"]
    assert pulls["state_requests"]["open"]["status"] == "complete"
    assert pulls["state_requests"]["closed"]["status"] == "complete"
    assert pulls["state_requests"]["merged"]["status"] == "incomplete"
    assert pulls["state_requests"]["merged"]["pages"] == 0
    assert (run_dir / "issues.jsonl").is_file()


def test_repository_detail_failure_does_not_create_an_empty_run(tmp_path, monkeypatch):
    output_dir = tmp_path / "raw-output"

    def reject_detail(self, path, *, params=None):
        raise PlatformApiError("gitee returned HTTP 404", status=404)

    monkeypatch.setattr(FakeClient, "get_json", reject_detail)
    with pytest.raises(PlatformApiError) as raised:
        collect_platform_repository(
            _config(output_dir),
            platform="gitee",
            instance_url="https://gitee.com",
            repo="private/not-found",
            token="token-value",
        )

    assert raised.value.status == 404
    assert not output_dir.exists()


def test_all_incomplete_resources_remain_processable_with_partial_provenance(tmp_path):
    repo_root = "repos/acme/demo"
    FakeClient.details[repo_root] = {
        "id": 30,
        "full_name": "acme/demo",
        "visibility": "public",
        "default_branch": "main",
        "issues_enabled": True,
        "pull_requests_enabled": True,
    }
    FakeClient.failures.add((f"{repo_root}/commits", None))
    FakeClient.failures.update(
        (f"{repo_root}/issues", state)
        for state in ("open", "progressing", "closed", "rejected")
    )
    FakeClient.failures.update(
        (f"{repo_root}/pulls", state)
        for state in ("open", "closed", "merged")
    )
    FakeClient.failures.add((f"{repo_root}/contributors", None))
    FakeClient.failures.add((f"{repo_root}/releases", None))

    raw_run = collect_platform_repository(
        _config(tmp_path / "raw"),
        platform="gitee",
        instance_url="https://gitee.com",
        repo="acme/demo",
        token="token-value",
    )
    raw_manifest = json.loads((raw_run / "manifest.json").read_text(encoding="utf-8"))
    processed_run = process_run(raw_run, tmp_path / "processed")
    processed_manifest = json.loads((processed_run / "manifest.json").read_text(encoding="utf-8"))

    assert raw_manifest["status"] == "partial_failure"
    assert all(
        raw_manifest["resources"][resource]["status"] == "incomplete"
        for resource in ("commits", "issues", "pull_requests", "contributors", "releases")
    )
    assert all((raw_run / filename).is_file() for filename in (
        "commits.jsonl", "issues.jsonl", "pull_requests.jsonl", "contributors.jsonl", "releases.jsonl"
    ))
    assert processed_manifest["status"] == "success"
    assert processed_manifest["source_status"] == "partial_failure"
    assert all(
        processed_manifest["source_collection"][resource]["status"] == "incomplete"
        for resource in ("commits", "issues", "pull_requests", "contributors", "releases")
    )


def test_cancelled_collection_keeps_a_failed_manifest_after_identity_resolution(tmp_path):
    repo_path = "repos/acme/demo"
    FakeClient.details[repo_path] = {
        "id": 31,
        "full_name": "acme/demo",
        "visibility": "public",
        "default_branch": "main",
        "issues_enabled": True,
        "pull_requests_enabled": True,
    }
    cancel_calls = 0

    def cancel_after_detail():
        nonlocal cancel_calls
        cancel_calls += 1
        return cancel_calls > 0

    with pytest.raises(PlatformCollectionCancelled):
        collect_platform_repository(
            _config(tmp_path),
            platform="gitee",
            instance_url="https://gitee.com",
            repo="acme/demo",
            token="token-value",
            cancel_requested=cancel_after_detail,
        )

    repository_root = tmp_path / repository_identity("gitee", "https://gitee.com", "31", "acme/demo")["repository_id"]
    run_dirs = list(repository_root.iterdir())
    assert len(run_dirs) == 1
    manifest = json.loads((run_dirs[0] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "failed"
    assert "token-value" not in json.dumps(manifest)


def test_client_keeps_auth_scoped_and_refuses_out_of_prefix_pagination_links():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org/gitlab",
        token="safe-token",
    )
    assert client._valid_api_url("https://git.example.org/gitlab/api/v4/projects/1")
    assert not client._valid_api_url("https://git.example.org/api/v4/projects/1")
    assert not client._valid_api_url("https://elsewhere.example/gitlab/api/v4/projects/1")
    with pytest.raises(PlatformApiError, match="pagination link left") as raised:
        client._next_url(
            '<https://attacker.invalid/gitlab/api/v4/projects/1?page=3>; rel="next"',
            "https://git.example.org/gitlab/api/v4/projects/1?page=1",
        )
    assert "safe-token" not in str(raised.value)
    with pytest.raises(ValueError, match="inside the configured API prefix"):
        client._build_url("../users")
    redirect_handler = collector._ApiPathRedirectHandler(client._valid_api_url)
    allowed = redirect_handler.redirect_request(
        Request("https://git.example.org/gitlab/api/v4/projects/old"),
        None,
        301,
        "moved",
        {},
        "https://git.example.org/gitlab/api/v4/projects/42",
    )
    assert allowed.full_url.endswith("/gitlab/api/v4/projects/42")
    with pytest.raises(HTTPError, match="redirect outside configured API path refused"):
        redirect_handler.redirect_request(
            Request("https://git.example.org/gitlab/api/v4/projects/old"),
            None,
            301,
            "moved",
            {},
            "https://git.example.org/api/v4/projects/42",
        )


def test_client_authentication_and_bounded_retries_with_mocked_transport():
    class JsonResponse:
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"ok":true}'

    gitee = PlatformRestClient(
        platform="gitee",
        instance_url="https://gitee.com",
        token="a +/token",
        max_retries=0,
    )
    gitee_requests = []

    def gitee_open(request, timeout):
        gitee_requests.append(request)
        return JsonResponse()

    gitee._opener.open = gitee_open
    assert gitee.get_json("repos/acme/demo")["ok"] is True
    assert parse_qs(urlsplit(gitee_requests[0].full_url).query)["access_token"] == ["a +/token"]
    assert "a +/token" not in gitee_requests[0].full_url
    assert gitee_requests[0].get_header("Private-token") is None
    gitee_redirect_handler = next(
        handler
        for handler in gitee._opener.handlers
        if isinstance(handler, collector._ApiPathRedirectHandler)
    )
    redirected = gitee_redirect_handler.redirect_request(
        Request(gitee_requests[0].full_url),
        None,
        301,
        "moved",
        {},
        "https://gitee.com/api/v5/repos/acme/renamed",
    )
    assert parse_qs(urlsplit(redirected.full_url).query)["access_token"] == ["a +/token"]

    gitlab = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="header-token",
        max_retries=2,
    )
    gitlab_requests = []
    delays: list[float] = []
    gitlab._wait = delays.append

    def gitlab_open(request, timeout):
        gitlab_requests.append(request)
        if len(gitlab_requests) < 3:
            raise HTTPError(request.full_url, 503, "unavailable", {}, BytesIO(b""))
        return JsonResponse()

    gitlab._opener.open = gitlab_open
    assert gitlab.get_json("projects/1")["ok"] is True
    assert len(gitlab_requests) == 3
    assert all(request.get_header("Private-token") == "header-token" for request in gitlab_requests)
    assert len(delays) == 2
    assert all("header-token" not in request.full_url for request in gitlab_requests)


@pytest.mark.parametrize(("status", "expected_attempts"), [(401, 1), (403, 1), (404, 1), (429, 3)])
def test_auth_permission_not_found_and_rate_limit_statuses(status, expected_attempts):
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="no-leak-token",
        max_retries=2,
    )
    attempts = []
    client._wait = lambda seconds: None

    def fail_with_status(request, timeout):
        attempts.append(request)
        headers = {"Retry-After": "0"} if status == 429 else {}
        raise HTTPError(request.full_url, status, "response body with no-leak-token", headers, BytesIO(b""))

    client._opener.open = fail_with_status
    with pytest.raises(PlatformApiError) as raised:
        client.get_json("projects/1")

    assert raised.value.status == status
    assert len(attempts) == expected_attempts
    assert "no-leak-token" not in str(raised.value)
    assert "https://" not in str(raised.value)


def test_rate_limit_header_retries_403_but_tls_failure_does_not_retry():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token-value",
        max_retries=2,
    )
    delays: list[float] = []
    client._wait = delays.append
    requests = []

    def rate_limited_once(request, timeout):
        requests.append(request)
        if len(requests) == 1:
            raise HTTPError(request.full_url, 403, "rate limited", {"X-RateLimit-Remaining": "0"}, BytesIO(b""))
        return _JsonResponse(b'{"ok":true}')

    client._opener.open = rate_limited_once
    assert client.get_json("projects/1")["ok"] is True
    assert len(requests) == 2
    assert len(delays) == 1

    tls_client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="tls-secret",
        max_retries=3,
    )
    tls_attempts = []

    def fail_tls(request, timeout):
        tls_attempts.append(request)
        raise URLError(ssl.SSLCertVerificationError("certificate failure tls-secret"))

    tls_client._opener.open = fail_tls
    with pytest.raises(PlatformApiError, match="TLS certificate verification failed") as raised:
        tls_client.get_json("projects/1")
    assert len(tls_attempts) == 1
    assert "tls-secret" not in str(raised.value)


def test_network_failure_retries_are_bounded_and_errors_do_not_expose_urls():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="network-secret",
        max_retries=1,
    )
    client._wait = lambda seconds: None
    requests = []

    def fail_network(request, timeout):
        requests.append(request)
        raise URLError("https://private-host.invalid?token=network-secret")

    client._opener.open = fail_network
    with pytest.raises(PlatformApiError, match="network request failed") as raised:
        client.get_json("projects/1")
    assert len(requests) == 2
    assert "network-secret" not in str(raised.value)
    assert "private-host" not in str(raised.value)


def test_pagination_uses_next_link_and_never_marks_a_capped_full_page_complete():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
    )
    first_url = client._build_url("projects/1/issues", {"per_page": 1, "page": 1})
    responses = [
        _JsonResponse(
            b'[{"id":1}]',
            {"link": f'<{first_url.replace("page=1", "page=2")}>; rel="next"'},
        ),
        _JsonResponse(b"[]"),
    ]
    requested_urls = []

    def linked_pages(request, timeout):
        requested_urls.append(request.full_url)
        return responses.pop(0)

    client._opener.open = linked_pages
    requests_seen: list[int] = []
    pages_seen: list[int] = []
    records = list(
        client.paginate(
            "projects/1/issues",
            params={"per_page": 1, "page": 1},
            max_pages=2,
            on_request=requests_seen.append,
            on_page=pages_seen.append,
        )
    )
    assert records == [{"id": 1}]
    assert len(requested_urls) == 2
    assert requests_seen == pages_seen == [1, 2]

    jumped_client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
    )
    first_url = jumped_client._build_url("projects/1/issues", {"per_page": 1, "page": 1})
    responses = [
        _JsonResponse(
            b'[{"id":1}]',
            {"Link": f'<{first_url.replace("page=1", "page=4")}>; rel="next"'},
        ),
        _JsonResponse(b'[{"id":2}]'),
        _JsonResponse(b"[]"),
    ]
    jumped_urls = []

    def jumped_pages(request, timeout):
        jumped_urls.append(request.full_url)
        return responses.pop(0)

    jumped_client._opener.open = jumped_pages
    assert list(
        jumped_client.paginate(
            "projects/1/issues",
            params={"per_page": 1, "page": 1},
            max_pages=3,
        )
    ) == [{"id": 1}, {"id": 2}]
    assert [parse_qs(urlsplit(url).query)["page"][0] for url in jumped_urls] == ["1", "4", "5"]

    capped_client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
    )
    capped_requests = []
    capped_client._opener.open = lambda request, timeout: (
        capped_requests.append(request) or _JsonResponse(b'[{"id":1}]')
    )
    with pytest.raises(PlatformApiError, match="pagination limit reached before the last page"):
        list(capped_client.paginate("projects/1/issues", params={"per_page": 1, "page": 1}, max_pages=1))
    assert len(capped_requests) == 1


def test_gitee_contributors_are_one_native_snapshot_not_length_based_pages():
    client = PlatformRestClient(platform="gitee", instance_url="https://gitee.com", token="session-token")
    snapshot = [{"name": f"Person {i}", "email": f"p{i}@example.invalid", "contributions": i} for i in range(5)]
    requested = []

    def respond(request, timeout):
        requested.append(request.full_url)
        assert len(requested) == 1
        return _JsonResponse(json.dumps(snapshot).encode(), {"total_count": "5"})

    client._opener.open = respond
    assert list(client.paginate("repos/acme/demo/contributors", params={"per_page": 2, "page": 1}, max_pages=1)) == snapshot
    assert parse_qs(urlsplit(requested[0]).query) == {"access_token": ["session-token"]}


@pytest.mark.parametrize("headers", [
    {"Link": '<https://gitee.com/api/v5/repos/acme/demo/contributors?page=2>; rel="next"'},
    {"X-Next-Page": "2"},
    {"total_count": "3"},
    {"total_count": "unknown"},
])
def test_gitee_snapshot_does_not_hide_unexpected_pagination_or_truncation(headers):
    client = PlatformRestClient(platform="gitee", instance_url="https://gitee.com", token="session-token")
    client._opener.open = lambda request, timeout: _JsonResponse(b'[{"id":1}]', headers)
    with pytest.raises(PlatformApiError, match="snapshot"):
        list(client.paginate("repos/acme/demo/contributors", params={"per_page": 100, "page": 1}, max_pages=20))


def test_gitee_native_contributor_snapshot_key_does_not_require_account_id(tmp_path):
    repo = "acme/snapshot"
    FakeClient.details[f"repos/{repo}"] = {"id": 72, "full_name": repo, "visibility": "public", "default_branch": "main"}
    first = {"name": "Snapshot Author", "email": "author@example.invalid", "contributions": 4}
    second = {"name": "Other Author", "email": "other@example.invalid", "contributions": 2}
    FakeClient.payloads[_payload_key(f"repos/{repo}/contributors", per_page=2, page=1)] = [first, dict(first), second]
    run = collect_platform_repository(_config(tmp_path), platform="gitee", instance_url="https://gitee.com", repo=repo, token="test-token")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    snapshot = manifest["resources"]["contributors"]
    assert snapshot["status"] == "complete"
    assert snapshot["written"] == 2
    assert snapshot["skipped"] == 1
    assert _records(run, "contributors.jsonl") == [first, second]
    processed = process_run(run, tmp_path / "processed")
    assert all(row["actor_login"] is None for row in _records(processed, "contributors.jsonl"))


def test_gitee_complete_snapshot_preserves_unidentified_native_rows(tmp_path):
    repo = "acme/anonymous-snapshot"
    FakeClient.details[f"repos/{repo}"] = {"id": 73, "full_name": repo, "visibility": "public", "default_branch": "main"}
    anonymous = {"name": "", "email": "", "contributions": 3}
    FakeClient.payloads[_payload_key(f"repos/{repo}/contributors", per_page=2, page=1)] = [anonymous, dict(anonymous)]
    run = collect_platform_repository(_config(tmp_path), platform="gitee", instance_url="https://gitee.com", repo=repo, token="test-token")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["resources"]["contributors"]["status"] == "complete"
    assert manifest["resources"]["contributors"]["written"] == 2
    assert _records(run, "contributors.jsonl") == [anonymous, anonymous]


def test_gitee_issue_next_link_repairs_observed_server_sort_alias():
    """Gitee emits created_at in Link but rejects it as an Issue sort value."""
    client = PlatformRestClient(platform="gitee", instance_url="https://gitee.com", token="session-token")
    responses = [
        _JsonResponse(
            b'[{"id":1}]',
            {"Link": '</api/v5/repos/acme/demo/issues?direction=desc&owner=acme&page=2&per_page=1&repo=demo&sort=created_at&state=closed&access_token=stale>; rel=next'},
        ),
        _JsonResponse(b"[]"),
    ]
    requested = []

    def respond(request, timeout):
        requested.append(request.full_url)
        params = parse_qs(urlsplit(request.full_url).query)
        if params["page"] == ["2"] and params.get("sort") != ["created"]:
            raise HTTPError(request.full_url, 400, "invalid sort", {}, BytesIO())
        return responses.pop(0)

    client._opener.open = respond
    assert list(client.paginate("repos/acme/demo/issues", params={"per_page": 1, "page": 1, "state": "closed"}, max_pages=2)) == [{"id": 1}]
    assert len(requested) == 2
    params = parse_qs(urlsplit(requested[1]).query)
    assert params == {"direction": ["desc"], "owner": ["acme"], "page": ["2"], "per_page": ["1"], "repo": ["demo"], "sort": ["created"], "state": ["closed"], "access_token": ["session-token"]}


@pytest.mark.parametrize("platform,path,sort", [
    ("gitlab", "projects/1/issues", "created_at"),
    ("gitee", "repos/acme/demo/commits", "created_at"),
    ("gitee", "repos/acme/demo/issues/1", "created_at"),
    ("gitee", "repos/acme/demo/issues", "created"),
    ("gitee", "repos/acme/demo/issues", "updated_at"),
    ("gitee", "repos/acme/demo/issues", "unknown"),
])
def test_gitee_issue_sort_workaround_does_not_rewrite_other_links(platform, path, sort):
    client = PlatformRestClient(platform=platform, instance_url="https://example.org/prefix", token="token")
    current = client._build_url(path, {"page": 1})
    next_url = client._build_url(path, {"page": 2, "sort": sort})
    assert client._next_url(f'<{next_url}>; rel="next"', current) == next_url
    with pytest.raises(PlatformApiError, match="origin or prefix"):
        client._next_url('<https://elsewhere.invalid/api/v5/repos/acme/demo/issues?sort=created_at>; rel=next', current)


def test_repeated_page_url_and_encoded_token_redaction():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
    )
    repeated_url = client._build_url("projects/1/issues", {"per_page": 1, "page": 1})
    requests = []
    client._opener.open = lambda request, timeout: (
        requests.append(request)
        or _JsonResponse(b'[{"id":1}]', {"Link": f'<{repeated_url}>; rel="next"'})
    )
    with pytest.raises(PlatformApiError, match="pagination repeated a page URL"):
        list(client.paginate("projects/1/issues", params={"per_page": 1, "page": 1}, max_pages=3))
    assert len(requests) == 1

    token = "a +/token"
    sanitized = collector._safe_error(
        f"raw={token}; percent={quote(token, safe='')}; plus={quote_plus(token, safe='')}",
        token,
        Path("build/acceptance/private-run"),
    )
    assert token not in sanitized
    assert quote(token, safe="") not in sanitized
    assert quote_plus(token, safe="") not in sanitized


def test_cancelled_client_stops_before_request():
    client = PlatformRestClient(
        platform="gitlab",
        instance_url="https://git.example.org",
        token="token",
        cancel_requested=lambda: True,
    )
    with pytest.raises(PlatformCollectionCancelled):
        client.get_json("projects/1")
