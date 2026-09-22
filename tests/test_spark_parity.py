from pathlib import Path

import pytest

from project_health.bigdata.spark_parity import (
    PARITY_FIELDS,
    SparkParityError,
    compare_aggregates,
    run_spark_parity,
    validate_input_uri,
)


def _expected(period: str = "2025-01") -> dict[str, dict[str, int]]:
    return {
        period: {field: index + 1 for index, field in enumerate(PARITY_FIELDS)}
    }


def test_compare_aggregates_reports_field_level_mismatches() -> None:
    actual = _expected()
    actual["2025-01"]["pr_opened_count"] = 99

    result = compare_aggregates(_expected(), actual)

    assert result["period_count"] == 1
    assert result["mismatch_count"] == 1
    assert result["periods"][0]["mismatched_fields"] == ["pr_opened_count"]


def test_compare_aggregates_fills_missing_periods_with_zero() -> None:
    result = compare_aggregates(_expected(), {})

    assert result["period_count"] == 1
    assert result["mismatch_count"] == 1
    assert result["periods"][0]["spark"]["commit_count"] == 0


def test_validate_input_uri_requires_the_minimal_local_contract(
    tmp_path: Path,
) -> None:
    input_dir = tmp_path / "processed"
    input_dir.mkdir()
    for filename in (
        "commits.jsonl",
        "issues.jsonl",
        "pull_requests.jsonl",
        "releases.jsonl",
    ):
        (input_dir / filename).write_text("", encoding="utf-8")

    assert validate_input_uri(str(input_dir)) == "local"
    assert validate_input_uri(
        "hdfs://namenode:8020/project-health/processed/run"
    ) == "hdfs"


def test_spark_runtime_is_optional_and_does_not_create_output(
    tmp_path: Path,
) -> None:
    if __import__("importlib.util").util.find_spec("pyspark") is not None:
        pytest.skip("the optional Spark runtime is installed")

    input_dir = tmp_path / "processed"
    input_dir.mkdir()
    for filename in (
        "commits.jsonl",
        "issues.jsonl",
        "pull_requests.jsonl",
        "releases.jsonl",
    ):
        (input_dir / filename).write_text("", encoding="utf-8")
    metrics = tmp_path / "metrics.jsonl"
    metrics.write_text(
        '{"schema_version":1,"repo":"owner/name","source_run_id":"run",'
        '"period":"2025-01","commit_count":1,"issue_opened_count":1,'
        '"pr_opened_count":1,"release_count":1,'
        '"active_contributor_count":1}\n',
        encoding="utf-8",
    )
    output = tmp_path / "parity.json"

    with pytest.raises(SparkParityError, match="PySpark is not installed"):
        run_spark_parity(str(input_dir), metrics, output)

    assert not output.exists()
