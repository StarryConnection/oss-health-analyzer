"""Calculate monthly activity metrics from normalized JSONL records."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any

from .coverage import RESOURCE_NAMES, validate_source
from .metrics_staging import METRICS_STAGING_PREFIX
from project_health.commit_time import (
    COMMITTED_TIME, GITHUB_COMMITTED_TIME_FIELD, github_committer_timestamp,
    validate_commit_time_basis, validate_github_v1_commit_time_basis,
)
from project_health.platforms import validate_repository_identity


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
_PROCESSING_FIELDS = (
    "status",
    "input_records",
    "written",
    "invalid",
    "duplicates",
    "skipped",
    "invalid_reasons",
)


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
    schema_version: int = 1
    repository_identity: dict[str, str] | None = None
    release_history: dict[str, Any] | None = None
    release_history_processed_sha256: str | None = None
    issue_history: dict[str, Any] | None = None
    pr_merge_history: dict[str, Any] | None = None


@dataclass
class _MonthBucket:
    commit_count: int = 0
    commit_days: set[date] = field(default_factory=set)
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
        self.snapshot_at: str | None = None
        self.resource_complete = {
            resource: _resource_is_complete(metadata, resource)
            for resource in RESOURCE_NAMES
        }
        self.activity_identity_complete = metadata.schema_version == 1 or all(
            metadata.source["resources"][resource]["actor_identity"]["status"] == "complete"
            for resource in ("commits", "issues", "pull_requests", "releases")
        )
        if metadata.source is not None:
            snapshot = metadata.source["resources"]["contributors"]["collection"].get("snapshot_at")
            self.snapshot_at = snapshot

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
            event_bucket.commit_days.add(event_time.date())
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
        if self.metadata.schema_version == 2:
            assert self.metadata.window_start is not None and self.metadata.window_end is not None
            current = _month_start(self.metadata.window_start)
            requested_months: list[datetime] = []
            while current < self.metadata.window_end:
                requested_months.append(current)
                current = _next_month(current)
            if not requested_months:
                return []
            first_month, last_month = requested_months[0], requested_months[-1]
        else:
            starts = [_month_start(min(self.period_timestamps))] if self.period_timestamps else []
            ends = [_month_start(max(self.period_timestamps))] if self.period_timestamps else []
            complete = (self.metadata.source or {}).get("complete_month_window")
            if complete is not None:
                starts.append(_parse_timestamp(complete["start"], "complete_month_window.start"))
                end = _parse_timestamp(complete["end_exclusive"], "complete_month_window.end_exclusive")
                ends.append(_month_start(end - timedelta(microseconds=1)))
            history = self.metadata.issue_history
            if history is not None and history["status"] == "complete":
                from .issue_maintenance import closed_month_window

                start, end = self.metadata.window_start, self.metadata.window_end
                assert start is not None and end is not None
                observed = _parse_timestamp(history["observed_at"], "issue history observed_at")
                bounds = closed_month_window(start, end, observed)
                if bounds is not None:
                    first, end = bounds
                    starts.append(first)
                    ends.append(_month_start(end - timedelta(microseconds=1)))
            if self.metadata.pr_merge_history is not None:
                searched_months = [_parse_timestamp(entry["period"] + "-01T00:00:00Z", "PR merge period")
                                   for entry in self.metadata.pr_merge_history["periods"] if entry["status"] == "observed"]
                if searched_months:
                    starts.append(searched_months[0])
                    ends.append(searched_months[-1])
            if not starts:
                return []
            first_month, last_month = min(starts), max(ends)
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
                    "schema_version": self.metadata.schema_version,
                    "repo": self.metadata.repo,
                    "source_run_id": self.metadata.source_run_id,
                    "period": current.strftime("%Y-%m"),
                    "period_start": _format_timestamp(current),
                    "period_end": _format_timestamp(next_month),
                    "commit_count": self._known_count("commits", bucket.commit_count),
                    "issue_opened_count": self._known_count("issues", bucket.issue_opened_count),
                    "issue_closed_count": self._known_count("issues", bucket.issue_closed_count),
                    "pr_opened_count": self._known_count("pull_requests", bucket.pr_opened_count),
                    "pr_closed_count": self._known_count("pull_requests", bucket.pr_closed_count),
                    "pr_merged_count": self._known_count("pull_requests", bucket.pr_merged_count),
                    "pr_merge_rate": pr_merge_rate if self.resource_complete["pull_requests"] else None,
                    "active_contributor_count": (
                        len(bucket.active_contributors)
                        if self.activity_identity_complete
                        and all(self.resource_complete[name] for name in ("commits", "issues", "pull_requests", "releases"))
                        else None
                    ),
                    "release_count": self._known_count("releases", bucket.release_count),
                    "issue_closed_duration_sample_count": (
                        len(bucket.issue_closed_durations) if self.resource_complete["issues"] else None
                    ),
                    "issue_closed_median_days": (
                        _median(bucket.issue_closed_durations) if self.resource_complete["issues"] else None
                    ),
                    "pr_merged_duration_sample_count": (
                        len(bucket.pr_merged_durations) if self.resource_complete["pull_requests"] else None
                    ),
                    "pr_merged_median_days": (
                        _median(bucket.pr_merged_durations) if self.resource_complete["pull_requests"] else None
                    ),
                    **({"repository_id": self.metadata.repository_identity["repository_id"]}
                       if self.metadata.repository_identity is not None else {}),
                }
            )
            current = next_month
        return records

    def summary(self, month_records: list[dict[str, Any]]) -> dict[str, Any]:
        period_start = month_records[0]["period_start"] if month_records else None
        period_end = month_records[-1]["period_end"] if month_records else None

        count_fields = (
            "commit_count",
            "issue_opened_count",
            "issue_closed_count",
            "pr_opened_count",
            "pr_closed_count",
            "pr_merged_count",
            "release_count",
        )
        totals = {
            field_name: _sum_known(row[field_name] for row in month_records)
            for field_name in count_fields
        }
        total_pr_merge_rate = (
            _ratio(totals["pr_merged_count"], totals["pr_closed_count"])
            if totals["pr_merged_count"] is not None and totals["pr_closed_count"] is not None
            else None
        )
        if total_pr_merge_rate is not None and total_pr_merge_rate > 1:
            raise MetricsError("summary PR merge rate is outside 0..1")
        totals["pr_merge_rate"] = total_pr_merge_rate
        totals["active_contributor_peak"] = _max_known(
            row["active_contributor_count"] for row in month_records
        )
        totals["issue_closed_duration_sample_count"] = _sum_known(
            row["issue_closed_duration_sample_count"] for row in month_records
        )
        totals["pr_merged_duration_sample_count"] = _sum_known(
            row["pr_merged_duration_sample_count"] for row in month_records
        )

        if self.metadata.schema_version == 2:
            for resource, fields in {
                "commits": ("commit_count",),
                "issues": ("issue_opened_count", "issue_closed_count", "issue_closed_duration_sample_count"),
                "pull_requests": ("pr_opened_count", "pr_closed_count", "pr_merged_count", "pr_merged_duration_sample_count"),
                "releases": ("release_count",),
            }.items():
                if not self.resource_complete[resource]:
                    for field_name in fields:
                        totals[field_name] = None
            if not self.resource_complete["pull_requests"]:
                totals["pr_merge_rate"] = None
            if not self.activity_identity_complete or any(
                not self.resource_complete[name]
                for name in ("commits", "issues", "pull_requests", "releases")
            ):
                totals["active_contributor_peak"] = None

        summary = {
            "schema_version": self.metadata.schema_version,
            "repo": self.metadata.repo,
            "source_run_id": self.metadata.source_run_id,
            "generated_at": _format_timestamp(datetime.now(timezone.utc)),
            "granularity": "month",
            "period_start": period_start,
            "period_end": period_end,
            "period_count": len(month_records),
            "totals": totals,
            "snapshot": {
                "contributor_count": self._known_count("contributors", self.contributor_count),
                "contribution_total": self._known_count("contributors", self.contribution_total),
                "collected_at": self.snapshot_at or self.collected_at,
            },
        }
        if self.metadata.repository_identity is not None:
            summary["repository_identity"] = self.metadata.repository_identity
        if self.metadata.source is not None:
            summary["source"] = self.metadata.source
        return summary

    def _known_count(self, resource: str, value: int) -> int | None:
        if self.metadata.schema_version == 2 and not self.resource_complete[resource]:
            return None
        return value


def calculate_metrics(
    input_dir: Path,
    output_root: Path = Path("data/curated"),
) -> Path:
    """Calculate monthly metrics for one successful processed run."""

    source_dir = Path(input_dir)
    fingerprints: dict[Path, tuple] = {}
    metadata = _read_source_metadata(source_dir, fingerprints)
    missing_files = [
        filename
        for filename in RESOURCE_FILES.values()
        if not (source_dir / filename).is_file()
    ]
    if missing_files:
        raise MetricsError(
            "processed run is missing resource files: " + ", ".join(missing_files)
        )

    repository_slug = (
        metadata.repository_identity["repository_id"]
        if metadata.repository_identity is not None
        else _repository_slug(metadata.repo)
    )
    destination_dir = Path(output_root) / repository_slug / metadata.source_run_id
    if os.path.lexists(destination_dir):
        raise MetricsError(f"output directory already exists: {destination_dir}")

    accumulator = _Accumulator(metadata)
    commit_activity = None
    if metadata.source is not None:
        from .commit_activity import CommitActivity

        commit_activity = CommitActivity(metadata.repository_identity, metadata.window_start, metadata.window_end)
    commit_digest = hashlib.sha256()
    release_digest = hashlib.sha256() if metadata.release_history is not None else None
    for resource, filename in RESOURCE_FILES.items():
        digest = commit_digest if resource == "commits" else release_digest if resource == "releases" else None
        for record in _read_records(source_dir / filename, resource, metadata, digest, fingerprints):
            if resource == "commits" and commit_activity is not None:
                commit_activity.observe(record)
            if metadata.schema_version == 1 or accumulator.resource_complete[resource]:
                accumulator.add(resource, record)

    month_records = accumulator.month_records()
    summary = accumulator.summary(month_records)
    if metadata.release_history is not None:
        from .release_timing import build_release_timing, validate_release_timing

        if release_digest.hexdigest() != metadata.release_history_processed_sha256:
            raise MetricsError("normalized releases do not match the release history input")
        summary["release_timing"] = build_release_timing(month_records, metadata.release_history)
        validate_release_timing(summary, month_records)
    if metadata.issue_history is not None:
        from .issue_maintenance import build_issue_maintenance, validate_issue_maintenance
        assert metadata.window_start is not None and metadata.window_end is not None
        summary["issue_maintenance"] = build_issue_maintenance(month_records, metadata.issue_history, window_start=metadata.window_start, window_end=metadata.window_end)
        validate_issue_maintenance(summary, month_records)
    if metadata.pr_merge_history is not None:
        from .pr_merge_history import build_pr_merge_summary, validate_pr_merge_summary

        summary["pr_merge_history"] = build_pr_merge_summary(metadata.pr_merge_history)
        validate_pr_merge_summary(summary, month_records)
    if commit_activity is not None:
        summary["commit_activity"] = commit_activity.build(summary, month_records, commit_digest.hexdigest())
    metrics_bytes = ("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in month_records)).encode("utf-8")
    summary_bytes = (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    from .active_development_days import derive_reasons

    basis, reasons = derive_reasons(summary, month_records)
    periods = []
    for row in month_records:
        reason = reasons[row["period"]]
        month = datetime.fromisoformat(row["period"] + "-01T00:00:00+00:00")
        bucket = accumulator.buckets.get(month)
        periods.append({"period": row["period"], "status": "unknown" if reason else "complete",
                        "active_days": None if reason else len(bucket.commit_days) if bucket else 0,
                        "reason": reason, "commit_count": row["commit_count"]})
    extension = {"schema_version": 1, "kind": "utc_active_commit_days", "repo": summary["repo"],
                 "source_run_id": summary["source_run_id"], "repository_identity": summary.get("repository_identity"),
                 "commit_time_basis": basis, "processed_commits_sha256": commit_digest.hexdigest(),
                 "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
                 "metrics_sha256": hashlib.sha256(metrics_bytes).hexdigest(), "periods": periods}
    canonical = json.dumps(extension, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    extension["content_sha256"] = hashlib.sha256(canonical).hexdigest()
    for path, fingerprint in fingerprints.items():
        try:
            unchanged = _file_fingerprint(path.stat()) == fingerprint
        except OSError as exc:
            raise MetricsError(f"input file unavailable before publication: {path}") from exc
        if not unchanged:
            raise MetricsError(f"input file changed before publication: {path}")
    destination_dir.parent.mkdir(parents=True, exist_ok=True)
    # A sibling staging directory remains on the target volume, including when
    # the repository directory is a mount point. Interrupted stages are kept.
    for _ in range(100):
        staging = destination_dir.parent / (METRICS_STAGING_PREFIX + secrets.token_hex(4))
        try:
            # Match the former mkdir permissions, including the process umask.
            staging.mkdir()
            break
        except FileExistsError:
            continue
    else:
        raise MetricsError("unable to create a unique metrics staging directory")
    _write_json_atomic(staging / "activity-days.json", extension)
    _write_jsonl_atomic(staging / "metrics.jsonl", month_records)
    _write_json_atomic(staging / "summary.json", summary)
    try:
        _publish_directory_without_replace(staging, destination_dir)
    except FileExistsError as exc:
        raise MetricsError(f"output directory already exists: {destination_dir}") from exc
    return destination_dir


def _publish_directory_without_replace(source: Path, destination: Path) -> None:
    """Publish a completed directory without replacing even an empty target."""
    if os.name == "nt":
        os.rename(source, destination)
        return

    # Plain POSIX rename may replace an empty directory, so use the platform's
    # exclusive rename operation or fail closed when it is unavailable.
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux"):
        operation = getattr(libc, "renameat2", None)
        arguments = (ctypes.c_int(-100), os.fsencode(source), ctypes.c_int(-100),
                     os.fsencode(destination), ctypes.c_uint(1))  # AT_FDCWD, RENAME_NOREPLACE
        signature = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    elif sys.platform == "darwin":
        operation = getattr(libc, "renamex_np", None)
        arguments = (os.fsencode(source), os.fsencode(destination), ctypes.c_uint(4))  # RENAME_EXCL
        signature = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
    else:
        operation = None
    if operation is None:
        raise MetricsError("exclusive directory publication is unavailable on this platform")
    operation.argtypes = signature
    operation.restype = ctypes.c_int
    if operation(*arguments) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def _read_source_metadata(source_dir: Path, fingerprints: dict[Path, tuple] | None = None) -> SourceMetadata:
    if not source_dir.is_dir():
        raise MetricsError(f"input directory does not exist: {source_dir}")
    manifest_path = source_dir / "manifest.json"
    if not manifest_path.is_file():
        raise MetricsError(f"source manifest does not exist: {manifest_path}")

    try:
        before = _file_fingerprint(manifest_path.stat())
        with manifest_path.open("rb") as handle:
            initial = _check_open_file(manifest_path, handle, before)
            manifest_bytes = handle.read()
            _check_finished_file(manifest_path, handle, initial)
            if fingerprints is not None:
                fingerprints[manifest_path] = initial
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetricsError(f"unable to read source manifest: {manifest_path}") from exc
    if not isinstance(manifest, Mapping):
        raise MetricsError("source manifest must be a JSON object")
    provenance = manifest.get("resource_provenance")
    provenance_resources = provenance.get("resources") if isinstance(provenance, Mapping) else None
    commits_provenance = provenance_resources.get("commits") if isinstance(provenance_resources, Mapping) else None
    page_resumed = isinstance(commits_provenance, Mapping) and commits_provenance.get("source") == "page_resumed"
    repo = manifest.get("repo")
    source_run_id = manifest.get("source_run_id")
    schema_version = manifest.get("schema_version", 1)
    collection = manifest.get("source_collection")
    if isinstance(collection, Mapping) and any(
        isinstance(item, Mapping)
        and item.get("reason") in ("pagination_drift_unknown", "pagination_completion_unverified")
        for item in collection.values()
    ) and not page_resumed:
        raise MetricsError("page-resumed source provenance is missing")
    if page_resumed and not (
        type(schema_version) is int and schema_version == 2
        and manifest.get("source_status") == "partial_failure"
        and isinstance(manifest.get("source_collection"), Mapping)
        and all(
            isinstance(manifest["source_collection"].get(name), Mapping)
            and manifest["source_collection"][name].get("status") == "incomplete"
            and manifest["source_collection"][name].get("end_reached") is False
            and manifest["source_collection"][name].get("reason") == (
                "pagination_drift_unknown"
                if name == "commits" or provenance.get("schema_version") == 2
                else "pagination_completion_unverified"
            )
            for name in RESOURCE_FILES
        )
    ):
        raise MetricsError("page-resumed commits are pending partial-metrics support")
    if isinstance(schema_version, bool) or schema_version not in {1, 2}:
        raise MetricsError("source manifest schema_version is unsupported")
    if manifest.get("status") != "success":
        raise MetricsError("source manifest status must be success")
    repository_identity: dict[str, str] | None = None
    if schema_version == 1:
        if not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
            raise MetricsError("source manifest repo must use the owner/name format")
    else:
        try:
            repository_identity = validate_repository_identity(manifest.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise MetricsError("source manifest repository identity is invalid") from exc
        if repo != repository_identity["path"]:
            raise MetricsError("source manifest repo does not match repository identity")
        if source_dir.parent.name != repository_identity["repository_id"]:
            raise MetricsError("repository directory does not match repository identity")
    if not isinstance(source_run_id, str) or not source_run_id:
        raise MetricsError("source manifest source_run_id is missing")
    if source_run_id != source_dir.name:
        raise MetricsError("source_run_id does not match the input directory")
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
        try:
            source = _build_source_metadata(
                manifest,
                window_start=window_start,
                window_end=window_end,
                schema_version=schema_version,
            )
        except ValueError as exc:
            raise MetricsError("processed source metadata is invalid") from exc
    elif schema_version == 2 or "complete_month_window" in manifest:
        raise MetricsError("source manifest window is missing")

    release_history = release_history_processed_sha256 = None
    if "release_history" in manifest or "release_history_processed_sha256" in manifest:
        from project_health.ingestion.release_history import validate_release_history

        try:
            release_history = validate_release_history(
                manifest["release_history"], repo=repo, run_id=source_run_id, repository_identity=repository_identity,
            )
            release_history_processed_sha256 = manifest["release_history_processed_sha256"]
            evidence = source["resources"]["releases"]
            if (not isinstance(release_history_processed_sha256, str)
                    or not re.fullmatch(r"[a-f0-9]{64}", release_history_processed_sha256)
                    or release_history["pages"] != evidence["collection"]["page_count"]
                    or release_history["fetched"] != evidence["collection"]["fetched"]
                    or evidence["collection"]["status"] != ("success" if schema_version == 1 else "complete")
                    or source.get("resource_provenance", {}).get("resources", {}).get("releases", {}).get("source") != "collected"):
                raise ValueError("released events or processed digest do not match")
        except (KeyError, TypeError, ValueError) as exc:
            raise MetricsError("processed release history is invalid") from exc
    issue_history = None
    if "issue_history" in manifest or "issue_history_repository_id" in manifest:
        from project_health.ingestion.issue_history import validate_issue_history
        try:
            if source is None or window_start is None or window_end is None:
                raise ValueError("missing issue source window")
            anchor = manifest["issue_history_repository_id"]
            issue_history = validate_issue_history(
                manifest["issue_history"], repo=repo, run_id=source_run_id, repository_id=anchor,
                window_start=window_start, window_end=window_end,
            )
            if issue_history["repository_id"] != anchor:
                raise ValueError("issue repository anchor mismatch")
            if _parse_timestamp(issue_history["observed_at"], "observed_at") > _parse_timestamp(manifest["processed_at"], "processed_at"):
                raise ValueError("issue capture after processing")
            if issue_history["status"] == "complete" and (schema_version != 1 or source["resources"]["issues"]["collection"]["status"] != "success"):
                raise ValueError("unsupported issue source")
        except (KeyError, TypeError, ValueError, MetricsError) as exc:
            raise MetricsError("processed issue history is invalid") from exc
    pr_merge_history = None
    if "pr_merge_history" in manifest or "pr_merge_history_repository_id" in manifest:
        from project_health.ingestion.github_pr_merge_history import validate_pr_merge_history

        try:
            if (schema_version != 1 or source is None or window_start is None or window_end is None
                    or source["resources"]["pull_requests"]["collection"]["status"] != "success"):
                raise ValueError("unsupported PR merge history source")
            repository_id = manifest["pr_merge_history_repository_id"]
            pr_merge_history = validate_pr_merge_history(manifest["pr_merge_history"], repo=repo, run_id=source_run_id,
                repository_id=repository_id, window_start=window_start, window_end=window_end)
            if (pr_merge_history["repository_id"] != repository_id
                    or _parse_timestamp(pr_merge_history["observed_at"], "observed_at") > _parse_timestamp(manifest["processed_at"], "processed_at")):
                raise ValueError("PR merge history observation or repository mismatch")
        except (KeyError, TypeError, ValueError, OverflowError, MetricsError) as exc:
            raise MetricsError("processed PR merge history is invalid") from exc
    return SourceMetadata(
        repo=repo,
        source_run_id=source_run_id,
        window_start=window_start,
        window_end=window_end,
        source=source,
        schema_version=schema_version,
        repository_identity=repository_identity,
        release_history=release_history,
        release_history_processed_sha256=release_history_processed_sha256,
        issue_history=issue_history,
        pr_merge_history=pr_merge_history,
    )


def _build_source_metadata(
    manifest: Mapping[str, Any],
    *,
    window_start: datetime,
    window_end: datetime,
    schema_version: int = 1,
) -> dict[str, Any] | None:
    collection = manifest.get("source_collection")
    processing = manifest.get("resources")
    if (
        not isinstance(collection, Mapping)
        or set(collection) != set(RESOURCE_NAMES)
        or not isinstance(processing, Mapping)
        or set(processing) != set(RESOURCE_NAMES)
    ):
        if schema_version == 2 or any(key in manifest for key in ("resource_provenance", "commit_time_basis", "complete_month_window")):
            raise ValueError("processed manifest resource evidence is incomplete")
        return None

    resources: dict[str, dict[str, Any]] = {}
    if schema_version == 2:
        validate_commit_time_basis(manifest, collection["commits"], manifest["repository_identity"]["platform"])
        for name in RESOURCE_NAMES:
            collection_stats = collection.get(name)
            processing_stats = processing.get(name)
            if not isinstance(collection_stats, Mapping) or not isinstance(processing_stats, Mapping):
                raise ValueError(f"v2 source metadata for {name} is missing")
            actor_identity = processing_stats.get("actor_identity")
            if not isinstance(actor_identity, Mapping):
                raise ValueError(f"v2 actor identity evidence for {name} is missing")
            resources[name] = {
                "collection": dict(collection_stats),
                "processing": {
                    field_name: processing_stats.get(field_name)
                    for field_name in (*_PROCESSING_FIELDS, "filtered", "filter_reasons")
                },
                "actor_identity": dict(actor_identity),
            }
        source = {
            "schema_version": 2,
            "requested_window": {
                "start": _format_timestamp(window_start),
                "end_exclusive": _format_timestamp(window_end),
            },
            "resources": resources,
        }
        if "resource_provenance" in manifest:
            source["resource_provenance"] = manifest["resource_provenance"]
        if "commit_time_basis" in manifest:
            source["commit_time_basis"] = manifest["commit_time_basis"]
        return validate_source(source, repository_identity=manifest.get("repository_identity"), repo=manifest.get("repo"))

    commit_collection = collection["commits"]
    if not isinstance(commit_collection, Mapping):
        if "commit_time_basis" in manifest:
            raise ValueError("processed Commit collection evidence is invalid")
        return None
    validate_github_v1_commit_time_basis(manifest, commit_collection)
    for name in RESOURCE_NAMES:
        collection_stats = collection.get(name)
        processing_stats = processing.get(name)
        if not isinstance(collection_stats, Mapping) or not isinstance(
            processing_stats, Mapping
        ):
            if "commit_time_basis" in manifest:
                raise ValueError("processed manifest resource evidence is incomplete")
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
    if "resource_provenance" in manifest:
        source["resource_provenance"] = manifest["resource_provenance"]
    if "commit_time_basis" in manifest:
        source["commit_time_basis"] = manifest["commit_time_basis"]
    if "complete_month_window" in manifest:
        source["complete_month_window"] = manifest["complete_month_window"]
    try:
        validate_source(source, repository_identity=manifest.get("repository_identity"), repo=manifest.get("repo"))
    except (TypeError, ValueError):
        if any(key in manifest for key in ("resource_provenance", "commit_time_basis", "complete_month_window")):
            raise
        return None
    return source


def _read_records(
    path: Path,
    resource: str,
    metadata: SourceMetadata,
    digest: Any = None,
    fingerprints: dict[Path, tuple] | None = None,
) -> Iterator[dict[str, Any]]:
    before = _file_fingerprint(path.stat())
    try:
        handle = path.open("rb")
    except OSError:
        raise

    with handle:
        initial = _check_open_file(path, handle, before)
        for line_number, line in enumerate(handle, start=1):
            if digest is not None:
                digest.update(line)
            if not line.strip():
                raise MetricsError(f"{path.name}:{line_number} is empty")
            try:
                record = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise MetricsError(
                    f"{path.name}:{line_number} is not valid JSON"
                ) from exc
            if not isinstance(record, dict):
                raise MetricsError(f"{path.name}:{line_number} must be a JSON object")
            _validate_record(record, resource, metadata, path.name, line_number)
            yield record
        _check_finished_file(path, handle, initial)
        if fingerprints is not None:
            fingerprints[path] = initial


def _file_fingerprint(stat: os.stat_result) -> tuple[int, int, int, int]:
    # Windows fstat reports a different ctime from stat for the same file.
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)


def _check_open_file(path: Path, handle: Any, before: tuple | None = None) -> tuple:
    opened = _file_fingerprint(os.fstat(handle.fileno()))
    if (before is not None and before != opened) or _file_fingerprint(path.stat()) != opened:
        raise MetricsError(f"input file changed while opening: {path}")
    return opened


def _check_finished_file(path: Path, handle: Any, initial: tuple) -> None:
    if _file_fingerprint(os.fstat(handle.fileno())) != initial or _file_fingerprint(path.stat()) != initial:
        raise MetricsError(f"input file changed while reading: {path}")


def _validate_record(
    record: dict[str, Any],
    resource: str,
    metadata: SourceMetadata,
    filename: str,
    line_number: int,
) -> None:
    location = f"{filename}:{line_number}"
    if record.get("schema_version") != metadata.schema_version:
        raise MetricsError(f"{location} schema_version does not match the source")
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

    event_time = _parse_timestamp(record.get("event_time"), "event_time", location)
    if resource == "commits":
        if not isinstance(record.get("sha"), str) or not record["sha"].strip():
            raise MetricsError(f"{location} sha is invalid")
        platform = (metadata.repository_identity or {}).get("platform", "github")
        if platform == "github" and (metadata.source or {}).get("commit_time_basis") == COMMITTED_TIME:
            if (record.get("event_time_basis") != GITHUB_COMMITTED_TIME_FIELD
                    or github_committer_timestamp(record["raw"]) != event_time):
                raise MetricsError(f"{location} event_time disagrees with the GitHub committer timestamp")
        return
    if resource == "issues":
        _validate_number(record, location, allow_string=metadata.schema_version == 2)
        _validate_optional_time(record, "closed_at", location)
        return
    if resource == "pull_requests":
        _validate_number(record, location, allow_string=metadata.schema_version == 2)
        _validate_optional_time(record, "closed_at", location)
        _validate_optional_time(record, "merged_at", location)
        return
    if resource == "releases":
        _validate_optional_time(record, "created_at", location)
        _validate_optional_time(record, "published_at", location)
        return
    raise MetricsError(f"{location} has an unsupported resource")


def _validate_number(
    record: Mapping[str, Any], location: str, *, allow_string: bool = False
) -> None:
    number = record.get("number")
    if isinstance(number, bool):
        raise MetricsError(f"{location} number is invalid")
    if isinstance(number, int) and number >= 0:
        return
    if allow_string and isinstance(number, str) and number.strip():
        return
    raise MetricsError(f"{location} number is invalid")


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


def _resource_is_complete(metadata: SourceMetadata, resource: str) -> bool:
    if metadata.schema_version == 1:
        return True
    if metadata.source is None:
        return False
    evidence = metadata.source["resources"][resource]
    return (
        evidence["collection"]["status"] == "complete"
        and evidence["processing"]["invalid"] == 0
    )


def _sum_known(values: Iterator[int | None] | Any) -> int | None:
    values = list(values)
    if any(value is None for value in values):
        return None
    return sum(values)


def _max_known(values: Iterator[int | None] | Any) -> int | None:
    values = list(values)
    if any(value is None for value in values):
        return None
    return max(values, default=0)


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
