"""Calculate a transparent baseline health score from monthly metrics."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MODEL_NAME = "baseline-v1"
SCORE_MIN = 0.0
SCORE_MAX = 100.0
TREND_THRESHOLD = 5.0
DURATION_CAP_DAYS = 30.0
COMPONENT_WEIGHTS = {
    "activity": 0.40,
    "collaboration": 0.35,
    "responsiveness": 0.25,
}
LEVEL_THRESHOLDS = {
    "healthy": 80.0,
    "stable": 60.0,
    "warning": 40.0,
}
ACTIVITY_CAPS = {
    "commit_count": 10,
    "issue_opened_count": 10,
    "pr_opened_count": 10,
    "release_count": 1,
}
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
_COUNT_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
)
_OPTIONAL_NUMBER_FIELDS = (
    "pr_merge_rate",
    "issue_closed_median_days",
    "pr_merged_median_days",
)


class HealthError(RuntimeError):
    """Raised when a curated metrics run cannot be scored."""


def calculate_health(input_dir: Path, output_file: Path | None = None) -> Path:
    """Calculate and atomically write health scores for one metrics run."""

    source_dir = Path(input_dir)
    summary, rows = _read_input(source_dir)
    target = Path(output_file) if output_file is not None else source_dir / "health.json"
    if target.exists():
        raise HealthError(f"output file already exists: {target}")

    result = _build_result(summary, rows)
    _write_json_atomic(target, result)
    return target


def select_health_periods(
    document: Mapping[str, Any],
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Return a health document rebuilt for an inclusive monthly range."""

    periods = document.get("periods")
    if not isinstance(periods, list):
        raise HealthError("health document periods are invalid")
    if start_period is not None:
        _parse_period(start_period, "start_period")
    if end_period is not None:
        _parse_period(end_period, "end_period")
    if start_period is not None and end_period is not None and start_period > end_period:
        raise HealthError("start_period must not be after end_period")

    selected = [
        period
        for period in periods
        if (start_period is None or period.get("period", "") >= start_period)
        and (end_period is None or period.get("period", "") <= end_period)
    ]
    return _build_health_view(document, selected)


def _build_health_view(
    document: Mapping[str, Any],
    source_periods: list[Any],
) -> dict[str, Any]:
    periods: list[dict[str, Any]] = []
    previous_components: dict[str, float | None] | None = None
    previous_score: float | None = None
    has_previous_period = False

    for source_period in source_periods:
        if not isinstance(source_period, Mapping):
            raise HealthError("health document period is invalid")
        components = source_period.get("components")
        if not isinstance(components, Mapping):
            raise HealthError("health document period components are invalid")
        current_components = {
            name: components.get(name)
            for name in COMPONENT_WEIGHTS
        }
        score = source_period.get("score")
        if score is not None and (
            isinstance(score, bool) or not isinstance(score, (int, float))
        ):
            raise HealthError("health document period score is invalid")
        score_change = _difference(score, previous_score)
        period = dict(source_period)
        period["components"] = current_components
        period["trend"] = _trend(score_change) if has_previous_period else "baseline"
        period["score_change"] = score_change
        period["drivers"] = _drivers(previous_components, current_components)
        periods.append(period)
        previous_components = current_components
        previous_score = float(score) if score is not None else None
        has_previous_period = True

    scored_periods = [period for period in periods if period.get("score") is not None]
    scores = [float(period["score"]) for period in scored_periods]
    overall_score = _rounded(sum(scores) / len(scores)) if scores else None
    first = scored_periods[0] if scored_periods else None
    last = scored_periods[-1] if scored_periods else None
    overall_change = (
        _difference(last["score"], first["score"])
        if first is not None and last is not None and len(scored_periods) > 1
        else None
    )

    result = dict(document)
    result.update(
        {
            "period_start": periods[0]["period_start"] if periods else None,
            "period_end": periods[-1]["period_end"] if periods else None,
            "period_count": len(periods),
            "scored_period_count": len(scored_periods),
            "overall_score": overall_score,
            "overall_level": _level(overall_score),
            "latest_score": last["score"] if last is not None else None,
            "latest_period": last["period"] if last is not None else None,
            "trend": {
                "direction": _trend(overall_change) if overall_change is not None else "unknown",
                "score_change": overall_change,
                "from_period": first["period"] if first is not None else None,
                "to_period": last["period"] if last is not None else None,
            },
            "periods": periods,
        }
    )
    return result


