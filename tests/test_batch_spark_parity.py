from __future__ import annotations

import json
from pathlib import Path

import pytest

from project_health.bigdata.batch_parity import (
    EXPERIMENTS,
    REPOSITORIES,
    BatchParityError,
    finalize_batch,
    main,
    prepare_batch,
)
from project_health.bigdata.spark_parity import PARITY_FIELDS


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")


def _metric_record(repo: str, run_id: str, period: str) -> dict[str, object]:
    record: dict[str, object] = {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "period": period,
    }
    record.update({field: 0 for field in PARITY_FIELDS if field not in {
        "pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days"
    }})
    record.update({
        "pr_merge_rate": None,
        "issue_closed_median_days": None,
        "pr_merged_median_days": None,
    })
    return record


def _inputs(tmp_path: Path) -> tuple[list[Path], Path, Path]:
    processed_root = tmp_path / "processed"
    curated_root = tmp_path / "curated"
    report_paths = []
    for year, spec in EXPERIMENTS.items():
        items = []
        for repo_index, repo in enumerate(REPOSITORIES):
            run_id = f"{year}{repo_index:02d}T000000000000Z"
            relative = Path(repo.replace("/", "__")) / run_id
            processed_dir = processed_root / relative
            curated_dir = curated_root / relative
            for filename in (
                "commits.jsonl", "issues.jsonl", "pull_requests.jsonl",
                "contributors.jsonl", "releases.jsonl",
            ):
                (processed_dir / filename).parent.mkdir(parents=True, exist_ok=True)
                (processed_dir / filename).write_text("", encoding="utf-8")
            _write_json(processed_dir / "manifest.json", {
                "schema_version": 1,
                "status": "success",
                "repo": repo,
                "source_run_id": run_id,
                "window": {"start": spec["start"], "end_exclusive": spec["end_exclusive"]},
            })
            metrics_path = curated_dir / "metrics.jsonl"
            metrics_path.parent.mkdir(parents=True, exist_ok=True)
            metrics_path.write_text("".join(
                json.dumps(_metric_record(repo, run_id, f"{year}-{month:02d}")) + "\n"
                for month in range(1, 13)
            ), encoding="utf-8")
            items.append({
                "repo": repo,
                "source_run_id": run_id,
                "eligible": True,
                "data_quality": {"period_count": 12},
            })
        report = tmp_path / f"{spec['experiment_id']}.json"
        _write_json(report, {
            "schema_version": 1,
            "experiment_id": spec["experiment_id"],
            "batch_id": f"source-{year}",
            "status": "success",
            "repository_count": 5,
            "eligible_repository_count": 5,
            "window": {"start": spec["start"], "end_exclusive": spec["end_exclusive"]},
            "items": items,
        })
        report_paths.append(report)
    return report_paths, processed_root, curated_root


def _parity_report(item: dict[str, object], *, mismatch: bool = False) -> dict[str, object]:
    periods = []
    for month in range(1, 13):
        expected = _metric_record(
            str(item["repo"]), str(item["source_run_id"]), f"{item['year']}-{month:02d}"
        )
        actual = dict(expected)
        fields: list[str] = []
        if mismatch and month == 1:
            actual["commit_count"] = 1
            fields = ["commit_count"]
        periods.append({
            "period": f"{item['year']}-{month:02d}",
            "expected": {key: expected[key] for key in PARITY_FIELDS},
            "spark": {key: actual[key] for key in PARITY_FIELDS},
            "matches": not fields,
            "mismatched_fields": fields,
        })
    return {
        "schema_version": 1,
        "status": "failed" if mismatch else "success",
        "repo": item["repo"],
        "source_run_id": item["source_run_id"],
        "compared_fields": list(PARITY_FIELDS),
        "period_count": 12,
        "mismatch_count": int(mismatch),
        "periods": periods,
    }


def _scenario_summary() -> dict[str, object]:
    return {
        "schema_version": 1,
        "status": "success",
        "compared_fields": list(PARITY_FIELDS),
        "cases": [
            {"name": "temporal", "status": "success", "period_count": 4,
             "compared_field_count": 13, "mismatch_count": 0, "report_file": "reports/temporal.json"},
            {"name": "sparse", "status": "success", "period_count": 3,
             "compared_field_count": 13, "mismatch_count": 0, "report_file": "reports/sparse.json"},
            {"name": "malformed", "status": "rejected_as_expected", "period_count": 0,
             "compared_field_count": 13, "mismatch_count": None, "report_file": None},
        ],
    }


