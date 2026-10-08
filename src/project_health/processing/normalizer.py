"""Normalize one successful GitHub collection run into local JSONL files."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}

_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class ProcessingError(RuntimeError):
    """Raised when a collection run cannot be processed as a whole."""


class RecordInvalid(ValueError):
    """Raised internally when one input record should be skipped."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SourceMetadata:
    """Metadata copied from the successful collection manifest."""

    repo: str
    source_run_id: str
    window_start: datetime
    window_end: datetime
    collected_at: str
    collection_evidence: dict[str, dict[str, Any]] | None = None


def process_run(
    input_dir: Path,
    output_root: Path = Path("data/processed"),
) -> Path:
    """Normalize one successful raw collection run and return its output path."""

    source_dir = Path(input_dir)
    destination_root = Path(output_root)
    metadata = _read_source_metadata(source_dir)

    missing_files = [
        filename
        for filename in RESOURCE_FILES.values()
        if not (source_dir / filename).is_file()
    ]
    if missing_files:
        raise ProcessingError(
            "source run is missing resource files: " + ", ".join(missing_files)
        )

    destination_dir = (
        destination_root / _repository_slug(metadata.repo) / metadata.source_run_id
    )
    if destination_dir.exists():
        raise ProcessingError(f"output directory already exists: {destination_dir}")
    destination_dir.mkdir(parents=True)

    manifest: dict[str, Any] = {
        "status": "running",
        "repo": metadata.repo,
        "source_run_id": metadata.source_run_id,
        "schema_version": 1,
        "processed_at": _format_timestamp(datetime.now(timezone.utc)),
        "window": {
            "start": _format_timestamp(metadata.window_start),
            "end_exclusive": _format_timestamp(metadata.window_end),
        },
        "resources": {},
    }
    if metadata.collection_evidence is not None:
        manifest["source_collection"] = metadata.collection_evidence
    _write_manifest(destination_dir, manifest)

    current_resource: str | None = None
    current_stats: dict[str, Any] | None = None

    try:
        for resource, filename in RESOURCE_FILES.items():
            current_resource = resource
            current_stats = _new_stats(filename)
            input_path = source_dir / filename
            output_path = destination_dir / filename

            try:
                current_stats["written"] = _write_jsonl_atomic(
                    output_path,
                    _normalized_records(
                        input_path,
                        resource,
                        metadata,
                        current_stats,
                    ),
                )
            except Exception:
                current_stats["status"] = "failed"
                manifest["resources"][resource] = _public_stats(current_stats)
                raise

            current_stats["status"] = "success"
            manifest["resources"][resource] = _public_stats(current_stats)
            _write_manifest(destination_dir, manifest)

        manifest["status"] = "success"
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        _write_manifest(destination_dir, manifest)
        return destination_dir
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        if current_resource and current_stats is not None:
            manifest["resources"][current_resource] = _public_stats(current_stats)
        manifest["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
        }
        _write_manifest(destination_dir, manifest)
        raise


