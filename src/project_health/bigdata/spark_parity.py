"""Optional PySpark metrics parity and materialization for local activity data.

The normal project runtime stays Python-only. The optional dependency is
loaded only when the Spark job is executed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from math import isfinite
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any
from urllib.parse import unquote, urlparse


PARITY_FIELDS = (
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
)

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
_FLOAT_FIELDS = (
    "pr_merge_rate",
    "issue_closed_median_days",
    "pr_merged_median_days",
)
_RESOURCE_FILES = (
    "commits.jsonl",
    "issues.jsonl",
    "pull_requests.jsonl",
    "contributors.jsonl",
    "releases.jsonl",
)
_SAFE_PERIOD = re.compile(r"^\d{4}-\d{2}$")
_SAFE_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_HDFS_URI = re.compile(r"^hdfs://[^/]+/.+")
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class SparkParityError(RuntimeError):
    """Raised when the optional Spark parity job cannot complete."""


@dataclass(frozen=True)
class SparkAggregation:
    monthly: dict[str, dict[str, Any]]
    contributor_count: int
    contribution_total: int
    collected_at: str | None


@dataclass(frozen=True)
class SparkExecution:
    input_kind: str
    window: tuple[datetime, datetime]
    aggregation: SparkAggregation
    spark_version: str
    hadoop_version: str | None


def validate_input_uri(input_uri: str) -> str:
    """Validate a local directory or an HDFS URI and return its kind."""

    if not isinstance(input_uri, str) or not input_uri.strip():
        raise SparkParityError("Spark input location is required")

    value = input_uri.strip()
    if value.startswith("hdfs://"):
        parsed = urlparse(value)
        path_parts = [unquote(part) for part in parsed.path.split("/") if part]
        if (
            not _HDFS_URI.fullmatch(value)
            or not parsed.netloc
            or any(part in {".", ".."} or "\\" in part for part in path_parts)
        ):
            raise SparkParityError("Spark HDFS input URI is invalid")
        return "hdfs"

    local_path = _local_path_from_uri(value)
    if not local_path.is_dir():
        raise SparkParityError("Spark local input directory does not exist")
    missing = [
        filename
        for filename in (*_RESOURCE_FILES, "manifest.json")
        if not (local_path / filename).is_file()
    ]
    if missing:
        raise SparkParityError("Spark local input is missing required run files")
    return "local"


def compare_aggregates(
    expected: Mapping[str, Mapping[str, Any]],
    actual: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare all monthly metrics while preserving null values."""

    periods = sorted(set(expected) | set(actual))
    rows: list[dict[str, Any]] = []
    mismatch_count = 0
    for period in periods:
        expected_row = _comparison_row(
            expected.get(period, {}), allow_empty=period not in expected
        )
        actual_row = _comparison_row(
            actual.get(period, {}), allow_empty=period not in actual
        )
        mismatches = [
            field
            for field in PARITY_FIELDS
            if expected_row[field] != actual_row[field]
        ]
        matches = not mismatches
        if not matches:
            mismatch_count += 1
        rows.append(
            {
                "period": period,
                "expected": expected_row,
                "spark": actual_row,
                "matches": matches,
                "mismatched_fields": mismatches,
            }
        )
    return {
        "periods": rows,
        "period_count": len(rows),
        "mismatch_count": mismatch_count,
    }


def _comparison_row(
    source: Mapping[str, Any], *, allow_empty: bool = False
) -> dict[str, Any]:
    if not source and allow_empty:
        return {
            **{field: 0 for field in _COUNT_FIELDS},
            **{field: None for field in _FLOAT_FIELDS},
        }
    missing = [field for field in PARITY_FIELDS if field not in source]
    if missing:
        raise SparkParityError("monthly comparison row is missing required fields")
    row: dict[str, Any] = {
        field: source[field] for field in _COUNT_FIELDS
    }
    row.update({field: source[field] for field in _FLOAT_FIELDS})
    return {field: row[field] for field in PARITY_FIELDS}