def _prepared(tmp_path: Path) -> tuple[Path, Path, Path, list[dict[str, object]], list[Path]]:
    reports, processed_root, curated_root = _inputs(tmp_path)
    batch_manifest = prepare_batch(
        list(reversed(reports)),
        processed_root=processed_root,
        curated_root=curated_root,
        output_dir=tmp_path / "batch",
        batch_id="batch-29",
    )
    manifest = json.loads(batch_manifest.read_text(encoding="utf-8"))
    return batch_manifest, processed_root, curated_root, manifest["items"], reports


def _execution(batch_manifest: Path, items: list[dict[str, object]], tmp_path: Path,
               *, mismatch_at: int | None = None, skipped_at: int | None = None) -> Path:
    batch_root = batch_manifest.parent
    execution_items = []
    for index, item in enumerate(items):
        report_relative = None
        status = "success"
        error_category = None
        if index == skipped_at:
            status = "skipped"
            error_category = "environment_unavailable"
        else:
            report_relative = f"runs/{index}.json"
            _write_json(batch_root / report_relative, _parity_report(item, mismatch=index == mismatch_at))
            if index == mismatch_at:
                status = "failed"
                error_category = "parity_mismatch"
        execution_items.append({
            "year": item["year"],
            "repo": item["repo"],
            "source_run_id": item["source_run_id"],
            "status": status,
            "report_file": report_relative,
            "error_category": error_category,
        })
    _write_json(batch_root / "scenarios" / "summary.json", _scenario_summary())
    execution_path = batch_root / "execution.json"
    _write_json(execution_path, {
        "schema_version": 1,
        "batch_id": "batch-29",
        "scenario_status": "success",
        "scenario_summary_file": "scenarios/summary.json",
        "items": execution_items,
    })
    return execution_path


def test_prepare_batch_validates_and_orders_all_ten_runs(tmp_path: Path) -> None:
    batch_manifest, _, _, items, _ = _prepared(tmp_path)
    payload = json.loads(batch_manifest.read_text(encoding="utf-8"))
    assert len(items) == payload["expected_run_count"] == 10
    assert payload["expected_period_count"] == 120
    assert [(item["year"], item["repo"]) for item in items] == [
        (year, repo) for year in (2024, 2025) for repo in REPOSITORIES
    ]
    assert all(len(item["source_hashes"]) == 7 for item in items)


def test_prepare_rejects_invalid_annual_window_and_source_manifest(tmp_path: Path) -> None:
    reports, processed_root, curated_root = _inputs(tmp_path)
    payload = json.loads(reports[0].read_text(encoding="utf-8"))
    payload["window"]["start"] = "2023-01-01T00:00:00Z"
    _write_json(reports[0], payload)
    with pytest.raises(BatchParityError, match="complete annual experiment"):
        prepare_batch(reports, processed_root=processed_root, curated_root=curated_root,
                      output_dir=tmp_path / "batch")
    assert not (tmp_path / "batch").exists()


def test_prepare_rejects_invalid_metrics_and_existing_output(tmp_path: Path) -> None:
    reports, processed_root, curated_root = _inputs(tmp_path)
    metric = curated_root / "pallets__flask" / "202400T000000000000Z" / "metrics.jsonl"
    metric.write_text("{}\n", encoding="utf-8")
    with pytest.raises(BatchParityError, match="curated metrics are invalid"):
        prepare_batch(reports, processed_root=processed_root, curated_root=curated_root,
                      output_dir=tmp_path / "batch")
    (tmp_path / "existing").mkdir()
    with pytest.raises(BatchParityError, match="already exists"):
        prepare_batch(reports, processed_root=processed_root, curated_root=curated_root,
                      output_dir=tmp_path / "existing")


def test_finalize_success_reports_all_120_months_and_1560_values(tmp_path: Path) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path)
    output = batch_manifest.parent / "summary.json"
    finalize_batch(batch_manifest, execution, output, experiment_reports=reports,
                   processed_root=processed_root, curated_root=curated_root)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["status"] == "success"
    assert (result["success_count"], result["failure_count"], result["skipped_count"]) == (10, 0, 0)
    assert result["compared_period_count"] == 120
    assert result["compared_metric_value_count"] == 120 * 13
    assert result["mismatch_period_count"] == result["mismatch_field_count"] == 0
    assert result["source_hashes_unchanged"] is True
    assert all(not Path(value).is_absolute() for value in (result["items"][0]["report_file"],))


def test_finalize_records_mismatch_and_skipped_runs(tmp_path: Path) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path, mismatch_at=0, skipped_at=1)
    output = batch_manifest.parent / "summary.json"
    finalize_batch(batch_manifest, execution, output, experiment_reports=reports,
                   processed_root=processed_root, curated_root=curated_root)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["status"] == "failed"
    assert (result["success_count"], result["failure_count"], result["skipped_count"]) == (8, 1, 1)
    assert result["compared_period_count"] == 108
    assert result["mismatch_period_count"] == result["mismatch_field_count"] == 1
    assert result["items"][0]["error_category"] == "parity_mismatch"
    assert result["items"][1]["error_category"] == "environment_unavailable"


