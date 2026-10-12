"""Serve a fixed synthetic GitHub REST fixture on loopback for offline QA."""

from __future__ import annotations

import argparse
import hmac
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from typing import Any
from urllib.parse import urlsplit


REPOSITORY = "fixture/studio-demo"
UNAVAILABLE_REPOSITORY = "fixture/unavailable"
SINCE = "2026-03-01"
UNTIL = "2026-08-31"
RESOURCES = ("commits", "issues", "pull_requests", "contributors", "releases")
_ROUTES = {
    "commits": "commits",
    "issues": "issues",
    "pulls": "pull_requests",
    "contributors": "contributors",
    "releases": "releases",
}


def _make_dataset() -> dict[str, list[dict[str, Any]]]:
    records: dict[str, list[dict[str, Any]]] = {resource: [] for resource in RESOURCES}
    for month in range(3, 9):
        month_text = f"{month:02d}"
        base_time = f"2026-{month_text}"
        actor = {
            "login": "fixture-maintainer",
            "id": 4101,
            "type": "User",
        }
        event_time = f"{base_time}-05T12:00:00Z"
        records["commits"].append(
            {
                "sha": f"fixture-commit-2026{month_text}",
                "html_url": "https://github.invalid/fixture/studio-demo/commit/fixture",
                "author": actor,
                "committer": actor,
                "commit": {
                    "author": {
                        "name": "Synthetic Maintainer",
                        "email": "maintainer@example.invalid",
                        "date": event_time,
                    },
                    "committer": {
                        "name": "Synthetic Maintainer",
                        "email": "maintainer@example.invalid",
                        "date": event_time,
                    },
                    "message": "Synthetic offline fixture commit.",
                    "parents": [],
                },
            }
        )
        records["issues"].append(
            {
                "id": 5100 + month,
                "number": month,
                "title": f"Synthetic fixture issue {month_text}",
                "state": "closed",
                "created_at": event_time,
                "updated_at": f"{base_time}-07T12:00:00Z",
                "closed_at": f"{base_time}-07T12:00:00Z",
                "user": actor,
                "labels": [],
                "comments": 1,
            }
        )
        records["pull_requests"].append(
            {
                "id": 5200 + month,
                "number": month,
                "title": f"Synthetic fixture pull request {month_text}",
                "state": "closed",
                "draft": False,
                "created_at": f"{base_time}-10T12:00:00Z",
                "updated_at": f"{base_time}-12T12:00:00Z",
                "closed_at": f"{base_time}-12T12:00:00Z",
                "merged_at": f"{base_time}-12T12:00:00Z",
                "user": actor,
                "base": {"ref": "main"},
                "head": {"ref": f"fixture-{month_text}"},
            }
        )
        records["releases"].append(
            {
                "id": 5300 + month,
                "tag_name": f"fixture-v2026.{month_text}",
                "name": f"Synthetic fixture release {month_text}",
                "created_at": f"{base_time}-19T12:00:00Z",
                "published_at": f"{base_time}-20T12:00:00Z",
                "draft": False,
                "prerelease": False,
                "author": actor,
            }
        )

    records["contributors"] = [
        {"id": 4101, "login": "fixture-maintainer", "contributions": 12, "type": "User"},
        {"id": 4102, "login": "fixture-reviewer", "contributions": 6, "type": "User"},
        {"id": 4103, "login": "fixture-contributor", "contributions": 3, "type": "User"},
    ]
    return records


_DATASET = _make_dataset()


def create_server(*, token: str | None = None, port: int = 18769) -> ThreadingHTTPServer:
    """Create the fixed fixture server; port 0 is reserved for in-process tests."""

    if isinstance(port, bool) or not isinstance(port, int) or not (
        port == 0 or 1024 <= port <= 65535
    ):
        raise ValueError("port must be 0 for tests or between 1024 and 65535")
    expected_token = token if token is not None else os.environ.get("OFFLINE_GITHUB_TOKEN")
    if not expected_token or not expected_token.strip():
        raise ValueError("OFFLINE_GITHUB_TOKEN is not configured")

    class FixtureHandler(BaseHTTPRequestHandler):
        server_version = "OfflineGitHubFixture/1.0"
        sys_version = ""

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/__fixture/status":
                with self.server.request_lock:
                    counts = {
                        repo: dict(resources)
                        for repo, resources in self.server.request_counts.items()
                    }
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "dataset": "synthetic-offline-github",
                        "synthetic": True,
                        "repository": REPOSITORY,
                        "unavailable_repository": UNAVAILABLE_REPOSITORY,
                        "date_range": {"since": SINCE, "until": UNTIL},
                        "record_counts": {
                            resource: len(_DATASET[resource]) for resource in RESOURCES
                        },
                        "request_counts": counts,
                    },
                )
                return

            parts = path.strip("/").split("/")
            if parts[0] != "repos" or not (
                len(parts) == 3 or (len(parts) == 4 and parts[3] in _ROUTES)
            ):
                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Not Found"})
                return

            authorization = self.headers.get("Authorization", "").encode(
                "utf-8", errors="replace"
            )
            expected = f"Bearer {self.server.fixture_token}".encode("utf-8")
            if not hmac.compare_digest(authorization, expected):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"message": "Bad credentials"})
                return

            repo = f"{parts[1]}/{parts[2]}"
            if repo not in {REPOSITORY, UNAVAILABLE_REPOSITORY}:
                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Not Found"})
                return

            if len(parts) == 3:
                if repo == UNAVAILABLE_REPOSITORY:
                    self._send_json(HTTPStatus.NOT_FOUND, {"message": "Not Found"})
                else:
                    self._send_json(
                        HTTPStatus.OK,
                        {"id": 4001, "full_name": REPOSITORY, "private": False},
                    )
                return

            resource = _ROUTES[parts[3]]
            with self.server.request_lock:
                self.server.request_counts[repo][resource] += 1
            if repo == UNAVAILABLE_REPOSITORY:
                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Not Found"})
                return
            self._send_json(HTTPStatus.OK, _DATASET[resource])

        def _send_json(self, status: HTTPStatus, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            try:
                status = HTTPStatus(code)
            except ValueError:
                status = HTTPStatus.INTERNAL_SERVER_ERROR
            self._send_json(status, {"message": status.phrase})

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), FixtureHandler)
    server.daemon_threads = True
    server.fixture_token = expected_token
    server.request_lock = Lock()
    server.request_counts = {
        repo: {resource: 0 for resource in RESOURCES}
        for repo in (REPOSITORY, UNAVAILABLE_REPOSITORY)
    }
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int, help="loopback port (1024-65535)")
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    try:
        server = create_server(port=args.port)
    except ValueError as exc:
        parser.error(str(exc))
    print(
        f"Synthetic fixture serving at http://127.0.0.1:{server.server_port}; "
        f"repo={REPOSITORY}; range={SINCE}..{UNTIL}"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
