"""Calculate monthly activity metrics from normalized JSONL records."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from .coverage import RESOURCE_NAMES, validate_source


RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}

_RESOURCE_NAMES = {
    "commits": "commit",
    "issues": "issue",
    "pull_requests": "pull_request",
    "contributors": "contributor",
    "releases": "release",
}
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class MetricsError(RuntimeError):
    """Raised when a processed run cannot be used for metric calculation."""


@dataclass(frozen=True)
class SourceMetadata:
    """Validated identity of one processed run."""

    repo: str
    source_run_id: str
    window_start: datetime | None = None
    window_end: datetime | None = None
    source: dict[str, Any] | None = None


@dataclass
class _MonthBucket:
    commit_count: int = 0
    issue_opened_count: int = 0
    issue_closed_count: int = 0
    pr_opened_count: int = 0
    pr_closed_count: int = 0
    pr_merged_count: int = 0
    release_count: int = 0
    active_contributors: set[str] = field(default_factory=set)
    issue_closed_durations: list[float] = field(default_factory=list)
    pr_merged_durations: list[float] = field(default_factory=list)


class _Accumulator:
    def __init__(self, metadata: SourceMetadata) -> None:
        self.metadata = metadata
        self.buckets: dict[datetime, _MonthBucket] = {}
        self.period_timestamps: list[datetime] = []
        self.collected_at: str | None = None
        self.contributor_count = 0
        self.contribution_total = 0

    def add(self, resource: str, record: Mapping[str, Any]) -> None:
        collected_at = _parse_timestamp(record["collected_at"], "collected_at")
        if self.collected_at is None:
            self.collected_at = _format_timestamp(collected_at)

        event_time = _optional_record_time(record, "event_time")
        if event_time is not None:
            self.period_timestamps.append(event_time)

        if resource == "contributors":
            self.contributor_count += 1
            self.contribution_total += record["contributions"]
            return

        if event_time is None:
            raise MetricsError(f"{resource} record has no event_time")

        event_bucket = self._bucket(event_time)
        actor_login = record.get("actor_login")
        if isinstance(actor_login, str) and actor_login.strip():
            event_bucket.active_contributors.add(actor_login)

        if resource == "commits":
            event_bucket.commit_count += 1
            return
        if resource == "issues":
            event_bucket.issue_opened_count += 1
            closed_at = _optional_record_time(record, "closed_at")
            if closed_at is not None and self._in_source_window(closed_at):
                self.period_timestamps.append(closed_at)
                closed_bucket = self._bucket(closed_at)
                closed_bucket.issue_closed_count += 1
                duration = _duration_days(event_time, closed_at)
                if duration is not None:
                    closed_bucket.issue_closed_durations.append(duration)
            return
        if resource == "pull_requests":
            event_bucket.pr_opened_count += 1
            closed_at = _optional_record_time(record, "closed_at")
            if closed_at is not None and self._in_source_window(closed_at):
                self.period_timestamps.append(closed_at)
                self._bucket(closed_at).pr_closed_count += 1
            merged_at = _optional_record_time(record, "merged_at")
            if merged_at is not None and self._in_source_window(merged_at):
                self.period_timestamps.append(merged_at)
                merged_bucket = self._bucket(merged_at)
                merged_bucket.pr_merged_count += 1
                duration = _duration_days(event_time, merged_at)
                if duration is not None:
                    merged_bucket.pr_merged_durations.append(duration)
            return
        if resource == "releases":
            event_bucket.release_count += 1
            return
        raise MetricsError(f"unsupported resource: {resource}")

    def _in_source_window(self, value: datetime) -> bool:
        if self.metadata.window_start is None or self.metadata.window_end is None:
            return True
        return self.metadata.window_start <= value < self.metadata.window_end

    def _bucket(self, value: datetime) -> _MonthBucket:
        month = _month_start(value)
        return self.buckets.setdefault(month, _MonthBucket())

    def month_records(self) -> list[dict[str, Any]]:
        if not self.period_timestamps:
            return []

        first_month = _month_start(min(self.period_timestamps))
        last_month = _month_start(max(self.period_timestamps))
        records: list[dict[str, Any]] = []
        current = first_month
        while current <= last_month:
            bucket = self.buckets.get(current, _MonthBucket())
            next_month = _next_month(current)
            pr_merge_rate = _ratio(
                bucket.pr_merged_count,
                bucket.pr_closed_count,
            )
            if pr_merge_rate is not None and pr_merge_rate > 1:
                raise MetricsError("monthly PR merge rate is outside 0..1")
            records.append(
                {
                    "schema_version": 1,
                    "repo": self.metadata.repo,
                    "source_run_id": self.metadata.source_run_id,
                    "period": current.strftime("%Y-%m"),
                    "period_start": _format_timestamp(current),
                    "period_end": _format_timestamp(next_month),
                    "commit_count": bucket.commit_count,
                    "issue_opened_count": bucket.issue_opened_count,
                    "issue_closed_count": bucket.issue_closed_count,
                    "pr_opened_count": bucket.pr_opened_count,
                    "pr_closed_count": bucket.pr_closed_count,
                    "pr_merged_count": bucket.pr_merged_count,
                    "pr_merge_rate": pr_merge_rate,
                    "active_contributor_count": len(bucket.active_contributors),
                    "release_count": bucket.release_count,
                    "issue_closed_duration_sample_count": len(
                        bucket.issue_closed_durations
                    ),
                    "issue_closed_median_days": _median(
                        bucket.issue_closed_durations
                    ),
                    "pr_merged_duration_sample_count": len(
                        bucket.pr_merged_durations
                    ),
                    "pr_merged_median_days": _median(bucket.pr_merged_durations),
                }
            )
            current = next_month
        return records

    def summary(self, month_records: list[dict[str, Any]]) -> dict[str, Any]:
        if self.period_timestamps:
            first_month = _month_start(min(self.period_timestamps))
            last_month = _next_month(_month_start(max(self.period_timestamps)))
            period_start = _format_timestamp(first_month)
            period_end = _format_timestamp(last_month)
        else:
            period_start = None
            period_end = None

        count_fields = (
            "commit_count",
            "issue_opened_count",
            "issue_closed_count",
            "pr_opened_count",
            "pr_closed_count",
            "pr_merged_count",
            "release_count",
        )
        totals = {field_name: sum(row[field_name] for row in month_records) for field_name in count_fields}
        total_pr_merge_rate = _ratio(
            totals["pr_merged_count"],
            totals["pr_closed_count"],
        )
        if total_pr_merge_rate is not None and total_pr_merge_rate > 1:
            raise MetricsError("summary PR merge rate is outside 0..1")
        totals["pr_merge_rate"] = total_pr_merge_rate
        totals["active_contributor_peak"] = max(
            (row["active_contributor_count"] for row in month_records),
            default=0,
        )
        totals["issue_closed_duration_sample_count"] = sum(
            row["issue_closed_duration_sample_count"] for row in month_records
        )
        totals["pr_merged_duration_sample_count"] = sum(
            row["pr_merged_duration_sample_count"] for row in month_records
        )

        summary = {
            "schema_version": 1,
            "repo": self.metadata.repo,
            "source_run_id": self.metadata.source_run_id,
            "generated_at": _format_timestamp(datetime.now(timezone.utc)),
            "granularity": "month",
            "period_start": period_start,
            "period_end": period_end,
            "period_count": len(month_records),
            "totals": totals,
            "snapshot": {
                "contributor_count": self.contributor_count,
                "contribution_total": self.contribution_total,
                "collected_at": self.collected_at,
            },
        }
        if self.metadata.source is not None:
            summary["source"] = self.metadata.source
        return summary


def calculate_metrics(
    input_dir: Path,
    output_root: Path = Path("data/curated"),
) -> Path:
    """Calculate monthly metrics for one successful processed run."""

    source_dir = Path(input_dir)
    metadata = _read_source_metadata(source_dir)
    missing_files = [
        filename
        for filename in RESOURCE_FILES.values()
        if not (source_dir / filename).is_file()
    ]
    if missing_files:
        raise MetricsError(
            "processed run is missing resource files: " + ", ".join(missing_files)
        )

    destination_dir = (
        Path(output_root) / _repository_slug(metadata.repo) / metadata.source_run_id
    )
    if destination_dir.exists():
        raise MetricsError(f"output directory already exists: {destination_dir}")

    accumulator = _Accumulator(metadata)
    for resource, filename in RESOURCE_FILES.items():
        for record in _read_records(source_dir / filename, resource, metadata):
            accumulator.add(resource, record)

    month_records = accumulator.month_records()
    summary = accumulator.summary(month_records)
    destination_dir.mkdir(parents=True)
    _write_jsonl_atomic(destination_dir / "metrics.jsonl", month_records)
    _write_json_atomic(destination_dir / "summary.json", summary)
    return destination_dir


def _read_source_metadata(source_dir: Path) -> SourceMetadata:
    if not source_dir.is_dir():
        raise MetricsError(f"input directory does not exist: {source_dir}")
    manifest_path = source_dir / "manifest.json"
    if not manifest_path.is_file():
        raise MetricsError(f"source manifest does not exist: {manifest_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetricsError(f"unable to read source manifest: {manifest_path}") from exc
    if not isinstance(manifest, Mapping):
        raise MetricsError("source manifest must be a JSON object")
    if manifest.get("status") != "success":
        raise MetricsError("source manifest status must be success")

    repo = manifest.get("repo")
    source_run_id = manifest.get("source_run_id")
    if not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
        raise MetricsError("source manifest repo must use the owner/name format")
    if not isinstance(source_run_id, str) or not source_run_id:
        raise MetricsError("source manifest source_run_id is missing")
    if source_run_id != source_dir.name:
        raise MetricsError("source_run_id does not match the input directory")
    if manifest.get("schema_version") != 1:
        raise MetricsError("source manifest schema_version must be 1")

    window_start: datetime | None = None
    window_end: datetime | None = None
    source: dict[str, Any] | None = None
    window = manifest.get("window")
    if window is not None:
        if not isinstance(window, Mapping):
            raise MetricsError("source manifest window must be an object")
        try:
            window_start = _parse_timestamp(window.get("start"), "window.start")
            window_end = _parse_timestamp(
                window.get("end_exclusive"), "window.end_exclusive"
            )
        except MetricsError as exc:
            raise MetricsError("source manifest window is invalid") from exc
        if window_start >= window_end:
            raise MetricsError("source manifest window must have a positive duration")
        source = _build_source_metadata(
            manifest,
            window_start=window_start,
            window_end=window_end,
        )

    return SourceMetadata(
        repo=repo,
        source_run_id=source_run_id,
        window_start=window_start,
        window_end=window_end,
        source=source,
    )


def _build_source_metadata(
    manifest: Mapping[str, Any],
    *,
    window_start: datetime,
    window_end: datetime,
) -> dict[str, Any] | None:
    collection = manifest.get("source_collection")
    processing = manifest.get("resources")
    if (
        not isinstance(collection, Mapping)
        or set(collection) != set(RESOURCE_NAMES)
        or not isinstance(processing, Mapping)
        or set(processing) != set(RESOURCE_NAMES)
    ):
        return None

    resources: dict[str, dict[str, Any]] = {}
    for name in RESOURCE_NAMES:
        collection_stats = collection.get(name)
        processing_stats = processing.get(name)
        if not isinstance(collection_stats, Mapping) or not isinstance(
            processing_stats, Mapping
        ):
            return None
        processing_fields = {
            "status": processing_stats.get("status"),
            "input_records": processing_stats.get("input_records"),
            "written": processing_stats.get("written"),
            "invalid": processing_stats.get("invalid"),
            "duplicates": processing_stats.get("duplicates"),
            "skipped": processing_stats.get("skipped"),
            "invalid_reasons": processing_stats.get("invalid_reasons"),
        }
        resources[name] = {
            "collection": dict(collection_stats),
            "processing": processing_fields,
        }

    source = {
        "schema_version": 1,
        "requested_window": {
            "start": _format_timestamp(window_start),
            "end_exclusive": _format_timestamp(window_end),
        },
        "resources": resources,
    }
    try:
        validate_source(source)
    except (TypeError, ValueError):
        return None
    return source


def _read_records(
    path: Path,
    resource: str,
    metadata: SourceMetadata,
) -> Iterator[dict[str, Any]]:
    try:
        handle = path.open("r", encoding="utf-8")
    except OSError:
        raise

    with handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise MetricsError(f"{path.name}:{line_number} is empty")
            try:
                record = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise MetricsError(
                    f"{path.name}:{line_number} is not valid JSON"
                ) from exc
            if not isinstance(record, dict):
                raise MetricsError(f"{path.name}:{line_number} must be a JSON object")
            _validate_record(record, resource, metadata, path.name, line_number)
            yield record


def _validate_record(
    record: dict[str, Any],
    resource: str,
    metadata: SourceMetadata,
    filename: str,
    line_number: int,
) -> None:
    location = f"{filename}:{line_number}"
    if record.get("schema_version") != 1:
        raise MetricsError(f"{location} schema_version must be 1")
    if record.get("resource") != _RESOURCE_NAMES[resource]:
        raise MetricsError(f"{location} has an unexpected resource")
    if record.get("repo") != metadata.repo:
        raise MetricsError(f"{location} has an unexpected repo")
    if record.get("source_run_id") != metadata.source_run_id:
        raise MetricsError(f"{location} has an unexpected source_run_id")
    if not isinstance(record.get("record_id"), str) or not record["record_id"].strip():
        raise MetricsError(f"{location} record_id is invalid")
    if not isinstance(record.get("raw"), Mapping):
        raise MetricsError(f"{location} raw must be an object")
    _validate_optional_text(record.get("actor_login"), "actor_login", location)
    _parse_timestamp(record.get("collected_at"), "collected_at", location)

    if resource == "contributors":
        if record.get("event_time") is not None:
            raise MetricsError(f"{location} contributor event_time must be null")
        contributions = record.get("contributions")
        if (
            isinstance(contributions, bool)
            or not isinstance(contributions, int)
            or contributions < 0
        ):
            raise MetricsError(f"{location} contributions must be a non-negative integer")
        return

    _parse_timestamp(record.get("event_time"), "event_time", location)
    if resource == "commits":
        if not isinstance(record.get("sha"), str) or not record["sha"].strip():
            raise MetricsError(f"{location} sha is invalid")
        return
    if resource == "issues":
        _validate_number(record, location)
        _validate_optional_time(record, "closed_at", location)
        return
    if resource == "pull_requests":
        _validate_number(record, location)
        _validate_optional_time(record, "closed_at", location)
        _validate_optional_time(record, "merged_at", location)
        return
    if resource == "releases":
        _validate_optional_time(record, "created_at", location)
        _validate_optional_time(record, "published_at", location)
        return
    raise MetricsError(f"{location} has an unsupported resource")


def _validate_number(record: Mapping[str, Any], location: str) -> None:
    number = record.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number < 0:
        raise MetricsError(f"{location} number must be a non-negative integer")


def _validate_optional_text(value: Any, field_name: str, location: str) -> None:
    if value is not None and not isinstance(value, str):
        raise MetricsError(f"{location} {field_name} must be a string or null")


def _validate_optional_time(record: Mapping[str, Any], field_name: str, location: str) -> None:
    value = record.get(field_name)
    if value is not None:
        _parse_timestamp(value, field_name, location)


def _optional_record_time(record: Mapping[str, Any], field_name: str) -> datetime | None:
    value = record.get(field_name)
    if value is None:
        return None
    return _parse_timestamp(value, field_name)


def _parse_timestamp(value: Any, field_name: str, location: str = "") -> datetime:
    if not isinstance(value, str) or not value.strip():
        detail = f"{location} " if location else ""
        raise MetricsError(f"{detail}{field_name} must be a timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        detail = f"{location} " if location else ""
        raise MetricsError(f"{detail}{field_name} is not a valid timestamp") from exc
    if parsed.tzinfo is None:
        detail = f"{location} " if location else ""
        raise MetricsError(f"{detail}{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _month_start(value: datetime) -> datetime:
    return datetime(value.year, value.month, 1, tzinfo=timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)


def _duration_days(start: datetime, end: datetime) -> float | None:
    seconds = (end - start).total_seconds()
    if seconds < 0:
        return None
    return round(seconds / 86400, 2)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    return round(float(median(values)), 2)


def _ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _repository_slug(repo: str) -> str:
    if not _REPOSITORY_PATTERN.fullmatch(repo):
        raise MetricsError("repo must use the owner/name format")
    return repo.replace("/", "__", 1)


def _write_jsonl_atomic(target: Path, records: list[dict[str, Any]]) -> None:
    partial = target.with_suffix(f"{target.suffix}.partial")
    with partial.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")
    partial.replace(target)


def _write_json_atomic(target: Path, value: Mapping[str, Any]) -> None:
    partial = target.with_suffix(f"{target.suffix}.partial")
    with partial.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    partial.replace(target)
