from __future__ import annotations

import io
import json
from email.message import Message
from http.client import IncompleteRead
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request

import pytest

from project_health import __version__
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion import cli as cli_module
from project_health.ingestion.github_client import (
    GitHubApiError,
    GitHubClient,
    _SameOriginRedirectHandler,
)


class FakeResponse:
    def __init__(self, payload: Any, *, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.status = status
        self.headers = Message()
        for key, value in (headers or {}).items():
            self.headers[key] = value
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def make_http_error(status: int, message: str, headers: dict[str, str] | None = None) -> HTTPError:
    error_headers = Message()
    for key, value in (headers or {}).items():
        error_headers[key] = value
    body = io.BytesIO(json.dumps({"message": message}).encode("utf-8"))
    return HTTPError("https://api.github.com/test", status, message, error_headers, body)


def test_paginate_follows_next_link_and_sets_headers() -> None:
    responses = iter(
        [
            FakeResponse(
                [{"id": 1}],
                headers={"Link": '<https://api.github.com/test?page=2>; rel="next"'},
            ),
            FakeResponse([{"id": 2}]),
        ]
    )
    requests: list[Any] = []

    def fake_urlopen(request: Any, timeout: float) -> FakeResponse:
        requests.append((request, timeout))
        return next(responses)

    client = GitHubClient(token="test-token", sleep=lambda _: None)
    with patch.object(client._opener, "open", fake_urlopen):
        records = list(client.paginate("/test", params={"per_page": 100}, max_pages=2))

    assert [record["id"] for record in records] == [1, 2]
    assert len(requests) == 2
    assert requests[0][0].get_header("Accept") == "application/vnd.github+json"
    assert requests[0][0].get_header("User-agent") == f"project-health/{__version__}"
    assert requests[0][0].get_header("Authorization") == "Bearer test-token"
    assert "test-token" not in requests[0][0].full_url
    assert requests[1][0].full_url.endswith("/test?page=2")


def test_paginate_rejects_next_link_on_another_origin() -> None:
    response = FakeResponse(
        [{"id": 1}],
        headers={"Link": '<https://attacker.example/collect>; rel="next"'},
    )
    requests: list[Any] = []

    def fake_open(request: Any, timeout: float) -> FakeResponse:
        requests.append(request)
        return response

    client = GitHubClient(token="test-token")
    with patch.object(client._opener, "open", fake_open):
        with pytest.raises(GitHubApiError, match="configured API origin"):
            list(client.paginate("/test", params={}, max_pages=2))

    assert len(requests) == 1
    assert requests[0].get_header("Authorization") == "Bearer test-token"


def test_client_rejects_unsafe_base_urls_and_resource_paths() -> None:
    for base_url in (
        "https://user:password@api.github.com",
        "https://api.github.com?token=secret",
        "ftp://api.github.com",
        "http://api.github.com",
    ):
        with pytest.raises(ValueError, match="base_url must use"):
            GitHubClient(base_url=base_url)

    client = GitHubClient()
    with pytest.raises(ValueError, match="configured origin"):
        list(client.paginate("https://attacker.example/test", params={}))
    assert GitHubClient(base_url="http://127.0.0.1:8000").base_url == "http://127.0.0.1:8000"


def test_redirect_handler_refuses_cross_origin_redirects() -> None:
    request = Request("https://api.github.com/test", headers={"Authorization": "Bearer test-token"})
    handler = _SameOriginRedirectHandler(("https", "api.github.com", 443))

    with pytest.raises(HTTPError, match="cross-origin redirect refused"):
        handler.redirect_request(
            request,
            io.BytesIO(),
            302,
            "Found",
            Message(),
            "https://attacker.example/collect",
        )


def test_retry_after_is_used_for_rate_limit() -> None:
    responses = iter(
        [
            make_http_error(429, "rate limited", {"Retry-After": "2"}),
            FakeResponse([]),
        ]
    )
    delays: list[float] = []

    def fake_urlopen(_: Any, timeout: float) -> FakeResponse:
        return next(responses)

    client = GitHubClient(max_retries=1, sleep=delays.append)
    with patch.object(client._opener, "open", fake_urlopen):
        assert list(client.paginate("/test", params={}, max_pages=1)) == []

    assert delays == [2.0]


def test_rate_limit_reset_header_is_used_for_403() -> None:
    responses = iter(
        [
            make_http_error(
                403,
                "API rate limit exceeded",
                {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "110"},
            ),
            FakeResponse([]),
        ]
    )
    delays: list[float] = []

    def fake_urlopen(_: Any, timeout: float) -> FakeResponse:
        return next(responses)

    client = GitHubClient(max_retries=1, sleep=delays.append, clock=lambda: 100.0)
    with patch.object(client._opener, "open", fake_urlopen):
        assert list(client.paginate("/test", params={}, max_pages=1)) == []

    assert delays == [10.0]


def test_non_retryable_http_error_fails_immediately() -> None:
    delays: list[float] = []

    def fake_urlopen(_: Any, timeout: float) -> FakeResponse:
        raise make_http_error(404, "Not Found")

    client = GitHubClient(max_retries=3, sleep=delays.append)
    with patch.object(client._opener, "open", fake_urlopen):
        with pytest.raises(GitHubApiError) as error:
            list(client.paginate("/test", params={}, max_pages=1))

    assert error.value.status == 404
    assert delays == []


def test_transient_transport_errors_are_retried() -> None:
    responses = iter([TimeoutError(), IncompleteRead(b"partial", 1), FakeResponse([])])
    delays: list[float] = []

    def fake_urlopen(_: Any, timeout: float) -> FakeResponse:
        action = next(responses)
        if isinstance(action, BaseException):
            raise action
        return action

    client = GitHubClient(max_retries=2, sleep=delays.append)
    with patch.object(client._opener, "open", fake_urlopen):
        assert list(client.paginate("/test", params={}, max_pages=1)) == []

    assert delays == [1.0, 2.0]


def test_max_pages_does_not_silently_truncate() -> None:
    response = FakeResponse(
        [{"id": 1}],
        headers={"Link": '<https://api.github.com/test?page=2>; rel="next"'},
    )

    def fake_urlopen(_: Any, timeout: float) -> FakeResponse:
        return response

    client = GitHubClient()
    with patch.object(client._opener, "open", fake_urlopen):
        with pytest.raises(GitHubApiError, match="pagination limit"):
            list(client.paginate("/test", params={}, max_pages=1))


def test_collection_request_validates_repo_dates_and_page_size(tmp_path: Path) -> None:
    request = CollectionRequest.from_strings(
        repo="octocat/Hello-World",
        since="2026-01-01",
        until="2026-01-31",
        output_dir=tmp_path,
    )
    assert request.owner == "octocat"
    assert request.repository_name == "Hello-World"

    with pytest.raises(ValueError, match="owner/name"):
        CollectionRequest.from_strings(
            repo="invalid-repository",
            since="2026-01-01",
            until="2026-01-31",
        )
    with pytest.raises(ValueError, match="not be later"):
        CollectionRequest.from_strings(
            repo="octocat/Hello-World",
            since="2026-02-01",
            until="2026-01-31",
        )
    with pytest.raises(ValueError, match="between 1 and 100"):
        CollectionRequest.from_strings(
            repo="octocat/Hello-World",
            since="2026-01-01",
            until="2026-01-31",
            per_page=101,
        )


class FakeClient:
    base_url = "https://api.github.com"

    def __init__(self, payloads: dict[str, list[dict[str, Any]]], *, private: bool = False) -> None:
        self.payloads = payloads
        self.private = private
        self.calls: list[tuple[str, dict[str, str | int]]] = []
        self.metadata_calls: list[str] = []

    def get_json(self, path: str) -> dict[str, Any]:
        self.metadata_calls.append(path)
        return {
            "id": 1296269,
            "full_name": "octocat/Hello-World",
            "private": self.private,
        }

    def paginate(
        self,
        path: str,
        *,
        params: dict[str, str | int],
        max_pages: int,
        on_page: Any,
        stop_after_page: Any = None,
    ) -> Any:
        resource = path.rsplit("/", maxsplit=1)[-1]
        self.calls.append((path, params))
        on_page(1)
        records = self.payloads[resource]
        yield from records
        if stop_after_page is not None:
            stop_after_page(records)


def test_collector_filters_resources_and_writes_manifest(tmp_path: Path) -> None:
    payloads = {
        "commits": [
            {"sha": "inside", "commit": {"author": {"date": "2026-01-10T12:00:00Z"}, "committer": {"date": "2026-01-10T12:00:00Z"}}},
            {"sha": "outside", "commit": {"author": {"date": "2025-12-31T12:00:00Z"}, "committer": {"date": "2025-12-31T12:00:00Z"}}},
        ],
        "issues": [
            {"number": 1, "created_at": "2026-01-05T12:00:00Z"},
            {
                "number": 2,
                "created_at": "2026-01-06T12:00:00Z",
                "pull_request": {"url": "https://api.github.com/pulls/2"},
            },
            {"number": 3, "created_at": "2026-02-01T12:00:00Z"},
        ],
        "pulls": [{"number": 4, "created_at": "2026-01-07T12:00:00Z"}],
        "contributors": [{"login": "octocat", "contributions": 10}],
        "releases": [
            {"tag_name": "v2", "published_at": "2026-01-20T12:00:00Z"},
            {
                "tag_name": "v1",
                "published_at": None,
                "created_at": "2026-01-21T12:00:00Z",
            },
            {"tag_name": "old", "published_at": "2025-12-01T12:00:00Z"},
        ],
    }
    request = CollectionRequest.from_strings(
        repo="octocat/Hello-World",
        since="2026-01-01",
        until="2026-01-31",
        output_dir=tmp_path,
    )

    client = FakeClient(payloads)
    run_dir = RepositoryCollector(client).collect(request)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["status"] == "success"
    assert client.metadata_calls == ["/repos/octocat/Hello-World"]
    assert manifest["resources"]["commits"]["written"] == 1
    assert manifest["resources"]["issues"]["written"] == 1
    assert manifest["resources"]["pull_requests"]["written"] == 1
    assert manifest["resources"]["contributors"]["written"] == 1
    assert manifest["resources"]["releases"]["written"] == 2
    issue_params = next(params for path, params in client.calls if path.endswith("/issues"))
    assert issue_params["since"] == "2026-01-01T00:00:00Z"
    issue_records = [
        json.loads(line)
        for line in (run_dir / "issues.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert issue_records == [
        {"number": 1, "created_at": "2026-01-05T12:00:00Z"}
    ]


@pytest.mark.parametrize(
    ("resource", "pages", "expected_ids", "expected_requests"),
    [
        ("issues", [[(1, "2026-01-03", False), (2, "2026-02-01", True)], None], [1], 1),
        ("issues", [[(1, "2026-02-01", False), (2, "2026-01-03", False)],
                    [(3, "2026-01-10", False)]], [2, 3], 2),
        ("issues", [[(1, "2026-01-10", False)], [(2, "2026-01-03", False), (3, "2026-02-01", True)],
                    [(4, "2026-01-09", False)]], [1, 2, 4], 3),
        ("issues", [[(1, None, True), (2, "2026-02-01", True)], [(3, "2026-01-10", False)]], [3], 2),
        ("pulls", [[(1, "2026-01-25", False), (2, "2025-12-30", False)], None], [1], 1),
        ("pulls", [[(1, "2025-12-30", False), (2, "2026-01-25", False)],
                   [(3, "2026-01-09", False)]], [2, 3], 2),
    ],
)
def test_public_collection_checks_creation_order_before_stopping(
    tmp_path, resource, pages, expected_ids, expected_requests,
):
    client = GitHubClient()
    repo_path = "/repos/octocat/Hello-World"
    requested_pages = []

    def open_page(request, timeout):
        url = urlsplit(request.full_url)
        if url.path == repo_path:
            return FakeResponse({"id": 1296269, "full_name": "octocat/Hello-World", "private": False,
                                 "created_at": "2024-12-01T00:00:00Z"})
        if url.path != f"{repo_path}/{resource}":
            return FakeResponse([])
        args = parse_qs(url.query)
        assert args["sort"] == ["created"]
        assert args["direction"] == ["asc" if resource == "issues" else "desc"]
        number = int(args.get("page", ["1"])[0])
        requested_pages.append(number)
        records = pages[number - 1]
        assert records is not None, "collector fetched a page beyond a verified boundary"
        payload = [
            {"id": identifier, "created_at": f"{day}T00:00:00Z" if day else None,
             **({"pull_request": {}} if is_pr else {})}
            for identifier, day, is_pr in records
        ]
        next_query = urlencode({**args, "page": [number + 1]}, doseq=True)
        next_page = f"<https://api.github.com{url.path}?{next_query}>; rel=\"next\""
        return FakeResponse(payload, headers={"Link": next_page} if number < len(pages) else {})

    request = CollectionRequest.from_strings(repo="octocat/Hello-World", since="2026-01-01",
                                             until="2026-01-31", output_dir=tmp_path)
    with patch.object(client._opener, "open", open_page):
        run = RepositoryCollector(client).collect(request)
    name = "pull_requests" if resource == "pulls" else "issues"
    rows = [json.loads(line) for line in (run / f"{name}.jsonl").read_bytes().splitlines()]
    stats = json.loads((run / "manifest.json").read_bytes())["resources"][name]
    assert [row["id"] for row in rows] == expected_ids
    assert requested_pages == list(range(1, expected_requests + 1))
    assert stats["status"] == "success" and stats["requests"] == expected_requests


class FailingClient(FakeClient):
    def paginate(
        self,
        path: str,
        *,
        params: dict[str, str | int],
        max_pages: int,
        on_page: Any,
        stop_after_page: Any = None,
    ) -> Any:
        if path.endswith("/pulls"):
            raise GitHubApiError("temporary API failure", status=503, url=path)
        yield from super().paginate(path, params=params, max_pages=max_pages, on_page=on_page,
                                    stop_after_page=stop_after_page)


def test_collector_stops_and_writes_failed_manifest(tmp_path: Path) -> None:
    payloads = {
        "commits": [],
        "issues": [],
        "pulls": [],
        "contributors": [],
        "releases": [],
    }
    request = CollectionRequest.from_strings(
        repo="octocat/Hello-World",
        since="2026-01-01",
        until="2026-01-31",
        output_dir=tmp_path,
    )

    with pytest.raises(GitHubApiError, match="temporary API failure"):
        RepositoryCollector(FailingClient(payloads)).collect(request)

    run_dirs = list((tmp_path / "octocat__Hello-World").iterdir())
    assert len(run_dirs) == 1
    run_dir = run_dirs[0]
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "failed"
    assert manifest["resources"]["commits"]["status"] == "success"
    assert not (run_dir / "releases.jsonl").exists()


def test_single_run_failure_manifest_redacts_secret_url_and_path(tmp_path: Path) -> None:
    secret = "test-secret-token"

    class SensitiveFailingClient(FakeClient):
        token = secret

        def paginate(
            self,
            path: str,
            *,
            params: dict[str, str | int],
            max_pages: int,
            on_page: Any,
        ) -> Any:
            raise GitHubApiError(
                f"request failed with {secret} at https://private.example/api and {tmp_path}"
            )

    request = CollectionRequest.from_strings(
        repo="octocat/Hello-World",
        since="2026-01-01",
        until="2026-01-31",
        output_dir=tmp_path,
    )
    with pytest.raises(GitHubApiError):
        RepositoryCollector(SensitiveFailingClient({})).collect(request)

    run_dir = next((tmp_path / "octocat__Hello-World").iterdir())
    manifest_text = (run_dir / "manifest.json").read_text(encoding="utf-8")
    assert secret not in manifest_text
    assert "private.example" not in manifest_text
    assert str(tmp_path) not in manifest_text
    assert "[REDACTED]" in manifest_text
    assert "[URL]" in manifest_text


def test_collection_cli_requires_token_before_client_or_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    output_dir = tmp_path / "raw"

    def fail_if_constructed(**_: Any) -> None:
        raise AssertionError("client must not be constructed without credentials")

    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(cli_module, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli_module, "GitHubClient", fail_if_constructed)

    result = cli_module.main(
        [
            "--repo",
            "octocat/Hello-World",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-31",
            "--output-dir",
            str(output_dir),
        ]
    )

    assert result == 1
    assert "GITHUB_TOKEN is not configured" in capsys.readouterr().err
    assert not output_dir.exists()


def test_collection_cli_redacts_secret_url_and_path_from_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = "test-secret-token"
    monkeypatch.setenv("GITHUB_TOKEN", secret)
    monkeypatch.setattr(cli_module, "load_dotenv", lambda *args, **kwargs: None)

    class SensitiveCollector:
        def __init__(self, _: Any) -> None:
            pass

        def collect(self, request: CollectionRequest) -> Path:
            raise GitHubApiError(
                f"request failed with {secret} at https://private.example/api and {request.output_dir}"
            )

    monkeypatch.setattr(cli_module, "RepositoryCollector", SensitiveCollector)
    result = cli_module.main(
        [
            "--repo",
            "octocat/Hello-World",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-31",
            "--output-dir",
            str(tmp_path),
        ]
    )

    error_text = capsys.readouterr().err
    assert result == 1
    assert secret not in error_text
    assert "private.example" not in error_text
    assert str(tmp_path) not in error_text


def _window_request() -> CollectionRequest:
    return CollectionRequest.from_strings(
        repo="owner/repo", since="2025-01-01", until="2025-12-31"
    )


def test_descending_pull_requests_stop_once_past_the_window_start() -> None:
    """PR 按创建时间降序拉取：越过窗口起点后不再读取更旧的页。"""

    stats: dict[str, Any] = {"fetched": 0, "accepted": 0, "skipped": 0}
    records = [
        {"number": 4, "created_at": "2025-06-01T00:00:00Z"},
        {"number": 3, "created_at": "2025-01-01T00:00:00Z"},
        {"number": 2, "created_at": "2024-12-31T00:00:00Z"},
        {"number": 1, "created_at": "2020-01-01T00:00:00Z"},
    ]
    accepted = list(
        RepositoryCollector._filter_records(
            "pull_requests", iter(records), _window_request(), stats
        )
    )
    assert [item["number"] for item in accepted] == [4, 3]
    assert stats["fetched"] == 3  # 第 4 条从未被读取，翻页已停止
    assert stats["skipped"] == 1


def test_ascending_issues_stop_once_past_the_window_end() -> None:
    """issues 仍按升序拉取：越过窗口终点后停止。"""

    stats: dict[str, Any] = {"fetched": 0, "accepted": 0, "skipped": 0}
    records = [
        {"number": 1, "created_at": "2025-01-01T00:00:00Z"},
        {"number": 2, "created_at": "2025-12-31T00:00:00Z"},
        {"number": 3, "created_at": "2026-01-01T00:00:00Z"},
        {"number": 4, "created_at": "2026-02-01T00:00:00Z"},
    ]
    accepted = list(
        RepositoryCollector._filter_records(
            "issues", iter(records), _window_request(), stats
        )
    )
    assert [item["number"] for item in accepted] == [1, 2]
    assert stats["fetched"] == 3


def test_descending_releases_stop_once_past_the_window_start() -> None:
    """releases 同为降序，越过窗口起点后停止。"""

    stats: dict[str, Any] = {"fetched": 0, "accepted": 0, "skipped": 0}
    records = [
        {"id": 3, "published_at": "2025-03-01T00:00:00Z"},
        {"id": 2, "published_at": "2024-11-01T00:00:00Z"},
        {"id": 1, "published_at": "2019-01-01T00:00:00Z"},
    ]
    accepted = list(
        RepositoryCollector._filter_records(
            "releases", iter(records), _window_request(), stats
        )
    )
    assert [item["id"] for item in accepted] == [3]
    assert stats["fetched"] == 2