def _read_input(source_dir: Path) -> tuple[Mapping[str, Any], list[dict[str, Any]]]:
    if not source_dir.is_dir():
        raise HealthError(f"input directory does not exist: {source_dir}")

    summary = _read_json_object(source_dir / "summary.json", "summary")
    metrics_path = source_dir / "metrics.jsonl"
    if not metrics_path.is_file():
        raise HealthError(f"metrics file does not exist: {metrics_path}")

    repo = summary.get("repo")
    source_run_id = summary.get("source_run_id")
    if not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
        raise HealthError("summary repo must use the owner/name format")
    if not isinstance(source_run_id, str) or not source_run_id:
        raise HealthError("summary source_run_id is missing")
    if source_run_id != source_dir.name:
        raise HealthError("source_run_id does not match the input directory")
    expected_parent = repo.replace("/", "__", 1)
    if source_dir.parent.name != expected_parent:
        raise HealthError("repository directory does not match summary repo")
    if summary.get("schema_version") != 1:
        raise HealthError("summary schema_version must be 1")
    if summary.get("granularity") != "month":
        raise HealthError("summary granularity must be month")

    period_count = _non_negative_int(summary.get("period_count"), "period_count")
    rows = _read_metric_rows(metrics_path, repo, source_run_id)
    if period_count != len(rows):
        raise HealthError("summary period_count does not match metrics rows")

    _validate_period_range(summary, rows)
    return summary, rows


