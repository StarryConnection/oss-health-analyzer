import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pytest

from project_health.bigdata.spark_parity import (
    PARITY_FIELDS,
    SparkParityError,
    _epoch_micros,
    _load_expected_metrics,
    _parse_timestamp,
    _rounded_duration_days,
    _validate_processed_manifest,
    compare_aggregates,
    run_spark_parity,
    validate_input_uri,
)

_SCENARIO_SCRIPT = Path(__file__).parents[1] / "scripts" / "create_spark_parity_scenarios.py"
_SCENARIO_SPEC = importlib.util.spec_from_file_location("spark_parity_scenarios", _SCENARIO_SCRIPT)
assert _SCENARIO_SPEC is not None and _SCENARIO_SPEC.loader is not None
_SCENARIO_MODULE = importlib.util.module_from_spec(_SCENARIO_SPEC)
sys.modules[_SCENARIO_SPEC.name] = _SCENARIO_MODULE
_SCENARIO_SPEC.loader.exec_module(_SCENARIO_MODULE)


REPO = "owner/name"
RUN_ID = "20240101T000000000000Z"
WINDOW = {
    "start": "2024-01-01T00:00:00Z",
    "end_exclusive": "2025-01-01T00:00:00Z",
}


def _expected(period: str = "2024-01") -> dict[str, dict[str, object]]:
    return {
        period: {
            "commit_count": 7,
            "issue_opened_count": 2,
            "issue_closed_count": 1,
            "pr_opened_count": 3,
            "pr_closed_count": 2,
            "pr_merged_count": 1,
            "pr_merge_rate": 0.5,
            "active_contributor_count": 4,
            "release_count": 1,
            "issue_closed_duration_sample_count": 1,
            "issue_closed_median_days": 2.75,
            "pr_merged_duration_sample_count": 1,
            "pr_merged_median_days": 4.5,
        }
    }


def _write_metrics(path: Path, rows: dict[str, dict[str, object]]) -> None:
    records = []
    for period, values in rows.items():
        records.append(
            {
                "schema_version": 1,
                "repo": REPO,
                "source_run_id": RUN_ID,
                "period": period,
                **values,
            }
        )
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records), encoding="utf-8"
    )


def _make_processed_run(parent: Path) -> Path:
    run_dir = parent / "owner__name" / RUN_ID
    run_dir.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "status": "success",
        "repo": REPO,
        "source_run_id": RUN_ID,
        "window": WINDOW,
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for filename in (
        "commits.jsonl",
        "issues.jsonl",
        "pull_requests.jsonl",
        "contributors.jsonl",
        "releases.jsonl",
    ):
        (run_dir / filename).write_text("", encoding="utf-8")
    return run_dir


def test_parity_fields_cover_all_thirteen_monthly_metrics() -> None:
    assert len(PARITY_FIELDS) == 13
    assert set(PARITY_FIELDS) == set(_expected()["2024-01"])