def run_spark_parity(
    input_uri: str,
    expected_metrics: Path,
    output_file: Path,
    master: str = "local[*]",
) -> Path:
    """Run the optional Spark aggregation and write a local parity report."""

    if output_file.exists():
        raise SparkParityError("Spark parity output already exists")
    validate_input_uri(input_uri)
    repo, source_run_id, expected = _load_expected_metrics(expected_metrics)
    execution = _run_spark_aggregation(
        input_uri, repo, source_run_id, master, "project-health-spark-parity"
    )
    comparison = compare_aggregates(expected, execution.aggregation.monthly)
    payload = {
        "schema_version": 1,
        "status": "success" if comparison["mismatch_count"] == 0 else "failed",
        "engine": "pyspark",
        "input_kind": execution.input_kind,
        "comparison_scope": "all 13 monthly activity metrics",
        "repo": repo,
        "source_run_id": source_run_id,
        "master": master,
        "generated_at": _now(),
        "compared_fields": list(PARITY_FIELDS),
        **comparison,
        "notes": [
            "This is an optional parity check, not a replacement for health scoring.",
            "Issue and pull request close/merge actions use the manifest UTC half-open window.",
            "Duration samples use Python-compatible per-record rounding before median aggregation.",
            "The Python metrics contract remains authoritative; this report covers one run only.",
        ],
    }
    _write_json_atomic(output_file, payload)
    return output_file


def _run_spark_aggregation(
    input_uri: str,
    repo: str,
    source_run_id: str,
    master: str,
    app_name: str,
) -> SparkExecution:
    input_kind = validate_input_uri(input_uri)
    window = None
    if input_kind == "local":
        manifest = _read_local_manifest(_local_path_from_uri(input_uri))
        window = _validate_processed_manifest(
            manifest, repo, source_run_id, input_uri, input_kind
        )

    try:
        from pyspark.sql import SparkSession, functions as F
    except ImportError as exc:
        raise SparkParityError(
            "PySpark is not installed; install requirements-spark.txt first"
        ) from exc

    spark_uri = _spark_location(input_uri)
    try:
        spark = (
            SparkSession.builder.master(master)
            .appName(app_name)
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate()
        )
        try:
            if input_kind == "hdfs":
                manifest = _read_spark_manifest(spark, spark_uri)
                window = _validate_processed_manifest(
                    manifest, repo, source_run_id, input_uri, input_kind
                )
            if window is None:
                raise SparkParityError(
                    "processed manifest collection window is required"
                )
            aggregation = _aggregate_spark(
                spark,
                spark_uri,
                repo,
                source_run_id,
                window,
                F,
            )
            spark_version = spark.version
            try:
                hadoop_version = (
                    spark.sparkContext._jvm.org.apache.hadoop.util.VersionInfo.getVersion()
                )
            except Exception:
                hadoop_version = None
        finally:
            spark.stop()
    except SparkParityError:
        raise
    except Exception as exc:
        raise SparkParityError("Spark aggregation failed") from exc

    return SparkExecution(
        input_kind=input_kind,
        window=window,
        aggregation=aggregation,
        spark_version=spark_version,
        hadoop_version=hadoop_version,
    )