def _read_json_object(path: Path, name: str) -> Mapping[str, Any]:
    if not path.is_file():
        raise HealthError(f"{name} file does not exist: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HealthError(f"unable to read {name} file: {path}") from exc
    if not isinstance(value, Mapping):
        raise HealthError(f"{name} must be a JSON object")
    return value


def _read_metric_rows(
    path: Path,
    repo: str,
    source_run_id: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        handle = path.open("r", encoding="utf-8")
    except OSError as exc:
        raise HealthError(f"unable to read metrics file: {path}") from exc

    with handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise HealthError(f"metrics.jsonl:{line_number} is empty")
            try:
                row = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise HealthError(
                    f"metrics.jsonl:{line_number} is not valid JSON"
                ) from exc
            if not isinstance(row, dict):
                raise HealthError(f"metrics.jsonl:{line_number} must be an object")
            _validate_metric_row(row, repo, source_run_id, line_number)
            rows.append(row)
    return rows


def _validate_metric_row(
    row: Mapping[str, Any],
    repo: str,
    source_run_id: str,
    line_number: int,
) -> None:
    location = f"metrics.jsonl:{line_number}"
    if row.get("schema_version") != 1:
        raise HealthError(f"{location} schema_version must be 1")
    if row.get("repo") != repo:
        raise HealthError(f"{location} has an unexpected repo")
    if row.get("source_run_id") != source_run_id:
        raise HealthError(f"{location} has an unexpected source_run_id")

    period = row.get("period")
    period_start = _parse_timestamp(row.get("period_start"), "period_start", location)
    period_end = _parse_timestamp(row.get("period_end"), "period_end", location)
    month_start = _parse_period(period, location)
    if period_start != month_start or period_end != _next_month(month_start):
        raise HealthError(f"{location} period boundaries are invalid")

    for field_name in _COUNT_FIELDS:
        _non_negative_int(row.get(field_name), field_name, location)
    for field_name in _OPTIONAL_NUMBER_FIELDS:
        value = row.get(field_name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HealthError(f"{location} {field_name} must be a number or null")
        if not math.isfinite(float(value)) or value < 0:
            raise HealthError(f"{location} {field_name} must be non-negative and finite")
        if field_name == "pr_merge_rate" and value > 1:
            raise HealthError(f"{location} pr_merge_rate must be between 0 and 1")

    if row["issue_closed_duration_sample_count"] == 0 and row["issue_closed_median_days"] is not None:
        raise HealthError(f"{location} issue duration has no samples")
    if row["pr_merged_duration_sample_count"] == 0 and row["pr_merged_median_days"] is not None:
        raise HealthError(f"{location} PR duration has no samples")
    if row["issue_closed_duration_sample_count"] > 0 and row["issue_closed_median_days"] is None:
        raise HealthError(f"{location} issue duration is missing its median")
    if row["pr_merged_duration_sample_count"] > 0 and row["pr_merged_median_days"] is None:
        raise HealthError(f"{location} PR duration is missing its median")


def _validate_period_range(
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
) -> None:
    period_start = summary.get("period_start")
    period_end = summary.get("period_end")
    if not rows:
        if period_start is not None or period_end is not None:
            raise HealthError("empty metrics must have an empty summary period")
        return

    first_start = _parse_timestamp(period_start, "period_start", "summary")
    last_end = _parse_timestamp(period_end, "period_end", "summary")
    if first_start != _parse_timestamp(rows[0]["period_start"], "period_start"):
        raise HealthError("summary period_start does not match metrics")
    if last_end != _parse_timestamp(rows[-1]["period_end"], "period_end"):
        raise HealthError("summary period_end does not match metrics")

    for previous, current in zip(rows, rows[1:]):
        if previous["period_end"] != current["period_start"]:
            raise HealthError("metrics periods must be ordered and contiguous")


def _build_result(
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    periods: list[dict[str, Any]] = []
    previous_components: dict[str, float | None] | None = None
    previous_score: float | None = None

    for row in rows:
        components = _component_scores(row)
        score = _weighted_score(components)
        score_change = _difference(score, previous_score)
        periods.append(
            {
                "period": row["period"],
                "period_start": row["period_start"],
                "period_end": row["period_end"],
                "score": score,
                "level": _level(score),
                "components": components,
                "trend": "baseline" if previous_score is None else _trend(score_change),
                "score_change": score_change,
                "drivers": _drivers(previous_components, components),
            }
        )
        previous_components = components
        previous_score = score

    scored_periods = [item for item in periods if item["score"] is not None]
    scores = [item["score"] for item in scored_periods]
    overall_score = _rounded(sum(scores) / len(scores)) if scores else None
    first = scored_periods[0] if scored_periods else None
    last = scored_periods[-1] if scored_periods else None
    overall_change = (
        _difference(last["score"], first["score"])
        if first is not None and last is not None and first is not last
        else None
    )

    return {
        "schema_version": 1,
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "model": {
            "name": MODEL_NAME,
            "score_range": [SCORE_MIN, SCORE_MAX],
            "component_weights": COMPONENT_WEIGHTS,
            "activity_caps": ACTIVITY_CAPS,
            "duration_cap_days": DURATION_CAP_DAYS,
            "level_thresholds": LEVEL_THRESHOLDS,
            "trend_threshold": TREND_THRESHOLD,
        },
        "period_start": summary.get("period_start"),
        "period_end": summary.get("period_end"),
        "period_count": len(periods),
        "scored_period_count": len(scored_periods),
        "overall_score": overall_score,
        "overall_level": _level(overall_score),
        "latest_score": last["score"] if last is not None else None,
        "latest_period": last["period"] if last is not None else None,
        "trend": {
            "direction": _trend(overall_change) if overall_change is not None else "unknown",
            "score_change": overall_change,
            "from_period": first["period"] if first is not None else None,
            "to_period": last["period"] if last is not None else None,
        },
        "periods": periods,
    }


def _component_scores(row: Mapping[str, Any]) -> dict[str, float | None]:
    activity = _average(
        _capped_score(row[field_name], cap)
        for field_name, cap in ACTIVITY_CAPS.items()
    )

    collaboration_values = [
        _capped_score(row["active_contributor_count"], 5),
    ]
    if row["pr_merge_rate"] is not None:
        collaboration_values.append(round(float(row["pr_merge_rate"]) * 100, 2))

    responsiveness_values = [
        _duration_score(row["issue_closed_median_days"]),
        _duration_score(row["pr_merged_median_days"]),
    ]
    responsiveness = _average(value for value in responsiveness_values if value is not None)
    return {
        "activity": activity,
        "collaboration": _average(collaboration_values),
        "responsiveness": responsiveness,
    }


def _weighted_score(components: Mapping[str, float | None]) -> float | None:
    available = [
        (value, COMPONENT_WEIGHTS[name])
        for name, value in components.items()
        if value is not None
    ]
    if not available:
        return None
    weighted_total = sum(value * weight for value, weight in available)
    weight_total = sum(weight for _, weight in available)
    return _rounded(weighted_total / weight_total)


def _capped_score(value: int | float, cap: int | float) -> float:
    return _rounded(min(float(value) / cap, 1.0) * 100)


def _duration_score(value: int | float | None) -> float | None:
    if value is None:
        return None
    return _rounded(max(0.0, 1.0 - float(value) / DURATION_CAP_DAYS) * 100)


def _average(values: Any) -> float | None:
    values = list(values)
    if not values:
        return None
    return _rounded(sum(values) / len(values))


def _difference(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None:
        return None
    return _rounded(current - previous)


def _drivers(
    previous: Mapping[str, float | None] | None,
    current: Mapping[str, float | None],
) -> list[dict[str, Any]]:
    if previous is None:
        return []
    changes = []
    for component in COMPONENT_WEIGHTS:
        change = _difference(current[component], previous[component])
        if change is not None and abs(change) >= TREND_THRESHOLD:
            changes.append(
                {
                    "component": component,
                    "change": change,
                    "direction": _trend(change),
                }
            )
    return sorted(changes, key=lambda item: abs(item["change"]), reverse=True)


def _level(score: float | None) -> str:
    if score is None:
        return "unknown"
    for level, threshold in LEVEL_THRESHOLDS.items():
        if score >= threshold:
            return level
    return "risk"


def _trend(change: float | None) -> str:
    if change is None:
        return "unknown"
    if change >= TREND_THRESHOLD:
        return "up"
    if change <= -TREND_THRESHOLD:
        return "down"
    return "stable"


def _parse_period(value: Any, location: str) -> datetime:
    if not isinstance(value, str):
        raise HealthError(f"{location} period must be YYYY-MM")
    match = _PERIOD_PATTERN.fullmatch(value)
    if match is None:
        raise HealthError(f"{location} period must be YYYY-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise HealthError(f"{location} period month is invalid")
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)


def _parse_timestamp(value: Any, field_name: str, location: str = "") -> datetime:
    if not isinstance(value, str) or not value.strip():
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} must be a timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} is invalid") from exc
    if parsed.tzinfo is None:
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _non_negative_int(value: Any, field_name: str, location: str = "") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} must be a non-negative integer")
    return value


def _rounded(value: float) -> float:
    return round(float(value), 2)


def _format_timestamp(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _write_json_atomic(target: Path, value: Mapping[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(f"{target.suffix}.partial")
    try:
        with partial.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        partial.replace(target)
    except OSError:
        partial.unlink(missing_ok=True)
        raise
