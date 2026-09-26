"""Prepare and validate an isolated Hive copy of fixed annual experiment data."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Sequence


EXPECTED_REPOSITORIES = (
    "django/django",
    "fastapi/fastapi",
    "pandas-dev/pandas",
    "pallets/flask",
    "psf/requests",
)
EXPECTED_YEARS = (2024, 2025)
HIVE_BASE_URI = "hdfs://namenode:8020/project-health/hive"
RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}
RESOURCE_NAMES = {
    "commits": "commit",
    "issues": "issue",
    "pull_requests": "pull_request",
    "contributors": "contributor",
    "releases": "release",
}
RESOURCE_COLUMNS: dict[str, tuple[str, ...]] = {
    "commits": (
        "schema_version", "resource", "repo", "source_run_id", "record_id",
        "event_time", "collected_at", "actor_login", "sha", "message",
        "author_login", "committer_login", "parent_count", "page_url",
    ),
    "issues": (
        "schema_version", "resource", "repo", "source_run_id", "record_id",
        "event_time", "collected_at", "actor_login", "number", "title", "state",
        "updated_at", "closed_at", "comments", "author_login", "label_names",
    ),
    "pull_requests": (
        "schema_version", "resource", "repo", "source_run_id", "record_id",
        "event_time", "collected_at", "actor_login", "number", "title", "state",
        "draft", "updated_at", "closed_at", "merged_at", "author_login",
        "base_ref", "head_ref",
    ),
    "contributors": (
        "schema_version", "resource", "repo", "source_run_id", "record_id",
        "event_time", "collected_at", "actor_login", "user_id", "login",
        "contributions", "type",
    ),
    "releases": (
        "schema_version", "resource", "repo", "source_run_id", "record_id",
        "event_time", "collected_at", "actor_login", "release_id", "tag_name",
        "name", "created_at", "published_at", "draft", "prerelease", "author_login",
    ),
}
TABLE_NAMES = (*RESOURCE_FILES.keys(), "run_summaries", "monthly_metrics")
EXPECTED_STACK_VERSIONS = {
    "hive": "4.2.1",
    "hadoop": "3.4.1",
    "postgres": "17.11-bookworm",
    "postgres_jdbc": "42.7.5",
}
METRIC_FIELDS = (
    "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
    "pr_closed_count", "pr_merged_count", "pr_merge_rate",
    "active_contributor_count", "release_count",
    "issue_closed_duration_sample_count", "issue_closed_median_days",
    "pr_merged_duration_sample_count", "pr_merged_median_days",
)
METRIC_COUNT_FIELDS = tuple(
    field for field in METRIC_FIELDS if field.endswith("_count")
)
METRIC_DECIMAL_FIELDS = (
    "pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days",
)
SUMMARY_TOTAL_FIELDS = (
    "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
    "pr_closed_count", "pr_merged_count", "release_count", "pr_merge_rate",
    "active_contributor_peak", "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
)
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
ATTEMPT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class HiveWarehouseError(ValueError):
    """Raised when a source run or Hive query result violates the contract."""


def prepare_hive_stage(
    *,
    report_2024: Path,
    report_2025: Path,
    processed_root: Path,
    curated_root: Path,
    staging_dir: Path,
    attempt_id: str,
) -> Path:
    """Validate exactly the ten annual-report runs and stage safe JSONL projections."""

    _require_attempt_id(attempt_id)
    target = Path(staging_dir)
    if target.exists() or target.is_symlink():
        raise HiveWarehouseError("staging target already exists")

    reports = {
        2024: _read_annual_report(Path(report_2024), 2024, "health-v1-2024"),
        2025: _read_annual_report(
            Path(report_2025), 2025, "health-v1-2025"
        ),
    }
    all_items: list[tuple[int, Mapping[str, Any]]] = []
    for year in EXPECTED_YEARS:
        all_items.extend((year, item) for item in reports[year]["items"])

    target.parent.mkdir(parents=True, exist_ok=True)
    temp_parent = Path(tempfile.mkdtemp(prefix="hive-stage-", dir=target.parent))
    payload = temp_parent / "payload"
    payload.mkdir()
    run_entries: list[dict[str, Any]] = []
    source_hashes: list[dict[str, str]] = []
    table_year_counts: dict[str, dict[str, int]] = {
        table: {str(year): 0 for year in EXPECTED_YEARS} for table in TABLE_NAMES
    }

    try:
        for year, item in all_items:
            repo = item["repo"]
            run_id = item["source_run_id"]
            slug = _repo_slug(repo)
            processed_dir = Path(processed_root) / slug / run_id
            curated_dir = Path(curated_root) / slug / run_id
            processed_manifest_path = processed_dir / "manifest.json"
            processed_manifest = _read_json_object(processed_manifest_path)
            _validate_processed_manifest(processed_manifest, repo, run_id, year)

            processed_relative = f"{slug}/{run_id}"
            curated_relative = f"{slug}/{run_id}"
            hashes_for_run: list[dict[str, str]] = []
            resource_counts: dict[str, int] = {}
            collected_at_values: set[str] = set()

            _record_source_hash(
                source_hashes, hashes_for_run, "processed", repo, run_id,
                "manifest.json", processed_manifest_path,
            )
            for table, filename in RESOURCE_FILES.items():
                source = processed_dir / filename
                source_hash = _sha256_file(source)
                _append_hash(source_hashes, hashes_for_run, "processed", repo, run_id, filename, source_hash)
                destination = _stage_file_path(payload, table, attempt_id, year, slug, run_id)
                destination.parent.mkdir(parents=True, exist_ok=True)
                count = _project_resource_file(
                    source=source,
                    destination=destination,
                    resource=table,
                    repo=repo,
                    run_id=run_id,
                    collected_at_values=collected_at_values,
                )
                declared = processed_manifest.get("resources", {}).get(table, {})
                if declared.get("status") != "success" or declared.get("written") != count:
                    raise HiveWarehouseError("processed resource count does not match its manifest")
                resource_counts[table] = count
                table_year_counts[table][str(year)] += count

            summary_path = curated_dir / "summary.json"
            metrics_path = curated_dir / "metrics.jsonl"
            summary = _read_json_object(summary_path)
            _validate_summary(summary, repo, run_id, year)
            metric_rows = _read_metrics(metrics_path, repo, run_id, year)
            if len(metric_rows) != 12 or summary.get("period_count") != len(metric_rows):
                raise HiveWarehouseError("curated run must contain twelve monthly metric rows")
            snapshot_time = summary.get("snapshot", {}).get("collected_at")
            if collected_at_values and collected_at_values != {snapshot_time}:
                raise HiveWarehouseError("collection timestamps differ within a run")

            _record_source_hash(
                source_hashes, hashes_for_run, "curated", repo, run_id,
                "summary.json", summary_path,
            )
            _record_source_hash(
                source_hashes, hashes_for_run, "curated", repo, run_id,
                "metrics.jsonl", metrics_path,
            )
            summary_target = _stage_file_path(
                payload, "run_summaries", attempt_id, year, slug, run_id
            )
            summary_target.parent.mkdir(parents=True, exist_ok=True)
            _write_jsonl(summary_target, [summary])
            metrics_target = _stage_file_path(
                payload, "monthly_metrics", attempt_id, year, slug, run_id
            )
            metrics_target.parent.mkdir(parents=True, exist_ok=True)
            _write_jsonl(metrics_target, metric_rows)
            table_year_counts["run_summaries"][str(year)] += 1
            table_year_counts["monthly_metrics"][str(year)] += len(metric_rows)

            run_entries.append(
                {
                    "repo": repo,
                    "experiment_year": year,
                    "source_run_id": run_id,
                    "processed_directory": processed_relative,
                    "curated_directory": curated_relative,
                    "resource_counts": resource_counts,
                    "summary_rows": 1,
                    "monthly_metric_rows": len(metric_rows),
                    "source_sha256": {
                        entry["file"]: entry["sha256"] for entry in hashes_for_run
                    },
                }
            )

        stage_manifest = {
            "schema_version": 1,
            "attempt_id": attempt_id,
            "generated_at": _now_utc(),
            "experiment_ids": ["health-v1-2024", "health-v1-2025"],
            "batch_ids": {str(year): reports[year]["batch_id"] for year in EXPECTED_YEARS},
            "windows": {str(year): reports[year]["window"] for year in EXPECTED_YEARS},
            "runs": run_entries,
            "table_year_counts": table_year_counts,
            "input_hashes": source_hashes,
        }
        _write_json(payload / "stage_manifest.json", stage_manifest)
        _write_text(payload / "register_partitions.sql", render_partition_sql(attempt_id))
        for name, query in render_validation_queries(attempt_id).items():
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


def render_partition_sql(attempt_id: str) -> str:
    """Return explicit, attempt-scoped partition registrations for all seven tables."""

    _require_attempt_id(attempt_id)
    statements = []
    for table in TABLE_NAMES:
        for year in EXPECTED_YEARS:
            location = (
                f"{HIVE_BASE_URI}/attempts/{attempt_id}/tables/{table}/"
                f"attempt_id={attempt_id}/experiment_year={year}"
            )
            statements.append(
                f"ALTER TABLE project_health.{table} ADD IF NOT EXISTS PARTITION "
                f"(attempt_id='{attempt_id}', experiment_year={year}) "
                f"LOCATION '{location}';"
            )
    return "\n".join(statements) + "\n"


def render_validation_queries(attempt_id: str) -> dict[str, str]:
    """Build deterministic read-only SQL statements for one safe attempt identifier."""

    _require_attempt_id(attempt_id)
    count_branches = [
        f"SELECT '{table}' AS dataset, experiment_year, repo, COUNT(*) AS row_count "
        f"FROM project_health.{table} WHERE attempt_id='{attempt_id}' "
        "GROUP BY experiment_year, repo"
        for table in TABLE_NAMES
    ]
    summary_fields = [
        "experiment_year", "repo", "source_run_id", "period_count", "period_start",
        "period_end",
        *(f"totals.{field} AS total_{field}" for field in SUMMARY_TOTAL_FIELDS),
        "snapshot.contributor_count AS contributor_count",
        "snapshot.contribution_total AS contribution_total",
        "snapshot.collected_at AS collected_at",
    ]
    metrics_fields = [
        "experiment_year", "repo", "source_run_id", "period", "period_start", "period_end",
        *METRIC_FIELDS,
    ]
    grouped_fields = [
        "experiment_year", "repo", "COUNT(*) AS month_count",
        *(f"SUM({field}) AS {field}" for field in (
            "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
            "pr_closed_count", "pr_merged_count", "release_count",
            "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
        )),
        "CASE WHEN SUM(pr_closed_count)=0 THEN NULL "
        "ELSE ROUND(SUM(pr_merged_count)/SUM(pr_closed_count), 4) END AS pr_merge_rate",
    ]
    return {
        "counts": "\nUNION ALL\n".join(count_branches)
        + "\nORDER BY dataset, experiment_year, repo",
        "summaries": (
            "SELECT " + ", ".join(summary_fields)
            + " FROM project_health.run_summaries"
            + f" WHERE attempt_id='{attempt_id}' ORDER BY experiment_year, repo"
        ),
        "metrics": (
            "SELECT " + ", ".join(metrics_fields)
            + " FROM project_health.monthly_metrics"
            + f" WHERE attempt_id='{attempt_id}' ORDER BY experiment_year, repo, period"
        ),
        "grouped": (
            "SELECT " + ", ".join(grouped_fields)
            + " FROM project_health.monthly_metrics"
            + f" WHERE attempt_id='{attempt_id}' GROUP BY experiment_year, repo"
            + " ORDER BY experiment_year, repo"
        ),
    }


def verify_hive_results(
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
    """Compare all source row counts, summaries and monthly metrics to Hive output."""

    stage_root = Path(staging_dir)
    stage_manifest = _read_json_object(stage_root / "stage_manifest.json")
    _validate_stage_manifest(stage_manifest)
    attempt_id = stage_manifest["attempt_id"]
    safe_versions = _validated_stack_versions(versions)

    mismatches: list[dict[str, Any]] = []
    _compare_count_csv(stage_manifest, counts_csv, mismatches)
    _compare_summary_csv(stage_root, stage_manifest, summaries_csv, mismatches)
    _compare_metrics_csv(stage_root, stage_manifest, metrics_csv, mismatches)
    _compare_grouped_csv(stage_root, stage_manifest, grouped_csv, mismatches)
    source_hashes_unchanged, changed_hash_count = _verify_source_hashes(
        stage_manifest, Path(processed_root), Path(curated_root)
    )

    table_counts = {
        table: {
            str(year): sum(
                run["resource_counts"].get(table, 0)
                if table in RESOURCE_FILES
                else run["summary_rows"] if table == "run_summaries"
                else run["monthly_metric_rows"]
                for run in stage_manifest["runs"]
                if run["experiment_year"] == year
            )
            for year in EXPECTED_YEARS
        }
        for table in TABLE_NAMES
    }
    mismatch_count = len(mismatches) + changed_hash_count
    return {
        "schema_version": 1,
        "attempt_id": attempt_id,
        "generated_at": _now_utc(),
        "status": "success" if mismatch_count == 0 else "failed",
        "stack": safe_versions,
        "experiment_ids": stage_manifest.get("experiment_ids"),
        "batch_ids": stage_manifest.get("batch_ids"),
        "windows": stage_manifest.get("windows"),
        "repository_count": len(EXPECTED_REPOSITORIES),
        "run_count": len(stage_manifest["runs"]),
        "table_counts": table_counts,
        "summary_rows": table_counts["run_summaries"]["2024"] + table_counts["run_summaries"]["2025"],
        "monthly_metric_rows": table_counts["monthly_metrics"]["2024"] + table_counts["monthly_metrics"]["2025"],
        "metric_fields_compared": list(METRIC_FIELDS),
        "comparison": {
            "count_mismatch_count": sum(1 for item in mismatches if item["dataset"] == "counts"),
            "summary_mismatch_count": sum(1 for item in mismatches if item["dataset"] == "summaries"),
            "monthly_mismatch_count": sum(1 for item in mismatches if item["dataset"] == "metrics"),
            "grouped_mismatch_count": sum(1 for item in mismatches if item["dataset"] == "grouped"),
            "source_hash_mismatch_count": changed_hash_count,
            "source_hashes_unchanged": source_hashes_unchanged,
            "mismatch_count": mismatch_count,
            "mismatches": mismatches,
        },
        "provisional": True,
    }


def write_report_atomic(output_file: Path, report: Mapping[str, Any]) -> Path:
    """Write one ignored report atomically without replacing an existing file."""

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


def _read_annual_report(path: Path, year: int, expected_id: str) -> dict[str, Any]:
    report = _read_json_object(path)
    window = report.get("window")
    expected_start = f"{year}-01-01T00:00:00Z"
    expected_end = f"{year + 1}-01-01T00:00:00Z"
    if (
        report.get("schema_version") != 1
        or report.get("status") != "success"
        or report.get("experiment_id") != expected_id
        or not isinstance(report.get("batch_id"), str)
        or not RUN_ID_PATTERN.fullmatch(report["batch_id"])
        or not isinstance(window, Mapping)
        or window.get("since") != f"{year}-01-01"
        or window.get("until") != f"{year}-12-31"
        or window.get("start") != expected_start
        or window.get("end_exclusive") != expected_end
        or report.get("repository_count") != len(EXPECTED_REPOSITORIES)
        or report.get("eligible_repository_count") != len(EXPECTED_REPOSITORIES)
        or report.get("excluded_repository_count") != 0
    ):
        raise HiveWarehouseError(f"annual experiment report for {year} is invalid")
    items = report.get("items")
    if not isinstance(items, list) or len(items) != len(EXPECTED_REPOSITORIES):
        raise HiveWarehouseError(f"annual experiment report for {year} has invalid items")
    found: dict[str, Mapping[str, Any]] = {}
    for item in items:
        if not isinstance(item, Mapping):
            raise HiveWarehouseError("annual experiment report item is invalid")
        repo = item.get("repo")
        run_id = item.get("source_run_id")
        if (
            repo not in EXPECTED_REPOSITORIES
            or repo in found
            or item.get("eligible") is not True
            or not isinstance(run_id, str)
            or not RUN_ID_PATTERN.fullmatch(run_id)
            or not isinstance(item.get("data_quality"), Mapping)
            or item["data_quality"].get("period_count") != 12
        ):
            raise HiveWarehouseError(f"annual experiment report for {year} has an invalid repository item")
        found[repo] = item
    if set(found) != set(EXPECTED_REPOSITORIES):
        raise HiveWarehouseError(f"annual experiment report for {year} has an unexpected repository set")
    return {"batch_id": report["batch_id"], "window": dict(window), "items": [found[repo] for repo in EXPECTED_REPOSITORIES]}


def _validated_stack_versions(versions: Mapping[str, str]) -> dict[str, str]:
    if dict(versions) != EXPECTED_STACK_VERSIONS:
        raise HiveWarehouseError("runtime version metadata does not match the pinned stack")
    return dict(EXPECTED_STACK_VERSIONS)


def _validate_stage_manifest(manifest: Mapping[str, Any]) -> None:
    attempt_id = manifest.get("attempt_id")
    _require_attempt_id(attempt_id)
    if (
        manifest.get("schema_version") != 1
        or manifest.get("experiment_ids") != ["health-v1-2024", "health-v1-2025"]
        or not isinstance(manifest.get("runs"), list)
        or len(manifest["runs"]) != len(EXPECTED_YEARS) * len(EXPECTED_REPOSITORIES)
        or not isinstance(manifest.get("batch_ids"), Mapping)
        or not isinstance(manifest.get("windows"), Mapping)
        or set(manifest["batch_ids"]) != {str(year) for year in EXPECTED_YEARS}
        or set(manifest["windows"]) != {str(year) for year in EXPECTED_YEARS}
    ):
        raise HiveWarehouseError("staging manifest is incomplete")

    expected_runs: dict[tuple[int, str], str] = {}
    for year in EXPECTED_YEARS:
        year_key = str(year)
        batch_id = manifest["batch_ids"].get(year_key)
        if not isinstance(batch_id, str) or not RUN_ID_PATTERN.fullmatch(batch_id):
            raise HiveWarehouseError("staging manifest batch identity is invalid")
        if manifest["windows"].get(year_key) != {
            "since": f"{year}-01-01",
            "until": f"{year}-12-31",
            "start": f"{year}-01-01T00:00:00Z",
            "end_exclusive": f"{year + 1}-01-01T00:00:00Z",
        }:
            raise HiveWarehouseError("staging manifest window is invalid")

    table_counts = {table: {str(year): 0 for year in EXPECTED_YEARS} for table in TABLE_NAMES}
    for run in manifest["runs"]:
        if not isinstance(run, Mapping):
            raise HiveWarehouseError("staging run entry is invalid")
        year = run.get("experiment_year")
        repo = run.get("repo")
        run_id = run.get("source_run_id")
        if (
            year not in EXPECTED_YEARS
            or repo not in EXPECTED_REPOSITORIES
            or not isinstance(run_id, str)
            or not RUN_ID_PATTERN.fullmatch(run_id)
            or (year, repo) in expected_runs
            or run.get("processed_directory") != f"{_repo_slug(repo)}/{run_id}"
            or run.get("curated_directory") != f"{_repo_slug(repo)}/{run_id}"
            or run.get("summary_rows") != 1
            or run.get("monthly_metric_rows") != 12
            or not isinstance(run.get("resource_counts"), Mapping)
            or set(run["resource_counts"]) != set(RESOURCE_FILES)
        ):
            raise HiveWarehouseError("staging run identity or path is invalid")
        for resource, count in run["resource_counts"].items():
            _require_nonnegative_int(count, f"{resource} row count")
            table_counts[resource][str(year)] += count
        table_counts["run_summaries"][str(year)] += 1
        table_counts["monthly_metrics"][str(year)] += 12
        expected_runs[(year, repo)] = run_id

    if set(expected_runs) != {(year, repo) for year in EXPECTED_YEARS for repo in EXPECTED_REPOSITORIES}:
        raise HiveWarehouseError("staging run cohort is incomplete")
    if manifest.get("table_year_counts") != table_counts:
        raise HiveWarehouseError("staging row-count summary is invalid")

    allowed_hash_files = {
        "processed": {"manifest.json", *RESOURCE_FILES.values()},
        "curated": {"summary.json", "metrics.jsonl"},
    }
    hashes = manifest.get("input_hashes")
    if not isinstance(hashes, list) or len(hashes) != 80:
        raise HiveWarehouseError("staging source hash list is incomplete")
    actual_hashes: set[tuple[str, str, str, str]] = set()
    for entry in hashes:
        if not isinstance(entry, Mapping):
            raise HiveWarehouseError("staging source hash entry is invalid")
        layer = entry.get("layer")
        repo = entry.get("repo")
        run_id = entry.get("source_run_id")
        filename = entry.get("file")
        digest = entry.get("sha256")
        if (
            layer not in allowed_hash_files
            or repo not in EXPECTED_REPOSITORIES
            or not isinstance(run_id, str)
            or not RUN_ID_PATTERN.fullmatch(run_id)
            or not isinstance(filename, str)
            or filename not in allowed_hash_files[layer]
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not any(expected_runs.get((year, repo)) == run_id for year in EXPECTED_YEARS)
        ):
            raise HiveWarehouseError("staging source hash identity is invalid")
        key = (layer, repo, run_id, filename)
        if key in actual_hashes:
            raise HiveWarehouseError("staging source hash entry is duplicated")
        actual_hashes.add(key)

    expected_hashes = {
        (layer, repo, run_id, filename)
        for (year, repo), run_id in expected_runs.items()
        for layer, filenames in allowed_hash_files.items()
        for filename in filenames
    }
    if actual_hashes != expected_hashes:
        raise HiveWarehouseError("staging source hash set is incomplete")


def _validate_processed_manifest(manifest: Mapping[str, Any], repo: str, run_id: str, year: int) -> None:
    start = f"{year}-01-01T00:00:00Z"
    end = f"{year + 1}-01-01T00:00:00Z"
    window = manifest.get("window")
    resources = manifest.get("resources")
    if (
        manifest.get("schema_version") != 1
        or manifest.get("status") != "success"
        or manifest.get("repo") != repo
        or manifest.get("source_run_id") != run_id
        or not isinstance(window, Mapping)
        or window.get("start") != start
        or window.get("end_exclusive") != end
        or not isinstance(resources, Mapping)
    ):
        raise HiveWarehouseError("processed manifest identity, status, or window is invalid")
    for table in RESOURCE_FILES:
        stats = resources.get(table)
        if not isinstance(stats, Mapping) or stats.get("status") != "success":
            raise HiveWarehouseError("processed manifest resource status is invalid")


def _validate_summary(summary: Mapping[str, Any], repo: str, run_id: str, year: int) -> None:
    if (
        summary.get("schema_version") != 1
        or summary.get("repo") != repo
        or summary.get("source_run_id") != run_id
        or not isinstance(summary.get("generated_at"), str)
        or summary.get("granularity") != "month"
        or summary.get("period_count") != 12
        or summary.get("period_start") != f"{year}-01-01T00:00:00Z"
        or summary.get("period_end") != f"{year + 1}-01-01T00:00:00Z"
        or not isinstance(summary.get("totals"), Mapping)
        or not isinstance(summary.get("snapshot"), Mapping)
    ):
        raise HiveWarehouseError("curated summary identity or structure is invalid")
    _parse_timestamp(summary["generated_at"], "generated_at")
    totals = summary["totals"]
    snapshot = summary["snapshot"]
    for field in SUMMARY_TOTAL_FIELDS:
        if field not in totals:
            raise HiveWarehouseError("curated summary totals are incomplete")
    for field in ("contributor_count", "contribution_total", "collected_at"):
        if field not in snapshot:
            raise HiveWarehouseError("curated summary snapshot is incomplete")
    for field in SUMMARY_TOTAL_FIELDS:
        if field == "pr_merge_rate":
            _validate_nullable_number(totals[field], field, 0, 1)
        else:
            _require_nonnegative_int(totals[field], field)
    expected_merge_rate = (
        round(totals["pr_merged_count"] / totals["pr_closed_count"], 4)
        if totals["pr_closed_count"]
        else None
    )
    if totals["pr_merge_rate"] != expected_merge_rate:
        raise HiveWarehouseError("curated summary pull request merge rate is inconsistent")
    _require_nonnegative_int(snapshot["contributor_count"], "snapshot.contributor_count")
    _require_nonnegative_int(snapshot["contribution_total"], "snapshot.contribution_total")
    if snapshot["collected_at"] is not None:
        _parse_timestamp(snapshot["collected_at"], "snapshot.collected_at")


def _read_metrics(path: Path, repo: str, run_id: str, year: int) -> list[dict[str, Any]]:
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
            _validate_metric_row(row, repo, run_id, year)
            rows.append(row)
    expected_periods = [f"{year}-{month:02d}" for month in range(1, 13)]
    if [row["period"] for row in rows] != expected_periods:
        raise HiveWarehouseError("curated metrics must contain ordered January-to-December rows")
    return rows


def _validate_metric_row(row: Mapping[str, Any], repo: str, run_id: str, year: int) -> None:
    required_fields = {
        "schema_version", "repo", "source_run_id", "period", "period_start", "period_end",
        *METRIC_FIELDS,
    }
    if (
        not required_fields.issubset(row)
        or row.get("schema_version") != 1
        or row.get("repo") != repo
        or row.get("source_run_id") != run_id
    ):
        raise HiveWarehouseError("curated metric identity is invalid")
    period = row.get("period")
    if not isinstance(period, str) or not re.fullmatch(rf"{year}-\d{{2}}", period):
        raise HiveWarehouseError("curated metric period is invalid")
    month = int(period[-2:])
    if not 1 <= month <= 12:
        raise HiveWarehouseError("curated metric period is invalid")
    start = f"{period}-01T00:00:00Z"
    end_year, end_month = (year + 1, 1) if month == 12 else (year, month + 1)
    end = f"{end_year}-{end_month:02d}-01T00:00:00Z"
    if row.get("period_start") != start or row.get("period_end") != end:
        raise HiveWarehouseError("curated metric month boundaries are invalid")
    for field in METRIC_COUNT_FIELDS:
        _require_nonnegative_int(row.get(field), field)
    _validate_nullable_number(row.get("pr_merge_rate"), "pr_merge_rate", 0, 1)
    for field in ("issue_closed_median_days", "pr_merged_median_days"):
        _validate_nullable_number(row.get(field), field, 0, None)
    for count_field, median_field in (
        ("issue_closed_duration_sample_count", "issue_closed_median_days"),
        ("pr_merged_duration_sample_count", "pr_merged_median_days"),
    ):
        if (row[count_field] == 0) != (row[median_field] is None):
            raise HiveWarehouseError("curated duration statistics are inconsistent")
    expected_merge_rate = (
        round(row["pr_merged_count"] / row["pr_closed_count"], 4)
        if row["pr_closed_count"]
        else None
    )
    if row["pr_merge_rate"] != expected_merge_rate:
        raise HiveWarehouseError("curated pull request merge rate is inconsistent")


def _project_resource_file(
    *,
    source: Path,
    destination: Path,
    resource: str,
    repo: str,
    run_id: str,
    collected_at_values: set[str],
) -> int:
    count = 0
    try:
        source_handle = source.open("r", encoding="utf-8")
    except OSError as exc:
        raise HiveWarehouseError("processed resource file is unavailable") from exc
    try:
        with source_handle, destination.open("x", encoding="utf-8", newline="\n") as target:
            for line in source_handle:
                if not line.strip():
                    raise HiveWarehouseError("processed resource contains an empty line")
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise HiveWarehouseError("processed resource contains invalid JSON") from exc
                if not isinstance(record, dict):
                    raise HiveWarehouseError("processed resource record must be an object")
                _validate_resource_record(record, resource, repo, run_id)
                collected_at_values.add(record["collected_at"])
                projected = {field: record.get(field) for field in RESOURCE_COLUMNS[resource]}
                target.write(json.dumps(projected, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
                target.write("\n")
                count += 1
    except OSError as exc:
        raise HiveWarehouseError("unable to stage processed resource") from exc
    return count


def _validate_resource_record(record: Mapping[str, Any], resource: str, repo: str, run_id: str) -> None:
    if (
        not set(RESOURCE_COLUMNS[resource]).issubset(record)
        or record.get("schema_version") != 1
        or record.get("resource") != RESOURCE_NAMES[resource]
        or record.get("repo") != repo
        or record.get("source_run_id") != run_id
        or not isinstance(record.get("record_id"), str)
        or not record["record_id"].strip()
        or not isinstance(record.get("raw"), Mapping)
    ):
        raise HiveWarehouseError("processed record schema or identity is invalid")
    collected_at = record.get("collected_at")
    _parse_timestamp(collected_at, "collected_at")
    if record.get("actor_login") is not None and not isinstance(record.get("actor_login"), str):
        raise HiveWarehouseError("processed actor_login has an invalid type")
    if resource == "contributors":
        if record.get("event_time") is not None:
            raise HiveWarehouseError("contributor event_time must be null")
        _require_nonnegative_int(record.get("contributions"), "contributions")
        if record.get("user_id") is not None:
            _require_nonnegative_int(record.get("user_id"), "user_id")
        _validate_optional_text(record.get("login"), "login")
        _validate_optional_text(record.get("type"), "type")
    else:
        _parse_timestamp(record.get("event_time"), "event_time")
        if resource == "commits":
            if not isinstance(record.get("sha"), str) or not record["sha"].strip():
                raise HiveWarehouseError("commit sha is invalid")
            if record.get("parent_count") is not None:
                _require_nonnegative_int(record["parent_count"], "parent_count")
            for field in ("message", "author_login", "committer_login", "page_url"):
                _validate_optional_text(record.get(field), field)
        elif resource in {"issues", "pull_requests"}:
            _require_nonnegative_int(record.get("number"), "number")
            for field in ("title", "state", "author_login"):
                _validate_optional_text(record.get(field), field)
            for field in (("updated_at", "closed_at") if resource == "issues" else ("updated_at", "closed_at", "merged_at")):
                _validate_optional_timestamp(record.get(field), field)
            if resource == "issues":
                if record.get("comments") is not None:
                    _require_nonnegative_int(record["comments"], "comments")
                names = record.get("label_names")
                if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
                    raise HiveWarehouseError("issue label_names is invalid")
            else:
                if record.get("draft") is not None and not isinstance(record.get("draft"), bool):
                    raise HiveWarehouseError("pull request draft is invalid")
                for field in ("base_ref", "head_ref"):
                    _validate_optional_text(record.get(field), field)
        else:
            if record.get("release_id") is not None:
                _require_nonnegative_int(record["release_id"], "release_id")
            for field in ("tag_name", "name", "author_login"):
                _validate_optional_text(record.get(field), field)
            for field in ("created_at", "published_at"):
                _validate_optional_timestamp(record.get(field), field)
            for field in ("draft", "prerelease"):
                if record.get(field) is not None and not isinstance(record.get(field), bool):
                    raise HiveWarehouseError(f"release {field} is invalid")


def _compare_count_csv(stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    rows = _read_csv(csv_text, ("dataset", "experiment_year", "repo", "row_count"))
    expected: dict[tuple[str, int, str], int] = {}
    for run in stage["runs"]:
        year = run["experiment_year"]
        repo = run["repo"]
        for table, count in run["resource_counts"].items():
            expected[(table, year, repo)] = count
        expected[("run_summaries", year, repo)] = run["summary_rows"]
        expected[("monthly_metrics", year, repo)] = run["monthly_metric_rows"]
    actual: dict[tuple[str, int, str], int] = {}
    for row in rows:
        try:
            key = (row["dataset"], int(row["experiment_year"]), row["repo"])
            count = int(row["row_count"])
        except (TypeError, ValueError) as exc:
            raise HiveWarehouseError("Hive count query returned invalid values") from exc
        if key in actual or count < 0:
            raise HiveWarehouseError("Hive count query contains duplicate or invalid rows")
        actual[key] = count
    keys = set(expected) | set(actual)
    for key in sorted(keys):
        if expected.get(key, 0) != actual.get(key, 0):
            _append_mismatch(mismatches, "counts", key[0], key[2], key[1], None, "row_count")


def _compare_summary_csv(stage_root: Path, stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    fields = (
        "experiment_year", "repo", "source_run_id", "period_count", "period_start", "period_end",
        *(f"total_{field}" for field in SUMMARY_TOTAL_FIELDS),
        "contributor_count", "contribution_total", "collected_at",
    )
    rows = _read_csv(csv_text, fields)
    expected = _expected_document_rows(stage_root, stage, "run_summaries")
    actual = _key_rows(rows, ("experiment_year", "repo", "source_run_id"), "summaries")
    _compare_key_sets(expected, actual, "summaries", mismatches)
    for key in sorted(set(expected) & set(actual)):
        row = actual[key]
        doc = expected[key]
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
                _append_mismatch(mismatches, "summaries", "run_summaries", key[1], key[0], None, field)
        for field in SUMMARY_TOTAL_FIELDS:
            if not _same_csv_value(row.get(f"total_{field}"), doc["totals"][field], decimal=field == "pr_merge_rate", nullable=True):
                _append_mismatch(mismatches, "summaries", "run_summaries", key[1], key[0], None, f"totals.{field}")


def _compare_metrics_csv(stage_root: Path, stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    fields = ("experiment_year", "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS)
    rows = _read_csv(csv_text, fields)
    expected = _expected_document_rows(stage_root, stage, "monthly_metrics", period_key=True)
    actual = _key_rows(rows, ("experiment_year", "repo", "source_run_id", "period"), "metrics")
    _compare_key_sets(expected, actual, "metrics", mismatches)
    string_fields = ("period_start", "period_end")
    for key in sorted(set(expected) & set(actual)):
        row = actual[key]
        doc = expected[key]
        for field in string_fields:
            if row.get(field) != doc.get(field):
                _append_mismatch(mismatches, "metrics", "monthly_metrics", key[1], key[0], key[3], field)
        for field in METRIC_FIELDS:
            decimal = field in METRIC_DECIMAL_FIELDS
            if not _same_csv_value(row.get(field), doc.get(field), integer=not decimal, decimal=decimal, nullable=True):
                _append_mismatch(mismatches, "metrics", "monthly_metrics", key[1], key[0], key[3], field)


def _compare_grouped_csv(stage_root: Path, stage: Mapping[str, Any], csv_text: str, mismatches: list[dict[str, Any]]) -> None:
    sum_fields = (
        "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
        "pr_closed_count", "pr_merged_count", "release_count",
        "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
    )
    fields = ("experiment_year", "repo", "month_count", *sum_fields, "pr_merge_rate")
    rows = _read_csv(csv_text, fields)
    actual = _key_rows(rows, ("experiment_year", "repo"), "grouped")
    expected: dict[tuple[str, str], Mapping[str, Any]] = {}
    for run in stage["runs"]:
        relative = Path("tables") / "run_summaries" / f"attempt_id={stage['attempt_id']}" / f"experiment_year={run['experiment_year']}" / f"{_repo_slug(run['repo'])}__{run['source_run_id']}.jsonl"
        doc = _read_jsonl_one(stage_root / relative)
        expected[(str(run["experiment_year"]), run["repo"])] = doc
    _compare_key_sets(expected, actual, "grouped", mismatches)
    for key in sorted(set(expected) & set(actual)):
        row = actual[key]
        doc = expected[key]
        if not _same_csv_value(row.get("month_count"), doc["period_count"], integer=True):
            _append_mismatch(mismatches, "grouped", "monthly_metrics", key[1], int(key[0]), None, "month_count")
        for field in sum_fields:
            if not _same_csv_value(row.get(field), doc["totals"][field], integer=True):
                _append_mismatch(mismatches, "grouped", "monthly_metrics", key[1], int(key[0]), None, field)
        if not _same_csv_value(row.get("pr_merge_rate"), doc["totals"]["pr_merge_rate"], decimal=True, nullable=True):
            _append_mismatch(mismatches, "grouped", "monthly_metrics", key[1], int(key[0]), None, "pr_merge_rate")


def _expected_document_rows(stage_root: Path, stage: Mapping[str, Any], table: str, period_key: bool = False) -> dict[tuple[str, ...], Mapping[str, Any]]:
    result: dict[tuple[str, ...], Mapping[str, Any]] = {}
    for run in stage["runs"]:
        relative = Path("tables") / table / f"attempt_id={stage['attempt_id']}" / f"experiment_year={run['experiment_year']}" / f"{_repo_slug(run['repo'])}__{run['source_run_id']}.jsonl"
        file_path = stage_root / relative
        try:
            lines = file_path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise HiveWarehouseError("staged file is missing") from exc
        for line in lines:
            if not line:
                continue
            try:
                doc = json.loads(line)
            except json.JSONDecodeError as exc:
                raise HiveWarehouseError("staged file contains invalid JSON") from exc
            key = (str(run["experiment_year"]), run["repo"], run["source_run_id"])
            if period_key:
                key += (doc.get("period"),)
            if key in result:
                raise HiveWarehouseError("staged document identity is duplicated")
            result[key] = doc
    return result


def _verify_source_hashes(stage: Mapping[str, Any], processed_root: Path, curated_root: Path) -> tuple[bool, int]:
    changed = 0
    for entry in stage.get("input_hashes", []):
        base = processed_root if entry.get("layer") == "processed" else curated_root if entry.get("layer") == "curated" else None
        if base is None:
            raise HiveWarehouseError("source hash manifest layer is invalid")
        path = base / _repo_slug(entry["repo"]) / entry["source_run_id"] / entry["file"]
        try:
            actual = _sha256_file(path)
        except HiveWarehouseError:
            changed += 1
            continue
        if actual != entry.get("sha256"):
            changed += 1
    return changed == 0, changed


def _read_csv(csv_text: str, expected_fields: Sequence[str]) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    if tuple(reader.fieldnames or ()) != tuple(expected_fields):
        raise HiveWarehouseError("Hive query CSV header is invalid")
    rows = list(reader)
    if any(None in row for row in rows):
        raise HiveWarehouseError("Hive query CSV row has an invalid column count")
    return rows


def _key_rows(rows: Sequence[Mapping[str, str]], fields: Sequence[str], dataset: str) -> dict[tuple[str, ...], Mapping[str, str]]:
    result: dict[tuple[str, ...], Mapping[str, str]] = {}
    for row in rows:
        key = tuple(row[field] for field in fields)
        if key in result:
            raise HiveWarehouseError(f"Hive {dataset} query returned duplicate keys")
        result[key] = row
    return result


def _compare_key_sets(expected: Mapping[tuple[Any, ...], Any], actual: Mapping[tuple[Any, ...], Any], dataset: str, mismatches: list[dict[str, Any]]) -> None:
    for key in sorted(set(expected) - set(actual)):
        year, repo = int(key[0]), key[1]
        run_id = key[2] if len(key) > 2 else None
        period = key[3] if len(key) > 3 else None
        _append_mismatch(mismatches, dataset, "monthly_metrics" if dataset in {"metrics", "grouped"} else "run_summaries", repo, year, period, "missing_row", run_id)
    for key in sorted(set(actual) - set(expected)):
        year, repo = int(key[0]), key[1]
        run_id = key[2] if len(key) > 2 else None
        period = key[3] if len(key) > 3 else None
        _append_mismatch(mismatches, dataset, "monthly_metrics" if dataset in {"metrics", "grouped"} else "run_summaries", repo, year, period, "unexpected_row", run_id)


def _same_csv_value(actual: Any, expected: Any, *, integer: bool = False, decimal: bool = False, nullable: bool = False) -> bool:
    actual_text = "" if actual is None else str(actual).strip()
    if nullable and expected is None:
        return actual_text.upper() in {"", "NULL", "\\N"}
    if nullable and actual_text.upper() in {"", "NULL", "\\N"}:
        return expected is None
    try:
        if integer:
            if isinstance(expected, bool):
                return False
            return int(actual_text) == expected
        if decimal:
            return Decimal(actual_text) == Decimal(str(expected))
        return actual_text == str(expected)
    except (ValueError, InvalidOperation, TypeError):
        return False


def _append_mismatch(
    mismatches: list[dict[str, Any]], dataset: str, table: str, repo: str,
    year: int, period: str | None, field: str, run_id: str | None = None,
) -> None:
    entry: dict[str, Any] = {
        "dataset": dataset, "table": table, "repo": repo,
        "experiment_year": year, "field": field,
    }
    if run_id:
        entry["source_run_id"] = run_id
    if period:
        entry["period"] = period
    mismatches.append(entry)


def _stage_file_path(root: Path, table: str, attempt_id: str, year: int, slug: str, run_id: str) -> Path:
    return root / "tables" / table / f"attempt_id={attempt_id}" / f"experiment_year={year}" / f"{slug}__{run_id}.jsonl"


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HiveWarehouseError("required JSON input is missing or invalid") from exc
    if not isinstance(document, dict):
        raise HiveWarehouseError("JSON input must be an object")
    return document


def _write_json(path: Path, document: Mapping[str, Any]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        handle.write("\n")


def _write_text(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(value)


def _write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            json.dump(row, handle, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            handle.write("\n")


def _read_jsonl_one(path: Path) -> dict[str, Any]:
    try:
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(lines) != 1:
            raise HiveWarehouseError("staged summary row count is invalid")
        document = json.loads(lines[0])
    except (OSError, json.JSONDecodeError) as exc:
        raise HiveWarehouseError("staged summary file is invalid") from exc
    if not isinstance(document, dict):
        raise HiveWarehouseError("staged summary row must be an object")
    return document


def _record_source_hash(
    all_hashes: list[dict[str, str]], run_hashes: list[dict[str, str]],
    layer: str, repo: str, run_id: str, filename: str, source: Path,
) -> None:
    digest = _sha256_file(source)
    _append_hash(all_hashes, run_hashes, layer, repo, run_id, filename, digest)


def _append_hash(
    all_hashes: list[dict[str, str]], run_hashes: list[dict[str, str]],
    layer: str, repo: str, run_id: str, filename: str, digest: str,
) -> None:
    entry = {"layer": layer, "repo": repo, "source_run_id": run_id, "file": filename, "sha256": digest}
    all_hashes.append(entry)
    run_hashes.append(entry)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise HiveWarehouseError("source file is missing or unreadable") from exc
    return digest.hexdigest()


def _repo_slug(repo: str) -> str:
    if not isinstance(repo, str) or not REPO_PATTERN.fullmatch(repo):
        raise HiveWarehouseError("repository identifier is invalid")
    return repo.replace("/", "__")


def _require_attempt_id(value: Any) -> None:
    if not isinstance(value, str) or not ATTEMPT_PATTERN.fullmatch(value):
        raise HiveWarehouseError("attempt identifier is invalid")


def _require_nonnegative_int(value: Any, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise HiveWarehouseError(f"{field} must be a non-negative integer")


def _validate_nullable_number(value: Any, field: str, minimum: float, maximum: float | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise HiveWarehouseError(f"{field} must be a finite number or null")
    if value < minimum or (maximum is not None and value > maximum):
        raise HiveWarehouseError(f"{field} is outside the accepted range")


def _validate_optional_text(value: Any, field: str) -> None:
    if value is not None and not isinstance(value, str):
        raise HiveWarehouseError(f"{field} must be a string or null")


def _validate_optional_timestamp(value: Any, field: str) -> None:
    if value is not None:
        _parse_timestamp(value, field)


def _parse_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise HiveWarehouseError(f"{field} must be an ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HiveWarehouseError(f"{field} must be an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise HiveWarehouseError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
