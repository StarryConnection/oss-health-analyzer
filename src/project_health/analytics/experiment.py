"""Audit and compare one fixed multi-repository health experiment."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
from statistics import mean, median
from typing import Any

from .health import HealthError, HealthModelConfig, _read_input
from ..ingestion.batch import BatchConfig, BatchConfigError, load_batch_config


MODEL_NAMES = ("baseline-v1", "calibrated-v1")
RESOURCE_NAMES = ("commits", "issues", "pull_requests", "contributors", "releases")
_REPOSITORY_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$"
)
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_PERIOD_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DEFAULT_EXPERIMENT_CONFIG = (
    Path(__file__).resolve().parents[3] / "config" / "repositories.experiment.json"
)
_METRIC_COUNT_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "release_count",
)


class ExperimentError(RuntimeError):
    """Raised when an experiment input or report cannot be handled."""


def evaluate_experiment(
    pipeline_report: Path,
    output_file: Path,
    raw_root: Path = Path("data/raw"),
    processed_root: Path = Path("data/processed"),
    curated_root: Path = Path("data/curated"),
    experiment_id: str = "health-v1-2025",
    config_file: Path | None = None,
) -> Path:
    """Read existing batch outputs and atomically write an experiment report."""

    if not _SAFE_NAME_PATTERN.fullmatch(experiment_id):
        raise ExperimentError("experiment_id is invalid")

    target = Path(output_file)
    if target.exists():
        raise ExperimentError("experiment report file already exists")

    pipeline = _read_json_object(Path(pipeline_report), "pipeline report")
    batch_id, pipeline_items, pipeline_status = _validate_pipeline_report(pipeline)
    expected_config = _load_experiment_config(config_file)
    batch_directory = _safe_child(Path(raw_root) / "batches", batch_id)
    batch_manifest = _read_json_object(
        batch_directory / "manifest.json",
        "batch manifest",
    )
    if batch_manifest.get("batch_id") != batch_id:
        raise ExperimentError("batch manifest identity is invalid")
    batch_window, configured_window = _validate_batch_manifest(
        batch_manifest,
        expected_config,
    )
    if not _same_repositories(pipeline_items, batch_manifest.get("items")):
        raise ExperimentError("pipeline and batch repositories do not match")

    expected_window = _window_from_config(expected_config)
    window_matches_config = batch_window == expected_window
    report_items = [
        _evaluate_item(
            item,
            raw_root=Path(raw_root),
            processed_root=Path(processed_root),
            curated_root=Path(curated_root),
            expected_window=expected_window,
            window_matches_config=window_matches_config,
        )
        for item in pipeline_items
    ]

    eligible_count = sum(item["eligible"] for item in report_items)
    report = {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "batch_id": batch_id,
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "provisional": True,
        "status": (
            "success"
            if pipeline_status == "success"
            and configured_window
            and window_matches_config
            and eligible_count == len(report_items)
            else "failed"
        ),
        "input_status": pipeline_status,
        "window": _window_document(expected_window, expected_config),
        "repository_count": len(report_items),
        "eligible_repository_count": eligible_count,
        "excluded_repository_count": len(report_items) - eligible_count,
        "items": report_items,
        "comparison": _build_comparison(report_items),
    }
    _write_json_atomic(target, report)
    return target


def _load_experiment_config(config_file: Path | None = None) -> BatchConfig:
    config_path = Path(config_file) if config_file is not None else _DEFAULT_EXPERIMENT_CONFIG
    try:
        return load_batch_config(config_path)
    except (BatchConfigError, OSError, ValueError) as exc:
        raise ExperimentError("experiment configuration is invalid") from exc


def _validate_pipeline_report(
    payload: Mapping[str, Any],
) -> tuple[str, list[Mapping[str, Any]], str]:
    if payload.get("schema_version") != 1:
        raise ExperimentError("pipeline report schema_version must be 1")
    batch_id = payload.get("batch_id")
    if not _is_safe_name(batch_id):
        raise ExperimentError("pipeline report batch_id is invalid")
    status = payload.get("status")
    if status not in {"success", "failed"}:
        raise ExperimentError("pipeline report status is invalid")
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ExperimentError("pipeline report items must be a non-empty list")
    repository_count = payload.get("repository_count")
    if repository_count != len(raw_items):
        raise ExperimentError("pipeline report repository_count is invalid")

    items: list[Mapping[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_items):
        if not isinstance(item, Mapping):
            raise ExperimentError(f"pipeline report item {index} is invalid")
        repo = item.get("repo")
        if not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
            raise ExperimentError(f"pipeline report item {index} repo is invalid")
        if repo.casefold() in seen:
            raise ExperimentError("pipeline report contains duplicate repositories")
        seen.add(repo.casefold())
        source_status = item.get("source_status")
        item_status = item.get("status")
        if source_status not in {"success", "failed"}:
            raise ExperimentError(f"pipeline report item {index} source status is invalid")
        if item_status not in {"success", "partial_failure", "failed"}:
            raise ExperimentError(f"pipeline report item {index} status is invalid")
        run_id = item.get("source_run_id")
        if run_id is not None and not _is_safe_name(run_id):
            raise ExperimentError(f"pipeline report item {index} run id is invalid")
        run_directory = item.get("run_directory")
        if run_directory is not None:
            if not isinstance(run_directory, str) or _unsafe_relative(run_directory):
                raise ExperimentError(f"pipeline report item {index} run directory is invalid")
            if run_id is not None and run_directory.replace("\\", "/") != (
                f"{_repository_slug(repo)}/{run_id}"
            ):
                raise ExperimentError(f"pipeline report item {index} run directory does not match")
        items.append(item)
    return batch_id, items, status


def _validate_batch_manifest(
    payload: Mapping[str, Any],
    expected_config: BatchConfig,
) -> tuple[tuple[date, date], bool]:
    if payload.get("schema_version") != 1:
        raise ExperimentError("batch manifest schema_version must be 1")
    if payload.get("status") not in {"success", "failed"}:
        raise ExperimentError("batch manifest status is invalid")
    request = payload.get("request")
    items = payload.get("items")
    if not isinstance(request, Mapping) or not isinstance(items, list) or not items:
        raise ExperimentError("batch manifest structure is invalid")
    try:
        actual_config = BatchConfig.from_mapping(
            {
                "schema_version": 1,
                "since": request.get("since"),
                "until": request.get("until"),
                "per_page": request.get("per_page"),
                "max_pages": request.get("max_pages"),
                "repositories": [item.get("repo") for item in items if isinstance(item, Mapping)],
            }
        )
    except (BatchConfigError, ValueError) as exc:
        raise ExperimentError("batch manifest request is invalid") from exc
    configured = (
        actual_config.since == expected_config.since
        and actual_config.until == expected_config.until
        and actual_config.per_page == expected_config.per_page
        and actual_config.max_pages == expected_config.max_pages
        and set(actual_config.repositories) == set(expected_config.repositories)
    )
    return _window_from_config(actual_config), configured


def _same_repositories(
    pipeline_items: list[Mapping[str, Any]],
    batch_items: Any,
) -> bool:
    if not isinstance(batch_items, list):
        return False
    pipeline_repos = [item.get("repo") for item in pipeline_items]
    batch_repos = [item.get("repo") for item in batch_items if isinstance(item, Mapping)]
    return pipeline_repos == batch_repos


def _evaluate_item(
    item: Mapping[str, Any],
    *,
    raw_root: Path,
    processed_root: Path,
    curated_root: Path,
    expected_window: tuple[date, date],
    window_matches_config: bool,
) -> dict[str, Any]:
    repo = item["repo"]
    run_id = item.get("source_run_id")
    run_directory = item.get("run_directory")
    result: dict[str, Any] = {
        "repo": repo,
        "source_run_id": run_id,
        "eligible": False,
        "exclusion_reasons": [],
        "data_quality": {
            "raw_status": "unknown",
            "processed_status": "unknown",
            "processing_invalid": 0,
            "processing_duplicates": 0,
            "processing_skipped": 0,
            "window_audit": {
                "out_of_window_close_events": 0,
                "out_of_window_merge_events": 0,
            },
            "period_count": 0,
            "period_start": None,
            "period_end": None,
            "partial_window_periods": [],
            "resource_counts": {},
            "no_responsiveness_sample_period_count": 0,
        },
        "metrics": None,
        "models": {},
        "score_delta": None,
        "warnings": [],
    }

    stage_names = ("processing", "metrics", "baseline-v1", "calibrated-v1")
    stages = item.get("stages")
    if item.get("source_status") != "success":
        result["exclusion_reasons"].append("source_collection_failed")
        return result
    if not isinstance(stages, Mapping):
        result["exclusion_reasons"].append("pipeline_item_failed")
        return result
    failed_stages = [name for name in stage_names if stages.get(name) != "success"]
    if failed_stages:
        result["exclusion_reasons"].extend(
            f"pipeline_stage_failed:{name}" for name in failed_stages
        )
        return result
    storage_only_failure = (
        item.get("status") == "partial_failure"
        and "repository_identity" not in item
        and any(stages.get(name) == "failed" for name in (
            "raw_projection", "processed_projection", "metrics_projection", "mysql_monthly",
        ))
    )
    if item.get("status") != "success" and not storage_only_failure:
        result["exclusion_reasons"].append("pipeline_item_failed")
        return result
    if not isinstance(run_id, str) or not _is_safe_name(run_id):
        result["exclusion_reasons"].append("missing_source_run_id")
        return result
    if not isinstance(run_directory, str) or _unsafe_relative(run_directory):
        result["exclusion_reasons"].append("invalid_run_directory")
        return result

    expected_directory = f"{_repository_slug(repo)}/{run_id}"
    if run_directory.replace("\\", "/") != expected_directory:
        result["exclusion_reasons"].append("run_directory_mismatch")
        return result

    try:
        raw_dir = _safe_child(raw_root, expected_directory)
        processed_dir = _safe_child(processed_root, expected_directory)
        curated_dir = _safe_child(curated_root, expected_directory)
        raw_manifest = _read_json_object(raw_dir / "manifest.json", "raw manifest")
        processed_manifest = _read_json_object(
            processed_dir / "manifest.json", "processed manifest"
        )
    except ExperimentError as exc:
        result["exclusion_reasons"].append(str(exc))
        return result

    quality = result["data_quality"]
    quality["raw_status"] = raw_manifest.get("status", "unknown")
    quality["processed_status"] = processed_manifest.get("status", "unknown")
    if raw_manifest.get("status") != "success":
        result["exclusion_reasons"].append("raw_manifest_failed")
    if processed_manifest.get("status") != "success":
        result["exclusion_reasons"].append("processed_manifest_failed")
    if raw_manifest.get("repo") != repo or processed_manifest.get("repo") != repo:
        result["exclusion_reasons"].append("manifest_identity_mismatch")
    if processed_manifest.get("source_run_id") != run_id:
        result["exclusion_reasons"].append("processed_run_id_mismatch")
    if processed_manifest.get("schema_version") != 1:
        result["exclusion_reasons"].append("processed_manifest_schema_invalid")

    try:
        raw_window = _optional_window(raw_manifest.get("window"))
    except ExperimentError:
        raw_window = None
        result["exclusion_reasons"].append("raw_window_invalid")
    try:
        processed_window = _optional_window(processed_manifest.get("window"))
    except ExperimentError:
        processed_window = None
        result["exclusion_reasons"].append("processed_window_invalid")
    if raw_window is None:
        result["exclusion_reasons"].append("raw_window_unavailable")
    if processed_window is None:
        result["exclusion_reasons"].append("legacy_window_unavailable")
    if raw_window is not None and raw_window != expected_window:
        result["exclusion_reasons"].append("raw_window_mismatch")
    if processed_window is not None and processed_window != expected_window:
        result["exclusion_reasons"].append("processed_window_mismatch")
    if raw_window is not None and processed_window is not None and raw_window != processed_window:
        result["exclusion_reasons"].append("manifest_window_mismatch")
    if not window_matches_config:
        result["exclusion_reasons"].append("experiment_configuration_mismatch")

    try:
        _read_processed_statistics(processed_manifest, quality, result["warnings"])
        audit_window = processed_window or raw_window
        if audit_window is not None:
            quality["window_audit"] = _audit_window_events(processed_dir, audit_window)
        summary, rows = _read_input(curated_dir)
        quality["partial_window_periods"] = _validate_metrics_window(
            summary, rows, expected_window
        )
        quality["period_count"] = len(rows)
        quality["period_start"] = summary.get("period_start")
        quality["period_end"] = summary.get("period_end")
        quality["no_responsiveness_sample_period_count"] = sum(
            1
            for row in rows
            if row["issue_closed_duration_sample_count"] == 0
            and row["pr_merged_duration_sample_count"] == 0
        )
        result["metrics"] = {
            "period_start": summary.get("period_start"),
            "period_end": summary.get("period_end"),
            "period_count": summary.get("period_count"),
            "totals": dict(summary["totals"]),
            "snapshot": dict(summary["snapshot"]),
        }
        baseline = _read_health_summary(
            curated_dir / "health.json", repo, run_id, "baseline-v1", rows
        )
        calibrated = _read_health_summary(
            curated_dir / "health-calibrated.json",
            repo,
            run_id,
            "calibrated-v1",
            rows,
        )
        result["models"] = {
            "baseline-v1": baseline,
            "calibrated-v1": calibrated,
        }
    except (ExperimentError, HealthError, OSError, KeyError, TypeError, ValueError):
        result["exclusion_reasons"].append("invalid_experiment_inputs")

    if quality["period_count"] == 0:
        result["exclusion_reasons"].append("no_event_months")
    elif quality["period_count"] < 6:
        result["exclusion_reasons"].append("period_count_below_minimum")
    result["exclusion_reasons"] = list(dict.fromkeys(result["exclusion_reasons"]))
    if not result["exclusion_reasons"] and len(result["models"]) == 2:
        result["eligible"] = True
        baseline_score = result["models"]["baseline-v1"]["overall_score"]
        calibrated_score = result["models"]["calibrated-v1"]["overall_score"]
        if baseline_score is not None and calibrated_score is not None:
            result["score_delta"] = _round_number(calibrated_score - baseline_score)
    return result


def _read_processed_statistics(
    manifest: Mapping[str, Any],
    quality: dict[str, Any],
    warnings: list[str],
) -> None:
    resources = manifest.get("resources")
    if not isinstance(resources, Mapping):
        raise ExperimentError("processed_resources_invalid")
    for resource in RESOURCE_NAMES:
        stats = resources.get(resource)
        if not isinstance(stats, Mapping) or stats.get("status") != "success":
            raise ExperimentError("processed_resource_failed")
        for field in ("invalid", "duplicates", "skipped"):
            value = stats.get(field, 0)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ExperimentError("processed_statistics_invalid")
            quality[
                {
                    "invalid": "processing_invalid",
                    "duplicates": "processing_duplicates",
                    "skipped": "processing_skipped",
                }[field]
            ] += value
        written = stats.get("written", 0)
        if isinstance(written, bool) or not isinstance(written, int) or written < 0:
            raise ExperimentError("processed_statistics_invalid")
        quality["resource_counts"][resource] = written
        if written == 0:
            warnings.append(f"empty_resource:{resource}")
    if quality["processing_duplicates"]:
        warnings.append("duplicate_records_present")
    if quality["processing_skipped"]:
        warnings.append("records_skipped_during_processing")
    snapshot_count = quality["resource_counts"].get("contributors", 0)
    if snapshot_count <= 1:
        warnings.append("small_contributor_snapshot")


def _audit_window_events(
    processed_dir: Path,
    window: tuple[date, date],
) -> dict[str, int]:
    start, end = _date_window_datetimes(window)
    close_events = 0
    merge_events = 0
    for filename, fields in (
        ("issues.jsonl", ("closed_at",)),
        ("pull_requests.jsonl", ("closed_at", "merged_at")),
    ):
        path = processed_dir / filename
        try:
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    try:
                        record = json.loads(line)
                    except (json.JSONDecodeError, TypeError) as exc:
                        raise ExperimentError("processed_record_invalid") from exc
                    if not isinstance(record, Mapping):
                        raise ExperimentError("processed_record_invalid")
                    for field in fields:
                        value = record.get(field)
                        if value is None:
                            continue
                        timestamp = _parse_timestamp(value)
                        if not start <= timestamp < end:
                            if field == "merged_at":
                                merge_events += 1
                            else:
                                close_events += 1
        except (OSError, UnicodeDecodeError) as exc:
            raise ExperimentError("processed_resource_unreadable") from exc
    return {
        "out_of_window_close_events": close_events,
        "out_of_window_merge_events": merge_events,
    }


def _validate_metrics_window(
    summary: Mapping[str, Any],
    rows: list[Mapping[str, Any]],
    window: tuple[date, date],
) -> list[str]:
    if len(rows) != summary.get("period_count"):
        raise ExperimentError("metrics_period_count_invalid")
    start, end = _date_window_datetimes(window)
    if not rows:
        if summary.get("period_start") is not None or summary.get("period_end") is not None:
            raise ExperimentError("metrics_empty_summary_range_invalid")
        return []

    summary_start = _parse_timestamp(summary.get("period_start"))
    summary_end = _parse_timestamp(summary.get("period_end"))
    first_start = _parse_timestamp(rows[0].get("period_start"))
    last_end = _parse_timestamp(rows[-1].get("period_end"))
    if summary_start != first_start or summary_end != last_end:
        raise ExperimentError("metrics_summary_range_mismatch")

    partial_periods: list[str] = []
    previous_end: datetime | None = None
    for row in rows:
        period_start = _parse_timestamp(row.get("period_start"))
        period_end = _parse_timestamp(row.get("period_end"))
        period = row.get("period")
        if not isinstance(period, str) or not _PERIOD_PATTERN.fullmatch(period):
            raise ExperimentError("metrics_period_invalid")
        year, month = (int(part) for part in period.split("-"))
        expected_start = datetime(year, month, 1, tzinfo=timezone.utc)
        next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
        expected_end = datetime(next_year, next_month, 1, tzinfo=timezone.utc)
        if period_start != expected_start or period_end != expected_end:
            raise ExperimentError("metrics_month_bucket_invalid")
        if previous_end is not None and period_start != previous_end:
            raise ExperimentError("metrics_month_buckets_not_contiguous")
        previous_end = period_end
        if period_start >= end or period_end <= start:
            raise ExperimentError("metrics_period_outside_window")
        if period_start < start or period_end > end:
            partial_periods.append(period)
    return partial_periods


def _read_health_summary(
    path: Path,
    repo: str,
    run_id: str,
    model_name: str,
    metric_rows: list[Mapping[str, Any]],
) -> dict[str, Any]:
    document = _read_json_object(path, f"{model_name} health")
    if document.get("schema_version") != 1:
        raise ExperimentError("health_schema_invalid")
    if document.get("repo") != repo or document.get("source_run_id") != run_id:
        raise ExperimentError("health_identity_mismatch")
    model = document.get("model")
    if not isinstance(model, Mapping) or model.get("name") != model_name:
        raise ExperimentError("health_model_mismatch")
    try:
        config = HealthModelConfig.from_mapping(
            model_name,
            model,
            allow_legacy_active_cap=True,
        )
    except HealthError as exc:
        raise ExperimentError("health_model_config_invalid") from exc
    periods = document.get("periods")
    if not isinstance(periods, list) or len(periods) != document.get("period_count"):
        raise ExperimentError("health_periods_invalid")
    metric_periods = [row.get("period") for row in metric_rows]
    health_periods: list[str] = []
    component_values = {name: [] for name in config.component_weights}
    for period in periods:
        if not isinstance(period, Mapping):
            raise ExperimentError("health_period_invalid")
        period_name = period.get("period")
        if not isinstance(period_name, str) or not _PERIOD_PATTERN.fullmatch(period_name):
            raise ExperimentError("health_period_invalid")
        health_periods.append(period_name)
        score = _optional_score(period.get("score"))
        if score is not None and not 0 <= score <= 100:
            raise ExperimentError("health_score_out_of_range")
        components = period.get("components")
        if not isinstance(components, Mapping):
            raise ExperimentError("health_components_invalid")
        for name in component_values:
            value = components.get(name)
            if value is not None:
                number = _optional_score(value)
                if number is None or not 0 <= number <= 100:
                    raise ExperimentError("health_component_out_of_range")
                component_values[name].append(number)
    if health_periods != metric_periods:
        raise ExperimentError("health_metrics_periods_mismatch")
    period_count = document.get("period_count")
    scored_count = document.get("scored_period_count")
    if not _non_negative_int(period_count) or not _non_negative_int(scored_count):
        raise ExperimentError("health_period_counts_invalid")
    summary: dict[str, Any] = {
        "overall_score": _optional_score(document.get("overall_score")),
        "overall_level": document.get("overall_level"),
        "latest_score": _optional_score(document.get("latest_score")),
        "latest_period": document.get("latest_period"),
        "period_count": period_count,
        "scored_period_count": scored_count,
        "trend": _health_trend(document.get("trend")),
        "component_available_period_count": {
            name: len(values) for name, values in component_values.items()
        },
        "component_average_scores": {
            name: (_round_number(mean(values)) if values else None)
            for name, values in component_values.items()
        },
    }
    if not isinstance(summary["overall_level"], str):
        raise ExperimentError("health_level_invalid")
    return summary


def _health_trend(value: Any) -> str:
    if not isinstance(value, Mapping) or not isinstance(value.get("direction"), str):
        raise ExperimentError("health_trend_invalid")
    return value["direction"]


def _build_comparison(items: list[Mapping[str, Any]]) -> dict[str, Any]:
    model_results: list[dict[str, Any]] = []
    for model_name in MODEL_NAMES:
        ranking = []
        for item in items:
            if not item.get("eligible"):
                continue
            model = item.get("models", {}).get(model_name)
            if not isinstance(model, Mapping):
                continue
            ranking.append(
                {
                    "repo": item["repo"],
                    "source_run_id": item["source_run_id"],
                    "overall_score": model["overall_score"],
                    "overall_level": model["overall_level"],
                    "latest_score": model["latest_score"],
                    "latest_period": model["latest_period"],
                    "period_count": model["period_count"],
                    "scored_period_count": model["scored_period_count"],
                    "trend": model["trend"],
                }
            )
        ranking.sort(key=_ranking_key)
        model_results.append(
            {
                "name": model_name,
                "available_count": len(ranking),
                "ranking": ranking,
            }
        )

    deltas = []
    for item in items:
        baseline = item.get("models", {}).get("baseline-v1")
        calibrated = item.get("models", {}).get("calibrated-v1")
        baseline_score = baseline.get("overall_score") if isinstance(baseline, Mapping) else None
        calibrated_score = calibrated.get("overall_score") if isinstance(calibrated, Mapping) else None
        delta = (
            _round_number(calibrated_score - baseline_score)
            if baseline_score is not None and calibrated_score is not None
            else None
        )
        deltas.append(
            {
                "repo": item["repo"],
                "source_run_id": item.get("source_run_id"),
                "baseline_score": baseline_score,
                "calibrated_score": calibrated_score,
                "delta": delta,
            }
        )
    values = [item["delta"] for item in deltas if item["delta"] is not None]
    level_changes = 0
    trend_changes = 0
    for item in items:
        baseline = item.get("models", {}).get("baseline-v1")
        calibrated = item.get("models", {}).get("calibrated-v1")
        if not isinstance(baseline, Mapping) or not isinstance(calibrated, Mapping):
            continue
        level_changes += baseline["overall_level"] != calibrated["overall_level"]
        trend_changes += baseline["trend"] != calibrated["trend"]
    coverage = _build_coverage(items)
    return {
        "models": model_results,
        "score_deltas": deltas,
        "delta_summary": _delta_summary(deltas, level_changes, trend_changes),
        "coverage": coverage,
    }


def _build_coverage(items: list[Mapping[str, Any]]) -> dict[str, Any]:
    repository_periods = []
    total_events = 0
    resource_counts: dict[str, int] = {name: 0 for name in RESOURCE_NAMES}
    empty_resources = 0
    total_resources = 0
    no_response_periods = 0
    for item in items:
        if not item.get("eligible"):
            continue
        quality = item["data_quality"]
        metrics = item["metrics"]
        totals = metrics["totals"]
        repository_periods.append(
            {
                "repo": item["repo"],
                "source_run_id": item["source_run_id"],
                "period_count": quality["period_count"],
            }
        )
        total_events += sum(int(totals.get(field, 0)) for field in _METRIC_COUNT_FIELDS)
        for resource, count in quality["resource_counts"].items():
            resource_counts[resource] += count
            total_resources += 1
            empty_resources += count == 0
        no_response_periods += quality["no_responsiveness_sample_period_count"]
    return {
        "repository_periods": repository_periods,
        "total_event_count": total_events,
        "resource_record_counts": resource_counts,
        "empty_resource_ratio": (
            _round_number(empty_resources / total_resources, 4)
            if total_resources
            else None
        ),
        "no_responsiveness_sample_period_count": no_response_periods,
    }


def _delta_summary(
    deltas: list[Mapping[str, Any]],
    level_changes: int,
    trend_changes: int,
) -> dict[str, Any]:
    values = [float(item["delta"]) for item in deltas if item["delta"] is not None]
    if not values:
        return {
            "available_count": 0,
            "average": None,
            "median": None,
            "minimum": None,
            "maximum": None,
            "minimum_repository": None,
            "maximum_repository": None,
            "level_changed_count": level_changes,
            "trend_changed_count": trend_changes,
        }
    available = [item for item in deltas if item["delta"] is not None]
    minimum = min(available, key=lambda item: (item["delta"], item["repo"]))
    maximum = max(available, key=lambda item: (item["delta"], item["repo"]))
    return {
        "available_count": len(values),
        "average": _round_number(mean(values)),
        "median": _round_number(median(values)),
        "minimum": _round_number(min(values)),
        "maximum": _round_number(max(values)),
        "minimum_repository": {
            "repo": minimum["repo"],
            "source_run_id": minimum["source_run_id"],
            "delta": minimum["delta"],
        },
        "maximum_repository": {
            "repo": maximum["repo"],
            "source_run_id": maximum["source_run_id"],
            "delta": maximum["delta"],
        },
        "level_changed_count": level_changes,
        "trend_changed_count": trend_changes,
    }


def _ranking_key(item: Mapping[str, Any]) -> tuple[bool, float, str, str]:
    score = item["overall_score"]
    return (
        score is None,
        0.0 if score is None else -float(score),
        item["repo"],
        item["source_run_id"],
    )


def _read_json_object(path: Path, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ExperimentError(f"{label}_unavailable") from exc
    if not isinstance(value, Mapping):
        raise ExperimentError(f"{label}_invalid")
    return value


def _safe_child(root: Path, relative: str) -> Path:
    normalized = relative.replace("\\", "/")
    if _unsafe_relative(normalized):
        raise ExperimentError("unsafe_relative_path")
    root_path = root.resolve()
    candidate = (root_path / Path(normalized)).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as exc:
        raise ExperimentError("unsafe_relative_path") from exc
    return candidate


def _unsafe_relative(value: str) -> bool:
    path = Path(value)
    return (
        path.is_absolute()
        or value.startswith("/")
        or ":" in value.split("/", 1)[0]
        or ".." in path.parts
    )


def _optional_window(value: Any) -> tuple[date, date] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ExperimentError("window_invalid")
    try:
        start = _parse_timestamp(value.get("start"))
        end = _parse_timestamp(value.get("end_exclusive"))
    except (ExperimentError, TypeError, ValueError) as exc:
        raise ExperimentError("window_invalid") from exc
    if start >= end:
        raise ExperimentError("window_invalid")
    return start.date(), end.date()


def _window_from_config(config: BatchConfig) -> tuple[date, date]:
    return config.since, config.until + timedelta(days=1)


def _window_document(
    window: tuple[date, date],
    config: BatchConfig,
) -> dict[str, str]:
    start, end = _date_window_datetimes(window)
    return {
        "since": config.since.isoformat(),
        "until": config.until.isoformat(),
        "start": _format_timestamp(start),
        "end_exclusive": _format_timestamp(end),
    }


def _date_window_datetimes(window: tuple[date, date]) -> tuple[datetime, datetime]:
    return (
        datetime.combine(window[0], datetime.min.time(), tzinfo=timezone.utc),
        datetime.combine(window[1], datetime.min.time(), tzinfo=timezone.utc),
    )


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ExperimentError("timestamp_invalid")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ExperimentError("timestamp_invalid") from exc
    if parsed.tzinfo is None:
        raise ExperimentError("timestamp_invalid")
    return parsed.astimezone(timezone.utc)


def _optional_score(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExperimentError("score_invalid")
    number = float(value)
    if not math.isfinite(number):
        raise ExperimentError("score_invalid")
    return _round_number(number)


def _non_negative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_safe_name(value: Any) -> bool:
    return isinstance(value, str) and _SAFE_NAME_PATTERN.fullmatch(value) is not None


def _repository_slug(repo: str) -> str:
    owner, repository = repo.split("/", maxsplit=1)
    return f"{owner}__{repository}"


def _round_number(value: float, digits: int = 2) -> float:
    return round(float(value), digits)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(target: Path, value: Mapping[str, Any]) -> None:
    if target.exists():
        raise ExperimentError("experiment report file already exists")
    partial = target.with_suffix(f"{target.suffix}.partial")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with partial.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        partial.replace(target)
    except OSError as exc:
        partial.unlink(missing_ok=True)
        raise ExperimentError("unable to write experiment report") from exc