def _read_source_metadata(source_dir: Path) -> SourceMetadata:
    if not source_dir.is_dir():
        raise ProcessingError(f"input directory does not exist: {source_dir}")

    manifest_path = source_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ProcessingError(f"source manifest does not exist: {manifest_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessingError(f"unable to read source manifest: {manifest_path}") from exc

    if not isinstance(manifest, Mapping):
        raise ProcessingError("source manifest must be a JSON object")
    if manifest.get("status") != "success":
        raise ProcessingError("source manifest status must be success")

    repo = manifest.get("repo")
    if not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
        raise ProcessingError("source manifest repo must use the owner/name format")

    window = manifest.get("window")
    if not isinstance(window, Mapping):
        raise ProcessingError("source manifest window is missing")
    try:
        window_start = _parse_timestamp(window.get("start"))
        window_end = _parse_timestamp(window.get("end_exclusive"))
    except ValueError as exc:
        raise ProcessingError("source manifest window contains an invalid timestamp") from exc
    if window_start >= window_end:
        raise ProcessingError("source manifest window must have a positive duration")

    collected_at_value = manifest.get("completed_at") or manifest.get("started_at")
    try:
        collected_at = _format_timestamp(_parse_timestamp(collected_at_value))
    except ValueError as exc:
        raise ProcessingError("source manifest has no valid collection timestamp") from exc

    source_run_id = source_dir.name
    if not source_run_id or source_run_id in {".", ".."}:
        raise ProcessingError("source run directory name is invalid")

    return SourceMetadata(
        repo=repo,
        source_run_id=source_run_id,
        window_start=window_start,
        window_end=window_end,
        collected_at=collected_at,
        collection_evidence=_collection_evidence(manifest),
    )


def _collection_evidence(
    manifest: Mapping[str, Any],
) -> dict[str, dict[str, Any]] | None:
    """Copy only successful page and record counts from a collection manifest."""

    resources = manifest.get("resources")
    if not isinstance(resources, Mapping) or set(resources) != set(RESOURCE_FILES):
        return None

    evidence: dict[str, dict[str, Any]] = {}
    for resource in RESOURCE_FILES:
        stats = resources.get(resource)
        if not isinstance(stats, Mapping) or stats.get("status") != "success":
            return None
        page_count = stats.get("requests")
        fetched = stats.get("fetched")
        written = stats.get("written")
        skipped = stats.get("skipped")
        counts = (page_count, fetched, written, skipped)
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in counts
        ) or page_count < 1 or fetched != written + skipped:
            return None
        evidence[resource] = {
            "status": "success",
            "page_count": page_count,
            "fetched": fetched,
            "written": written,
            "skipped": skipped,
        }
    return evidence


def _normalized_records(
    input_path: Path,
    resource: str,
    metadata: SourceMetadata,
    stats: dict[str, Any],
) -> Iterator[dict[str, Any]]:
    seen: set[str] = set()

    try:
        handle = input_path.open("r", encoding="utf-8")
    except OSError:
        raise

    with handle:
        for line_number, line in enumerate(handle, start=1):
            stats["input_records"] += 1
            if not line.strip():
                _mark_invalid(stats, "invalid_json")
                continue

            try:
                raw = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                _mark_invalid(stats, "invalid_json")
                continue

            try:
                normalized = _normalize_record(resource, raw, metadata)
            except RecordInvalid as exc:
                _mark_invalid(stats, exc.reason)
                continue

            record_id = normalized["record_id"]
            if record_id in seen:
                stats["duplicates"] += 1
                stats["skipped"] += 1
                continue
            seen.add(record_id)
            yield normalized


def _normalize_record(
    resource: str,
    raw: Any,
    metadata: SourceMetadata,
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise RecordInvalid("not_object")

    if resource == "commits":
        return _normalize_commit(raw, metadata)
    if resource == "issues":
        return _normalize_issue(raw, metadata)
    if resource == "pull_requests":
        return _normalize_pull_request(raw, metadata)
    if resource == "contributors":
        return _normalize_contributor(raw, metadata)
    if resource == "releases":
        return _normalize_release(raw, metadata)
    raise ProcessingError(f"unsupported resource: {resource}")


def _normalize_commit(raw: dict[str, Any], metadata: SourceMetadata) -> dict[str, Any]:
    commit = raw.get("commit")
    if not isinstance(commit, Mapping):
        raise RecordInvalid("missing_commit_object")

    sha = _stable_id(raw, "sha")
    author = commit.get("author")
    committer = commit.get("committer")
    author_time = _nested_time(author, "date")
    committer_time = _nested_time(committer, "date")
    event_time = author_time or committer_time
    if event_time is None:
        raise RecordInvalid("invalid_timestamp")
    _ensure_in_window(event_time, metadata)

    author_login = _actor_login(raw.get("author"))
    committer_login = _actor_login(raw.get("committer"))
    result = _base_record(
        resource="commit",
        record_id=sha,
        event_time=event_time,
        actor_login=author_login or committer_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "sha": sha,
            "message": _optional_text(commit.get("message")),
            "author_login": author_login,
            "committer_login": committer_login,
            "parent_count": _parent_count(commit.get("parents")),
            "page_url": _optional_text(raw.get("html_url")),
        }
    )
    return result


