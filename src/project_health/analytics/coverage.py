"""Validate source completeness evidence and derive month coverage."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import re
from typing import Any


SOURCE_SCHEMA_VERSION = 1
RESOURCE_NAMES = (
    "commits",
    "issues",
    "pull_requests",
    "contributors",
    "releases",
)

_SOURCE_FIELDS = frozenset({"schema_version", "requested_window", "resources"})
_WINDOW_FIELDS = frozenset({"start", "end_exclusive"})
_RESOURCE_FIELDS = frozenset({"collection", "processing"})
_COLLECTION_FIELDS = frozenset(
    {"status", "page_count", "fetched", "written", "skipped"}
)
_PROCESSING_FIELDS = frozenset(
    {
        "status",
        "input_records",
        "written",
        "invalid",
        "duplicates",
        "skipped",
        "invalid_reasons",
    }
)
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
_INVALID_REASON_CODES = frozenset(
    {
        "invalid_json",
        "not_object",
        "missing_commit_object",
        "invalid_timestamp",
        "issue_is_pull_request",
        "missing_id",
        "invalid_id",
        "missing_required_field",
        "invalid_field_type",
        "invalid_actor",
        "outside_source_window",
    }
)
_MAX_COVERAGE_MONTHS = 1200
_LATEST_EXCLUSIVE_BOUNDARY = datetime(9999, 12, 1, tzinfo=timezone.utc)


def validate_source(source: Any) -> dict[str, Any]:
    """Validate and return the fixed source-v1 object used by curated summaries."""

    if not isinstance(source, Mapping) or set(source) != _SOURCE_FIELDS:
        raise ValueError("summary source fields are invalid")
    version = source.get("schema_version")
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version != SOURCE_SCHEMA_VERSION
    ):
        raise ValueError("summary source schema_version is unsupported")

    window = source.get("requested_window")
    if not isinstance(window, Mapping) or set(window) != _WINDOW_FIELDS:
        raise ValueError("summary source requested_window is invalid")
    start = _parse_utc_timestamp(window.get("start"), "source window start")
    end = _parse_utc_timestamp(window.get("end_exclusive"), "source window end")
    if start >= end:
        raise ValueError("summary source requested_window must have positive duration")
    if end > _LATEST_EXCLUSIVE_BOUNDARY:
        raise ValueError("summary source requested_window exceeds the supported metric range")
    if _month_span(start, end) > _MAX_COVERAGE_MONTHS:
        raise ValueError("summary source requested_window exceeds the supported coverage range")

    resources = source.get("resources")
    if not isinstance(resources, Mapping) or set(resources) != set(RESOURCE_NAMES):
        raise ValueError("summary source resources are invalid")
    for name in RESOURCE_NAMES:
        entry = resources.get(name)
        if not isinstance(entry, Mapping) or set(entry) != _RESOURCE_FIELDS:
            raise ValueError(f"summary source resource {name} is invalid")
        collection = entry.get("collection")
        if not isinstance(collection, Mapping) or set(collection) != _COLLECTION_FIELDS:
            raise ValueError(f"summary source resource {name} collection is invalid")
        if collection.get("status") != "success":
            raise ValueError(f"summary source resource {name} collection is incomplete")
        page_count, fetched, collected, collection_skipped = (
            collection.get("page_count"),
            collection.get("fetched"),
            collection.get("written"),
            collection.get("skipped"),
        )
        _require_nonnegative_int(page_count, f"{name} page_count")
        _require_nonnegative_int(fetched, f"{name} fetched")
        _require_nonnegative_int(collected, f"{name} collected")
        _require_nonnegative_int(collection_skipped, f"{name} collection skipped")
        if page_count < 1 or fetched != collected + collection_skipped:
            raise ValueError(f"summary source resource {name} collection counts are inconsistent")

        processing = entry.get("processing")
        if not isinstance(processing, Mapping) or set(processing) != _PROCESSING_FIELDS:
            raise ValueError(f"summary source resource {name} processing is invalid")
        if processing.get("status") != "success":
            raise ValueError(f"summary source resource {name} processing is incomplete")
        input_records = processing.get("input_records")
        normalized = processing.get("written")
        invalid = processing.get("invalid")
        duplicates = processing.get("duplicates")
        processing_skipped = processing.get("skipped")
        for field_name, value in (
            ("input_records", input_records),
            ("written", normalized),
            ("invalid", invalid),
            ("duplicates", duplicates),
            ("skipped", processing_skipped),
        ):
            _require_nonnegative_int(value, f"{name} {field_name}")
        if (
            input_records != normalized + invalid + duplicates
            or processing_skipped != invalid + duplicates
            or input_records != collected
        ):
            raise ValueError(f"summary source resource {name} processing counts are inconsistent")

        reasons = processing.get("invalid_reasons")
        if not isinstance(reasons, Mapping):
            raise ValueError(f"summary source resource {name} invalid_reasons is invalid")
        reason_total = 0
        for reason, count in reasons.items():
            if not isinstance(reason, str) or reason not in _INVALID_REASON_CODES:
                raise ValueError(f"summary source resource {name} invalid reason is invalid")
            _require_nonnegative_int(count, f"{name} invalid reason count")
            if count == 0:
                raise ValueError(f"summary source resource {name} invalid reason count is invalid")
            reason_total += count
        if reason_total != invalid:
            raise ValueError(f"summary source resource {name} invalid reasons are inconsistent")

    return dict(source)


def coverage_summary_status(
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """Return a short list status without inferring coverage from metric rows."""

    del metric_rows  # A known empty result can still cover the full request window.
    source = summary.get("source")
    if source is None:
        return "unknown"
    source = validate_source(source)
    start, end = _source_bounds(source)
    if not _is_month_boundary(start) or not _is_month_boundary(end):
        return "partial"
    if any(
        resource["processing"]["invalid"] > 0
        for resource in source["resources"].values()
    ):
        return "partial"
    return "full"


def build_coverage(
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Build coverage facts without adding, changing, or synthesizing metrics."""

    _validate_period_filter(start_period, end_period)
    metric_periods = _metric_periods(metric_rows)
    source_value = summary.get("source")
    source = validate_source(source_value) if source_value is not None else None
    selected_metric_periods = {
        period
        for period in metric_periods
        if _period_selected(period, start_period, end_period)
    }

    if source is None:
        periods = [
            {
                "period": period,
                "window_status": "unknown",
                "status": "unknown",
                "has_metrics": True,
                "reasons": ["source_metadata_unavailable"],
            }
            for period in sorted(selected_metric_periods)
        ]
        resources = {
            name: {
                "status": "unknown",
                "collection": None,
                "processing": None,
                "reasons": ["source_metadata_unavailable"],
            }
            for name in RESOURCE_NAMES
        }
        limitations = [
            {"code": "source_metadata_unavailable"},
            {"code": "observed_months_do_not_prove_requested_window"},
        ]
        requested_window = None
        overall_status = "unknown"
    else:
        start, end = _source_bounds(source)
        requested_periods = _window_periods(start, end)
        all_periods = requested_periods | metric_periods
        selected_periods = {
            period
            for period in all_periods
            if _period_selected(period, start_period, end_period)
        }
        has_invalid = any(
            resource["processing"]["invalid"] > 0
            for resource in source["resources"].values()
        )
        periods = []
        for period in sorted(selected_periods):
            window_status = _window_status(period, start, end)
            reasons: list[str] = []
            if window_status == "partial":
                reasons.append("partial_month_window")
            if window_status == "missing":
                reasons.append("outside_requested_window")
            if has_invalid and window_status in {"full", "partial"}:
                reasons.append("invalid_records_excluded")
            has_metrics = period in selected_metric_periods
            if not has_metrics and window_status in {"full", "partial"}:
                reasons.append("no_materialized_metrics")
            if window_status == "missing":
                status = "missing"
            elif window_status == "unknown":
                status = "unknown"
            elif window_status == "partial" or has_invalid:
                status = "partial"
            else:
                status = "full"
            periods.append(
                {
                    "period": period,
                    "window_status": window_status,
                    "status": status,
                    "has_metrics": has_metrics,
                    "reasons": reasons,
                }
            )

        resources = {}
        limitations = [{"code": "scope_limited_to_supported_resources"}]
        for name in RESOURCE_NAMES:
            evidence = source["resources"][name]
            processing = evidence["processing"]
            reasons = []
            status = "full"
            if processing["invalid"] > 0:
                status = "partial"
                reasons.append("invalid_records_excluded")
                limitations.append(
                    {
                        "code": "invalid_records_excluded",
                        "resource": name,
                        "count": processing["invalid"],
                    }
                )
            if evidence["collection"]["skipped"] > 0:
                limitations.append(
                    {
                        "code": "collection_records_excluded",
                        "resource": name,
                        "count": evidence["collection"]["skipped"],
                    }
                )
            if processing["duplicates"] > 0:
                limitations.append(
                    {
                        "code": "duplicate_records_removed",
                        "resource": name,
                        "count": processing["duplicates"],
                    }
                )
            resources[name] = {
                "status": status,
                "collection": evidence["collection"],
                "processing": processing,
                "reasons": reasons,
            }
        requested_window = dict(source["requested_window"])
        overall_status = _aggregate_status(periods)

    return {
        "version": 1,
        "repo": summary.get("repo"),
        "source_run_id": summary.get("source_run_id"),
        "requested_window": requested_window,
        "status": overall_status,
        "periods": periods,
        "resources": resources,
        "limitations": limitations,
    }


