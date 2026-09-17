"""Export reproducible, privacy-safe materials for thesis experiments."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any


MODEL_NAMES = ("baseline-v1", "calibrated-v1")
HEALTH_LEVELS = ("healthy", "stable", "warning", "risk", "unknown")
EXPECTED_REPOSITORY_COUNT = 5
EXPECTED_PERIOD_COUNT = 12
EXPECTED_SAMPLE_COUNT = 60

_REPOSITORY_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$"
)
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_PERIOD_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_METRIC_INTEGER_FIELDS = (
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
_METRIC_NUMBER_FIELDS = (
    "pr_merge_rate",
    "issue_closed_median_days",
    "pr_merged_median_days",
)
_METRIC_EXPORT_FIELDS = (
    "repo",
    "source_run_id",
    "period",
    "period_start",
    "period_end",
    *_METRIC_INTEGER_FIELDS,
    *_METRIC_NUMBER_FIELDS,
    "baseline_score",
    "baseline_level",
    "calibrated_score",
    "calibrated_level",
)
_REPOSITORY_EXPORT_FIELDS = (
    "baseline_rank",
    "calibrated_rank",
    "repo",
    "source_run_id",
    "period_count",
    "baseline_score",
    "baseline_level",
    "baseline_latest_score",
    "baseline_latest_period",
    "baseline_trend",
    "calibrated_score",
    "calibrated_level",
    "calibrated_latest_score",
    "calibrated_latest_period",
    "calibrated_trend",
    "score_delta",
    "level_changed",
    "trend_changed",
)
_QUALITY_EXPORT_FIELDS = (
    "repo",
    "source_run_id",
    "raw_status",
    "processed_status",
    "processing_invalid",
    "processing_duplicates",
    "processing_skipped",
    "out_of_window_close_events",
    "out_of_window_merge_events",
    "period_count",
    "period_start",
    "period_end",
    "commit_records",
    "issue_records",
    "pull_request_records",
    "contributor_records",
    "release_records",
    "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
    "no_responsiveness_sample_period_count",
    "warnings",
)


class ThesisExportError(RuntimeError):
    """Raised when a thesis material package cannot be exported safely."""


def export_thesis_package(
    experiment_report: Path,
    annotation_report: Path,
    output_dir: Path,
    curated_root: Path = Path("data/curated"),
) -> Path:
    """Validate local experiment inputs and atomically export a material package."""

    target = Path(output_dir)
    if target.exists():
        raise ThesisExportError("output directory already exists")

    experiment = _read_json_object(Path(experiment_report), "experiment report")
    experiment_context = _validate_experiment(experiment)
    annotation = _read_json_object(Path(annotation_report), "annotation report")
    annotation_context = _validate_annotation(annotation, experiment_context)

    repository_data = _read_curated_data(
        Path(curated_root),
        experiment_context,
        annotation_context["items"],
    )
    repository_rows = _build_repository_rows(repository_data)
    monthly_rows = _build_monthly_rows(repository_data)
    quality_rows = _build_quality_rows(repository_data)
    model_evaluation = _build_model_evaluation(annotation, experiment_context)

    manifest = _build_manifest(
        experiment,
        experiment_report=Path(experiment_report),
        annotation_report=Path(annotation_report),
        repository_data=repository_data,
        output_files=(
            "manifest.json",
            "report.md",
            "repository_comparison.csv",
            "monthly_metrics.csv",
            "data_quality.csv",
            "model_evaluation.json",
        ),
    )
    markdown = _build_markdown(
        experiment,
        annotation,
        repository_rows,
        quality_rows,
    )
    documents: dict[str, Any] = {
        "manifest.json": ("json", manifest),
        "report.md": ("text", markdown),
        "repository_comparison.csv": (
            "csv",
            (_REPOSITORY_EXPORT_FIELDS, repository_rows),
        ),
        "monthly_metrics.csv": ("csv", (_METRIC_EXPORT_FIELDS, monthly_rows)),
        "data_quality.csv": ("csv", (_QUALITY_EXPORT_FIELDS, quality_rows)),
        "model_evaluation.json": ("json", model_evaluation),
    }
    _write_package_atomic(target, documents)
    return target


def _validate_experiment(payload: Mapping[str, Any]) -> dict[str, Any]:
    if payload.get("schema_version") != 1:
        raise ThesisExportError("experiment report schema is invalid")
    if payload.get("status") != "success":
        raise ThesisExportError("experiment report must be successful")

    experiment_id = _safe_name(payload.get("experiment_id"))
    batch_id = _safe_name(payload.get("batch_id"))
    if experiment_id is None or batch_id is None:
        raise ThesisExportError("experiment identity is invalid")

    window = payload.get("window")
    if not isinstance(window, Mapping):
        raise ThesisExportError("experiment window is invalid")
    for field in ("since", "until", "start", "end_exclusive"):
        if not isinstance(window.get(field), str) or not window[field].strip():
            raise ThesisExportError("experiment window is invalid")
    start = _parse_timestamp(window["start"])
    end = _parse_timestamp(window["end_exclusive"])
    if start >= end:
        raise ThesisExportError("experiment window is invalid")

    items = payload.get("items")
    if not isinstance(items, list) or len(items) != EXPECTED_REPOSITORY_COUNT:
        raise ThesisExportError("experiment repository cohort is invalid")
    if payload.get("repository_count") != len(items):
        raise ThesisExportError("experiment repository count is invalid")
    if payload.get("eligible_repository_count") != len(items):
        raise ThesisExportError("experiment eligible count is invalid")
    if payload.get("excluded_repository_count") != 0:
        raise ThesisExportError("experiment contains excluded repositories")

    repositories: list[dict[str, Any]] = []
    seen_repositories: set[str] = set()
    for item in items:
        if not isinstance(item, Mapping) or item.get("eligible") is not True:
            raise ThesisExportError("experiment repository item is not eligible")
        repo = item.get("repo")
        run_id = item.get("source_run_id")
        if (
            not isinstance(repo, str)
            or _REPOSITORY_PATTERN.fullmatch(repo) is None
            or repo in seen_repositories
            or _safe_name(run_id) is None
        ):
            raise ThesisExportError("experiment repository identity is invalid")
        seen_repositories.add(repo)

        metrics = item.get("metrics")
        models = item.get("models")
        if not isinstance(metrics, Mapping) or not isinstance(models, Mapping):
            raise ThesisExportError("experiment repository summary is invalid")
        if metrics.get("period_count") != EXPECTED_PERIOD_COUNT:
            raise ThesisExportError("experiment repository period count is invalid")
        for model_name in MODEL_NAMES:
            model = models.get(model_name)
            if not isinstance(model, Mapping):
                raise ThesisExportError("experiment model summary is invalid")
            _validate_model_summary(model)
        repositories.append(
            {
                "repo": repo,
                "source_run_id": run_id,
                "experiment_item": item,
            }
        )

    if len(seen_repositories) != EXPECTED_REPOSITORY_COUNT:
        raise ThesisExportError("experiment repository cohort is invalid")
    return {
        "experiment_id": experiment_id,
        "batch_id": batch_id,
        "window": {
            key: window[key]
            for key in ("since", "until", "start", "end_exclusive")
        },
        "repositories": repositories,
    }


def _validate_model_summary(model: Mapping[str, Any]) -> None:
    for field in ("period_count", "scored_period_count"):
        value = model.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ThesisExportError("experiment model period count is invalid")
    for field in ("overall_score", "latest_score"):
        value = model.get(field)
        if value is None:
            continue
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or not 0 <= float(value) <= 100
        ):
            raise ThesisExportError("experiment model score is invalid")
    for field in ("overall_level", "trend"):
        if not isinstance(model.get(field), str):
            raise ThesisExportError("experiment model label is invalid")
    if model["overall_level"] not in HEALTH_LEVELS:
        raise ThesisExportError("experiment model level is invalid")
    if model["trend"] not in {"up", "stable", "down", "unknown"}:
        raise ThesisExportError("experiment model trend is invalid")


def _validate_annotation(
    payload: Mapping[str, Any],
    experiment: Mapping[str, Any],
) -> dict[str, Any]:
    if payload.get("schema_version") != 1:
        raise ThesisExportError("annotation report schema is invalid")
    if payload.get("status") != "success":
        raise ThesisExportError("annotation report must be successful")
    if payload.get("usable_for_calibration") is not True:
        raise ThesisExportError("annotation report is not ready")
    if payload.get("experiment_id") != experiment["experiment_id"]:
        raise ThesisExportError("annotation experiment identity mismatch")
    if payload.get("batch_id") != experiment["batch_id"]:
        raise ThesisExportError("annotation batch identity mismatch")

    cohort = payload.get("cohort")
    if not isinstance(cohort, Mapping):
        raise ThesisExportError("annotation cohort is invalid")
    if (
        cohort.get("repository_count") != EXPECTED_REPOSITORY_COUNT
        or cohort.get("period_count") != EXPECTED_PERIOD_COUNT
        or cohort.get("expected_sample_count") != EXPECTED_SAMPLE_COUNT
    ):
        raise ThesisExportError("annotation cohort size is invalid")

    expected_samples = {
        (repository["repo"], f"2025-{month:02d}")
        for repository in experiment["repositories"]
        for month in range(1, EXPECTED_PERIOD_COUNT + 1)
    }
    items = payload.get("items")
    if not isinstance(items, list) or len(items) != EXPECTED_SAMPLE_COUNT:
        raise ThesisExportError("annotation samples are invalid")
    item_map: dict[tuple[str, str], Mapping[str, Any]] = {}
    for item in items:
        if not isinstance(item, Mapping):
            raise ThesisExportError("annotation sample is invalid")
        key = (item.get("repo"), item.get("period"))
        if key not in expected_samples or key in item_map:
            raise ThesisExportError("annotation sample identity is invalid")
        consensus = item.get("consensus_level")
        if consensus not in HEALTH_LEVELS or consensus == "unknown":
            raise ThesisExportError("annotation consensus is not complete")
        for model_name in MODEL_NAMES:
            level_key = model_name.replace("-v1", "_level")
            if item.get(level_key) not in HEALTH_LEVELS:
                raise ThesisExportError("annotation model level is invalid")
        item_map[key] = item
    if set(item_map) != expected_samples:
        raise ThesisExportError("annotation samples do not cover the cohort")

    models = payload.get("models")
    if not isinstance(models, Mapping):
        raise ThesisExportError("annotation model results are invalid")
    for model_name in MODEL_NAMES:
        model = models.get(model_name)
        if not isinstance(model, Mapping):
            raise ThesisExportError("annotation model result is invalid")
        _validate_annotation_model(model)
    for field in ("readiness", "coverage", "agreement", "comparison"):
        if not isinstance(payload.get(field), Mapping):
            raise ThesisExportError("annotation aggregate is invalid")

    return {"items": item_map}


def _validate_annotation_model(model: Mapping[str, Any]) -> None:
    for field in (
        "sample_count",
        "human_label_count",
        "unscored_prediction_count",
    ):
        value = model.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ThesisExportError("annotation model count is invalid")
    for field in ("accuracy", "macro_f1"):
        value = model.get(field)
        if value is None:
            continue
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or not 0 <= float(value) <= 1
        ):
            raise ThesisExportError("annotation model metric is invalid")
    if not isinstance(model.get("per_class"), Mapping):
        raise ThesisExportError("annotation per-class metrics are invalid")
    if not isinstance(model.get("confusion_matrix"), Mapping):
        raise ThesisExportError("annotation confusion matrix is invalid")


def _read_curated_data(
    curated_root: Path,
    experiment: Mapping[str, Any],
    annotation_items: Mapping[tuple[str, str], Mapping[str, Any]],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    expected_periods = [f"2025-{month:02d}" for month in range(1, 13)]
    for repository in experiment["repositories"]:
        repo = repository["repo"]
        run_id = repository["source_run_id"]
        run_dir = curated_root / _repository_slug(repo) / run_id
        summary = _read_json_object(run_dir / "summary.json", "curated summary")
        _validate_curated_summary(summary, repo, run_id, repository["experiment_item"])
        metrics = _read_metric_rows(
            run_dir / "metrics.jsonl",
            repo,
            run_id,
            expected_periods,
        )
        health = {
            model_name: _read_health(
                run_dir / filename,
                repo,
                run_id,
                model_name,
                expected_periods,
            )
            for model_name, filename in (
                ("baseline-v1", "health.json"),
                ("calibrated-v1", "health-calibrated.json"),
            )
        }
        for period in expected_periods:
            annotation = annotation_items[(repo, period)]
            for model_name in MODEL_NAMES:
                expected_level = annotation[
                    model_name.replace("-v1", "_level")
                ]
                if health[model_name]["periods"][period]["level"] != expected_level:
                    raise ThesisExportError("curated and annotation levels mismatch")
        result.append(
            {
                "repo": repo,
                "source_run_id": run_id,
                "experiment_item": repository["experiment_item"],
                "summary": summary,
                "metrics": metrics,
                "health": health,
            }
        )
    return result


def _validate_curated_summary(
    summary: Mapping[str, Any],
    repo: str,
    run_id: str,
    experiment_item: Mapping[str, Any],
) -> None:
    if summary.get("schema_version") != 1:
        raise ThesisExportError("curated summary schema is invalid")
    if summary.get("repo") != repo or summary.get("source_run_id") != run_id:
        raise ThesisExportError("curated summary identity mismatch")
    if summary.get("granularity") != "month":
        raise ThesisExportError("curated summary granularity is invalid")
    if summary.get("period_count") != EXPECTED_PERIOD_COUNT:
        raise ThesisExportError("curated summary period count is invalid")
    experiment_metrics = experiment_item.get("metrics")
    if isinstance(experiment_metrics, Mapping):
        for field in ("period_start", "period_end"):
            if summary.get(field) != experiment_metrics.get(field):
                raise ThesisExportError("curated summary window mismatch")


def _read_metric_rows(
    path: Path,
    repo: str,
    run_id: str,
    expected_periods: list[str],
) -> list[dict[str, Any]]:
    if not path.is_file():
        raise ThesisExportError("curated metrics are unavailable")
    rows: list[dict[str, Any]] = []
    try:
        handle = path.open("r", encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ThesisExportError("curated metrics are unavailable") from exc
    try:
        with handle:
            for line in handle:
                if not line.strip():
                    raise ThesisExportError("curated metrics contain an empty line")
                try:
                    row = json.loads(line)
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ThesisExportError("curated metrics are invalid") from exc
                if not isinstance(row, dict):
                    raise ThesisExportError("curated metric row is invalid")
                _validate_metric_row(row, repo, run_id)
                rows.append(row)
    except OSError as exc:
        raise ThesisExportError("curated metrics are unavailable") from exc
    if [row["period"] for row in rows] != expected_periods:
        raise ThesisExportError("curated metric periods are invalid")
    return rows


def _validate_metric_row(row: Mapping[str, Any], repo: str, run_id: str) -> None:
    if (
        row.get("schema_version") != 1
        or row.get("repo") != repo
        or row.get("source_run_id") != run_id
        or not isinstance(row.get("period"), str)
        or _PERIOD_PATTERN.fullmatch(row["period"]) is None
        or not isinstance(row.get("period_start"), str)
        or not isinstance(row.get("period_end"), str)
    ):
        raise ThesisExportError("curated metric identity is invalid")
    _parse_timestamp(row["period_start"])
    _parse_timestamp(row["period_end"])
    for field in _METRIC_INTEGER_FIELDS:
        value = row.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ThesisExportError("curated metric integer is invalid")
    for field in _METRIC_NUMBER_FIELDS:
        value = row.get(field)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ThesisExportError("curated metric number is invalid")
        if not math.isfinite(float(value)) or value < 0:
            raise ThesisExportError("curated metric number is invalid")
        if field == "pr_merge_rate" and value > 1:
            raise ThesisExportError("curated merge rate is invalid")


def _read_health(
    path: Path,
    repo: str,
    run_id: str,
    model_name: str,
    expected_periods: list[str],
) -> dict[str, Any]:
    document = _read_json_object(path, f"{model_name} health")
    if (
        document.get("schema_version") != 1
        or document.get("repo") != repo
        or document.get("source_run_id") != run_id
    ):
        raise ThesisExportError("health identity is invalid")
    model = document.get("model")
    if not isinstance(model, Mapping) or model.get("name") != model_name:
        raise ThesisExportError("health model identity is invalid")
    periods = document.get("periods")
    if not isinstance(periods, list) or len(periods) != len(expected_periods):
        raise ThesisExportError("health periods are invalid")
    period_map: dict[str, dict[str, Any]] = {}
    for period in periods:
        if not isinstance(period, Mapping):
            raise ThesisExportError("health period is invalid")
        name = period.get("period")
        level = period.get("level")
        score = period.get("score")
        if (
            not isinstance(name, str)
            or name not in expected_periods
            or name in period_map
            or level not in HEALTH_LEVELS
        ):
            raise ThesisExportError("health period identity is invalid")
        if score is not None and (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(float(score))
            or not 0 <= float(score) <= 100
        ):
            raise ThesisExportError("health score is invalid")
        components = period.get("components")
        if not isinstance(components, Mapping):
            raise ThesisExportError("health components are invalid")
        period_map[name] = dict(period)
    if set(period_map) != set(expected_periods):
        raise ThesisExportError("health periods do not cover the window")
    return {
        "document": document,
        "periods": period_map,
    }


def _build_repository_rows(
    repository_data: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    ranking: dict[str, dict[tuple[str, str], int]] = {}
    for model_name in MODEL_NAMES:
        ordered = sorted(
            repository_data,
            key=lambda item: _ranking_key(
                item["experiment_item"]["models"][model_name],
                item["repo"],
                item["source_run_id"],
            ),
        )
        ranking[model_name] = {
            _repository_key(item): index
            for index, item in enumerate(ordered, start=1)
        }

    rows: list[dict[str, Any]] = []
    for item in sorted(
        repository_data,
        key=lambda value: (value["repo"], value["source_run_id"]),
    ):
        baseline = item["experiment_item"]["models"]["baseline-v1"]
        calibrated = item["experiment_item"]["models"]["calibrated-v1"]
        baseline_score = baseline.get("overall_score")
        calibrated_score = calibrated.get("overall_score")
        rows.append(
            {
                "baseline_rank": ranking["baseline-v1"][_repository_key(item)],
                "calibrated_rank": ranking["calibrated-v1"][_repository_key(item)],
                "repo": item["repo"],
                "source_run_id": item["source_run_id"],
                "period_count": baseline.get("period_count"),
                "baseline_score": baseline_score,
                "baseline_level": baseline.get("overall_level"),
                "baseline_latest_score": baseline.get("latest_score"),
                "baseline_latest_period": baseline.get("latest_period"),
                "baseline_trend": baseline.get("trend"),
                "calibrated_score": calibrated_score,
                "calibrated_level": calibrated.get("overall_level"),
                "calibrated_latest_score": calibrated.get("latest_score"),
                "calibrated_latest_period": calibrated.get("latest_period"),
                "calibrated_trend": calibrated.get("trend"),
                "score_delta": (
                    round(float(calibrated_score) - float(baseline_score), 2)
                    if baseline_score is not None and calibrated_score is not None
                    else None
                ),
                "level_changed": baseline.get("overall_level")
                != calibrated.get("overall_level"),
                "trend_changed": baseline.get("trend") != calibrated.get("trend"),
            }
        )
    return rows


def _build_monthly_rows(
    repository_data: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in sorted(
        repository_data,
        key=lambda value: (value["repo"], value["source_run_id"]),
    ):
        baseline_periods = item["health"]["baseline-v1"]["periods"]
        calibrated_periods = item["health"]["calibrated-v1"]["periods"]
        for metric in item["metrics"]:
            period = metric["period"]
            baseline = baseline_periods[period]
            calibrated = calibrated_periods[period]
            row = {field: metric.get(field) for field in _METRIC_EXPORT_FIELDS}
            row.update(
                {
                    "baseline_score": baseline.get("score"),
                    "baseline_level": baseline.get("level"),
                    "calibrated_score": calibrated.get("score"),
                    "calibrated_level": calibrated.get("level"),
                }
            )
            rows.append(row)
    return rows


def _build_quality_rows(
    repository_data: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in sorted(
        repository_data,
        key=lambda value: (value["repo"], value["source_run_id"]),
    ):
        experiment_item = item["experiment_item"]
        quality = experiment_item.get("data_quality")
        metrics = item["summary"].get("totals")
        if not isinstance(quality, Mapping) or not isinstance(metrics, Mapping):
            raise ThesisExportError("experiment quality summary is invalid")
        window_audit = quality.get("window_audit")
        resource_counts = quality.get("resource_counts")
        if not isinstance(window_audit, Mapping) or not isinstance(resource_counts, Mapping):
            raise ThesisExportError("experiment quality summary is invalid")
        warnings = experiment_item.get("warnings", [])
        if not isinstance(warnings, list) or any(
            not isinstance(value, str) for value in warnings
        ):
            raise ThesisExportError("experiment warnings are invalid")
        rows.append(
            {
                "repo": item["repo"],
                "source_run_id": item["source_run_id"],
                "raw_status": quality.get("raw_status"),
                "processed_status": quality.get("processed_status"),
                "processing_invalid": quality.get("processing_invalid"),
                "processing_duplicates": quality.get("processing_duplicates"),
                "processing_skipped": quality.get("processing_skipped"),
                "out_of_window_close_events": window_audit.get(
                    "out_of_window_close_events"
                ),
                "out_of_window_merge_events": window_audit.get(
                    "out_of_window_merge_events"
                ),
                "period_count": quality.get("period_count"),
                "period_start": quality.get("period_start"),
                "period_end": quality.get("period_end"),
                "commit_records": resource_counts.get("commits"),
                "issue_records": resource_counts.get("issues"),
                "pull_request_records": resource_counts.get("pull_requests"),
                "contributor_records": resource_counts.get("contributors"),
                "release_records": resource_counts.get("releases"),
                "issue_closed_duration_sample_count": metrics.get(
                    "issue_closed_duration_sample_count"
                ),
                "pr_merged_duration_sample_count": metrics.get(
                    "pr_merged_duration_sample_count"
                ),
                "no_responsiveness_sample_period_count": quality.get(
                    "no_responsiveness_sample_period_count"
                ),
                "warnings": ";".join(warnings),
            }
        )
    return rows


def _build_model_evaluation(
    annotation: Mapping[str, Any],
    experiment: Mapping[str, Any],
) -> dict[str, Any]:
    model_fields = (
        "sample_count",
        "human_label_count",
        "unscored_prediction_count",
        "accuracy",
        "macro_f1",
        "per_class",
        "confusion_matrix",
    )
    models = {}
    source_models = annotation["models"]
    for model_name in MODEL_NAMES:
        source = source_models[model_name]
        models[model_name] = {field: source.get(field) for field in model_fields}

    comparison_fields = (
        "accuracy_delta",
        "macro_f1_delta",
        "prediction_change_count",
        "baseline_better_count",
        "calibrated_better_count",
        "tie_count",
    )
    coverage_fields = (
        "annotation_count",
        "annotated_sample_count",
        "pending_sample_count",
        "unknown_consensus_count",
        "conflicting_sample_count",
        "unresolved_tie_count",
        "multi_annotated_sample_count",
        "unanimous_sample_count",
        "raw_agreement_rate",
        "consensus_coverage",
        "usable_consensus_count",
        "distinct_consensus_levels",
    )
    agreement_fields = (
        "annotation_count",
        "annotated_sample_count",
        "pending_sample_count",
        "unknown_consensus_count",
        "consensus_coverage",
    )
    readiness_fields = (
        "expected_sample_count",
        "usable_label_count",
        "distinct_levels",
        "all_samples_labeled",
        "at_least_three_levels",
        "ready",
    )
    return {
        "schema_version": 1,
        "experiment_id": experiment["experiment_id"],
        "batch_id": experiment["batch_id"],
        "provisional": True,
        "cohort": {
            "repository_count": EXPECTED_REPOSITORY_COUNT,
            "period_count": EXPECTED_PERIOD_COUNT,
            "expected_sample_count": EXPECTED_SAMPLE_COUNT,
        },
        "readiness": {
            field: annotation.get("readiness", {}).get(field)
            for field in readiness_fields
        },
        "coverage": {
            field: annotation.get("coverage", {}).get(field)
            for field in coverage_fields
        },
        "agreement": {
            field: annotation.get("agreement", {}).get(field)
            for field in agreement_fields
        },
        "models": models,
        "comparison": {
            field: annotation.get("comparison", {}).get(field)
            for field in comparison_fields
        },
    }


def _build_manifest(
    experiment: Mapping[str, Any],
    *,
    experiment_report: Path,
    annotation_report: Path,
    repository_data: list[Mapping[str, Any]],
    output_files: tuple[str, ...],
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "package_id": experiment["experiment_id"],
        "experiment_id": experiment["experiment_id"],
        "batch_id": experiment["batch_id"],
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "provisional": True,
        "status": "success",
        "window": dict(experiment["window"]),
        "repository_count": len(repository_data),
        "eligible_repository_count": len(repository_data),
        "annotation_sample_count": EXPECTED_SAMPLE_COUNT,
        "source_reports": {
            "experiment": experiment_report.name,
            "annotation": annotation_report.name,
        },
        "files": list(output_files),
    }


def _build_markdown(
    experiment: Mapping[str, Any],
    annotation: Mapping[str, Any],
    repository_rows: list[Mapping[str, Any]],
    quality_rows: list[Mapping[str, Any]],
) -> str:
    lines = [
        "# health-v1-2025 论文实验材料",
        "",
        "本材料包由本地实验报告、标注评估报告和 curated 月度结果生成。",
        "结果仅用于当前候选模型实验整理，始终保留 provisional=true，不代表最终论文结论。",
        "",
        "## 实验概况",
        "",
        f"- 实验 ID：{experiment['experiment_id']}",
        f"- 批次 ID：{experiment['batch_id']}",
        f"- 时间窗口：{experiment['window']['since']} 至 {experiment['window']['until']}",
        f"- 仓库数量：{len(repository_rows)}",
        f"- 标注样本：{EXPECTED_SAMPLE_COUNT}",
        f"- 标注报告状态：{annotation.get('status')}",
        f"- 可用于当前模型比较：{annotation.get('usable_for_calibration')}",
        "",
        "## 仓库模型对比",
        "",
        "|仓库|baseline-v1|calibrated-v1|分数差|等级变化|趋势变化|",
        "|---|---:|---:|---:|---|---|",
    ]
    for row in repository_rows:
        lines.append(
            "|{repo}|{baseline}|{calibrated}|{delta}|{level}|{trend}|".format(
                repo=row["repo"],
                baseline=_display(row["baseline_score"]),
                calibrated=_display(row["calibrated_score"]),
                delta=_display(row["score_delta"]),
                level="是" if row["level_changed"] else "否",
                trend="是" if row["trend_changed"] else "否",
            )
        )
    lines.extend(
        [
            "",
            "## 数据质量",
            "",
            "|仓库|月份|Commit|Issue|PR|Contributor|Release|窗口外关闭|窗口外合并|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in quality_rows:
        lines.append(
            "|{repo}|{periods}|{commits}|{issues}|{prs}|{contributors}|{releases}|{closes}|{merges}|".format(
                repo=row["repo"],
                periods=_display(row["period_count"]),
                commits=_display(row["commit_records"]),
                issues=_display(row["issue_records"]),
                prs=_display(row["pull_request_records"]),
                contributors=_display(row["contributor_records"]),
                releases=_display(row["release_records"]),
                closes=_display(row["out_of_window_close_events"]),
                merges=_display(row["out_of_window_merge_events"]),
            )
        )
    lines.extend(
        [
            "",
            "## 标注评估说明",
            "",
            "评估使用人工共识等级比较 baseline-v1 和 calibrated-v1，输出 accuracy、macro-F1、各等级指标和混淆矩阵。",
            "confidence 不参与投票；标注者姓名、理由和原始 CSV 不进入本材料包。",
            "当前结果仍属于有限仓库、单年度窗口下的候选模型验证，需要更多仓库、时间窗口和专家标注后再讨论最终模型。",
            "",
        ]
    )
    return "\n".join(lines)


def _write_package_atomic(target: Path, documents: Mapping[str, Any]) -> None:
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(
            tempfile.mkdtemp(prefix=f".{target.name}.tmp-", dir=str(parent))
        )
        try:
            for filename, (kind, value) in documents.items():
                path = temporary / filename
                if kind == "json":
                    path.write_text(
                        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                        newline="\n",
                    )
                elif kind == "text":
                    path.write_text(value, encoding="utf-8", newline="\n")
                elif kind == "csv":
                    fields, rows = value
                    with path.open("w", encoding="utf-8", newline="") as handle:
                        writer = csv.DictWriter(handle, fieldnames=fields)
                        writer.writeheader()
                        for row in rows:
                            writer.writerow(
                                {
                                    field: _csv_value(row.get(field))
                                    for field in fields
                                }
                            )
                else:
                    raise ThesisExportError("unknown export document type")
            if target.exists():
                raise ThesisExportError("output directory already exists")
            os.rename(temporary, target)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
    except ThesisExportError:
        raise
    except (OSError, TypeError, ValueError) as exc:
        raise ThesisExportError("unable to write thesis material package") from exc


def _read_json_object(path: Path, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ThesisExportError(f"{label} is unavailable") from exc
    if not isinstance(value, Mapping):
        raise ThesisExportError(f"{label} is invalid")
    return value


def _ranking_key(
    model: Mapping[str, Any],
    repo: str,
    source_run_id: str,
) -> tuple[bool, float, str, str]:
    score = model.get("overall_score")
    return (
        score is None,
        0.0 if score is None else -float(score),
        repo,
        source_run_id,
    )


def _repository_key(item: Mapping[str, Any]) -> tuple[str, str]:
    return item["repo"], item["source_run_id"]


def _repository_slug(repo: str) -> str:
    return repo.replace("/", "__", 1)


def _safe_name(value: Any) -> str | None:
    if isinstance(value, str) and _SAFE_NAME_PATTERN.fullmatch(value):
        return value
    return None


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ThesisExportError("timestamp is invalid")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ThesisExportError("timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise ThesisExportError("timestamp is invalid")
    return parsed.astimezone(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _csv_value(value: Any) -> str | int | float:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return value


def _display(value: Any) -> str:
    if value is None:
        return "暂无"
    return str(value)
