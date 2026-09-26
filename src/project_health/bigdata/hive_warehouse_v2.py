"""Version 2 Hive staging and result verification for experiment reports."""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any, Mapping, Sequence

from .hive_warehouse import (
    EXPECTED_STACK_VERSIONS,
    METRIC_DECIMAL_FIELDS,
    METRIC_FIELDS,
    RESOURCE_FILES,
    SUMMARY_TOTAL_FIELDS,
    TABLE_NAMES,
    HiveWarehouseError,
    _now_utc,
    _parse_timestamp,
    _project_resource_file,
    _read_csv,
    _read_json_object,
    _repo_slug,
    _require_attempt_id,
    _require_nonnegative_int,
    _same_csv_value,
    _sha256_file,
    _validate_metric_row,
    _validate_nullable_number,
    _validated_stack_versions,
    _write_json,
    _write_jsonl,
    _write_text,
)


HIVE_V2_DATABASE = "project_health_v2"
HIVE_V2_BASE_URI = "hdfs://namenode:8020/project-health/hive-v2"
_SAFE_EXPERIMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_SAFE_REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_PERIOD = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_HASH_FILES = {
    "processed": {"manifest.json", *RESOURCE_FILES.values()},
    "curated": {"summary.json", "metrics.jsonl"},
}


def prepare_hive_stage_v2(
    *,
    experiment_reports: Sequence[Path],
    processed_root: Path,
    curated_root: Path,
    staging_dir: Path,
    attempt_id: str,
) -> Path:
    """Validate successful experiment reports and stage isolated v2 JSONL files."""

    _require_attempt_id(attempt_id)
    target = Path(staging_dir)
    if target.exists() or target.is_symlink():
        raise HiveWarehouseError("staging target already exists")
    if not experiment_reports:
        raise HiveWarehouseError("at least one experiment report is required")

    experiments: list[dict[str, Any]] = []
    seen_experiments: set[str] = set()
    for report_path in experiment_reports:
        report = _read_json_object(Path(report_path))
        experiment = _validate_experiment_report(report, Path(report_path).name)
        experiment_id = experiment["experiment_id"]
        if experiment_id in seen_experiments:
            raise HiveWarehouseError("experiment report identity is duplicated")
        seen_experiments.add(experiment_id)
        experiments.append(experiment)

    identities: set[tuple[str, str]] = set()
    stage_paths: set[tuple[str, str, str]] = set()
    for experiment in experiments:
        for item in experiment["items"]:
            identity = (item["repo"].casefold(), item["source_run_id"].casefold())
            relative_identity = (_repo_slug(item["repo"]), item["source_run_id"])
            path_identity = (experiment["experiment_id"], *relative_identity)
            if identity in identities:
                raise HiveWarehouseError("source run appears in multiple experiment reports")
            if path_identity in stage_paths:
                raise HiveWarehouseError("staging path identity is duplicated")
            identities.add(identity)
            stage_paths.add(path_identity)

    target.parent.mkdir(parents=True, exist_ok=True)
    temp_parent = Path(tempfile.mkdtemp(prefix="hive-v2-stage-", dir=target.parent))
    payload = temp_parent / "payload"
    payload.mkdir()
    runs: list[dict[str, Any]] = []
    input_hashes: list[dict[str, str]] = []
    counts: dict[str, dict[str, int]] = {
        table: {experiment["experiment_id"]: 0 for experiment in experiments}
        for table in TABLE_NAMES
    }

    try:
        for experiment in experiments:
            for item in experiment["items"]:
                run_entry, hashes = _stage_run(
                    payload=payload,
                    experiment=experiment,
                    item=item,
                    processed_root=Path(processed_root),
                    curated_root=Path(curated_root),
                    attempt_id=attempt_id,
                )
                runs.append(run_entry)
                input_hashes.extend(hashes)
                for table, count in run_entry["resource_counts"].items():
                    counts[table][experiment["experiment_id"]] += count
                counts["run_summaries"][experiment["experiment_id"]] += 1
                counts["monthly_metrics"][experiment["experiment_id"]] += run_entry["monthly_metric_rows"]

        stage_manifest = {
            "schema_version": 2,
            "attempt_id": attempt_id,
            "generated_at": _now_utc(),
            "experiment_ids": [item["experiment_id"] for item in experiments],
            "experiments": [
                {
                    "experiment_id": experiment["experiment_id"],
                    "stage_key": _experiment_stage_key(experiment["experiment_id"]),
                    "batch_id": experiment["batch_id"],
                    "window": experiment["window"],
                    "repository_count": len(experiment["items"]),
                    "report_file": experiment["report_file"],
                    "repositories": [
                        {"repo": item["repo"], "source_run_id": item["source_run_id"]}
                        for item in experiment["items"]
                    ],
                }
                for experiment in experiments
            ],
            "runs": runs,
            "table_experiment_counts": counts,
            "input_hashes": input_hashes,
        }
        _validate_stage_manifest_v2(stage_manifest)
        _write_json(payload / "stage_manifest.json", stage_manifest)
        _write_text(
            payload / "register_partitions.sql",
            render_partition_sql_v2(stage_manifest),
        )
        for name, query in render_validation_queries_v2(stage_manifest).items():
            _write_text(payload / f"query_{name}.sql", query + ";\n")
        if target.exists() or target.is_symlink():
            raise HiveWarehouseError("staging target already exists")
        os.replace(payload, target)
        return target
    except Exception:
        shutil.rmtree(temp_parent, ignore_errors=True)
        raise
    finally:
        if temp_parent.exists():
            shutil.rmtree(temp_parent, ignore_errors=True)