def _normalize_issue(raw: dict[str, Any], metadata: SourceMetadata) -> dict[str, Any]:
    if "pull_request" in raw:
        raise RecordInvalid("issue_is_pull_request")

    number = _required_int(raw.get("number"))
    record_id = _stable_id(raw, "id", fallback_value=number)
    event_time = _required_time(raw.get("created_at"))
    _ensure_in_window(event_time, metadata)
    actor_login = _actor_login(raw.get("user"))
    result = _base_record(
        resource="issue",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "number": number,
            "title": _optional_text(raw.get("title")),
            "state": _optional_text(raw.get("state")),
            "updated_at": _format_optional(raw.get("updated_at")),
            "closed_at": _format_optional(raw.get("closed_at")),
            "comments": _optional_int(raw.get("comments")),
            "author_login": actor_login,
            "label_names": _label_names(raw.get("labels")),
        }
    )
    return result


def _normalize_pull_request(
    raw: dict[str, Any],
    metadata: SourceMetadata,
) -> dict[str, Any]:
    number = _required_int(raw.get("number"))
    record_id = _stable_id(raw, "id", fallback_value=number)
    event_time = _required_time(raw.get("created_at"))
    _ensure_in_window(event_time, metadata)
    actor_login = _actor_login(raw.get("user"))
    result = _base_record(
        resource="pull_request",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "number": number,
            "title": _optional_text(raw.get("title")),
            "state": _optional_text(raw.get("state")),
            "draft": _optional_bool(raw.get("draft")),
            "updated_at": _format_optional(raw.get("updated_at")),
            "closed_at": _format_optional(raw.get("closed_at")),
            "merged_at": _format_optional(raw.get("merged_at")),
            "author_login": actor_login,
            "base_ref": _branch_ref(raw.get("base")),
            "head_ref": _branch_ref(raw.get("head")),
        }
    )
    return result


def _normalize_contributor(
    raw: dict[str, Any],
    metadata: SourceMetadata,
) -> dict[str, Any]:
    user_id = _optional_int(raw.get("id"))
    login = _optional_text(raw.get("login"))
    if user_id is None and login is None:
        raise RecordInvalid("missing_id")
    record_id = _stable_id(raw, "id", fallback_value=login)
    contributions = _required_int(raw.get("contributions"))
    result = _base_record(
        resource="contributor",
        record_id=record_id,
        event_time=None,
        actor_login=login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "user_id": user_id,
            "login": login,
            "contributions": contributions,
            "type": _optional_text(raw.get("type")),
        }
    )
    return result


def _normalize_release(raw: dict[str, Any], metadata: SourceMetadata) -> dict[str, Any]:
    record_id = _stable_id(raw, "id", fallback_value=raw.get("tag_name"))
    created_at = _format_optional(raw.get("created_at"))
    published_at = _format_optional(raw.get("published_at"))
    event_time = _parse_optional(raw.get("published_at")) or _parse_optional(
        raw.get("created_at")
    )
    if event_time is None:
        raise RecordInvalid("invalid_timestamp")
    _ensure_in_window(event_time, metadata)
    actor_login = _actor_login(raw.get("author"))
    result = _base_record(
        resource="release",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "release_id": _optional_int(raw.get("id")),
            "tag_name": _optional_text(raw.get("tag_name")),
            "name": _optional_text(raw.get("name")),
            "created_at": created_at,
            "published_at": published_at,
            "draft": _optional_bool(raw.get("draft")),
            "prerelease": _optional_bool(raw.get("prerelease")),
            "author_login": actor_login,
        }
    )
    return result


