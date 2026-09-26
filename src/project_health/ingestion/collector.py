"""Collect GitHub repository activity into local JSONL files."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote

from .github_client import GitHubClient
from .sanitization import sanitize_error_message
from .storage import RunStorage


_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


@dataclass(frozen=True)
class CollectionRequest:
    """Validated inputs for one repository collection run."""

    repo: str
    since: date
    until: date
    output_dir: Path = Path("data/raw")
    per_page: int = 100
    max_pages: int = 100

    def __post_init__(self) -> None:
        if not _REPOSITORY_PATTERN.fullmatch(self.repo):
            raise ValueError("repo must use the owner/name format")
        if self.since > self.until:
            raise ValueError("since must not be later than until")
        if not 1 <= self.per_page <= 100:
            raise ValueError("per_page must be between 1 and 100")
        if self.max_pages <= 0:
            raise ValueError("max_pages must be greater than 0")

    @classmethod
    def from_strings(
        cls,
        *,
        repo: str,
        since: str,
        until: str,
        output_dir: str | Path = "data/raw",
        per_page: int = 100,
        max_pages: int = 100,
    ) -> "CollectionRequest":
        try:
            since_date = date.fromisoformat(since)
            until_date = date.fromisoformat(until)
        except ValueError as exc:
            raise ValueError("since and until must use YYYY-MM-DD") from exc

        return cls(
            repo=repo,
            since=since_date,
            until=until_date,
            output_dir=Path(output_dir),
            per_page=per_page,
            max_pages=max_pages,
        )

    @property
    def owner(self) -> str:
        return self.repo.split("/", maxsplit=1)[0]

    @property
    def repository_name(self) -> str:
        return self.repo.split("/", maxsplit=1)[1]

    @property
    def window_start(self) -> datetime:
        return datetime.combine(self.since, time.min, tzinfo=timezone.utc)

    @property
    def window_end(self) -> datetime:
        return datetime.combine(self.until + timedelta(days=1), time.min, tzinfo=timezone.utc)


class RepositoryCollector:
    """Collect all supported GitHub activity resources serially."""

    def __init__(self, client: GitHubClient) -> None:
        self.client = client
        self.last_run_dir: Path | None = None

    def collect(self, request: CollectionRequest) -> Path:
        self.last_run_dir = None
        storage = RunStorage.create(request.output_dir, request.owner, request.repository_name)
        self.last_run_dir = storage.run_dir
        manifest: dict[str, Any] = {
            "status": "running",
            "repo": request.repo,
            "since": request.since.isoformat(),
            "until": request.until.isoformat(),
            "window": {
                "start": _format_timestamp(request.window_start),
                "end_exclusive": _format_timestamp(request.window_end),
            },
            "api_url": self.client.base_url,
            "started_at": _format_timestamp(datetime.now(timezone.utc)),
            "resources": {},
        }
        storage.write_manifest(manifest)

        try:
            for resource, filename in _RESOURCE_FILES.items():
                stats: dict[str, Any] = {
                    "path": filename,
                    "requests": 0,
                    "fetched": 0,
                    "written": 0,
                    "skipped": 0,
                }

                def on_page(page_count: int, *, current_stats: dict[str, Any] = stats) -> None:
                    current_stats["requests"] = page_count

                raw_records = self._records_for(resource, request, on_page)
                filtered_records = self._filter_records(resource, raw_records, request, stats)
                try:
                    stats["written"] = storage.write_jsonl(filename, filtered_records)
                except Exception:
                    stats["written"] = stats.get("accepted", 0)
                    stats["status"] = "failed"
                    manifest["resources"][resource] = _public_stats(stats)
                    raise

                stats["status"] = "success"
                manifest["resources"][resource] = _public_stats(stats)
                storage.write_manifest(manifest)

            manifest["status"] = "success"
            manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
            storage.write_manifest(manifest)
            return storage.run_dir
        except Exception as exc:
            manifest["status"] = "failed"
            manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
            manifest["error"] = {
                "type": type(exc).__name__,
                "message": sanitize_error_message(
                    str(exc),
                    secrets=(getattr(self.client, "token", None),),
                    paths=(
                        str(request.output_dir),
                        str(request.output_dir.resolve()),
                        str(Path.cwd()),
                        str(Path.cwd().resolve()),
                    ),
                ),
            }
            storage.write_manifest(manifest)
            raise

    def _records_for(
        self,
        resource: str,
        request: CollectionRequest,
        on_page: Any,
    ) -> Iterator[dict[str, Any]]:
        owner = quote(request.owner, safe="")
        repo = quote(request.repository_name, safe="")
        resource_path = f"/repos/{owner}/{repo}"
        common_params: dict[str, str | int] = {"per_page": request.per_page}

        if resource == "commits":
            params = {
                **common_params,
                "since": _format_timestamp(request.window_start),
                "until": _format_timestamp(request.window_end),
            }
            path = f"{resource_path}/commits"
        elif resource == "issues":
            params = {
                **common_params,
                "since": _format_timestamp(request.window_start),
                "state": "all",
                "sort": "created",
                "direction": "asc",
            }
            path = f"{resource_path}/issues"
        elif resource == "pull_requests":
            params = {
                **common_params,
                "state": "all",
                "sort": "created",
                "direction": "asc",
            }
            path = f"{resource_path}/pulls"
        elif resource == "contributors":
            params = common_params
            path = f"{resource_path}/contributors"
        elif resource == "releases":
            params = common_params
            path = f"{resource_path}/releases"
        else:
            raise ValueError(f"unsupported resource: {resource}")

        yield from self.client.paginate(
            path,
            params=params,
            max_pages=request.max_pages,
            on_page=on_page,
        )

    @staticmethod
    def _filter_records(
        resource: str,
        records: Iterator[dict[str, Any]],
        request: CollectionRequest,
        stats: dict[str, Any],
    ) -> Iterator[dict[str, Any]]:
        for record in records:
            stats["fetched"] += 1

            if resource == "contributors":
                stats["accepted"] = stats.get("accepted", 0) + 1
                yield record
                continue

            if resource == "issues" and "pull_request" in record:
                stats["skipped"] += 1
                continue

            timestamp_text = _record_timestamp(resource, record)
            timestamp = _parse_timestamp(timestamp_text)
            if timestamp is None or not request.window_start <= timestamp < request.window_end:
                stats["skipped"] += 1
                if resource in {"issues", "pull_requests"} and timestamp is not None:
                    if timestamp >= request.window_end:
                        return
                if resource == "releases" and timestamp is not None and timestamp < request.window_start:
                    return
                continue

            stats["accepted"] = stats.get("accepted", 0) + 1
            yield record


def _record_timestamp(resource: str, record: dict[str, Any]) -> str | None:
    if resource == "commits":
        commit = record.get("commit")
        if isinstance(commit, dict):
            author = commit.get("author")
            committer = commit.get("committer")
            if isinstance(author, dict) and isinstance(author.get("date"), str):
                return author["date"]
            if isinstance(committer, dict) and isinstance(committer.get("date"), str):
                return committer["date"]
    elif resource in {"issues", "pull_requests"}:
        value = record.get("created_at")
        if isinstance(value, str):
            return value
    elif resource == "releases":
        published_at = record.get("published_at")
        if isinstance(published_at, str):
            return published_at
        created_at = record.get("created_at")
        if isinstance(created_at, str):
            return created_at
    return None


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _public_stats(stats: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in stats.items() if key != "accepted"}
