"""Compare two complete annual health experiments without rescoring inputs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
from statistics import mean, median
import tempfile
from typing import Any


MODEL_NAMES = ("baseline-v1", "calibrated-v1")
HEALTH_LEVELS = ("healthy", "stable", "warning", "risk", "unknown")
EXPECTED_REPOSITORIES = (
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
)
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T")
_SUMMARY_MODEL_FIELDS = (
    "overall_score",
    "overall_level",
    "latest_score",
    "latest_period",
    "period_count",
    "scored_period_count",
    "trend",
    "component_available_period_count",
    "component_average_scores",
)
_QUALITY_FIELDS = (
    "raw_status",
    "processed_status",
    "processing_invalid",
    "processing_duplicates",
    "processing_skipped",
    "window_audit",
    "period_count",
    "period_start",
    "period_end",
    "resource_counts",
    "no_responsiveness_sample_period_count",
)
_NUMERIC_TOTAL_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "release_count",
)


class LongitudinalError(RuntimeError):
    """Raised when annual experiment reports cannot be compared."""


def compare_experiments(
    experiment_reports: list[Path],
    output_file: Path,
) -> Path:
    """Compare the existing annual experiment summaries and write one report."""

    if len(experiment_reports) != 2:
        raise LongitudinalError("exactly two experiment reports are required")

    target = Path(output_file)
    if target.exists():
        raise LongitudinalError("longitudinal report file already exists")

    reports = [
        _validate_report(_read_json(Path(path), "experiment report"))
        for path in experiment_reports
    ]
    reports.sort(key=lambda value: value["year"])

    years = [report["year"] for report in reports]
    if years != [2024, 2025]:
        raise LongitudinalError("reports must cover the 2024 and 2025 annual windows")

    experiment_ids = [report["experiment_id"] for report in reports]
    if len(set(experiment_ids)) != 2:
        raise LongitudinalError("experiment reports must have distinct identities")

    repository_sets = [set(report["items"]) for report in reports]
    if repository_sets[0] != repository_sets[1]:
        raise LongitudinalError("experiment reports must contain the same repositories")
    if repository_sets[0] != set(EXPECTED_REPOSITORIES):
        raise LongitudinalError("experiment reports must contain the fixed experiment cohort")

    items = _build_items(reports)
    report = {
        "schema_version": 1,
        "comparison_id": "health-v1-2024-2025",
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "provisional": True,
        "status": "success",
        "experiment_ids": experiment_ids,
        "windows": [
            _window_summary(report)
            for report in reports
        ],
        "repository_count": len(items),
        "annotation_scope": {
            str(report["year"]): report["experiment_id"] == "health-v1-2025"
            for report in reports
        },
        "items": items,
        "models": _build_model_comparison(reports, items),
        "data_quality": _build_quality_summary(reports),
    }
    _write_json_atomic(target, report)
    return target


def _validate_report(payload: Mapping[str, Any]) -> dict[str, Any]:
    if payload.get("schema_version") != 1:
        raise LongitudinalError("experiment report schema_version must be 1")
    if payload.get("status") != "success":
        raise LongitudinalError("experiment report must have success status")
    if payload.get("provisional") is not True:
        raise LongitudinalError("experiment report provisional flag is invalid")

    experiment_id = payload.get("experiment_id")
    if not _is_safe_name(experiment_id):
        raise LongitudinalError("experiment report experiment_id is invalid")
    window = payload.get("window")
    year, normalized_window = _validate_window(window)

    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or len(raw_items) != len(EXPECTED_REPOSITORIES):
        raise LongitudinalError("experiment report items are invalid")
    repository_count = payload.get("repository_count")
    eligible_count = payload.get("eligible_repository_count")
    if repository_count != len(raw_items) or eligible_count != len(raw_items):
        raise LongitudinalError("experiment report repository counts are invalid")

    items: dict[str, Mapping[str, Any]] = {}
    for item in raw_items:
        if not isinstance(item, Mapping):
            raise LongitudinalError("experiment report item is invalid")
        repo = item.get("repo")
        if not isinstance(repo, str) or repo in items:
            raise LongitudinalError("experiment report repository identity is invalid")
        if item.get("eligible") is not True:
            raise LongitudinalError("experiment report contains an ineligible repository")
        _validate_item(item, normalized_window)
        items[repo] = item

    return {
        "experiment_id": experiment_id,
        "year": year,
        "window": normalized_window,
        "items": items,
        "generated_at": payload.get("generated_at"),
    }


def _validate_window(value: Any) -> tuple[int, dict[str, str]]:
    if not isinstance(value, Mapping):
        raise LongitudinalError("experiment report window is invalid")
    since = value.get("since")
    until = value.get("until")
    start = value.get("start")
    end_exclusive = value.get("end_exclusive")
    if not all(isinstance(entry, str) for entry in (since, until, start, end_exclusive)):
        raise LongitudinalError("experiment report window is incomplete")
    try:
        start_dt = _parse_timestamp(start)
        end_dt = _parse_timestamp(end_exclusive)
        since_dt = datetime.fromisoformat(f"{since}T00:00:00+00:00")
        until_dt = datetime.fromisoformat(f"{until}T00:00:00+00:00")
    except ValueError as exc:
        raise LongitudinalError("experiment report window is invalid") from exc
    if start_dt.day != 1 or start_dt.month != 1:
        raise LongitudinalError("experiment report window must start on January 1")
    if end_dt.year != start_dt.year + 1 or end_dt.month != 1 or end_dt.day != 1:
        raise LongitudinalError("experiment report window must cover one full year")
    if (
        start_dt != since_dt
        or end_dt <= start_dt
        or until_dt + timedelta(days=1) != end_dt
    ):
        raise LongitudinalError("experiment report window fields are inconsistent")
    if end_dt != datetime(start_dt.year + 1, 1, 1, tzinfo=timezone.utc):
        raise LongitudinalError("experiment report window must use UTC")
    return start_dt.year, {
        "since": since,
        "until": until,
        "start": _format_timestamp(start_dt),
        "end_exclusive": _format_timestamp(end_dt),
    }


def _validate_item(item: Mapping[str, Any], window: Mapping[str, str]) -> None:
    run_id = item.get("source_run_id")
    if not _is_safe_name(run_id):
        raise LongitudinalError("experiment report source_run_id is invalid")

    metrics = item.get("metrics")
    quality = item.get("data_quality")
    models = item.get("models")
    if not isinstance(metrics, Mapping) or not isinstance(quality, Mapping):
        raise LongitudinalError("experiment report item summaries are invalid")
    if metrics.get("period_count") != 12 or quality.get("period_count") != 12:
        raise LongitudinalError("experiment report must contain twelve months")
    if metrics.get("period_start") != window["start"] or metrics.get("period_end") != window["end_exclusive"]:
        raise LongitudinalError("experiment report metrics window is inconsistent")
    if not isinstance(models, Mapping):
        raise LongitudinalError("experiment report model summaries are invalid")
    for model_name in MODEL_NAMES:
        summary = models.get(model_name)
        if not isinstance(summary, Mapping):
            raise LongitudinalError(f"experiment report is missing {model_name}")
        if summary.get("period_count") != 12:
            raise LongitudinalError(f"{model_name} period count is invalid")
        level = summary.get("overall_level")
        if level not in HEALTH_LEVELS:
            raise LongitudinalError(f"{model_name} level is invalid")
        for field in ("overall_score", "latest_score"):
            if summary.get(field) is not None and _number(summary.get(field)) is None:
                raise LongitudinalError(f"{model_name} score is invalid")


def _build_items(reports: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    older, newer = reports
    result: list[dict[str, Any]] = []
    for repo in sorted(older["items"]):
        periods: dict[str, Any] = {}
        for report in reports:
            item = report["items"][repo]
            periods[str(report["year"])] = {
                "experiment_id": report["experiment_id"],
                "source_run_id": item["source_run_id"],
                "period_start": item["metrics"]["period_start"],
                "period_end": item["metrics"]["period_end"],
                "period_count": item["metrics"]["period_count"],
                "metrics": {
                    "totals": _copy_mapping(item["metrics"].get("totals")),
                    "snapshot": _copy_mapping(item["metrics"].get("snapshot")),
                },
                "data_quality": _copy_quality(item["data_quality"]),
            }

        models: dict[str, Any] = {}
        for model_name in MODEL_NAMES:
            older_summary = older["items"][repo]["models"][model_name]
            newer_summary = newer["items"][repo]["models"][model_name]
            old_score = _number(older_summary.get("overall_score"))
            new_score = _number(newer_summary.get("overall_score"))
            models[model_name] = {
                str(older["year"]): _copy_model_summary(older_summary),
                str(newer["year"]): _copy_model_summary(newer_summary),
                "score_delta": (
                    _round(new_score - old_score)
                    if old_score is not None and new_score is not None
                    else None
                ),
                "level_changed": (
                    older_summary.get("overall_level") != newer_summary.get("overall_level")
                    if old_score is not None and new_score is not None
                    else None
                ),
                "trend_changed": (
                    older_summary.get("trend") != newer_summary.get("trend")
                    if old_score is not None and new_score is not None
                    else None
                ),
            }
        warnings = []
        for report in reports:
            for warning in report["items"][repo].get("warnings", []):
                if isinstance(warning, str) and warning not in warnings:
                    warnings.append(warning)
        result.append(
            {
                "repo": repo,
                "periods": periods,
                "models": models,
                "warnings": warnings,
            }
        )
    return result


def _build_model_comparison(
    reports: Sequence[Mapping[str, Any]],
    items: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    older, newer = reports
    comparison: dict[str, Any] = {}
    for model_name in MODEL_NAMES:
        rankings = []
        for report in reports:
            ranked = sorted(
                report["items"].items(),
                key=lambda pair: _ranking_key(
                    pair[0],
                    pair[1]["source_run_id"],
                    pair[1]["models"][model_name],
                ),
            )
            rankings.append(
                {
                    "experiment_id": report["experiment_id"],
                    "year": report["year"],
                    "items": [
                        {
                            "rank": index,
                            "repo": repo,
                            "source_run_id": item["source_run_id"],
                            **_copy_model_summary(item["models"][model_name]),
                        }
                        for index, (repo, item) in enumerate(ranked, start=1)
                    ],
                }
            )
        deltas = [
            item["models"][model_name]["score_delta"]
            for item in items
            if item["models"][model_name]["score_delta"] is not None
        ]
        level_changes = sum(
            item["models"][model_name]["level_changed"] is True for item in items
        )
        trend_changes = sum(
            item["models"][model_name]["trend_changed"] is True for item in items
        )
        comparison[model_name] = {
            "annual_average_scores": [
                {
                    "experiment_id": report["experiment_id"],
                    "year": report["year"],
                    "average_score": _average_score(report, model_name),
                }
                for report in reports
            ],
            "rankings": rankings,
            "score_delta": {
                "from_experiment_id": older["experiment_id"],
                "to_experiment_id": newer["experiment_id"],
                "available_count": len(deltas),
                "average": _round(mean(deltas)) if deltas else None,
                "median": _round(median(deltas)) if deltas else None,
                "minimum": _round(min(deltas)) if deltas else None,
                "maximum": _round(max(deltas)) if deltas else None,
            },
            "level_change_count": level_changes,
            "trend_change_count": trend_changes,
        }
    return comparison


def _build_quality_summary(
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    windows = []
    for report in reports:
        resource_counts = {name: 0 for name in ("commits", "issues", "pull_requests", "contributors", "releases")}
        window_audit = {
            "out_of_window_close_events": 0,
            "out_of_window_merge_events": 0,
        }
        event_total = 0
        no_responsiveness = 0
        for item in report["items"].values():
            quality = item["data_quality"]
            for resource, count in (quality.get("resource_counts") or {}).items():
                if resource in resource_counts and _number(count) is not None:
                    resource_counts[resource] += int(count)
            for field in window_audit:
                value = _number((quality.get("window_audit") or {}).get(field))
                if value is not None:
                    window_audit[field] += int(value)
            totals = item["metrics"].get("totals") or {}
            event_total += sum(
                int(_number(totals.get(field)) or 0)
                for field in _NUMERIC_TOTAL_FIELDS
            )
            if (
                _number(quality.get("no_responsiveness_sample_period_count"))
                or 0
            ) > 0:
                no_responsiveness += 1
        windows.append(
            {
                "experiment_id": report["experiment_id"],
                "year": report["year"],
                "repository_count": len(report["items"]),
                "eligible_repository_count": len(report["items"]),
                "period_count": 12,
                "event_total": event_total,
                "resource_counts": resource_counts,
                "window_audit": window_audit,
                "repositories_without_responsiveness_samples": no_responsiveness,
            }
        )
    return {
        "windows": windows,
        "paired_repository_count": len(reports[0]["items"]),
        "unpaired_repository_count": 0,
    }


def _average_score(report: Mapping[str, Any], model_name: str) -> float | None:
    scores = [
        score
        for item in report["items"].values()
        if (score := _number(item["models"][model_name].get("overall_score"))) is not None
    ]
    return _round(mean(scores)) if scores else None


def _ranking_key(
    repo: str,
    source_run_id: str,
    summary: Mapping[str, Any],
) -> tuple[bool, float, str, str]:
    score = _number(summary.get("overall_score"))
    return (score is None, -(score or 0.0), repo, str(source_run_id))


def _copy_model_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    return {
        field: _copy_mapping(value.get(field))
        if field in {"component_available_period_count", "component_average_scores"}
        else value.get(field)
        for field in _SUMMARY_MODEL_FIELDS
        if field in value
    }


def _copy_quality(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    return {
        field: _copy_mapping(value.get(field))
        if field in {"window_audit", "resource_counts"}
        else value.get(field)
        for field in _QUALITY_FIELDS
        if field in value
    }


def _copy_mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _read_json(path: Path, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LongitudinalError(f"{label} cannot be read") from exc
    if not isinstance(value, Mapping):
        raise LongitudinalError(f"{label} must be a JSON object")
    return value


def _write_json_atomic(target: Path, value: Mapping[str, Any]) -> None:
    if target.exists():
        raise LongitudinalError("longitudinal report file already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        fd, name = tempfile.mkstemp(
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
        )
        temporary = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, target)
    except OSError as exc:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise LongitudinalError("unable to write longitudinal report") from exc


def _parse_timestamp(value: str) -> datetime:
    if not _TIMESTAMP_PATTERN.match(value):
        raise ValueError("timestamp is invalid")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp timezone is missing")
    return parsed.astimezone(timezone.utc)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _round(value: float) -> float:
    return round(value, 2)


def _is_safe_name(value: Any) -> bool:
    return isinstance(value, str) and bool(_SAFE_NAME_PATTERN.fullmatch(value))


def _window_summary(report: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "experiment_id": report["experiment_id"],
        "year": report["year"],
        **report["window"],
    }


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