def _source_bounds(source: Mapping[str, Any]) -> tuple[datetime, datetime]:
    window = source["requested_window"]
    return (
        _parse_utc_timestamp(window["start"], "source window start"),
        _parse_utc_timestamp(window["end_exclusive"], "source window end"),
    )


def _parse_utc_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError(f"{label} must use UTC")
    return parsed.astimezone(timezone.utc)


def _require_nonnegative_int(value: Any, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")


def _metric_periods(rows: Sequence[Mapping[str, Any]]) -> set[str]:
    periods: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("metric row is invalid")
        period = row.get("period")
        if not isinstance(period, str) or _period_start(period) is None:
            raise ValueError("metric period must use YYYY-MM")
        if period == "9999-12":
            raise ValueError("metric period exceeds the supported metric range")
        periods.add(period)
    return periods


def _validate_period_filter(start_period: str | None, end_period: str | None) -> None:
    if start_period is not None and _period_start(start_period) is None:
        raise ValueError("start_period must use YYYY-MM")
    if end_period is not None and _period_start(end_period) is None:
        raise ValueError("end_period must use YYYY-MM")
    if start_period is not None and end_period is not None and start_period > end_period:
        raise ValueError("start_period must not be after end_period")


def _period_start(period: str) -> datetime | None:
    if not isinstance(period, str):
        return None
    match = _PERIOD_PATTERN.fullmatch(period)
    if match is None:
        return None
    year, month = int(match.group(1)), int(match.group(2))
    if year < 1 or not 1 <= month <= 12:
        return None
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _period_selected(
    period: str,
    start_period: str | None,
    end_period: str | None,
) -> bool:
    return (start_period is None or period >= start_period) and (
        end_period is None or period <= end_period
    )


def _aggregate_status(periods: Sequence[Mapping[str, Any]]) -> str:
    if not periods:
        return "missing"
    statuses = {period["status"] for period in periods}
    if statuses == {"full"}:
        return "full"
    if statuses == {"missing"}:
        return "missing"
    return "partial"


def _window_periods(start: datetime, end: datetime) -> set[str]:
    current = datetime(start.year, start.month, 1, tzinfo=timezone.utc)
    periods: set[str] = set()
    while current < end:
        if _next_month(current) > start:
            periods.add(current.strftime("%Y-%m"))
        current = _next_month(current)
    return periods


def _month_span(start: datetime, end: datetime) -> int:
    months = (end.year - start.year) * 12 + end.month - start.month
    if not _is_month_boundary(end):
        months += 1
    return months


def _window_status(period: str, start: datetime, end: datetime) -> str:
    month_start = _period_start(period)
    if month_start is None:
        return "unknown"
    month_end = _next_month(month_start)
    if month_end <= start or month_start >= end:
        return "missing"
    if start <= month_start and month_end <= end:
        return "full"
    return "partial"


def _is_month_boundary(value: datetime) -> bool:
    return value == datetime(value.year, value.month, 1, tzinfo=timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)