def materialize_spark_metrics(
    input_uri: str,
    reference_run: Path,
    output_dir: Path,
    master: str = "local[*]",
    model_config: Path | None = None,
) -> Path:
    """Publish one Spark-derived curated run after Python reference checks."""

    reference = Path(reference_run)
    output = Path(output_dir)
    repo, source_run_id, reference_summary, expected = _load_reference_run(reference)
    if output.name != source_run_id or output.parent.name != repo.replace("/", "__", 1):
        raise SparkParityError("Spark output directory does not match run identity")
    if output.exists() or output.is_symlink():
        raise SparkParityError("Spark output directory already exists")
    if reference.resolve() == output.resolve() or reference.resolve() in output.resolve().parents:
        raise SparkParityError("Spark output directory overlaps its Python reference")
    if not input_uri.startswith("hdfs://"):
        input_path = _local_path_from_uri(input_uri).resolve()
        if input_path == output.resolve() or input_path in output.resolve().parents:
            raise SparkParityError("Spark output directory overlaps its input")

    execution = _run_spark_aggregation(
        input_uri, repo, source_run_id, master, "project-health-spark-metrics"
    )
    records = _monthly_records(repo, source_run_id, execution.aggregation.monthly)
    actual = {row["period"]: row for row in records}
    comparison = compare_aggregates(expected, actual)
    if comparison["mismatch_count"]:
        raise SparkParityError(
            f"Spark metrics differ from Python reference in {comparison['mismatch_count']} periods"
        )

    summary = _build_summary(
        repo,
        source_run_id,
        records,
        {
            "contributor_count": execution.aggregation.contributor_count,
            "contribution_total": execution.aggregation.contribution_total,
            "collected_at": execution.aggregation.collected_at,
        },
    )
    summary_mismatches = _summary_mismatches(reference_summary, summary)
    if summary_mismatches:
        raise SparkParityError("Spark summary differs from Python reference")

    output.parent.mkdir(parents=True, exist_ok=True)
    staging_root = Path(
        tempfile.mkdtemp(
            prefix=".spark-",
            suffix=".partial",
            dir=output.parent.parent,
        )
    )
    staging_parent = staging_root / output.parent.name
    staging = staging_parent / source_run_id
    try:
        staging.mkdir(parents=True)
        _write_metrics_jsonl(staging / "metrics.jsonl", records)
        _write_json_atomic(staging / "summary.json", summary)
        from project_health.analytics.health import calculate_health

        calculate_health(staging, model_name="baseline-v1", config_file=model_config)
        calculate_health(staging, model_name="calibrated-v1", config_file=model_config)
        _write_json_atomic(
            staging / "spark_manifest.json",
            {
                "schema_version": 1,
                "status": "success",
                "engine": "pyspark",
                "input_kind": execution.input_kind,
                "repo": repo,
                "source_run_id": source_run_id,
                "window": {
                    "start": _utc_iso(execution.window[0]),
                    "end_exclusive": _utc_iso(execution.window[1]),
                },
                "spark_version": execution.spark_version,
                "hadoop_version": execution.hadoop_version,
                "compared_fields": list(PARITY_FIELDS),
                "compared_period_count": comparison["period_count"],
                "mismatch_count": comparison["mismatch_count"],
                "summary_mismatches": summary_mismatches,
                "generated_at": _now(),
            },
        )
        if output.exists() or output.is_symlink():
            raise SparkParityError("Spark output directory already exists")
        os.rename(staging, output)
        try:
            shutil.rmtree(staging_root)
        except OSError:
            pass
    except Exception as exc:
        try:
            shutil.rmtree(staging_root)
        except OSError:
            pass
        if isinstance(exc, SparkParityError):
            raise
        raise SparkParityError("unable to publish Spark metrics run") from exc
    return output


def _load_reference_run(
    run_dir: Path,
) -> tuple[str, str, dict[str, Any], dict[str, dict[str, Any]]]:
    if run_dir.is_symlink() or not run_dir.is_dir():
        raise SparkParityError("Python reference run does not exist")
    summary_path = run_dir / "summary.json"
    metrics_path = run_dir / "metrics.jsonl"
    if not summary_path.is_file() or not metrics_path.is_file():
        raise SparkParityError("Python reference run is incomplete")
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        metrics_text = metrics_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SparkParityError("Python reference run is invalid") from exc
    if isinstance(summary, dict) and summary.get("schema_version") == 2:
        raise SparkParityError("Spark does not support schema v2 platform results; use Python metrics")
    if not isinstance(summary, dict) or summary.get("schema_version") != 1:
        raise SparkParityError("Python reference summary schema is invalid")
    repo = summary.get("repo")
    source_run_id = summary.get("source_run_id")
    if (
        not _valid_repository(repo)
        or not _valid_run_id(source_run_id)
        or run_dir.name != source_run_id
        or run_dir.parent.name != repo.replace("/", "__", 1)
        or summary.get("granularity") != "month"
    ):
        raise SparkParityError("Python reference summary identity is invalid")

    lines = metrics_text.splitlines()
    if any(not line.strip() for line in lines):
        raise SparkParityError("Python reference metrics contains an empty line")
    if lines:
        loaded_repo, loaded_run, expected = _load_expected_metrics(metrics_path)
        if (loaded_repo, loaded_run) != (repo, source_run_id):
            raise SparkParityError("Python reference metrics identity is inconsistent")
        metric_records = [json.loads(line) for line in lines]
    else:
        expected = {}
        metric_records = []

    periods = [record.get("period") for record in metric_records]
    if periods != sorted(set(periods)):
        raise SparkParityError("Python reference periods are not unique and ordered")
    for record in metric_records:
        period_start, period_end = _period_bounds(record.get("period"))
        if (
            _parse_timestamp(record.get("period_start"), "period_start") != period_start
            or _parse_timestamp(record.get("period_end"), "period_end") != period_end
        ):
            raise SparkParityError("Python reference period boundaries are invalid")
    if len(periods) > 1:
        expected_periods = _period_range(periods[0], periods[-1])
        if periods != expected_periods:
            raise SparkParityError("Python reference periods are not contiguous")

    if (
        isinstance(summary.get("period_count"), bool)
        or summary.get("period_count") != len(metric_records)
        or not isinstance(summary.get("totals"), Mapping)
        or not isinstance(summary.get("snapshot"), Mapping)
    ):
        raise SparkParityError("Python reference summary fields are invalid")
    snapshot = summary["snapshot"]
    if (
        not _valid_non_negative_int(snapshot.get("contributor_count"))
        or not _valid_non_negative_int(snapshot.get("contribution_total"))
    ):
        raise SparkParityError("Python reference snapshot is invalid")
    collected_at = snapshot.get("collected_at")
    if collected_at is not None:
        if not isinstance(collected_at, str) or _utc_iso(
            _parse_timestamp(collected_at, "snapshot.collected_at")
        ) != collected_at:
            raise SparkParityError("Python reference snapshot timestamp is invalid")

    calculated = _build_summary(repo, source_run_id, metric_records, snapshot)
    if _summary_mismatches(summary, calculated):
        raise SparkParityError("Python reference summary does not match its metrics")
    return repo, source_run_id, summary, expected