def _base_record(
    *,
    resource: str,
    record_id: str,
    event_time: datetime | None,
    actor_login: str | None,
    raw: dict[str, Any],
    metadata: SourceMetadata,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "resource": resource,
        "repo": metadata.repo,
        "source_run_id": metadata.source_run_id,
        "record_id": record_id,
        "event_time": _format_timestamp(event_time) if event_time else None,
        "collected_at": metadata.collected_at,
        "actor_login": actor_login,
        "raw": raw,
    }


def _stable_id(
    raw: Mapping[str, Any],
    field: str,
    *,
    fallback_value: Any = None,
) -> str:
    value = raw.get(field)
    if value is None:
        value = fallback_value
    return _as_identifier(value)


def _as_identifier(value: Any) -> str:
    if isinstance(value, bool):
        raise RecordInvalid("invalid_id")
    if isinstance(value, int):
        if value < 0:
            raise RecordInvalid("invalid_id")
        return str(value)
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise RecordInvalid("missing_id")


def _required_int(value: Any) -> int:
    if value is None:
        raise RecordInvalid("missing_required_field")
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RecordInvalid("invalid_field_type")
    return value


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RecordInvalid("invalid_field_type")
    return value


def _optional_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise RecordInvalid("invalid_field_type")
    return value


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise RecordInvalid("invalid_field_type")
    return value


def _actor_login(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise RecordInvalid("invalid_actor")
    return _optional_text(value.get("login"))


def _nested_time(value: Any, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise RecordInvalid("invalid_field_type")
    return _parse_optional(value.get(field))


def _required_time(value: Any) -> datetime:
    parsed = _parse_optional(value)
    if parsed is None:
        raise RecordInvalid("invalid_timestamp")
    return parsed


def _parse_optional(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return _parse_timestamp(value)
    except ValueError as exc:
        raise RecordInvalid("invalid_timestamp") from exc


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty string")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _format_optional(value: Any) -> str | None:
    parsed = _parse_optional(value)
    return _format_timestamp(parsed) if parsed else None


def _format_timestamp(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _ensure_in_window(value: datetime, metadata: SourceMetadata) -> None:
    if not metadata.window_start <= value < metadata.window_end:
        raise RecordInvalid("outside_source_window")


def _parent_count(value: Any) -> int | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise RecordInvalid("invalid_field_type")
    return len(value)


def _label_names(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise RecordInvalid("invalid_field_type")
    names: list[str] = []
    for label in value:
        if not isinstance(label, Mapping):
            raise RecordInvalid("invalid_field_type")
        name = label.get("name")
        if not isinstance(name, str):
            raise RecordInvalid("invalid_field_type")
        names.append(name)
    return names


def _branch_ref(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise RecordInvalid("invalid_field_type")
    return _optional_text(value.get("ref"))


def _new_stats(filename: str) -> dict[str, Any]:
    return {
        "path": filename,
        "input_records": 0,
        "written": 0,
        "invalid": 0,
        "duplicates": 0,
        "skipped": 0,
        "invalid_reasons": {},
    }


def _mark_invalid(stats: dict[str, Any], reason: str) -> None:
    stats["invalid"] += 1
    stats["skipped"] += 1
    reasons = stats["invalid_reasons"]
    reasons[reason] = reasons.get(reason, 0) + 1


def _public_stats(stats: dict[str, Any]) -> dict[str, Any]:
    result = dict(stats)
    result["invalid_reasons"] = dict(sorted(stats["invalid_reasons"].items()))
    return result


def _repository_slug(repo: str) -> str:
    if not _REPOSITORY_PATTERN.fullmatch(repo):
        raise ProcessingError("repo must use the owner/name format")
    return repo.replace("/", "__", 1)


def _write_jsonl_atomic(
    target: Path,
    records: Iterator[dict[str, Any]],
) -> int:
    partial = target.with_suffix(f"{target.suffix}.partial")
    count = 0
    with partial.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")
            count += 1
    partial.replace(target)
    return count


def _write_manifest(destination_dir: Path, manifest: dict[str, Any]) -> None:
    target = destination_dir / "manifest.json"
    partial = target.with_suffix(".json.partial")
    with partial.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    partial.replace(target)
