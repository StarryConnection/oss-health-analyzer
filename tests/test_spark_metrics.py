from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pytest

from project_health.bigdata import spark_parity
from project_health.bigdata.spark_parity import (
    PARITY_FIELDS,
    SparkAggregation,
    SparkExecution,
    SparkParityError,
    _build_summary,
    _monthly_records,
    materialize_spark_metrics,
)


REPO = "owner/name"
RUN_ID = "20240101T000000000000Z"
COLLECTED_AT = "2026-09-20T13:24:53Z"
WINDOW = {
    "start": "2024-01-01T00:00:00Z",
    "end_exclusive": "2025-01-01T00:00:00Z",
}
_FLOAT_FIELDS = {
    "pr_merge_rate",
    "issue_closed_median_days",
    "pr_merged_median_days",
}


def _zero_metrics() -> dict[str, int | float | None]:
    return {field: None if field in _FLOAT_FIELDS else 0 for field in PARITY_FIELDS}


def _fixture_aggregation() -> SparkAggregation:
    january = _zero_metrics()
    january.update(commit_count=1, issue_opened_count=2, pr_opened_count=1, active_contributor_count=1)
    march = _zero_metrics()
    march.update(
        commit_count=2,
        issue_closed_count=1,
        pr_opened_count=1,
        pr_closed_count=2,
        pr_merged_count=1,
        pr_merge_rate=0.5,
        active_contributor_count=2,
        release_count=1,
        issue_closed_duration_sample_count=1,
        issue_closed_median_days=1.25,
        pr_merged_duration_sample_count=1,
        pr_merged_median_days=2.0,
    )
    return SparkAggregation(
        monthly={"2024-01": january, "2024-03": march},
        contributor_count=2,
        contribution_total=3,
        collected_at=COLLECTED_AT,
    )


def _make_input_and_reference(tmp_path: Path) -> tuple[Path, Path, list[dict[str, object]]]:
    processed = tmp_path / "data" / "processed" / "owner__name" / RUN_ID
    processed.mkdir(parents=True)
    (processed / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "success",
                "repo": REPO,
                "source_run_id": RUN_ID,
                "window": WINDOW,
            }
        ),
        encoding="utf-8",
    )
    for filename in (
        "commits.jsonl",
        "issues.jsonl",
        "pull_requests.jsonl",
        "contributors.jsonl",
        "releases.jsonl",
    ):
        (processed / filename).write_text("", encoding="utf-8")

    reference = tmp_path / "data" / "curated" / "owner__name" / RUN_ID
    reference.mkdir(parents=True)
    rows = _monthly_records(REPO, RUN_ID, _fixture_aggregation().monthly)
    payloads = [json.dumps(row, separators=(",", ":")) for row in rows]
    (reference / "metrics.jsonl").write_text("\n".join(payloads) + "\n", encoding="utf-8")
    summary = _build_summary(
        REPO,
        RUN_ID,
        rows,
        {
            "contributor_count": 2,
            "contribution_total": 3,
            "collected_at": COLLECTED_AT,
        },
    )
    summary["generated_at"] = COLLECTED_AT
    (reference / "summary.json").write_text(json.dumps(summary), encoding="utf-8")

    from project_health.analytics.health import calculate_health

    calculate_health(reference, model_name="baseline-v1")
    calculate_health(reference, model_name="calibrated-v1")
    return processed, reference, rows


def _patch_spark(monkeypatch: pytest.MonkeyPatch, aggregation: SparkAggregation) -> None:
    monkeypatch.setattr(
        spark_parity,
        "_run_spark_aggregation",
        lambda *_args, **_kwargs: SparkExecution(
            input_kind="local",
            window=(
                datetime(2024, 1, 1, tzinfo=timezone.utc),
                datetime(2025, 1, 1, tzinfo=timezone.utc),
            ),
            aggregation=aggregation,
            spark_version="3.5.9",
            hadoop_version="3.5.0",
        ),
    )


def test_monthly_records_fill_gaps_and_preserve_all_metric_fields() -> None:
    rows = _monthly_records(REPO, RUN_ID, _fixture_aggregation().monthly)

    assert [row["period"] for row in rows] == ["2024-01", "2024-02", "2024-03"]
    assert set(PARITY_FIELDS).issubset(rows[1])
    assert rows[1]["commit_count"] == 0
    assert rows[1]["pr_merge_rate"] is None
    assert rows[1]["period_start"] == "2024-02-01T00:00:00Z"
    assert rows[1]["period_end"] == "2024-03-01T00:00:00Z"