@pytest.mark.parametrize("damage", ["invalid_json", "schema", "identity", "metric_fields"])
def test_finalize_isolates_invalid_run_report_and_continues(
    tmp_path: Path, damage: str
) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path)
    report_path = batch_manifest.parent / "runs" / "0.json"
    if damage == "invalid_json":
        report_path.write_text('{"private_marker":"must-not-leak",\n', encoding="utf-8")
    else:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if damage == "schema":
            report["schema_version"] = 2
        elif damage == "identity":
            report["repo"] = "other/repository"
        else:
            del report["periods"][0]["expected"]["commit_count"]
        _write_json(report_path, report)

    output = batch_manifest.parent / "summary.json"
    finalize_batch(batch_manifest, execution, output, experiment_reports=reports,
                   processed_root=processed_root, curated_root=curated_root)

    serialized = output.read_text(encoding="utf-8")
    result = json.loads(serialized)
    assert result["status"] == "failed"
    assert (result["success_count"], result["failure_count"], result["skipped_count"]) == (9, 1, 0)
    assert result["compared_period_count"] == 9 * 12
    assert result["compared_metric_value_count"] == 9 * 12 * len(PARITY_FIELDS)
    assert result["mismatch_period_count"] == result["mismatch_field_count"] == 0
    assert result["items"][0]["status"] == "failed"
    assert result["items"][0]["error_category"] == "invalid_report"
    assert result["items"][-1]["status"] == "success"
    assert "must-not-leak" not in serialized
    assert str(report_path) not in serialized


def test_finalize_preserves_missing_report_category(tmp_path: Path) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path)
    payload = json.loads(execution.read_text(encoding="utf-8"))
    payload["items"][0]["report_file"] = None
    _write_json(execution, payload)

    output = batch_manifest.parent / "summary.json"
    finalize_batch(batch_manifest, execution, output, experiment_reports=reports,
                   processed_root=processed_root, curated_root=curated_root)

    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["status"] == "failed"
    assert (result["success_count"], result["failure_count"], result["skipped_count"]) == (9, 1, 0)
    assert result["items"][0]["error_category"] == "missing_report"
    assert result["compared_period_count"] == 9 * 12


def test_finalize_downgrades_changed_source_hash_to_failure(tmp_path: Path) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path)
    changed = processed_root / items[0]["run_directory"] / "commits.jsonl"
    changed.write_text('{"changed":true}\n', encoding="utf-8")
    output = batch_manifest.parent / "summary.json"
    finalize_batch(batch_manifest, execution, output, experiment_reports=reports,
                   processed_root=processed_root, curated_root=curated_root)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["status"] == "failed"
    assert result["failure_count"] == 1
    assert result["items"][0]["source_hashes_unchanged"] is False
    assert result["items"][0]["error_category"] == "source_hash_changed"


def test_finalize_detects_changed_experiment_report_hash(tmp_path: Path) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path)
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    report["generated_at"] = "changed"
    _write_json(reports[0], report)
    output = batch_manifest.parent / "summary.json"
    finalize_batch(batch_manifest, execution, output, experiment_reports=reports,
                   processed_root=processed_root, curated_root=curated_root)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["status"] == "failed"
    assert result["source_hashes_unchanged"] is False
    assert any(not source["sha256_unchanged"] for source in result["input_reports"])


@pytest.mark.parametrize(
    "unsafe_path", ["../outside.json", "/outside.json", "D:/outside.json", "D:outside.json"]
)
def test_finalize_rejects_report_path_traversal_and_overwrite(
    tmp_path: Path, unsafe_path: str
) -> None:
    batch_manifest, processed_root, curated_root, items, reports = _prepared(tmp_path)
    execution = _execution(batch_manifest, items, tmp_path)
    payload = json.loads(execution.read_text(encoding="utf-8"))
    payload["items"][0]["report_file"] = unsafe_path
    _write_json(execution, payload)
    with pytest.raises(BatchParityError, match="unsafe"):
        finalize_batch(batch_manifest, execution, batch_manifest.parent / "summary.json",
                       experiment_reports=reports,
                       processed_root=processed_root, curated_root=curated_root)

    existing = batch_manifest.parent / "present.json"
    existing.write_text("{}\n", encoding="utf-8")
    with pytest.raises(BatchParityError, match="already exists"):
        finalize_batch(batch_manifest, execution, existing, experiment_reports=reports,
                       processed_root=processed_root, curated_root=curated_root)


def test_batch_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "prepare" in capsys.readouterr().out
