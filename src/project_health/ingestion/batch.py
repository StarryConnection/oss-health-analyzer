"""Configuration and serial execution for multiple repository collections."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any, Callable, Mapping

from .collector import CollectionRequest, RepositoryCollector
from .github_client import GitHubClient
from .sanitization import sanitize_error_message


class BatchConfigError(ValueError):
    """Raised when a batch configuration is missing or invalid."""


class BatchCollectionError(RuntimeError):
    """Raised when the batch result itself cannot be written."""


_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class BatchConfig:
    """Validated, immutable settings shared by every repository run."""

    since: date
    until: date
    per_page: int
    max_pages: int
    repositories: tuple[str, ...]

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "BatchConfig":
        if payload.get("schema_version") != 1:
            raise BatchConfigError("schema_version must be 1")

        since = _parse_date(payload.get("since"), "since")
        until = _parse_date(payload.get("until"), "until")
        if since > until:
            raise BatchConfigError("since must not be later than until")

        per_page = _parse_integer(payload.get("per_page"), "per_page")
        if not 1 <= per_page <= 100:
            raise BatchConfigError("per_page must be between 1 and 100")

        max_pages = _parse_integer(payload.get("max_pages"), "max_pages")
        if max_pages <= 0:
            raise BatchConfigError("max_pages must be greater than 0")

        repositories = payload.get("repositories")
        if not isinstance(repositories, list) or not repositories:
            raise BatchConfigError("repositories must be a non-empty list")

        validated_repositories: list[str] = []
        seen: set[str] = set()
        for index, repo in enumerate(repositories):
            if not isinstance(repo, str):
                raise BatchConfigError(f"repositories[{index}] must be a string")
            if repo.casefold() in seen:
                raise BatchConfigError(f"duplicate repository: {repo}")
            try:
                CollectionRequest(
                    repo=repo,
                    since=since,
                    until=until,
                    per_page=per_page,
                    max_pages=max_pages,
                )
            except ValueError as exc:
                raise BatchConfigError(f"repositories[{index}]: {exc}") from exc
            seen.add(repo.casefold())
            validated_repositories.append(repo)

        return cls(
            since=since,
            until=until,
            per_page=per_page,
            max_pages=max_pages,
            repositories=tuple(validated_repositories),
        )

    def request_for(self, repo: str, output_dir: Path) -> CollectionRequest:
        """Build one existing single-repository request without network access."""

        return CollectionRequest(
            repo=repo,
            since=self.since,
            until=self.until,
            output_dir=output_dir,
            per_page=self.per_page,
            max_pages=self.max_pages,
        )


def load_batch_config(config_file: Path) -> BatchConfig:
    """Read and validate a JSON batch configuration."""

    try:
        payload = json.loads(config_file.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BatchConfigError(f"configuration file does not exist: {config_file}") from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BatchConfigError(f"unable to read configuration file: {config_file}") from exc

    if not isinstance(payload, dict):
        raise BatchConfigError("configuration must be a JSON object")
    return BatchConfig.from_mapping(payload)


def run_batch(
    config_file: Path,
    output_dir: Path = Path("data/raw"),
) -> Path:
    """Run all configured repositories serially and return the batch directory."""

    config = load_batch_config(config_file)
    return run_batch_config(config, output_dir)


def run_batch_config(
    config: BatchConfig,
    output_dir: Path = Path("data/raw"),
    *, token: str | None = None,
    reuse_source_runs: Mapping[str, Path] | None = None,
    cancel_check: Callable[[], bool] | None = None,
    issue_history: bool = False,
    pr_merge_history: bool = False,
) -> Path:
    """Run one already validated batch configuration."""

    token = token if token is not None else os.getenv("GITHUB_TOKEN")
    if not token or not token.strip():
        raise BatchCollectionError("GITHUB_TOKEN is not configured")

    output_root = Path(output_dir)
    client = GitHubClient(
        base_url=os.getenv("GITHUB_API_URL", "https://api.github.com"),
        token=token,
    )
    collector = RepositoryCollector(client)
    batch_dir, batch_id = _create_batch_directory(output_root)
    started_at = _format_timestamp(datetime.now(timezone.utc))
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "batch_id": batch_id,
        "status": "running",
        "started_at": started_at,
        "api_url": client.base_url,
        "request": {
            "since": config.since.isoformat(),
            "until": config.until.isoformat(),
            "per_page": config.per_page,
            "max_pages": config.max_pages,
        },
        "repository_count": len(config.repositories),
        "success_count": 0,
        "failure_count": 0,
        "items": [],
    }
    _write_manifest(batch_dir, manifest)

    for repo in config.repositories:
        item: dict[str, Any]
        try:
            run_dir = collector.collect(config.request_for(repo, output_root),
                                        **({"issue_history": True} if issue_history else {}),
                                        **({"pr_merge_history": True} if pr_merge_history else {}),
                                        **({"cancel_requested": cancel_check} if cancel_check is not None else {}),
                                        **({"reuse_source_run": reuse_source_runs[repo]}
                                           if reuse_source_runs and repo in reuse_source_runs else {}))
        except Exception as exc:  # ponytail: isolate per-run failures; add typed policies if needed
            item = {
                "repo": repo,
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": _sanitize_error(str(exc), output_root, token=token),
            }
            failed_run_dir = getattr(collector, "last_run_dir", None)
            if failed_run_dir is not None:
                failed_run_id = Path(failed_run_dir).name
                item["run_id"] = failed_run_id
                item["run_directory"] = f"{_repository_slug(repo)}/{failed_run_id}"
        else:
            item = {
                "repo": repo,
                "status": "success",
                "run_id": Path(run_dir).name,
                "run_directory": f"{_repository_slug(repo)}/{Path(run_dir).name}",
            }

        manifest["items"].append(item)
        manifest["success_count"] = sum(
            entry["status"] == "success" for entry in manifest["items"]
        )
        manifest["failure_count"] = sum(
            entry["status"] == "failed" for entry in manifest["items"]
        )
        _write_manifest(batch_dir, manifest)

    manifest["status"] = "failed" if manifest["failure_count"] else "success"
    manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
    _write_manifest(batch_dir, manifest)
    return batch_dir


def _parse_date(value: Any, field_name: str) -> date:
    if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
        raise BatchConfigError(f"{field_name} must use YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BatchConfigError(f"{field_name} must use YYYY-MM-DD") from exc


def _parse_integer(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BatchConfigError(f"{field_name} must be an integer")
    return value


def _create_batch_directory(output_root: Path) -> tuple[Path, str]:
    batches_root = output_root / "batches"
    try:
        batches_root.mkdir(parents=True, exist_ok=True)
        for _ in range(3):
            batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            batch_dir = batches_root / batch_id
            try:
                batch_dir.mkdir()
                return batch_dir, batch_id
            except FileExistsError:
                continue
    except OSError as exc:
        raise BatchCollectionError("unable to create batch output directory") from exc
    raise BatchCollectionError("unable to allocate a unique batch id")


def _write_manifest(batch_dir: Path, manifest: dict[str, Any]) -> None:
    target = batch_dir / "manifest.json"
    partial = target.with_suffix(".json.partial")
    try:
        with partial.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        partial.replace(target)
    except OSError as exc:
        raise BatchCollectionError("unable to write batch manifest") from exc


def _repository_slug(repo: str) -> str:
    owner, repository = repo.split("/", maxsplit=1)
    return f"{owner}__{repository}"


def _sanitize_error(message: str, output_root: Path, *, token: str | None = None) -> str:
    return sanitize_error_message(
        message,
        secrets=(token, os.getenv("GITHUB_TOKEN")),
        paths=(
            str(output_root),
            str(output_root.resolve()),
            str(Path.cwd()),
            str(Path.cwd().resolve()),
        ),
    )


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
