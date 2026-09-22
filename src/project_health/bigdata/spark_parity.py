"""Optional PySpark parity check for the local activity data contract.

The normal project runtime stays Python-only. The optional dependency is
loaded only when the Spark job is executed.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any
from urllib.parse import unquote, urlparse


PARITY_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "pr_opened_count",
    "release_count",
    "active_contributor_count",
)

_RESOURCE_FILES = {
    "commits.jsonl": "commit_count",
    "issues.jsonl": "issue_opened_count",
    "pull_requests.jsonl": "pr_opened_count",
    "releases.jsonl": "release_count",
}
_SAFE_PERIOD = re.compile(r"^\d{4}-\d{2}$")
_HDFS_URI = re.compile(r"^hdfs://[^/]+/.+")


class SparkParityError(RuntimeError):
    """Raised when the optional Spark parity job cannot complete."""


def validate_input_uri(input_uri: str) -> str:
    """Validate a local directory or an HDFS URI and return its kind."""

    if not isinstance(input_uri, str) or not input_uri.strip():
        raise SparkParityError("Spark input location is required")

    value = input_uri.strip()
    if value.startswith("hdfs://"):
        if not _HDFS_URI.fullmatch(value):
            raise SparkParityError("Spark HDFS input URI is invalid")
        return "hdfs"

    local_path = _local_path_from_uri(value)
    if not local_path.is_dir():
        raise SparkParityError("Spark local input directory does not exist")
    missing = [
        filename
        for filename in _RESOURCE_FILES
        if not (local_path / filename).is_file()
    ]
    if missing:
        raise SparkParityError("Spark local input is missing resource files")
    return "local"


def compare_aggregates(
    expected: Mapping[str, Mapping[str, int]],
    actual: Mapping[str, Mapping[str, int]],
) -> dict[str, Any]:
    """Compare monthly aggregate values without depending on Spark."""

    periods = sorted(set(expected) | set(actual))
    rows: list[dict[str, Any]] = []
    mismatch_count = 0
    for period in periods:
        expected_row = {
            field: int(expected.get(period, {}).get(field, 0))
            for field in PARITY_FIELDS
        }
        actual_row = {
            field: int(actual.get(period, {}).get(field, 0))
            for field in PARITY_FIELDS
        }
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


def run_spark_parity(
    input_uri: str,
    expected_metrics: Path,
    output_file: Path,
    master: str = "local[*]",
) -> Path:
    """Run the optional Spark aggregation and write a local parity report."""

    if output_file.exists():
        raise SparkParityError("Spark parity output already exists")
    input_kind = validate_input_uri(input_uri)
    repo, source_run_id, expected = _load_expected_metrics(expected_metrics)

    try:
        from pyspark.sql import SparkSession, functions as F
        from pyspark.sql.types import StringType, StructField, StructType
    except ImportError as exc:
        raise SparkParityError(
            "PySpark is not installed; install requirements-spark.txt first"
        ) from exc

    schema = StructType(
        [
            StructField("event_time", StringType(), True),
            StructField("actor_login", StringType(), True),
        ]
    )
    spark_uri = _spark_location(input_uri)
    actual: dict[str, dict[str, int]] = {}
    try:
        spark = (
            SparkSession.builder.master(master)
            .appName("project-health-spark-parity")
            .getOrCreate()
        )
        try:
            frames = {}
            for filename in _RESOURCE_FILES:
                text_rows = spark.read.text(
                    f"{spark_uri.rstrip('/')}/{filename}"
                )
                frames[filename] = (
                    text_rows.select(
                        F.from_json(F.col("value"), schema).alias("record")
                    )
                    .select(
                        F.col("record.event_time").alias("event_time"),
                        F.col("record.actor_login").alias("actor_login"),
                    )
                    .where(F.col("event_time").isNotNull())
                    .where(F.col("event_time").rlike(r"^\d{4}-\d{2}-"))
                    .withColumn(
                        "period", F.substring(F.col("event_time"), 1, 7)
                    )
                )

            for filename, field in _RESOURCE_FILES.items():
                counts = (
                    frames[filename]
                    .groupBy("period")
                    .count()
                    .collect()
                )
                for row in counts:
                    actual.setdefault(str(row["period"]), {})[field] = int(
                        row["count"]
                    )

            activity_frames = [
                frames[filename]
                .select("period", "actor_login")
                .where(F.col("actor_login").isNotNull())
                .where(F.length(F.trim(F.col("actor_login"))) > 0)
                for filename in (
                    "commits.jsonl",
                    "issues.jsonl",
                    "pull_requests.jsonl",
                )
            ]
            activity = activity_frames[0]
            for frame in activity_frames[1:]:
                activity = activity.unionByName(frame)
            contributors = (
                activity.groupBy("period")
                .agg(
                    F.countDistinct("actor_login").alias(
                        "active_contributor_count"
                    )
                )
                .collect()
            )
            for row in contributors:
                actual.setdefault(str(row["period"]), {})[
                    "active_contributor_count"
                ] = int(row["active_contributor_count"])
        finally:
            spark.stop()
    except SparkParityError:
        raise
    except Exception as exc:
        raise SparkParityError("Spark parity execution failed") from exc

    comparison = compare_aggregates(expected, actual)
    payload = {
        "schema_version": 1,
        "status": "success" if comparison["mismatch_count"] == 0 else "failed",
        "engine": "pyspark",
        "input_kind": input_kind,
        "comparison_scope": "monthly event counts and active contributors",
        "repo": repo,
        "source_run_id": source_run_id,
        "master": master,
        "generated_at": _now(),
        "compared_fields": list(PARITY_FIELDS),
        **comparison,
        "notes": [
            "This is an optional parity check, not a replacement for health scoring.",
            "The Python metrics contract remains authoritative until full Spark parity is verified.",
        ],
    }
    _write_json_atomic(output_file, payload)
    return output_file


def _load_expected_metrics(
    path: Path,
) -> tuple[str, str, dict[str, dict[str, int]]]:
    if not path.is_file():
        raise SparkParityError("expected metrics file does not exist")

    expected: dict[str, dict[str, int]] = {}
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
        if not isinstance(record, Mapping) or record.get("schema_version") != 1:
            raise SparkParityError("expected metrics record schema is invalid")
        current_repo = record.get("repo")
        current_run = record.get("source_run_id")
        period = record.get("period")
        if (
            not isinstance(current_repo, str)
            or not isinstance(current_run, str)
            or not isinstance(period, str)
            or not _SAFE_PERIOD.fullmatch(period)
        ):
            raise SparkParityError(f"expected metrics record {index} is invalid")
        if repo is None:
            repo = current_repo
            source_run_id = current_run
        if current_repo != repo or current_run != source_run_id:
            raise SparkParityError("expected metrics identity is inconsistent")
        if period in expected:
            raise SparkParityError("expected metrics contains duplicate periods")
        row: dict[str, int] = {}
        for field in PARITY_FIELDS:
            value = record.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise SparkParityError("expected metrics contains invalid counts")
            row[field] = value
        expected[period] = row

    if repo is None or source_run_id is None or not expected:
        raise SparkParityError("expected metrics is empty")
    return repo, source_run_id, expected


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