def test_materialize_writes_python_compatible_run_and_two_health_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    processed, reference, _ = _make_input_and_reference(tmp_path)
    source_hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in processed.iterdir()
    }
    output = tmp_path / "data" / "spark-curated" / "owner__name" / RUN_ID
    _patch_spark(monkeypatch, _fixture_aggregation())

    result = materialize_spark_metrics(str(processed), reference, output)

    assert result == output
    assert {path.name for path in output.iterdir()} == {
        "metrics.jsonl",
        "summary.json",
        "health.json",
        "health-calibrated.json",
        "spark_manifest.json",
    }
    rows = [json.loads(line) for line in (output / "metrics.jsonl").read_text().splitlines()]
    assert len(rows) == 3
    assert rows[1]["commit_count"] == 0
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["period_count"] == 3
    assert summary["totals"]["commit_count"] == 3
    assert summary["snapshot"] == {
        "contributor_count": 2,
        "contribution_total": 3,
        "collected_at": COLLECTED_AT,
    }
    for filename in ("health.json", "health-calibrated.json"):
        spark_health = json.loads((output / filename).read_text(encoding="utf-8"))
        ref_health = json.loads((reference / filename).read_text(encoding="utf-8"))
        assert spark_health["periods"] == ref_health["periods"]
        assert spark_health["overall_score"] == ref_health["overall_score"]
        assert spark_health["overall_level"] == ref_health["overall_level"]
    manifest_text = (output / "spark_manifest.json").read_text(encoding="utf-8")
    manifest = json.loads(manifest_text)
    assert manifest["mismatch_count"] == 0
    assert manifest["compared_fields"] == list(PARITY_FIELDS)
    assert str(tmp_path) not in manifest_text
    assert "hdfs://" not in manifest_text
    assert "token" not in manifest_text.lower()
    assert {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in processed.iterdir()
    } == source_hashes


def test_empty_metrics_reference_can_be_materialized(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reference = tmp_path / "data" / "curated" / "owner__name" / "empty-run"
    reference.mkdir(parents=True)
    (reference / "metrics.jsonl").write_text("", encoding="utf-8")
    (reference / "summary.json").write_text(
        json.dumps(
            {
                **_build_summary(
                    REPO,
                    "empty-run",
                    [],
                    {"contributor_count": 0, "contribution_total": 0, "collected_at": None},
                ),
                "generated_at": COLLECTED_AT,
            }
        ),
        encoding="utf-8",
    )
    processed = tmp_path / "data" / "processed" / "owner__name" / "empty-run"
    processed.mkdir(parents=True)
    (processed / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "success",
                "repo": REPO,
                "source_run_id": "empty-run",
                "window": WINDOW,
            }
        ),
        encoding="utf-8",
    )
    for filename in (
        "commits.jsonl",
        "issues.jsonl",
        "pull_requests.jsonl",
        "contributors.jsonl",
        "releases.jsonl",
    ):
        (processed / filename).write_text("", encoding="utf-8")
    _patch_spark(
        monkeypatch,
        SparkAggregation({}, 0, 0, None),
    )
    output = tmp_path / "data" / "spark-curated" / "owner__name" / "empty-run"

    materialize_spark_metrics(str(processed), reference, output)

    assert (output / "metrics.jsonl").read_text(encoding="utf-8") == ""
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["period_count"] == 0
    assert summary["period_start"] is None and summary["period_end"] is None
    assert summary["snapshot"]["collected_at"] is None


def test_metric_mismatch_refuses_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    processed, reference, _ = _make_input_and_reference(tmp_path)
    bad = _fixture_aggregation()
    altered = {period: dict(row) for period, row in bad.monthly.items()}
    altered["2024-01"]["commit_count"] += 1
    _patch_spark(monkeypatch, SparkAggregation(altered, 2, 3, COLLECTED_AT))
    output_parent = tmp_path / "data" / "spark-curated" / "owner__name"
    output = output_parent / RUN_ID

    with pytest.raises(SparkParityError, match="differ from Python reference"):
        materialize_spark_metrics(str(processed), reference, output)

    assert not output.exists()
    assert not output_parent.exists()


def test_summary_mismatch_refuses_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    processed, reference, _ = _make_input_and_reference(tmp_path)
    _patch_spark(monkeypatch, SparkAggregation(_fixture_aggregation().monthly, 9, 99, COLLECTED_AT))
    output = tmp_path / "data" / "spark-curated" / "owner__name" / RUN_ID

    with pytest.raises(SparkParityError, match="summary differs"):
        materialize_spark_metrics(str(processed), reference, output)

    assert not output.exists()


def test_existing_output_is_never_replaced_or_spark_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    processed, reference, _ = _make_input_and_reference(tmp_path)
    output = tmp_path / "data" / "spark-curated" / "owner__name" / RUN_ID
    output.mkdir(parents=True)
    marker = output / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(spark_parity, "_run_spark_aggregation", lambda *_a, **_k: pytest.fail())

    with pytest.raises(SparkParityError, match="already exists"):
        materialize_spark_metrics(str(processed), reference, output)

    assert marker.read_text(encoding="utf-8") == "keep"


def test_health_failure_cleans_only_the_temporary_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    processed, reference, _ = _make_input_and_reference(tmp_path)
    output_parent = tmp_path / "data" / "spark-curated" / "owner__name"
    output = output_parent / RUN_ID
    _patch_spark(monkeypatch, _fixture_aggregation())

    def fail_health(*_args: object, **_kwargs: object) -> Path:
        raise RuntimeError("synthetic scoring failure")

    monkeypatch.setattr("project_health.analytics.health.calculate_health", fail_health)
    with pytest.raises(SparkParityError, match="unable to publish"):
        materialize_spark_metrics(str(processed), reference, output)

    assert not output.exists()
    assert list(output_parent.iterdir()) == []
    assert list(output_parent.parent.glob(".spark-*.partial")) == []