def _monthly_records(
    repo: str,
    source_run_id: str,
    monthly: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    if not monthly:
        return []
    periods = _period_range(min(monthly), max(monthly))
    records: list[dict[str, Any]] = []
    for period in periods:
        start, end = _period_bounds(period)
        values = _comparison_row(monthly.get(period, {}), allow_empty=period not in monthly)
        records.append(
            {
                "schema_version": 1,
                "repo": repo,
                "source_run_id": source_run_id,
                "period": period,
                "period_start": _utc_iso(start),
                "period_end": _utc_iso(end),
                **values,
            }
        )
    return records


def _period_range(start_period: str, end_period: str) -> list[str]:
    start, _ = _period_bounds(start_period)
    end, _ = _period_bounds(end_period)
    periods: list[str] = []
    current = start
    while current <= end:
        periods.append(current.strftime("%Y-%m"))
        current = (
            datetime(current.year + 1, 1, 1, tzinfo=timezone.utc)
            if current.month == 12
            else datetime(current.year, current.month + 1, 1, tzinfo=timezone.utc)
        )
    return periods


def _period_bounds(period: Any) -> tuple[datetime, datetime]:
    if not isinstance(period, str) or not _SAFE_PERIOD.fullmatch(period):
        raise SparkParityError("Python reference period is invalid")
    try:
        start = datetime.strptime(f"{period}-01", "%Y-%m-%d").replace(
            tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise SparkParityError("Python reference period is invalid") from exc
    next_month = (
        datetime(start.year + 1, 1, 1, tzinfo=timezone.utc)
        if start.month == 12
        else datetime(start.year, start.month + 1, 1, tzinfo=timezone.utc)
    )
    return start, next_month


def _build_summary(
    repo: str,
    source_run_id: str,
    records: list[Mapping[str, Any]],
    snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    count_fields = (
        "commit_count",
        "issue_opened_count",
        "issue_closed_count",
        "pr_opened_count",
        "pr_closed_count",
        "pr_merged_count",
        "release_count",
    )
    totals = {field: sum(row[field] for row in records) for field in count_fields}
    totals["pr_merge_rate"] = (
        None
        if totals["pr_closed_count"] == 0
        else round(totals["pr_merged_count"] / totals["pr_closed_count"], 4)
    )
    totals["active_contributor_peak"] = max(
        (row["active_contributor_count"] for row in records), default=0
    )
    for field in (
        "issue_closed_duration_sample_count",
        "pr_merged_duration_sample_count",
    ):
        totals[field] = sum(row[field] for row in records)
    return {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": source_run_id,
        "generated_at": _now(),
        "granularity": "month",
        "period_start": records[0]["period_start"] if records else None,
        "period_end": records[-1]["period_end"] if records else None,
        "period_count": len(records),
        "totals": totals,
        "snapshot": dict(snapshot),
    }


def _summary_mismatches(
    expected: Mapping[str, Any], actual: Mapping[str, Any]
) -> list[str]:
    fields = (
        "schema_version",
        "repo",
        "source_run_id",
        "granularity",
        "period_start",
        "period_end",
        "period_count",
        "totals",
        "snapshot",
    )
    return [field for field in fields if expected.get(field) != actual.get(field)]


def _valid_non_negative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _write_metrics_jsonl(path: Path, records: list[Mapping[str, Any]]) -> None:
    try:
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
                handle.write("\n")
    except OSError as exc:
        raise SparkParityError("unable to write Spark metrics") from exc


def _load_expected_metrics(
    path: Path,
) -> tuple[str, str, dict[str, dict[str, Any]]]:
    if not path.is_file():
        raise SparkParityError("expected metrics file does not exist")

    expected: dict[str, dict[str, Any]] = {}
    repo: str | None = None
    source_run_id: str | None = None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise SparkParityError("unable to read expected metrics") from exc
    for index, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SparkParityError("expected metrics contains invalid JSON") from exc
        if isinstance(record, Mapping) and record.get("schema_version") == 2:
            raise SparkParityError("Spark does not support schema v2 platform results; use Python metrics")
        if not isinstance(record, Mapping) or record.get("schema_version") != 1:
            raise SparkParityError("expected metrics record schema is invalid")
        current_repo = record.get("repo")
        current_run = record.get("source_run_id")
        period = record.get("period")
        if (
            not _valid_repository(current_repo)
            or not _valid_run_id(current_run)
            or not isinstance(period, str)
            or not _SAFE_PERIOD.fullmatch(period)
        ):
            raise SparkParityError(f"expected metrics record {index} is invalid")
        try:
            datetime.strptime(period, "%Y-%m")
        except ValueError as exc:
            raise SparkParityError(f"expected metrics record {index} has an invalid period") from exc
        if repo is None:
            repo = current_repo
            source_run_id = current_run
        if current_repo != repo or current_run != source_run_id:
            raise SparkParityError("expected metrics identity is inconsistent")
        if period in expected:
            raise SparkParityError("expected metrics contains duplicate periods")
        if any(field not in record for field in PARITY_FIELDS):
            raise SparkParityError("expected metrics is missing parity fields")
        row: dict[str, Any] = {}
        for field in _COUNT_FIELDS:
            value = record[field]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise SparkParityError("expected metrics contains invalid counts")
            row[field] = value
        for field in _FLOAT_FIELDS:
            value = record[field]
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < 0
            ):
                raise SparkParityError("expected metrics contains invalid numeric values")
            row[field] = value
        if row["pr_merge_rate"] is not None and row["pr_merge_rate"] > 1:
            raise SparkParityError("expected pull request merge rate is outside 0..1")
        if (row["pr_closed_count"] == 0) != (row["pr_merge_rate"] is None):
            raise SparkParityError("expected pull request merge rate is inconsistent")
        expected_merge_rate = (
            round(row["pr_merged_count"] / row["pr_closed_count"], 4)
            if row["pr_closed_count"]
            else None
        )
        if row["pr_merge_rate"] != expected_merge_rate:
            raise SparkParityError("expected pull request merge rate is inconsistent")
        if (row["issue_closed_duration_sample_count"] == 0) != (
            row["issue_closed_median_days"] is None
        ):
            raise SparkParityError("expected issue duration statistics are inconsistent")
        if (row["pr_merged_duration_sample_count"] == 0) != (
            row["pr_merged_median_days"] is None
        ):
            raise SparkParityError("expected pull request duration statistics are inconsistent")
        expected[period] = row

    if repo is None or source_run_id is None or not expected:
        raise SparkParityError("expected metrics is empty")
    return repo, source_run_id, expected


def _valid_repository(value: Any) -> bool:
    if not isinstance(value, str) or not _SAFE_REPOSITORY.fullmatch(value):
        return False
    return all(part not in {".", ".."} for part in value.split("/"))


def _valid_run_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and value not in {".", ".."}
        and ".." not in value
        and _SAFE_RUN_ID.fullmatch(value) is not None
    )


def _read_local_manifest(run_dir: Path) -> Mapping[str, Any]:
    try:
        value = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SparkParityError("processed manifest is missing or invalid") from exc
    if not isinstance(value, Mapping):
        raise SparkParityError("processed manifest must be a JSON object")
    return value


def _read_spark_manifest(spark: Any, spark_uri: str) -> Mapping[str, Any]:
    try:
        lines = spark.read.text(f"{spark_uri.rstrip('/')}/manifest.json").collect()
        text = "\n".join(row["value"] for row in lines)
        value = json.loads(text)
    except Exception as exc:
        raise SparkParityError("unable to read the HDFS processed manifest") from exc
    if not isinstance(value, Mapping):
        raise SparkParityError("processed manifest must be a JSON object")
    return value


def _validate_processed_manifest(
    manifest: Mapping[str, Any],
    repo: str,
    source_run_id: str,
    input_uri: str,
    input_kind: str,
) -> tuple[datetime, datetime]:
    if manifest.get("schema_version") == 2:
        raise SparkParityError("Spark does not support schema v2 platform results; use Python metrics")
    if manifest.get("schema_version") != 1 or manifest.get("status") != "success":
        raise SparkParityError("processed manifest must be a successful schema v1 run")
    if manifest.get("repo") != repo or manifest.get("source_run_id") != source_run_id:
        raise SparkParityError("processed manifest identity does not match expected metrics")

    slug = repo.replace("/", "__", 1)
    if input_kind == "local":
        run_dir = _local_path_from_uri(input_uri)
        if run_dir.name != source_run_id or run_dir.parent.name != slug:
            raise SparkParityError("processed run directory does not match its identity")
    else:
        parsed = urlparse(input_uri)
        parts = [unquote(part) for part in parsed.path.split("/") if part]
        if (
            parsed.scheme != "hdfs"
            or not parsed.netloc
            or len(parts) < 2
            or parts[-2:] != [slug, source_run_id]
        ):
            raise SparkParityError("HDFS input path does not match its run identity")

    window = manifest.get("window")
    if not isinstance(window, Mapping):
        raise SparkParityError("processed manifest collection window is missing")
    start = _parse_timestamp(window.get("start"), "window.start")
    end = _parse_timestamp(window.get("end_exclusive"), "window.end_exclusive")
    if start >= end:
        raise SparkParityError("processed manifest collection window is invalid")
    return start, end


def _parse_timestamp(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise SparkParityError(f"processed manifest {field_name} is invalid")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise SparkParityError(f"processed manifest {field_name} is invalid") from exc
    if parsed.tzinfo is None:
        raise SparkParityError(f"processed manifest {field_name} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _epoch_micros(value: datetime) -> int:
    delta = value.astimezone(timezone.utc) - _EPOCH
    return ((delta.days * 86400 + delta.seconds) * 1_000_000) + delta.microseconds


def _rounded_duration_days(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    seconds = (end - start).total_seconds()
    if seconds < 0:
        return None
    return round(seconds / 86400, 2)


def _aggregate_spark(
    spark: Any,
    spark_uri: str,
    repo: str,
    source_run_id: str,
    window: tuple[datetime, datetime],
    functions: Any,
) -> SparkAggregation:
    from pyspark.sql.types import (
        DoubleType,
        IntegerType,
        LongType,
        StringType,
        StructField,
        StructType,
    )

    F = functions
    schema = StructType(
        [
            StructField("schema_version", IntegerType(), True),
            StructField("resource", StringType(), True),
            StructField("repo", StringType(), True),
            StructField("source_run_id", StringType(), True),
            StructField("record_id", StringType(), True),
            StructField("event_time", StringType(), True),
            StructField("actor_login", StringType(), True),
            StructField("closed_at", StringType(), True),
            StructField("merged_at", StringType(), True),
            StructField("collected_at", StringType(), True),
            StructField("contributions", LongType(), True),
            StructField("_corrupt_record", StringType(), True),
        ]
    )
    expected_resources = {
        "commits.jsonl": "commit",
        "issues.jsonl": "issue",
        "pull_requests.jsonl": "pull_request",
        "contributors.jsonl": "contributor",
        "releases.jsonl": "release",
    }
    frames: dict[str, Any] = {}
    timestamp_fields = ("event_time", "closed_at", "merged_at", "collected_at")
    for filename, resource in expected_resources.items():
        raw = spark.read.text(f"{spark_uri.rstrip('/')}/{filename}")
        parsed = raw.select(F.from_json(F.col("value"), schema).alias("r"))
        frame = parsed.select("r.*")
        timestamp_exprs = {
            field: F.to_timestamp(F.col(field)).alias(f"{field}_ts")
            for field in timestamp_fields
        }
        frame = frame.select("*", *timestamp_exprs.values())
        invalid = (
            F.col("_corrupt_record").isNotNull()
            | (F.col("schema_version") != 1)
            | (F.col("resource") != resource)
            | (F.col("repo") != repo)
            | (F.col("source_run_id") != source_run_id)
            | F.col("record_id").isNull()
            | (F.length(F.trim(F.col("record_id"))) == 0)
            | F.col("collected_at_ts").isNull()
        )
        for field in ("closed_at", "merged_at"):
            invalid = invalid | (
                F.col(field).isNotNull() & F.col(f"{field}_ts").isNull()
            )
        if resource == "contributor":
            invalid = invalid | F.col("event_time").isNotNull()
            invalid = invalid | F.col("contributions").isNull() | (F.col("contributions") < 0)
        else:
            invalid = invalid | F.col("event_time_ts").isNull()
        if frame.filter(invalid).limit(1).count():
            raise SparkParityError(f"processed {filename} violates the normalized record contract")
        frames[filename] = frame

    zero = F.lit(0).cast("long")
    event_frames = []
    event_kinds = {
        "commits.jsonl": "commit_count",
        "issues.jsonl": "issue_opened_count",
        "pull_requests.jsonl": "pr_opened_count",
        "releases.jsonl": "release_count",
    }
    for filename, metric in event_kinds.items():
        frame = frames[filename]
        actor = (
            F.when(F.length(F.trim(F.col("actor_login"))) > 0, F.col("actor_login"))
            if filename in {
                "commits.jsonl",
                "issues.jsonl",
                "pull_requests.jsonl",
                "releases.jsonl",
            }
            else F.lit(None).cast("string")
        )
        event_frames.append(
            frame.select(
                F.date_format("event_time_ts", "yyyy-MM").alias("period"),
                *(F.lit(1).cast("long").alias(field) if field == metric else zero.alias(field)
                  for field in ("commit_count", "issue_opened_count", "pr_opened_count", "release_count")),
                actor.alias("actor_login"),
            )
        )
    events = event_frames[0]
    for frame in event_frames[1:]:
        events = events.unionByName(frame)
    event_months = events.groupBy("period").agg(
        *(F.sum(F.col(field)).alias(field) for field in (
            "commit_count", "issue_opened_count", "pr_opened_count", "release_count"
        )),
        F.countDistinct("actor_login").alias("active_contributor_count"),
    )

    start_us, end_us = _epoch_micros(window[0]), _epoch_micros(window[1])
    def spark_duration_days(start: datetime | None, end: datetime | None) -> float | None:
        # Keep the worker function self-contained; executors do not mount this package.
        from datetime import timezone as utc_timezone

        if start is None or end is None:
            return None
        if start.tzinfo is None:
            start = start.replace(tzinfo=utc_timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=utc_timezone.utc)
        seconds = (end - start).total_seconds()
        if seconds < 0:
            return None
        return round(seconds / 86400, 2)

    duration_udf = F.udf(spark_duration_days, DoubleType())
    action_rows = []
    def in_window(column: str) -> Any:
        return (
            F.col(f"{column}_ts").isNotNull()
            & (F.unix_micros(F.col(f"{column}_ts")) >= start_us)
            & (F.unix_micros(F.col(f"{column}_ts")) < end_us)
        )

    issue_frame = frames["issues.jsonl"]
    action_rows.append(
        issue_frame.filter(in_window("closed_at")).select(
            F.date_format("closed_at_ts", "yyyy-MM").alias("period"),
            F.lit(1).cast("long").alias("issue_closed_count"),
            zero.alias("pr_closed_count"), zero.alias("pr_merged_count"),
            duration_udf("event_time_ts", "closed_at_ts").alias("issue_duration"),
            F.lit(None).cast("double").alias("pr_duration"),
        )
    )
    pr_frame = frames["pull_requests.jsonl"]
    action_rows.append(
        pr_frame.filter(in_window("closed_at")).select(
            F.date_format("closed_at_ts", "yyyy-MM").alias("period"),
            zero.alias("issue_closed_count"),
            F.lit(1).cast("long").alias("pr_closed_count"),
            zero.alias("pr_merged_count"),
            F.lit(None).cast("double").alias("issue_duration"),
            F.lit(None).cast("double").alias("pr_duration"),
        )
    )
    action_rows.append(
        pr_frame.filter(in_window("merged_at")).select(
            F.date_format("merged_at_ts", "yyyy-MM").alias("period"),
            zero.alias("issue_closed_count"), zero.alias("pr_closed_count"),
            F.lit(1).cast("long").alias("pr_merged_count"),
            F.lit(None).cast("double").alias("issue_duration"),
            duration_udf("event_time_ts", "merged_at_ts").alias("pr_duration"),
        )
    )
    actions = action_rows[0]
    for frame in action_rows[1:]:
        actions = actions.unionByName(frame)
    action_months = actions.groupBy("period").agg(
        *(F.sum(F.col(field)).alias(field) for field in (
            "issue_closed_count", "pr_closed_count", "pr_merged_count"
        )),
        F.count("issue_duration").alias("issue_closed_duration_sample_count"),
        F.median("issue_duration").alias("issue_closed_median_days"),
        F.count("pr_duration").alias("pr_merged_duration_sample_count"),
        F.median("pr_duration").alias("pr_merged_median_days"),
    )

    event_rows = {row["period"]: row.asDict() for row in event_months.collect()}
    action_results = {row["period"]: row.asDict() for row in action_months.collect()}
    result: dict[str, dict[str, Any]] = {}
    for period in sorted(set(event_rows) | set(action_results)):
        row = _comparison_row({}, allow_empty=True)
        row.update(event_rows.get(period, {}))
        row.update(action_results.get(period, {}))
        closed = row["pr_closed_count"]
        row["pr_merge_rate"] = (
            None if closed == 0 else round(row["pr_merged_count"] / closed, 4)
        )
        for field in ("issue_closed_median_days", "pr_merged_median_days"):
            value = row[field]
            row[field] = None if value is None else round(float(value), 2)
        result[period] = {field: row[field] for field in PARITY_FIELDS}
    collected = None
    for frame in frames.values():
        values = frame.select("collected_at")
        collected = values if collected is None else collected.unionByName(values)
    collection_times = [
        row["collected_at"]
        for row in collected.distinct().limit(2).collect()
    ] if collected is not None else []
    if len(collection_times) > 1:
        raise SparkParityError("processed records have inconsistent collection times")
    collected_at = (
        _utc_iso(_parse_timestamp(collection_times[0], "collected_at"))
        if collection_times
        else None
    )

    snapshot_row = frames["contributors.jsonl"].agg(
        F.count(F.lit(1)).alias("contributor_count"),
        F.coalesce(F.sum("contributions"), zero).alias("contribution_total"),
    ).first()
    return SparkAggregation(
        monthly=result,
        contributor_count=int(snapshot_row["contributor_count"]),
        contribution_total=int(snapshot_row["contribution_total"]),
        collected_at=collected_at,
    )


def _local_path_from_uri(value: str) -> Path:
    if value.startswith("file://"):
        parsed = urlparse(value)
        path = unquote(parsed.path)
        if re.match(r"^/[A-Za-z]:", path):
            path = path[1:]
        return Path(path)
    return Path(value)


def _spark_location(value: str) -> str:
    if value.startswith(("hdfs://", "file://")):
        return value
    return Path(value).resolve().as_uri()


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _utc_iso(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _write_json_atomic(target: Path, payload: Mapping[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle = None
    try:
        handle = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        )
        with handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(handle.name, target)
    except OSError as exc:
        if handle is not None:
            try:
                Path(handle.name).unlink(missing_ok=True)
            except OSError:
                pass
        raise SparkParityError("unable to write Spark parity report") from exc