def render_partition_sql_v2(stage_manifest: Mapping[str, Any]) -> str:
    """Generate attempt- and experiment-scoped partition registration SQL."""

    _validate_stage_manifest_v2(stage_manifest)
    attempt_id = stage_manifest["attempt_id"]
    statements: list[str] = []
    for table in TABLE_NAMES:
        for experiment in stage_manifest["experiments"]:
            experiment_id = experiment["experiment_id"]
            location = (
                f"{HIVE_V2_BASE_URI}/attempts/{attempt_id}/tables/{table}/"
                f"attempt_id={attempt_id}/experiment_id={experiment_id}"
            )
            statements.append(
                f"ALTER TABLE {HIVE_V2_DATABASE}.{table} ADD IF NOT EXISTS PARTITION "
                f"(attempt_id='{attempt_id}', experiment_id='{experiment_id}') "
                f"LOCATION '{location}';"
            )
    return "\n".join(statements) + "\n"


def render_validation_queries_v2(stage_manifest: Mapping[str, Any]) -> dict[str, str]:
    """Build deterministic read-only v2 SQL queries for the staged experiments."""

    _validate_stage_manifest_v2(stage_manifest)
    attempt_id = stage_manifest["attempt_id"]
    experiment_ids = stage_manifest["experiment_ids"]
    experiment_filter = ", ".join(f"'{value}'" for value in experiment_ids)
    count_branches = [
        f"SELECT '{table}' AS dataset, experiment_id, repo, COUNT(*) AS row_count "
        f"FROM {HIVE_V2_DATABASE}.{table} WHERE attempt_id='{attempt_id}' "
        f"AND experiment_id IN ({experiment_filter}) GROUP BY experiment_id, repo"
        for table in TABLE_NAMES
    ]
    summary_fields = [
        "experiment_id", "repo", "source_run_id", "period_count", "period_start", "period_end",
        *(f"totals.{field} AS total_{field}" for field in SUMMARY_TOTAL_FIELDS),
        "snapshot.contributor_count AS contributor_count",
        "snapshot.contribution_total AS contribution_total",
        "snapshot.collected_at AS collected_at",
    ]
    metric_fields = [
        "experiment_id", "repo", "source_run_id", "period", "period_start", "period_end",
        *METRIC_FIELDS,
    ]
    additive_fields = (
        "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
        "pr_closed_count", "pr_merged_count", "release_count",
        "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
    )
    grouped_fields = [
        "experiment_id", "repo", "COUNT(*) AS month_count",
        *(f"SUM({field}) AS {field}" for field in additive_fields),
        "MAX(active_contributor_count) AS active_contributor_peak",
        "CASE WHEN SUM(pr_closed_count)=0 THEN NULL "
        "ELSE ROUND(SUM(pr_merged_count)/SUM(pr_closed_count), 4) END AS pr_merge_rate",
    ]
    return {
        "counts": "\nUNION ALL\n".join(count_branches)
        + "\nORDER BY dataset, experiment_id, repo",
        "summaries": (
            "SELECT " + ", ".join(summary_fields)
            + f" FROM {HIVE_V2_DATABASE}.run_summaries WHERE attempt_id='{attempt_id}'"
            + f" AND experiment_id IN ({experiment_filter}) ORDER BY experiment_id, repo"
        ),
        "metrics": (
            "SELECT " + ", ".join(metric_fields)
            + f" FROM {HIVE_V2_DATABASE}.monthly_metrics WHERE attempt_id='{attempt_id}'"
            + f" AND experiment_id IN ({experiment_filter}) ORDER BY experiment_id, repo, period"
        ),
        "grouped": (
            "SELECT " + ", ".join(grouped_fields)
            + f" FROM {HIVE_V2_DATABASE}.monthly_metrics WHERE attempt_id='{attempt_id}'"
            + f" AND experiment_id IN ({experiment_filter}) GROUP BY experiment_id, repo"
            + " ORDER BY experiment_id, repo"
        ),
    }


