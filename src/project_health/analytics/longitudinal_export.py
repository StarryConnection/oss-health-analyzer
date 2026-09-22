"""Export reproducible, privacy-safe materials for annual comparisons."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from statistics import mean, median
from typing import Any

from .provenance import fingerprints, runtime_context

from .longitudinal import (
    EXPECTED_REPOSITORIES,
    LongitudinalError,
    _validate_report,
)
from .thesis_export import (
    HEALTH_LEVELS,
    MODEL_NAMES,
    ThesisExportError,
    _build_model_evaluation as _build_annotation_evaluation,
    _csv_value,
    _format_timestamp,
    _read_health,
    _read_json_object,
    _read_metric_rows,
    _repository_slug,
    _validate_annotation,
    _validate_curated_summary,
    _validate_experiment,
    _write_package_atomic,
)


EXPECTED_YEARS = (2024, 2025)
EXPECTED_PERIOD_COUNT = 12
EXPECTED_SAMPLE_COUNT = 60
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")

_MONTHLY_FIELDS = (
    "repo",
    "year",
    "source_run_id",
    "period",
    "period_start",
    "period_end",
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "pr_merge_rate",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "issue_closed_median_days",
    "pr_merged_duration_sample_count",
    "pr_merged_median_days",
    "baseline_score",
    "baseline_level",
    "baseline_activity_score",
    "baseline_collaboration_score",
    "baseline_responsiveness_score",
    "calibrated_score",
    "calibrated_level",
    "calibrated_activity_score",
    "calibrated_collaboration_score",
    "calibrated_responsiveness_score",
)

_REPOSITORY_FIELDS = (
    "repo",
    "source_run_id_2024",
    "source_run_id_2025",
    "period_count_2024",
    "period_count_2025",
    "baseline_rank_2024",
    "baseline_rank_2025",
    "baseline_rank_change",
    "baseline_score_2024",
    "baseline_score_2025",
    "baseline_score_delta",
    "baseline_level_2024",
    "baseline_level_2025",
    "baseline_level_changed",
    "baseline_trend_2024",
    "baseline_trend_2025",
    "baseline_trend_changed",
    "calibrated_rank_2024",
    "calibrated_rank_2025",
    "calibrated_rank_change",
    "calibrated_score_2024",
    "calibrated_score_2025",
    "calibrated_score_delta",
    "calibrated_level_2024",
    "calibrated_level_2025",
    "calibrated_level_changed",
    "calibrated_trend_2024",
    "calibrated_trend_2025",
    "calibrated_trend_changed",
)

_QUALITY_FIELDS = (
    "repo",
    "year",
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


class LongitudinalExportError(ThesisExportError):
    """Raised when a cross-year thesis package cannot be exported safely."""


def export_longitudinal_thesis_package(
    longitudinal_report: Path,
    annual_reports: list[Path],
    annotation_report: Path,
    output_dir: Path,
    curated_root: Path = Path("data/curated"),
) -> Path:
    """Validate local annual results and atomically export one comparison package."""

    target = Path(output_dir)
    if target.exists():
        raise LongitudinalExportError("output directory already exists")

    source_paths = {'report/comparison': Path(longitudinal_report),
                    'report/labels': Path(annotation_report)}
    source_paths.update({f'report/annual-{index}': Path(path)
                         for index, path in enumerate(sorted(annual_reports))})
    report_hashes = fingerprints(source_paths)

    comparison = _validate_longitudinal_report(
        _read_json_object(Path(longitudinal_report), "longitudinal report")
    )
    annual = _load_annual_reports(annual_reports)
    _validate_comparison_against_annual(comparison, annual)

    annotation_payload = _read_json_object(
        Path(annotation_report), "annotation report"
    )
    annotation_experiment = _validate_experiment(annual[2025]["payload"])
    _validate_annotation(annotation_payload, annotation_experiment)

    for year in EXPECTED_YEARS:
        for repo, item in annual[year]['items'].items():
            for filename in ('summary.json', 'metrics.jsonl', 'health.json', 'health-calibrated.json'):
                role = f'curated/{year}/{repo}/{item["source_run_id"]}/{filename}'
                source_paths[role] = Path(curated_root) / _repository_slug(repo) / item['source_run_id'] / filename
    source_hashes = fingerprints(source_paths)
    if report_hashes != [entry for entry in source_hashes if entry['role'].startswith('report/')]:
        raise LongitudinalExportError('input reports changed during export')

    curated = _read_curated_results(
        annual,
        Path(curated_root),
        annotation_payload,
    )
    repository_rows = _build_repository_rows(annual)
    monthly_rows = _build_monthly_rows(curated)
    quality_rows = _build_quality_rows(curated)
    model_evaluation = _build_model_evaluation(
        annual,
        repository_rows,
        annotation_payload,
        annotation_experiment,
        comparison["payload"],
    )
    manifest = _build_manifest(
        comparison["payload"],
        annual,
        longitudinal_report=Path(longitudinal_report),
        annual_reports=annual_reports,
        annotation_report=Path(annotation_report),
        output_files=(
            "manifest.json",
            "report.md",
            "repository_comparison.csv",
            "monthly_metrics.csv",
            "data_quality.csv",
            "model_evaluation.json",
        ),
    )
    manifest['provenance'] = {'schema_version': 1, 'inputs': source_hashes, **runtime_context()}
    documents: dict[str, Any] = {
        "manifest.json": ("json", manifest),
        "report.md": (
            "text",
            _build_markdown(
                comparison["payload"],
                annual,
                repository_rows,
                quality_rows,
                model_evaluation,
            ),
        ),
        "repository_comparison.csv": ("csv", (_REPOSITORY_FIELDS, repository_rows)),
        "monthly_metrics.csv": ("csv", (_MONTHLY_FIELDS, monthly_rows)),
        "data_quality.csv": ("csv", (_QUALITY_FIELDS, quality_rows)),
        "model_evaluation.json": ("json", model_evaluation),
    }
    if fingerprints(source_paths) != source_hashes:
        raise LongitudinalExportError('source inputs changed during export')
    _write_package_atomic(target, documents)
    return target


def _validate_longitudinal_report(payload: Mapping[str, Any]) -> dict[str, Any]:
    if payload.get("schema_version") != 1:
        raise LongitudinalExportError("longitudinal report schema is invalid")
    if payload.get("status") != "success":
        raise LongitudinalExportError("longitudinal report must be successful")
    if payload.get("provisional") is not True:
        raise LongitudinalExportError("longitudinal report provisional flag is invalid")
    if payload.get("comparison_id") != "health-v1-2024-2025":
        raise LongitudinalExportError("longitudinal comparison identity is invalid")
    if payload.get("experiment_ids") != ["health-v1-2024", "health-v1-2025"]:
        raise LongitudinalExportError("longitudinal experiment identities are invalid")
    if payload.get("repository_count") != len(EXPECTED_REPOSITORIES):
        raise LongitudinalExportError("longitudinal repository count is invalid")
    if payload.get("annotation_scope") != {"2024": False, "2025": True}:
        raise LongitudinalExportError("longitudinal annotation scope is invalid")

    windows = payload.get("windows")
    if not isinstance(windows, list) or len(windows) != 2:
        raise LongitudinalExportError("longitudinal windows are invalid")
    window_map: dict[int, Mapping[str, Any]] = {}
    for window in windows:
        if not isinstance(window, Mapping) or window.get("year") not in EXPECTED_YEARS:
            raise LongitudinalExportError("longitudinal window is invalid")
        if window.get("experiment_id") != f"health-v1-{window['year']}":
            raise LongitudinalExportError("longitudinal window identity is invalid")
        if window["year"] in window_map:
            raise LongitudinalExportError("longitudinal windows are duplicated")
        for field in ("since", "until", "start", "end_exclusive"):
            if not isinstance(window.get(field), str) or not window[field].strip():
                raise LongitudinalExportError("longitudinal window is incomplete")
        window_map[window["year"]] = window
    if set(window_map) != set(EXPECTED_YEARS):
        raise LongitudinalExportError("longitudinal windows do not cover both years")

    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or len(raw_items) != len(EXPECTED_REPOSITORIES):
        raise LongitudinalExportError("longitudinal items are invalid")
    items: dict[str, Mapping[str, Any]] = {}
    for item in raw_items:
        if not isinstance(item, Mapping):
            raise LongitudinalExportError("longitudinal item is invalid")
        repo = item.get("repo")
        if repo not in EXPECTED_REPOSITORIES or repo in items:
            raise LongitudinalExportError("longitudinal repository identity is invalid")
        periods = item.get("periods")
        models = item.get("models")
        if not isinstance(periods, Mapping) or not isinstance(models, Mapping):
            raise LongitudinalExportError("longitudinal item summary is invalid")
        if set(periods) != {"2024", "2025"}:
            raise LongitudinalExportError("longitudinal periods are invalid")
        for year in EXPECTED_YEARS:
            period = periods[str(year)]
            if not isinstance(period, Mapping) or not _safe_name(period.get("source_run_id")):
                raise LongitudinalExportError("longitudinal run identity is invalid")
            if period.get("period_count") != EXPECTED_PERIOD_COUNT:
                raise LongitudinalExportError("longitudinal period count is invalid")
            model_map = models.get("baseline-v1"), models.get("calibrated-v1")
            if any(
                not isinstance(model_map_item, Mapping)
                or not isinstance(model_map_item.get(str(year)), Mapping)
                for model_map_item in model_map
            ):
                raise LongitudinalExportError("longitudinal model summary is invalid")
        items[repo] = item
    if set(items) != set(EXPECTED_REPOSITORIES):
        raise LongitudinalExportError("longitudinal cohort is invalid")
    return {"payload": payload, "windows": window_map, "items": items}


def _load_annual_reports(paths: list[Path]) -> dict[int, dict[str, Any]]:
    if len(paths) != 2:
        raise LongitudinalExportError("exactly two annual reports are required")
    result: dict[int, dict[str, Any]] = {}
    for path in paths:
        payload = _read_json_object(Path(path), "annual experiment report")
        try:
            context = _validate_report(payload)
        except LongitudinalError as exc:
            raise LongitudinalExportError("annual experiment report is invalid") from exc
        year = context["year"]
        if year not in EXPECTED_YEARS or year in result:
            raise LongitudinalExportError("annual report years are invalid")
        expected_id = f"health-v1-{year}"
        if context["experiment_id"] != expected_id:
            raise LongitudinalExportError("annual report experiment identity is invalid")
        if not _safe_name(payload.get("batch_id")):
            raise LongitudinalExportError("annual report batch identity is invalid")
        if set(context["items"]) != set(EXPECTED_REPOSITORIES):
            raise LongitudinalExportError("annual report cohort is invalid")
        result[year] = {
            "payload": payload,
            "year": year,
            "experiment_id": context["experiment_id"],
            "batch_id": payload["batch_id"],
            "window": context["window"],
            "items": context["items"],
            "report_name": Path(path).name,
        }
    if set(result) != set(EXPECTED_YEARS):
        raise LongitudinalExportError("annual reports must cover 2024 and 2025")
    return result


def _validate_comparison_against_annual(
    comparison: Mapping[str, Any],
    annual: Mapping[int, Mapping[str, Any]],
) -> None:
    for year in EXPECTED_YEARS:
        context = annual[year]
        if comparison["windows"][year] != {
            key: context["window"][key]
            for key in ("since", "until", "start", "end_exclusive")
        } and any(
            comparison["windows"][year].get(key) != context["window"].get(key)
            for key in ("since", "until", "start", "end_exclusive")
        ):
            raise LongitudinalExportError("longitudinal and annual windows differ")
        for repo in EXPECTED_REPOSITORIES:
            annual_item = context["items"][repo]
            comparison_item = comparison["items"][repo]
            period = comparison_item["periods"][str(year)]
            if (
                period.get("experiment_id") != context["experiment_id"]
                or period.get("source_run_id") != annual_item["source_run_id"]
                or period.get("period_start") != annual_item["metrics"]["period_start"]
                or period.get("period_end") != annual_item["metrics"]["period_end"]
                or period.get("period_count") != EXPECTED_PERIOD_COUNT
            ):
                raise LongitudinalExportError("longitudinal and annual identities differ")
            for model_name in MODEL_NAMES:
                annual_model = annual_item["models"][model_name]
                comparison_model = comparison_item["models"][model_name][str(year)]
                for field in (
                    "overall_score",
                    "overall_level",
                    "latest_score",
                    "latest_period",
                    "period_count",
                    "scored_period_count",
                    "trend",
                ):
                    if comparison_model.get(field) != annual_model.get(field):
                        raise LongitudinalExportError(
                            "longitudinal and annual model summaries differ"
                        )


def _read_curated_results(
    annual: Mapping[int, Mapping[str, Any]],
    curated_root: Path,
    annotation_payload: Mapping[str, Any],
) -> list[dict[str, Any]]:
    annotation_items = {
        (item["repo"], item["period"]): item
        for item in annotation_payload.get("items", [])
        if isinstance(item, Mapping)
    }
    result: list[dict[str, Any]] = []
    for year in EXPECTED_YEARS:
        context = annual[year]
        expected_periods = [f"{year}-{month:02d}" for month in range(1, 13)]
        for repo in EXPECTED_REPOSITORIES:
            item = context["items"][repo]
            run_id = item["source_run_id"]
            run_dir = curated_root / _repository_slug(repo) / run_id
            summary = _read_json_object(run_dir / "summary.json", "curated summary")
            _validate_curated_summary(summary, repo, run_id, item)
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
            _validate_health_metric_alignment(metrics, health)
            if year == 2025:
                for metric in metrics:
                    annotation = annotation_items.get((repo, metric["period"]))
                    if annotation is None:
                        raise LongitudinalExportError("annotation samples are incomplete")
                    for model_name in MODEL_NAMES:
                        level_key = model_name.replace("-v1", "_level")
                        if (
                            health[model_name]["periods"][metric["period"]]["level"]
                            != annotation[level_key]
                        ):
                            raise LongitudinalExportError(
                                "curated and annotation levels differ"
                            )
            result.append(
                {
                    "year": year,
                    "repo": repo,
                    "source_run_id": run_id,
                    "experiment_item": item,
                    "summary": summary,
                    "metrics": metrics,
                    "health": health,
                }
            )
    return result


def _validate_health_metric_alignment(
    metrics: Sequence[Mapping[str, Any]],
    health: Mapping[str, Mapping[str, Any]],
) -> None:
    metric_map = {metric["period"]: metric for metric in metrics}
    for model in health.values():
        for period, health_row in model["periods"].items():
            metric = metric_map[period]
            for field in ("period_start", "period_end"):
                value = health_row.get(field)
                if value is not None and value != metric[field]:
                    raise LongitudinalExportError("health and metric periods differ")


def _build_repository_rows(
    annual: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    ranking: dict[int, dict[str, dict[str, int]]] = {}
    for year in EXPECTED_YEARS:
        ranking[year] = {}
        context = annual[year]
        for model_name in MODEL_NAMES:
            ordered = sorted(
                EXPECTED_REPOSITORIES,
                key=lambda repo: _ranking_key(
                    context["items"][repo]["models"][model_name],
                    repo,
                    context["items"][repo]["source_run_id"],
                ),
            )
            ranking[year][model_name] = {
                repo: index for index, repo in enumerate(ordered, start=1)
            }

    rows: list[dict[str, Any]] = []
    for repo in sorted(EXPECTED_REPOSITORIES):
        old = annual[2024]["items"][repo]
        new = annual[2025]["items"][repo]
        row: dict[str, Any] = {
            "repo": repo,
            "source_run_id_2024": old["source_run_id"],
            "source_run_id_2025": new["source_run_id"],
            "period_count_2024": old["metrics"]["period_count"],
            "period_count_2025": new["metrics"]["period_count"],
        }
        for model_name, prefix in (("baseline-v1", "baseline"), ("calibrated-v1", "calibrated")):
            old_model = old["models"][model_name]
            new_model = new["models"][model_name]
            old_score = _number(old_model.get("overall_score"))
            new_score = _number(new_model.get("overall_score"))
            row.update(
                {
                    f"{prefix}_rank_2024": ranking[2024][model_name][repo],
                    f"{prefix}_rank_2025": ranking[2025][model_name][repo],
                    f"{prefix}_rank_change": (
                        ranking[2025][model_name][repo]
                        - ranking[2024][model_name][repo]
                    ),
                    f"{prefix}_score_2024": old_model.get("overall_score"),
                    f"{prefix}_score_2025": new_model.get("overall_score"),
                    f"{prefix}_score_delta": (
                        _round(new_score - old_score)
                        if old_score is not None and new_score is not None
                        else None
                    ),
                    f"{prefix}_level_2024": old_model.get("overall_level"),
                    f"{prefix}_level_2025": new_model.get("overall_level"),
                    f"{prefix}_level_changed": _changed(
                        old_model, new_model, "overall_level", old_score, new_score
                    ),
                    f"{prefix}_trend_2024": old_model.get("trend"),
                    f"{prefix}_trend_2025": new_model.get("trend"),
                    f"{prefix}_trend_changed": _changed(
                        old_model, new_model, "trend", old_score, new_score
                    ),
                }
            )
        rows.append(row)
    return rows


def _build_monthly_rows(
    curated: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in sorted(curated, key=lambda value: (value["repo"], value["year"], value["source_run_id"])):
        baseline = item["health"]["baseline-v1"]["periods"]
        calibrated = item["health"]["calibrated-v1"]["periods"]
        for metric in item["metrics"]:
            period = metric["period"]
            baseline_row = baseline[period]
            calibrated_row = calibrated[period]
            baseline_components = baseline_row.get("components", {})
            calibrated_components = calibrated_row.get("components", {})
            row = {
                "repo": item["repo"],
                "year": item["year"],
                "source_run_id": item["source_run_id"],
                **{field: metric.get(field) for field in (
                    "period",
                    "period_start",
                    "period_end",
                    "commit_count",
                    "issue_opened_count",
                    "issue_closed_count",
                    "pr_opened_count",
                    "pr_closed_count",
                    "pr_merged_count",
                    "pr_merge_rate",
                    "active_contributor_count",
                    "release_count",
                    "issue_closed_duration_sample_count",
                    "issue_closed_median_days",
                    "pr_merged_duration_sample_count",
                    "pr_merged_median_days",
                )},
                "baseline_score": baseline_row.get("score"),
                "baseline_level": baseline_row.get("level"),
                "baseline_activity_score": baseline_components.get("activity"),
                "baseline_collaboration_score": baseline_components.get("collaboration"),
                "baseline_responsiveness_score": baseline_components.get("responsiveness"),
                "calibrated_score": calibrated_row.get("score"),
                "calibrated_level": calibrated_row.get("level"),
                "calibrated_activity_score": calibrated_components.get("activity"),
                "calibrated_collaboration_score": calibrated_components.get("collaboration"),
                "calibrated_responsiveness_score": calibrated_components.get("responsiveness"),
            }
            rows.append(row)
    return rows


def _build_quality_rows(curated: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in sorted(curated, key=lambda value: (value["repo"], value["year"], value["source_run_id"])):
        experiment_item = item["experiment_item"]
        quality = experiment_item.get("data_quality")
        if not isinstance(quality, Mapping):
            raise LongitudinalExportError("annual data quality summary is invalid")
        window_audit = quality.get("window_audit")
        resource_counts = quality.get("resource_counts")
        if not isinstance(window_audit, Mapping) or not isinstance(resource_counts, Mapping):
            raise LongitudinalExportError("annual data quality summary is invalid")
        warnings = experiment_item.get("warnings", [])
        if not isinstance(warnings, list) or any(not isinstance(value, str) for value in warnings):
            raise LongitudinalExportError("annual warnings are invalid")
        issue_samples = sum(
            int(metric.get("issue_closed_duration_sample_count", 0))
            for metric in item["metrics"]
        )
        pr_samples = sum(
            int(metric.get("pr_merged_duration_sample_count", 0))
            for metric in item["metrics"]
        )
        rows.append(
            {
                "repo": item["repo"],
                "year": item["year"],
                "source_run_id": item["source_run_id"],
                "raw_status": quality.get("raw_status"),
                "processed_status": quality.get("processed_status"),
                "processing_invalid": quality.get("processing_invalid"),
                "processing_duplicates": quality.get("processing_duplicates"),
                "processing_skipped": quality.get("processing_skipped"),
                "out_of_window_close_events": window_audit.get("out_of_window_close_events"),
                "out_of_window_merge_events": window_audit.get("out_of_window_merge_events"),
                "period_count": quality.get("period_count"),
                "period_start": quality.get("period_start"),
                "period_end": quality.get("period_end"),
                "commit_records": resource_counts.get("commits"),
                "issue_records": resource_counts.get("issues"),
                "pull_request_records": resource_counts.get("pull_requests"),
                "contributor_records": resource_counts.get("contributors"),
                "release_records": resource_counts.get("releases"),
                "issue_closed_duration_sample_count": issue_samples,
                "pr_merged_duration_sample_count": pr_samples,
                "no_responsiveness_sample_period_count": quality.get(
                    "no_responsiveness_sample_period_count"
                ),
                "warnings": ";".join(warnings),
            }
        )
    return rows


def _build_model_evaluation(
    annual: Mapping[int, Mapping[str, Any]],
    repository_rows: Sequence[Mapping[str, Any]],
    annotation_payload: Mapping[str, Any],
    annotation_experiment: Mapping[str, Any],
    comparison_payload: Mapping[str, Any],
) -> dict[str, Any]:
    annual_models: dict[str, Any] = {}
    for year in EXPECTED_YEARS:
        annual_models[str(year)] = {}
        context = annual[year]
        for model_name in MODEL_NAMES:
            ordered = sorted(
                EXPECTED_REPOSITORIES,
                key=lambda repo: _ranking_key(
                    context["items"][repo]["models"][model_name],
                    repo,
                    context["items"][repo]["source_run_id"],
                ),
            )
            scores = [
                _number(context["items"][repo]["models"][model_name].get("overall_score"))
                for repo in EXPECTED_REPOSITORIES
            ]
            values = [score for score in scores if score is not None]
            annual_models[str(year)][model_name] = {
                "available_count": len(values),
                "average_score": _round(mean(values)) if values else None,
                "median_score": _round(median(values)) if values else None,
                "ranking": [
                    {
                        "rank": index,
                        "repo": repo,
                        "source_run_id": context["items"][repo]["source_run_id"],
                        **_model_summary_fields(
                            context["items"][repo]["models"][model_name]
                        ),
                    }
                    for index, repo in enumerate(ordered, start=1)
                ],
            }

    cross_year: dict[str, Any] = {}
    for model_name, prefix in (("baseline-v1", "baseline"), ("calibrated-v1", "calibrated")):
        deltas = [
            row[f"{prefix}_score_delta"]
            for row in repository_rows
            if row[f"{prefix}_score_delta"] is not None
        ]
        cross_year[model_name] = {
            "repository_score_deltas": [
                {
                    "repo": row["repo"],
                    "score_delta": row[f"{prefix}_score_delta"],
                    "level_changed": row[f"{prefix}_level_changed"],
                    "trend_changed": row[f"{prefix}_trend_changed"],
                }
                for row in repository_rows
            ],
            "average_score_delta": _round(mean(deltas)) if deltas else None,
            "median_score_delta": _round(median(deltas)) if deltas else None,
            "minimum_score_delta": _round(min(deltas)) if deltas else None,
            "maximum_score_delta": _round(max(deltas)) if deltas else None,
            "level_change_count": sum(
                row[f"{prefix}_level_changed"] is True for row in repository_rows
            ),
            "trend_change_count": sum(
                row[f"{prefix}_trend_changed"] is True for row in repository_rows
            ),
        }

    model_difference: dict[str, Any] = {}
    for year in EXPECTED_YEARS:
        values = []
        level_changes = 0
        trend_changes = 0
        for repo in EXPECTED_REPOSITORIES:
            baseline = annual[year]["items"][repo]["models"]["baseline-v1"]
            calibrated = annual[year]["items"][repo]["models"]["calibrated-v1"]
            baseline_score = _number(baseline.get("overall_score"))
            calibrated_score = _number(calibrated.get("overall_score"))
            if baseline_score is not None and calibrated_score is not None:
                values.append(calibrated_score - baseline_score)
                level_changes += baseline.get("overall_level") != calibrated.get("overall_level")
                trend_changes += baseline.get("trend") != calibrated.get("trend")
        model_difference[str(year)] = {
            "average_calibrated_minus_baseline": _round(mean(values)) if values else None,
            "median_calibrated_minus_baseline": _round(median(values)) if values else None,
            "level_change_count": level_changes,
            "trend_change_count": trend_changes,
        }

    annotation_summary = _build_annotation_evaluation(
        annotation_payload,
        annotation_experiment,
    )
    return {
        "schema_version": 1,
        "comparison_id": comparison_payload["comparison_id"],
        "provisional": True,
        "annotation_scope": {"2024": False, "2025": True},
        "annual_models": annual_models,
        "cross_year": cross_year,
        "model_difference": model_difference,
        "annotation_2025": annotation_summary,
    }


def _build_manifest(
    comparison: Mapping[str, Any],
    annual: Mapping[int, Mapping[str, Any]],
    *,
    longitudinal_report: Path,
    annual_reports: Sequence[Path],
    annotation_report: Path,
    output_files: Sequence[str],
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "package_id": comparison["comparison_id"],
        "comparison_id": comparison["comparison_id"],
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "provisional": True,
        "status": "success",
        "experiment_ids": [annual[year]["experiment_id"] for year in EXPECTED_YEARS],
        "windows": comparison["windows"],
        "repository_count": len(EXPECTED_REPOSITORIES),
        "annual_period_count": {str(year): EXPECTED_PERIOD_COUNT for year in EXPECTED_YEARS},
        "monthly_record_count": len(EXPECTED_REPOSITORIES) * len(EXPECTED_YEARS) * EXPECTED_PERIOD_COUNT,
        "annotation_scope": {"2024": False, "2025": True},
        "annotation_sample_count": EXPECTED_SAMPLE_COUNT,
        "source_reports": {
            "longitudinal": longitudinal_report.name,
            "annual": [annual[year]["report_name"] for year in EXPECTED_YEARS],
            "annotation": "annotation-evaluation.json",
        },
        "files": list(output_files),
    }


def _build_markdown(
    comparison: Mapping[str, Any],
    annual: Mapping[int, Mapping[str, Any]],
    repository_rows: Sequence[Mapping[str, Any]],
    quality_rows: Sequence[Mapping[str, Any]],
    model_evaluation: Mapping[str, Any],
) -> str:
    lines = [
        "# health-v1-2024-2025 跨年度论文实验材料",
        "",
        "本材料包由已有的 2024/2025 实验报告、跨年度报告、curated 月度结果和 2025 年标注评估报告生成。",
        "本报告只提供可复核的描述性统计，结果保持 `provisional=true`，不代表最终论文模型结论。",
        "",
        "## 实验概况",
        "",
        f"- 比较 ID：{comparison['comparison_id']}",
        f"- 仓库数量：{len(EXPECTED_REPOSITORIES)}",
        "- 年度窗口：2024-01-01 至 2024-12-31、2025-01-01 至 2025-12-31（UTC 左闭右开）",
        "- 2024 年人工标注：未进行",
        "- 2025 年人工标注：仅保留聚合评估摘要",
        "- 图表数据：`repository_comparison.csv`、`monthly_metrics.csv`、`model_evaluation.json`",
        "",
        "## 年度模型摘要",
        "",
        "|模型|2024 年平均分|2025 年平均分|平均变化|跨年度等级变化|跨年度趋势变化|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for model_name in MODEL_NAMES:
        annual_model = model_evaluation["annual_models"]
        cross = model_evaluation["cross_year"][model_name]
        lines.append(
            "|{model}|{old}|{new}|{delta}|{levels}|{trends}|".format(
                model=model_name,
                old=_display(annual_model["2024"][model_name]["average_score"]),
                new=_display(annual_model["2025"][model_name]["average_score"]),
                delta=_display(cross["average_score_delta"]),
                levels=cross["level_change_count"],
                trends=cross["trend_change_count"],
            )
        )
    lines.extend(
        [
            "",
            "## 仓库跨年度比较",
            "",
            "`rank_change` 定义为 2025 年排名减去 2024 年排名，负数表示排名上升。",
            "",
            "|仓库|baseline 2024|baseline 2025|baseline 分数变化|calibrated 2024|calibrated 2025|calibrated 分数变化|",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in repository_rows:
        lines.append(
            "|{repo}|{b_old}|{b_new}|{b_delta}|{c_old}|{c_new}|{c_delta}|".format(
                repo=row["repo"],
                b_old=_display(row["baseline_score_2024"]),
                b_new=_display(row["baseline_score_2025"]),
                b_delta=_display(row["baseline_score_delta"]),
                c_old=_display(row["calibrated_score_2024"]),
                c_new=_display(row["calibrated_score_2025"]),
                c_delta=_display(row["calibrated_score_delta"]),
            )
        )
    lines.extend(
        [
            "",
            "## 数据质量",
            "",
            "|仓库|年度|月份|Commit|Issue|PR|Contributor|Release|窗口外关闭|窗口外合并|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in quality_rows:
        lines.append(
            "|{repo}|{year}|{periods}|{commits}|{issues}|{prs}|{contributors}|{releases}|{closes}|{merges}|".format(
                repo=row["repo"],
                year=row["year"],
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
    annotation = model_evaluation["annotation_2025"]
    lines.extend(
        [
            "",
            "## 2025 年人工标注评估",
            "",
            "2025 年评估使用已有人工共识结果；2024 年没有人工标注，因此不生成 2024 年 accuracy、F1 或混淆矩阵。",
            f"- baseline-v1 accuracy：{_display(annotation['models']['baseline-v1'].get('accuracy'))}",
            f"- baseline-v1 macro-F1：{_display(annotation['models']['baseline-v1'].get('macro_f1'))}",
            f"- calibrated-v1 accuracy：{_display(annotation['models']['calibrated-v1'].get('accuracy'))}",
            f"- calibrated-v1 macro-F1：{_display(annotation['models']['calibrated-v1'].get('macro_f1'))}",
            f"- 多标注一致性摘要：{_display(annotation['coverage'].get('raw_agreement_rate'))}",
            "",
            "## 限制",
            "",
            "Issue/PR 指标基于窗口内创建队列，未覆盖窗口前创建、窗口内关闭的全部历史记录。",
            "Contributor 是采集时快照，不是年度末历史人数。",
            "标注采用三位完整标注加第四位对六条争议样本复核；不等同于四位完整独立标注。",
            "默认 baseline-v1 保持不变；数量上限可能导致活动分数饱和，排名不能解释为绝对健康程度。",
            "当前比较只覆盖 5 个仓库和两个自然年度，使用本地已生成数据，不代表因果关系或最终健康度模型。",
            "2024 年没有人工标签，不能将 2025 年标签、accuracy 或 F1 迁移到 2024 年。",
            "后续需要更多仓库、时间窗口和专家标注后，再进行模型参数优化和论文最终结论判断。",
            "",
        ]
    )
    return "\n".join(lines)


def _model_summary_fields(model: Mapping[str, Any]) -> dict[str, Any]:
    return {
        field: model.get(field)
        for field in (
            "overall_score",
            "overall_level",
            "latest_score",
            "latest_period",
            "period_count",
            "scored_period_count",
            "trend",
        )
    }


def _ranking_key(
    model: Mapping[str, Any],
    repo: str,
    source_run_id: str,
) -> tuple[bool, float, str, str]:
    score = _number(model.get("overall_score"))
    return score is None, 0.0 if score is None else -score, repo, source_run_id


def _changed(
    old_model: Mapping[str, Any],
    new_model: Mapping[str, Any],
    field: str,
    old_score: float | None,
    new_score: float | None,
) -> bool | None:
    if old_score is None or new_score is None:
        return None
    return old_model.get(field) != new_model.get(field)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _round(value: float) -> float:
    return round(value, 2)


def _safe_name(value: Any) -> bool:
    return isinstance(value, str) and _SAFE_NAME_PATTERN.fullmatch(value) is not None


def _display(value: Any) -> str:
    return "暂无" if value is None else str(value)