def test_synthetic_scenarios_encode_python_window_and_contributor_semantics(
    tmp_path: Path,
) -> None:
    scenarios = _SCENARIO_MODULE.create_scenarios(tmp_path / "scenarios")
    temporal = scenarios["cases"]["temporal"]
    metrics_path = tmp_path / "scenarios" / temporal["metrics_file"]
    rows = {
        row["period"]: row
        for row in map(json.loads, metrics_path.read_text(encoding="utf-8").splitlines())
    }

    assert list(rows) == ["2024-01", "2024-02", "2024-03", "2024-04"]
    assert rows["2024-01"]["issue_closed_count"] == 1
    assert rows["2024-01"]["issue_closed_median_days"] == 0.0
    assert rows["2024-02"]["issue_closed_median_days"] == 1.0
    assert rows["2024-02"]["pr_closed_count"] == 1
    assert rows["2024-02"]["pr_merged_count"] == 1
    assert rows["2024-03"]["issue_closed_count"] == 1
    assert rows["2024-03"]["pr_closed_count"] == 2
    assert rows["2024-03"]["pr_merged_count"] == 1
    assert rows["2024-03"]["pr_merge_rate"] == 0.5
    assert rows["2024-03"]["issue_closed_duration_sample_count"] == 0
    assert rows["2024-03"]["pr_merged_duration_sample_count"] == 0
    assert rows["2024-04"]["issue_closed_count"] == 0
    assert rows["2024-04"]["pr_closed_count"] == 0
    assert rows["2024-04"]["pr_merged_count"] == 1
    assert rows["2024-04"]["pr_merge_rate"] is None
    assert rows["2024-04"]["pr_merged_duration_sample_count"] == 1
    assert rows["2024-04"]["active_contributor_count"] == 4

    sparse = scenarios["cases"]["sparse"]
    sparse_metrics = tmp_path / "scenarios" / sparse["metrics_file"]
    sparse_rows = list(map(json.loads, sparse_metrics.read_text(encoding="utf-8").splitlines()))
    assert [row["period"] for row in sparse_rows] == ["2024-01", "2024-02", "2024-03"]
    assert sparse_rows[1]["commit_count"] == 0
    assert sparse_rows[1]["issue_opened_count"] == 0
    assert sparse_rows[1]["pr_merge_rate"] is None
    assert sparse_rows[1]["issue_closed_median_days"] is None

    malformed = scenarios["cases"]["malformed"]
    malformed_input = tmp_path / "scenarios" / malformed["processed_directory"]
    assert (malformed_input / "commits.jsonl").read_text(encoding="utf-8") == "{invalid json\n"


def test_compare_aggregates_reports_field_level_mismatches_including_float() -> None:
    actual = _expected()
    actual["2024-01"]["pr_merge_rate"] = 0.75
    actual["2024-01"]["issue_closed_median_days"] = 3.0

    result = compare_aggregates(_expected(), actual)

    assert result["period_count"] == 1
    assert result["mismatch_count"] == 1
    assert result["periods"][0]["mismatched_fields"] == [
        "pr_merge_rate",
        "issue_closed_median_days",
    ]


def test_compare_aggregates_preserves_null_and_zero_defaults() -> None:
    expected = _expected()
    expected["2024-01"]["pr_merge_rate"] = None
    expected["2024-01"]["issue_closed_median_days"] = None
    expected["2024-01"]["issue_closed_duration_sample_count"] = 0
    expected["2024-01"]["pr_merged_median_days"] = None
    expected["2024-01"]["pr_merged_duration_sample_count"] = 0
    assert compare_aggregates(expected, expected)["mismatch_count"] == 0

    result = compare_aggregates(expected, {})

    assert result["period_count"] == 1
    assert result["mismatch_count"] == 1
    row = result["periods"][0]["spark"]
    assert row["commit_count"] == 0
    assert row["pr_merge_rate"] is None
    assert row["issue_closed_median_days"] is None


def test_compare_aggregates_rejects_a_partially_missing_metric_row() -> None:
    incomplete = {"2024-01": {"commit_count": 1}}
    with pytest.raises(SparkParityError, match="missing required fields"):
        compare_aggregates(incomplete, incomplete)


def test_compare_aggregates_handles_gaps_and_zero_denominator() -> None:
    zero_row = {
        field: (0 if field.endswith("_count") else None)
        for field in PARITY_FIELDS
    }
    expected = {
        "2024-01": zero_row,
        "2024-02": _expected("2024-02")["2024-02"],
        "2024-03": zero_row,
    }
    actual = {"2024-02": _expected("2024-02")["2024-02"]}
    result = compare_aggregates(expected, actual)
    assert result["period_count"] == 3
    assert result["mismatch_count"] == 0
    assert result["periods"][0]["expected"]["pr_merge_rate"] is None
    assert result["periods"][2]["spark"]["pr_merged_median_days"] is None


def test_validate_input_uri_requires_five_resources_and_manifest(tmp_path: Path) -> None:
    run_dir = _make_processed_run(tmp_path)
    assert validate_input_uri(str(run_dir)) == "local"
    (run_dir / "contributors.jsonl").unlink()
    with pytest.raises(SparkParityError, match="missing required run files"):
        validate_input_uri(str(run_dir))