def verify_hive_results_v2(
    *,
    staging_dir: Path,
    counts_csv: str,
    summaries_csv: str,
    metrics_csv: str,
    grouped_csv: str,
    processed_root: Path,
    curated_root: Path,
    versions: Mapping[str, str],
) -> dict[str, Any]:
    """Compare the four Hive query result sets and recheck all source hashes."""

    stage_root = Path(staging_dir)
    stage = _read_json_object(stage_root / "stage_manifest.json")
    _validate_stage_manifest_v2(stage)
    stack = _validated_stack_versions(versions)
    mismatches: list[dict[str, Any]] = []
    _compare_counts_v2(stage, counts_csv, mismatches)
    _compare_summaries_v2(stage_root, stage, summaries_csv, mismatches)
    _compare_metrics_v2(stage_root, stage, metrics_csv, mismatches)
    _compare_grouped_v2(stage_root, stage, grouped_csv, mismatches)
    unchanged, changed_count = _verify_source_hashes_v2(
        stage, Path(processed_root), Path(curated_root)
    )

    run_by_key = {
        (run["experiment_id"], run["repo"]): run for run in stage["runs"]
    }
    by_experiment: list[dict[str, Any]] = []
    for experiment in stage["experiments"]:
        experiment_id = experiment["experiment_id"]
        experiment_runs = [run for run in stage["runs"] if run["experiment_id"] == experiment_id]
        by_experiment.append({
            "experiment_id": experiment_id,
            "batch_id": experiment["batch_id"],
            "window": experiment["window"],
            "repository_count": len(experiment_runs),
            "run_count": len(experiment_runs),
            "summary_rows": len(experiment_runs),
            "monthly_metric_rows": sum(run["monthly_metric_rows"] for run in experiment_runs),
            "partial_window_period_count": sum(len(run["partial_window_periods"]) for run in experiment_runs),
            "table_record_counts": {
                table: stage["table_experiment_counts"][table][experiment_id]
                for table in TABLE_NAMES
            },
        })
    by_repository = []
    for key in sorted(run_by_key):
        run = run_by_key[key]
        by_repository.append({
            "experiment_id": run["experiment_id"],
            "repo": run["repo"],
            "source_run_id": run["source_run_id"],
            "period_count": run["monthly_metric_rows"],
            "partial_window_periods": run["partial_window_periods"],
            "table_record_counts": {
                **run["resource_counts"],
                "run_summaries": run["summary_rows"],
                "monthly_metrics": run["monthly_metric_rows"],
            },
        })
    mismatch_count = len(mismatches) + changed_count
    return {
        "schema_version": 2,
        "attempt_id": stage["attempt_id"],
        "generated_at": _now_utc(),
        "status": "success" if mismatch_count == 0 else "failed",
        "provisional": True,
        "stack": stack,
        "experiment_count": len(stage["experiments"]),
        "experiment_ids": stage["experiment_ids"],
        "repository_count": len({run["repo"] for run in stage["runs"]}),
        "run_count": len(stage["runs"]),
        "summary_rows": len(stage["runs"]),
        "monthly_metric_rows": sum(run["monthly_metric_rows"] for run in stage["runs"]),
        "record_counts": {
            "by_experiment": by_experiment,
            "by_repository": by_repository,
        },
        "comparison": {
            "metric_fields": list(METRIC_FIELDS),
            "mismatch_count": mismatch_count,
            "mismatches": mismatches,
            "source_hashes_unchanged": unchanged,
            "source_hash_count": len(stage["input_hashes"]),
            "changed_hash_count": changed_count,
        },
    }


def write_hive_v2_report_atomic(output_file: Path, report: Mapping[str, Any]) -> Path:
    """Write a v2 result report atomically without replacing an existing file."""

    destination = Path(output_file)
    if destination.exists() or destination.is_symlink():
        raise HiveWarehouseError("report output already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=destination.parent,
            prefix=f".{destination.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        if destination.exists() or destination.is_symlink():
            raise HiveWarehouseError("report output already exists")
        os.replace(temporary, destination)
        return destination
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def _validate_experiment_report(report: Mapping[str, Any], report_file: str) -> dict[str, Any]:
    experiment_id = report.get("experiment_id")
    batch_id = report.get("batch_id")
    window = _validate_report_window(report.get("window"))
    items = report.get("items")
    count = report.get("repository_count")
    if (
        report.get("schema_version") != 1
        or report.get("status") != "success"
        or not _safe_identifier(experiment_id)
        or not isinstance(batch_id, str)
        or not _SAFE_RUN_ID.fullmatch(batch_id)
        or not isinstance(items, list)
        or not items
        or count != len(items)
        or report.get("eligible_repository_count") != count
        or report.get("excluded_repository_count") != 0
    ):
        raise HiveWarehouseError("experiment report is failed, incomplete, or invalid")

    repositories: set[str] = set()
    run_items: list[dict[str, Any]] = []
    slug_owners: dict[str, str] = {}
    for item in items:
        if not isinstance(item, Mapping):
            raise HiveWarehouseError("experiment report item is invalid")
        repo = item.get("repo")
        run_id = item.get("source_run_id")
        quality = item.get("data_quality")
        if (
            not isinstance(repo, str)
            or not _SAFE_REPOSITORY.fullmatch(repo)
            or repo.casefold() in repositories
            or item.get("eligible") is not True
            or not isinstance(run_id, str)
            or not _SAFE_RUN_ID.fullmatch(run_id)
            or not isinstance(quality, Mapping)
            or isinstance(quality.get("period_count"), bool)
            or not isinstance(quality.get("period_count"), int)
            or quality["period_count"] < 6
        ):
            raise HiveWarehouseError("experiment report contains an invalid or ineligible repository")
        repositories.add(repo.casefold())
        slug = _repo_slug(repo)
        previous_repo = slug_owners.setdefault(slug, repo)
        if previous_repo != repo:
            raise HiveWarehouseError("repository directory slug is ambiguous")
        run_items.append({"repo": repo, "source_run_id": run_id, "data_quality": dict(quality)})
    return {
        "experiment_id": experiment_id,
        "batch_id": batch_id,
        "window": window,
        "report_file": report_file,
        "items": run_items,
    }


def _validate_report_window(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise HiveWarehouseError("experiment report window is invalid")
    since_text = value.get("since")
    until_text = value.get("until")
    if not isinstance(since_text, str) or not isinstance(until_text, str):
        raise HiveWarehouseError("experiment report window dates are invalid")
    try:
        since = date.fromisoformat(since_text)
        until = date.fromisoformat(until_text)
    except (ValueError, OverflowError) as exc:
        raise HiveWarehouseError("experiment report window dates are invalid") from exc
    if since.isoformat() != since_text or until.isoformat() != until_text or since > until:
        raise HiveWarehouseError("experiment report window dates are invalid")
    start = datetime.combine(since, time.min, tzinfo=timezone.utc)
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc)
    normalized = {
        "since": since_text,
        "until": until_text,
        "start": _format_timestamp(start),
        "end_exclusive": _format_timestamp(end),
    }
    if any(value.get(key) != expected for key, expected in normalized.items()):
        raise HiveWarehouseError("experiment report window boundaries are inconsistent")
    return normalized


def _stage_run(
    *,
    payload: Path,
    experiment: Mapping[str, Any],
    item: Mapping[str, Any],
    processed_root: Path,
    curated_root: Path,
    attempt_id: str,
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    experiment_id = experiment["experiment_id"]
    window = experiment["window"]
    repo = item["repo"]
    run_id = item["source_run_id"]
    slug = _repo_slug(repo)
    stage_key = _experiment_stage_key(experiment_id)
    file_key = _source_file_key(repo, run_id)
    processed_dir = processed_root / slug / run_id
    curated_dir = curated_root / slug / run_id
    processed_manifest_path = processed_dir / "manifest.json"
    processed_manifest = _read_json_object(processed_manifest_path)
    _validate_processed_manifest_v2(processed_manifest, repo, run_id, window)

    hashes: list[dict[str, str]] = []
    resource_counts: dict[str, int] = {}
    collected_at_values: set[str] = set()
    _append_source_hash(hashes, "processed", experiment_id, repo, run_id, "manifest.json", processed_manifest_path)
    for table, filename in RESOURCE_FILES.items():
        source = processed_dir / filename
        _append_source_hash(hashes, "processed", experiment_id, repo, run_id, filename, source)
        destination = _stage_file_path_v2(payload, table, stage_key, file_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        count = _project_resource_file(
            source=source,
            destination=destination,
            resource=table,
            repo=repo,
            run_id=run_id,
            collected_at_values=collected_at_values,
        )
        stats = processed_manifest["resources"][table]
        if stats.get("written") != count:
            raise HiveWarehouseError("processed resource count does not match its manifest")
        resource_counts[table] = count

    summary_path = curated_dir / "summary.json"
    metrics_path = curated_dir / "metrics.jsonl"
    summary = _read_json_object(summary_path)
    metric_rows = _read_metrics_v2(metrics_path, repo, run_id, window)
    partial_periods = _validate_summary_v2(summary, repo, run_id, metric_rows, window)
    report_quality = item["data_quality"]
    if report_quality.get("period_count") != len(metric_rows):
        raise HiveWarehouseError("experiment report period count does not match curated metrics")
    declared_partial = report_quality.get("partial_window_periods")
    if declared_partial is not None and declared_partial != partial_periods:
        raise HiveWarehouseError("experiment report partial months do not match curated metrics")
    if collected_at_values and collected_at_values != {summary["snapshot"]["collected_at"]}:
        raise HiveWarehouseError("collection timestamps differ within a run")

    _append_source_hash(hashes, "curated", experiment_id, repo, run_id, "summary.json", summary_path)
    _append_source_hash(hashes, "curated", experiment_id, repo, run_id, "metrics.jsonl", metrics_path)
    summary_target = _stage_file_path_v2(payload, "run_summaries", stage_key, file_key)
    summary_target.parent.mkdir(parents=True, exist_ok=True)
    _write_jsonl(summary_target, [summary])
    metrics_target = _stage_file_path_v2(payload, "monthly_metrics", stage_key, file_key)
    metrics_target.parent.mkdir(parents=True, exist_ok=True)
    _write_jsonl(metrics_target, metric_rows)

    return ({
        "experiment_id": experiment_id,
        "batch_id": experiment["batch_id"],
        "window": window,
        "repo": repo,
        "source_run_id": run_id,
        "file_key": file_key,
        "processed_directory": f"{slug}/{run_id}",
        "curated_directory": f"{slug}/{run_id}",
        "resource_counts": resource_counts,
        "summary_rows": 1,
        "monthly_metric_rows": len(metric_rows),
        "periods": [row["period"] for row in metric_rows],
        "partial_window_periods": partial_periods,
    }, hashes)


def _validate_processed_manifest_v2(
    manifest: Mapping[str, Any], repo: str, run_id: str, window: Mapping[str, str]
) -> None:
    actual_window = manifest.get("window")
    resources = manifest.get("resources")
    if (
        manifest.get("schema_version") != 1
        or manifest.get("status") != "success"
        or manifest.get("repo") != repo
        or manifest.get("source_run_id") != run_id
        or not isinstance(actual_window, Mapping)
        or actual_window.get("start") != window["start"]
        or actual_window.get("end_exclusive") != window["end_exclusive"]
        or not isinstance(resources, Mapping)
    ):
        raise HiveWarehouseError("processed manifest identity, status, or window is invalid")
    for table in RESOURCE_FILES:
        stats = resources.get(table)
        if not isinstance(stats, Mapping) or stats.get("status") != "success":
            raise HiveWarehouseError("processed manifest resource status is invalid")
        _require_nonnegative_int(stats.get("written"), f"{table}.written")


def _read_metrics_v2(
    path: Path, repo: str, run_id: str, window: Mapping[str, str]
) -> list[dict[str, Any]]:
    window_start = _parse_timestamp(window["start"], "window.start")
    window_end = _parse_timestamp(window["end_exclusive"], "window.end_exclusive")
    rows: list[dict[str, Any]] = []
    try:
        handle = path.open("r", encoding="utf-8")
    except OSError as exc:
        raise HiveWarehouseError("curated metrics file is unavailable") from exc
    with handle:
        for line in handle:
            if not line.strip():
                raise HiveWarehouseError("curated metrics contains an empty line")
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise HiveWarehouseError("curated metrics contains invalid JSON") from exc
            if not isinstance(row, dict):
                raise HiveWarehouseError("curated metric row must be an object")
            period = row.get("period")
            match = _PERIOD.fullmatch(period) if isinstance(period, str) else None
            if not match:
                raise HiveWarehouseError("curated metric period is invalid")
            _validate_metric_row(row, repo, run_id, int(match.group(1)))
            bucket_start = _parse_timestamp(row["period_start"], "period_start")
            bucket_end = _parse_timestamp(row["period_end"], "period_end")
            if bucket_start >= window_end or bucket_end <= window_start:
                raise HiveWarehouseError("curated metric month does not intersect its experiment window")
            if rows and _next_month(rows[-1]["period"]) != period:
                raise HiveWarehouseError("curated metric months are duplicated or not contiguous")
            rows.append(row)
    if len(rows) < 6:
        raise HiveWarehouseError("curated run has fewer than six monthly metrics")
    return rows


def _validate_summary_v2(
    summary: Mapping[str, Any],
    repo: str,
    run_id: str,
    rows: Sequence[Mapping[str, Any]],
    window: Mapping[str, str],
) -> list[str]:
    totals = summary.get("totals")
    snapshot = summary.get("snapshot")
    if (
        summary.get("schema_version") != 1
        or summary.get("repo") != repo
        or summary.get("source_run_id") != run_id
        or summary.get("granularity") != "month"
        or summary.get("period_count") != len(rows)
        or not rows
        or not isinstance(summary.get("generated_at"), str)
        or not isinstance(totals, Mapping)
        or not isinstance(snapshot, Mapping)
    ):
        raise HiveWarehouseError("curated summary identity or structure is invalid")
    for field in ("contributor_count", "contribution_total", "collected_at"):
        if field not in snapshot:
            raise HiveWarehouseError("curated summary snapshot is incomplete")
    _parse_timestamp(summary["generated_at"], "generated_at")
    if (
        _parse_timestamp(summary.get("period_start"), "summary.period_start")
        != _parse_timestamp(rows[0]["period_start"], "period_start")
        or _parse_timestamp(summary.get("period_end"), "summary.period_end")
        != _parse_timestamp(rows[-1]["period_end"], "period_end")
    ):
        raise HiveWarehouseError("curated summary range does not match metrics")
    for field in SUMMARY_TOTAL_FIELDS:
        if field not in totals:
            raise HiveWarehouseError("curated summary totals are incomplete")
        if field == "pr_merge_rate":
            _validate_nullable_number(totals[field], field, 0, 1)
        else:
            _require_nonnegative_int(totals[field], field)
    for field in ("contributor_count", "contribution_total"):
        _require_nonnegative_int(snapshot.get(field), f"snapshot.{field}")
    if snapshot.get("collected_at") is not None:
        _parse_timestamp(snapshot["collected_at"], "snapshot.collected_at")

    partial: list[str] = []
    window_start = _parse_timestamp(window["start"], "window.start")
    window_end = _parse_timestamp(window["end_exclusive"], "window.end_exclusive")
    for row in rows:
        month_start = _parse_timestamp(row["period_start"], "period_start")
        month_end = _parse_timestamp(row["period_end"], "period_end")
        if month_start < window_start or month_end > window_end:
            partial.append(row["period"])
    return partial


def _validate_stage_manifest_v2(manifest: Mapping[str, Any]) -> None:
    attempt_id = manifest.get("attempt_id")
    _require_attempt_id(attempt_id)
    experiment_ids = manifest.get("experiment_ids")
    experiments = manifest.get("experiments")
    runs = manifest.get("runs")
    if (
        manifest.get("schema_version") != 2
        or not isinstance(experiment_ids, list)
        or not experiment_ids
        or not isinstance(experiments, list)
        or not isinstance(runs, list)
        or len(experiment_ids) != len(experiments)
        or [item.get("experiment_id") if isinstance(item, Mapping) else None for item in experiments] != experiment_ids
    ):
        raise HiveWarehouseError("v2 staging manifest is incomplete")
    if any(not _safe_identifier(value) for value in experiment_ids) or len(set(experiment_ids)) != len(experiment_ids):
        raise HiveWarehouseError("v2 staging experiment identifiers are invalid")

    expected_runs: dict[tuple[str, str, str], Mapping[str, Any]] = {}
    report_metadata: dict[str, Mapping[str, Any]] = {}
    for experiment in experiments:
        if not isinstance(experiment, Mapping):
            raise HiveWarehouseError("v2 staging experiment entry is invalid")
        experiment_id = experiment.get("experiment_id")
        batch_id = experiment.get("batch_id")
        if not _safe_identifier(experiment_id) or not isinstance(batch_id, str) or not _SAFE_RUN_ID.fullmatch(batch_id):
            raise HiveWarehouseError("v2 staging experiment identity is invalid")
        if experiment.get("stage_key") != _experiment_stage_key(experiment_id):
            raise HiveWarehouseError("v2 staging experiment directory key is invalid")
        window = _validate_report_window(experiment.get("window"))
        repositories = experiment.get("repositories")
        if not isinstance(repositories, list) or not repositories:
            raise HiveWarehouseError("v2 staging repository list is invalid")
        if experiment.get("repository_count") != len(repositories):
            raise HiveWarehouseError("v2 staging repository count is invalid")
        if not isinstance(experiment.get("report_file"), str) or not experiment["report_file"]:
            raise HiveWarehouseError("v2 staging report file label is invalid")
        repo_seen: set[str] = set()
        for item in repositories:
            if not isinstance(item, Mapping):
                raise HiveWarehouseError("v2 staging repository entry is invalid")
            repo, run_id = item.get("repo"), item.get("source_run_id")
            if (
                not isinstance(repo, str)
                or not _SAFE_REPOSITORY.fullmatch(repo)
                or repo.casefold() in repo_seen
                or not isinstance(run_id, str)
                or not _SAFE_RUN_ID.fullmatch(run_id)
            ):
                raise HiveWarehouseError("v2 staging repository identity is invalid")
            repo_seen.add(repo.casefold())
            key = (experiment_id, repo, run_id)
            if key in expected_runs:
                raise HiveWarehouseError("v2 staging source run is duplicated")
            expected_runs[key] = {"window": window}
        report_metadata[experiment_id] = experiment

    seen_source_runs: set[tuple[str, str]] = set()
    seen_file_keys: set[tuple[str, str]] = set()
    seen_run_keys: set[tuple[str, str, str]] = set()
    table_counts = {table: {exp_id: 0 for exp_id in experiment_ids} for table in TABLE_NAMES}
    for run in runs:
        if not isinstance(run, Mapping):
            raise HiveWarehouseError("v2 staging run entry is invalid")
        experiment_id, repo, run_id = run.get("experiment_id"), run.get("repo"), run.get("source_run_id")
        key = (experiment_id, repo, run_id)
        if key not in expected_runs or key in seen_run_keys:
            raise HiveWarehouseError("v2 staging run does not match its experiment report")
        seen_run_keys.add(key)
        source_key = (repo.casefold(), run_id.casefold())
        if source_key in seen_source_runs:
            raise HiveWarehouseError("v2 staging source run appears more than once")
        seen_source_runs.add(source_key)
        expected_file_key = _source_file_key(repo, run_id)
        file_key = run.get("file_key")
        file_key_identity = (experiment_id, file_key)
        if file_key != expected_file_key or file_key_identity in seen_file_keys:
            raise HiveWarehouseError("v2 staging file identity is invalid or duplicated")
        seen_file_keys.add(file_key_identity)
        slug = _repo_slug(repo)
        relative = f"{slug}/{run_id}"
        if (
            run.get("processed_directory") != relative
            or run.get("curated_directory") != relative
            or run.get("window") != expected_runs[key]["window"]
            or run.get("batch_id") != report_metadata[experiment_id]["batch_id"]
            or run.get("summary_rows") != 1
            or not isinstance(run.get("periods"), list)
            or len(run["periods"]) < 6
            or run.get("monthly_metric_rows") != len(run["periods"])
            or not isinstance(run.get("partial_window_periods"), list)
            or not isinstance(run.get("resource_counts"), Mapping)
            or set(run["resource_counts"]) != set(RESOURCE_FILES)
        ):
            raise HiveWarehouseError("v2 staging run identity or count is invalid")
        period_set: set[str] = set()
        window_start = _parse_timestamp(run["window"]["start"], "window.start")
        window_end = _parse_timestamp(run["window"]["end_exclusive"], "window.end_exclusive")
        actual_partial: list[str] = []
        for period in run["periods"]:
            match = _PERIOD.fullmatch(period) if isinstance(period, str) else None
            if not match or period in period_set:
                raise HiveWarehouseError("v2 staging periods are invalid")
            period_set.add(period)
            month_start = datetime(int(match.group(1)), int(match.group(2)), 1, tzinfo=timezone.utc)
            next_year, next_month = _next_month_parts(int(match.group(1)), int(match.group(2)))
            month_end = datetime(next_year, next_month, 1, tzinfo=timezone.utc)
            if month_start >= window_end or month_end <= window_start:
                raise HiveWarehouseError("v2 staging period does not intersect its window")
            if month_start < window_start or month_end > window_end:
                actual_partial.append(period)
        if run["partial_window_periods"] != actual_partial:
            raise HiveWarehouseError("v2 staging partial-window month list is invalid")
        for table, count in run["resource_counts"].items():
            _require_nonnegative_int(count, f"{table} record count")
            table_counts[table][experiment_id] += count
        table_counts["run_summaries"][experiment_id] += 1
        table_counts["monthly_metrics"][experiment_id] += len(run["periods"])

    if set(expected_runs) != seen_run_keys:
        raise HiveWarehouseError("v2 staging run set is incomplete")
    if manifest.get("table_experiment_counts") != table_counts:
        raise HiveWarehouseError("v2 staging record count summary is invalid")

    hashes = manifest.get("input_hashes")
    if not isinstance(hashes, list) or len(hashes) != len(runs) * 8:
        raise HiveWarehouseError("v2 staging source hash list is incomplete")
    expected_hash_keys = {
        (layer, run["experiment_id"], run["repo"], run["source_run_id"], filename)
        for run in runs
        for layer, filenames in _HASH_FILES.items()
        for filename in filenames
    }
    actual_hash_keys: set[tuple[str, str, str, str, str]] = set()
    for entry in hashes:
        if not isinstance(entry, Mapping):
            raise HiveWarehouseError("v2 staging source hash entry is invalid")
        layer, experiment_id = entry.get("layer"), entry.get("experiment_id")
        repo, run_id, filename, digest = (
            entry.get("repo"), entry.get("source_run_id"), entry.get("file"), entry.get("sha256")
        )
        key = (layer, experiment_id, repo, run_id, filename)
        if (
            key not in expected_hash_keys
            or key in actual_hash_keys
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise HiveWarehouseError("v2 staging source hash identity is invalid")
        actual_hash_keys.add(key)
    if actual_hash_keys != expected_hash_keys:
        raise HiveWarehouseError("v2 staging source hash set is incomplete")


def _compare_counts_v2(stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    rows = _read_csv(csv_text, ("dataset", "experiment_id", "repo", "row_count"))
    expected: dict[tuple[str, str, str], int] = {}
    for run in stage["runs"]:
        exp_id, repo = run["experiment_id"], run["repo"]
        for table, count in run["resource_counts"].items():
            expected[(table, exp_id, repo)] = count
        expected[("run_summaries", exp_id, repo)] = 1
        expected[("monthly_metrics", exp_id, repo)] = run["monthly_metric_rows"]
    actual: dict[tuple[str, str, str], int] = {}
    for row in rows:
        try:
            key = (row["dataset"], row["experiment_id"], row["repo"])
            count = int(row["row_count"])
        except (KeyError, TypeError, ValueError) as exc:
            raise HiveWarehouseError("Hive v2 count query returned invalid values") from exc
        if key in actual or count < 0:
            raise HiveWarehouseError("Hive v2 count query contains duplicate or invalid rows")
        actual[key] = count
    for key in sorted(set(expected) | set(actual)):
        if expected.get(key, 0) != actual.get(key, 0):
            mismatches.append({"dataset": "counts", "table": key[0], "experiment_id": key[1], "repo": key[2], "field": "row_count"})


def _compare_summaries_v2(stage_root: Path, stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    fields = (
        "experiment_id", "repo", "source_run_id", "period_count", "period_start", "period_end",
        *(f"total_{field}" for field in SUMMARY_TOTAL_FIELDS),
        "contributor_count", "contribution_total", "collected_at",
    )
    rows = _read_csv(csv_text, fields)
    expected = _expected_rows_v2(stage_root, stage, "run_summaries")
    actual = _key_rows_v2(rows, ("experiment_id", "repo", "source_run_id"), "summaries")
    _compare_keys_v2(expected, actual, "summaries", mismatches)
    for key in sorted(set(expected) & set(actual)):
        doc, row = expected[key], actual[key]
        simple = {
            "period_count": doc["period_count"],
            "period_start": doc["period_start"],
            "period_end": doc["period_end"],
            "contributor_count": doc["snapshot"]["contributor_count"],
            "contribution_total": doc["snapshot"]["contribution_total"],
            "collected_at": doc["snapshot"]["collected_at"],
        }
        for field, value in simple.items():
            if not _same_csv_value(row.get(field), value, integer=field in {"period_count", "contributor_count", "contribution_total"}):
                _append_mismatch_v2(mismatches, "summaries", key, None, field)
        for field in SUMMARY_TOTAL_FIELDS:
            if not _same_csv_value(row.get(f"total_{field}"), doc["totals"][field], decimal=field == "pr_merge_rate", nullable=True):
                _append_mismatch_v2(mismatches, "summaries", key, None, f"totals.{field}")


def _compare_metrics_v2(stage_root: Path, stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    fields = ("experiment_id", "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS)
    rows = _read_csv(csv_text, fields)
    expected = _expected_rows_v2(stage_root, stage, "monthly_metrics", period_key=True)
    actual = _key_rows_v2(rows, ("experiment_id", "repo", "source_run_id", "period"), "metrics")
    _compare_keys_v2(expected, actual, "metrics", mismatches)
    for key in sorted(set(expected) & set(actual)):
        doc, row = expected[key], actual[key]
        for field in ("period_start", "period_end"):
            if row.get(field) != doc.get(field):
                _append_mismatch_v2(mismatches, "metrics", key, key[3], field)
        for field in METRIC_FIELDS:
            decimal = field in METRIC_DECIMAL_FIELDS
            if not _same_csv_value(row.get(field), doc.get(field), integer=not decimal, decimal=decimal, nullable=True):
                _append_mismatch_v2(mismatches, "metrics", key, key[3], field)


def _compare_grouped_v2(stage_root: Path, stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    sum_fields = (
        "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
        "pr_closed_count", "pr_merged_count", "release_count",
        "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
    )
    rows = _read_csv(csv_text, (
        "experiment_id", "repo", "month_count", *sum_fields,
        "active_contributor_peak", "pr_merge_rate",
    ))
    actual = _key_rows_v2(rows, ("experiment_id", "repo"), "grouped")
    expected_summaries = _expected_rows_v2(stage_root, stage, "run_summaries")
    expected = {(key[0], key[1]): value for key, value in expected_summaries.items()}
    _compare_keys_v2(expected, actual, "grouped", mismatches)
    for key in sorted(set(expected) & set(actual)):
        doc, row = expected[key], actual[key]
        if not _same_csv_value(row.get("month_count"), doc["period_count"], integer=True):
            _append_mismatch_v2(mismatches, "grouped", key, None, "month_count")
        for field in sum_fields:
            if not _same_csv_value(row.get(field), doc["totals"][field], integer=True):
                _append_mismatch_v2(mismatches, "grouped", key, None, field)
        if not _same_csv_value(
            row.get("active_contributor_peak"),
            doc["totals"]["active_contributor_peak"],
            integer=True,
        ):
            _append_mismatch_v2(mismatches, "grouped", key, None, "active_contributor_peak")
        if not _same_csv_value(row.get("pr_merge_rate"), doc["totals"]["pr_merge_rate"], decimal=True, nullable=True):
            _append_mismatch_v2(mismatches, "grouped", key, None, "pr_merge_rate")


def _expected_rows_v2(
    stage_root: Path, stage: Mapping[str, Any], table: str, *, period_key: bool = False
) -> dict[tuple[str, ...], Mapping[str, Any]]:
    result: dict[tuple[str, ...], Mapping[str, Any]] = {}
    stage_keys = {item["experiment_id"]: item["stage_key"] for item in stage["experiments"]}
    for run in stage["runs"]:
        path = _stage_file_path_v2(
            stage_root,
            table,
            stage_keys[run["experiment_id"]],
            run["file_key"],
        )
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise HiveWarehouseError("v2 staged file is missing") from exc
        for line in lines:
            if not line:
                continue
            try:
                doc = json.loads(line)
            except json.JSONDecodeError as exc:
                raise HiveWarehouseError("v2 staged file contains invalid JSON") from exc
            if not isinstance(doc, Mapping):
                raise HiveWarehouseError("v2 staged row must be an object")
            key = (run["experiment_id"], run["repo"], run["source_run_id"])
            if period_key:
                key += (doc.get("period"),)
            if key in result:
                raise HiveWarehouseError("v2 staged document identity is duplicated")
            result[key] = doc
    return result


def _key_rows_v2(rows: Sequence[Mapping[str, str]], fields: Sequence[str], dataset: str) -> dict[tuple[str, ...], Mapping[str, str]]:
    result: dict[tuple[str, ...], Mapping[str, str]] = {}
    for row in rows:
        key = tuple(row[field] for field in fields)
        if key in result:
            raise HiveWarehouseError(f"Hive v2 {dataset} query returned duplicate keys")
        result[key] = row
    return result


def _compare_keys_v2(
    expected: Mapping[tuple[str, ...], Any],
    actual: Mapping[tuple[str, ...], Any],
    dataset: str,
    mismatches: list[dict[str, Any]],
) -> None:
    for key in sorted(set(expected) - set(actual)):
        mismatches.append({"dataset": dataset, "experiment_id": key[0], "repo": key[1], "field": "missing_row"})
    for key in sorted(set(actual) - set(expected)):
        mismatches.append({"dataset": dataset, "experiment_id": key[0], "repo": key[1], "field": "unexpected_row"})


def _append_mismatch_v2(
    mismatches: list[dict[str, Any]], dataset: str, key: tuple[str, ...], period: str | None, field: str
) -> None:
    entry: dict[str, Any] = {
        "dataset": dataset,
        "experiment_id": key[0],
        "repo": key[1],
        "field": field,
    }
    if len(key) > 2:
        entry["source_run_id"] = key[2]
    if period is not None:
        entry["period"] = period
    mismatches.append(entry)


def _verify_source_hashes_v2(
    stage: Mapping[str, Any], processed_root: Path, curated_root: Path
) -> tuple[bool, int]:
    changed = 0
    for entry in stage["input_hashes"]:
        base = processed_root if entry["layer"] == "processed" else curated_root
        source = base / _repo_slug(entry["repo"]) / entry["source_run_id"] / entry["file"]
        try:
            actual = _sha256_file(source)
        except HiveWarehouseError:
            changed += 1
            continue
        if actual != entry["sha256"]:
            changed += 1
    return changed == 0, changed


def _append_source_hash(
    hashes: list[dict[str, str]],
    layer: str,
    experiment_id: str,
    repo: str,
    run_id: str,
    filename: str,
    source: Path,
) -> None:
    hashes.append({
        "layer": layer,
        "experiment_id": experiment_id,
        "repo": repo,
        "source_run_id": run_id,
        "file": filename,
        "sha256": _sha256_file(source),
    })


def _stage_file_path_v2(root: Path, table: str, stage_key: str, file_key: str) -> Path:
    return root / "tables" / table / f"experiment_key={stage_key}" / f"{file_key}.jsonl"


def _experiment_stage_key(experiment_id: str) -> str:
    return hashlib.sha256(experiment_id.encode("utf-8")).hexdigest()[:16]


def _source_file_key(repo: str, run_id: str) -> str:
    return hashlib.sha256(f"{repo}\0{run_id}".encode("utf-8")).hexdigest()[:24]


def _safe_identifier(value: Any) -> bool:
    return isinstance(value, str) and value not in {".", ".."} and bool(_SAFE_EXPERIMENT_ID.fullmatch(value))


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _next_month(period: str) -> str:
    match = _PERIOD.fullmatch(period)
    if not match:
        raise HiveWarehouseError("curated metric period is invalid")
    year, month = int(match.group(1)), int(match.group(2))
    next_year, next_month = _next_month_parts(year, month)
    return f"{next_year:04d}-{next_month:02d}"


def _next_month_parts(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)