def test_hdfs_input_uri_must_have_a_host_and_path() -> None:
    assert validate_input_uri("hdfs://namenode:8020/root/owner__name/run") == "hdfs"
    with pytest.raises(SparkParityError):
        validate_input_uri("hdfs:///root/owner__name/run")
    with pytest.raises(SparkParityError):
        validate_input_uri("hdfs://namenode:8020/root/../owner__name/run")


def test_expected_metrics_validate_all_fields_and_null_invariants(tmp_path: Path) -> None:
    metrics = tmp_path / "metrics.jsonl"
    _write_metrics(metrics, _expected())
    repo, run_id, rows = _load_expected_metrics(metrics)
    assert (repo, run_id) == (REPO, RUN_ID)
    assert rows == _expected()

    invalid = _expected()
    invalid["2024-01"]["issue_closed_duration_sample_count"] = 0
    _write_metrics(metrics, invalid)
    with pytest.raises(SparkParityError, match="issue duration statistics"):
        _load_expected_metrics(metrics)


def test_expected_metrics_reject_invalid_types_and_inconsistent_merge_rate(
    tmp_path: Path,
) -> None:
    metrics = tmp_path / "metrics.jsonl"
    invalid = _expected()
    invalid["2024-01"]["release_count"] = True
    _write_metrics(metrics, invalid)
    with pytest.raises(SparkParityError, match="invalid counts"):
        _load_expected_metrics(metrics)

    invalid = _expected()
    invalid["2024-01"]["pr_merge_rate"] = None
    _write_metrics(metrics, invalid)
    with pytest.raises(SparkParityError, match="merge rate is inconsistent"):
        _load_expected_metrics(metrics)

    invalid = _expected()
    invalid["2024-01"]["pr_merge_rate"] = 0.75
    _write_metrics(metrics, invalid)
    with pytest.raises(SparkParityError, match="merge rate is inconsistent"):
        _load_expected_metrics(metrics)


def test_manifest_window_is_utc_left_closed_right_open(tmp_path: Path) -> None:
    run_dir = _make_processed_run(tmp_path)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    start, end = _validate_processed_manifest(
        manifest, REPO, RUN_ID, str(run_dir), "local"
    )
    start_us, end_us = _epoch_micros(start), _epoch_micros(end)
    at_start = _epoch_micros(_parse_timestamp(WINDOW["start"], "start"))
    at_end = _epoch_micros(_parse_timestamp(WINDOW["end_exclusive"], "end"))
    assert start_us <= at_start < end_us
    assert not start_us <= at_end < end_us


def test_processed_manifest_rejects_identity_window_and_run_path_mismatch(
    tmp_path: Path,
) -> None:
    run_dir = _make_processed_run(tmp_path)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    with pytest.raises(SparkParityError, match="identity"):
        _validate_processed_manifest(manifest, "other/repo", RUN_ID, str(run_dir), "local")

    manifest["window"]["start"] = "2024-01-01T00:00:00"
    with pytest.raises(SparkParityError, match="timezone"):
        _validate_processed_manifest(manifest, REPO, RUN_ID, str(run_dir), "local")


def test_duration_rounding_matches_python_metrics_and_excludes_negative() -> None:
    from project_health.analytics.metrics import _duration_days

    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    edge = start + timedelta(days=2.675)
    assert _rounded_duration_days(start, edge) == _duration_days(start, edge)
    assert _rounded_duration_days(edge, start) is None


def test_spark_runtime_is_optional_and_rejects_manifest_before_import(
    tmp_path: Path,
) -> None:
    if importlib.util.find_spec("pyspark") is not None:
        pytest.skip("the optional Spark runtime is installed")

    run_dir = _make_processed_run(tmp_path)
    metrics = tmp_path / "metrics.jsonl"
    _write_metrics(metrics, _expected())
    output = tmp_path / "parity.json"

    with pytest.raises(SparkParityError, match="PySpark is not installed"):
        run_spark_parity(str(run_dir), metrics, output)
    assert not output.exists()

    manifest_path = run_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps({"schema_version": 1, "status": "failed"}), encoding="utf-8"
    )
    with pytest.raises(SparkParityError, match="successful schema v1"):
        run_spark_parity(str(run_dir), metrics, output)
    assert not output.exists()
