from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from project_health.bigdata.hive_warehouse import (
    EXPECTED_STACK_VERSIONS,
    METRIC_FIELDS,
    RESOURCE_FILES,
    SUMMARY_TOTAL_FIELDS,
    HiveWarehouseError,
)
from project_health.bigdata.hive_warehouse_v2 import (
    HIVE_V2_BASE_URI,
    HIVE_V2_DATABASE,
    prepare_hive_stage_v2,
    render_partition_sql_v2,
    render_validation_queries_v2,
    verify_hive_results_v2,
    write_hive_v2_report_atomic,
)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _month_end(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _run_fixture(
    root: Path,
    *,
    experiment_id: str = "health-custom-cross-year",
    repo: str = "example-org/tool",
    run_id: str = "run-custom-001",
    since: str = "2024-09-15",
    until: str = "2025-03-10",
    first_period: str = "2024-09",
    month_count: int = 7,
    data_root: Path | None = None,
) -> tuple[Path, Path, Path, Path]:
    data_root = data_root or root
    processed_root, curated_root = data_root / "processed", data_root / "curated"
    start = f"{since}T00:00:00Z"
    end_date = date.fromisoformat(until) + timedelta(days=1)
    end = f"{end_date.isoformat()}T00:00:00Z"
    window = {"since": since, "until": until, "start": start, "end_exclusive": end}
    slug = repo.replace("/", "__")
    processed = processed_root / slug / run_id
    curated = curated_root / slug / run_id
    collected_at = "2026-09-27T12:00:00Z"

    processed_resources: dict[str, dict[str, object]] = {
        name: {"status": "success", "written": 0} for name in RESOURCE_FILES
    }
    processed_resources["commits"]["written"] = 1
    _write_json(processed / "manifest.json", {
        "schema_version": 1,
        "status": "success",
        "repo": repo,
        "source_run_id": run_id,
        "processed_at": collected_at,
        "window": {"start": start, "end_exclusive": end},
        "resources": processed_resources,
    })
    _write_jsonl(processed / "commits.jsonl", [{
        "schema_version": 1,
        "resource": "commit",
        "repo": repo,
        "source_run_id": run_id,
        "record_id": "sha-001",
        "event_time": "2024-09-20T12:00:00Z",
        "collected_at": collected_at,
        "actor_login": "tester",
        "sha": "sha-001",
        "message": "safe projection fixture",
        "author_login": "tester",
        "committer_login": "tester",
        "parent_count": 1,
        "page_url": "https://example.invalid/commit",
        "raw": {"must_not_be_staged": True},
    }])
    for resource in ("issues", "pull_requests", "contributors", "releases"):
        _write_jsonl(processed / RESOURCE_FILES[resource], [])

    year, month = (int(part) for part in first_period.split("-"))
    rows: list[dict[str, object]] = []
    for index in range(month_count):
        current_year, current_month = year, month
        for _ in range(index):
            current_year, current_month = _month_end(current_year, current_month)
        next_year, next_month = _month_end(current_year, current_month)
        period = f"{current_year:04d}-{current_month:02d}"
        rows.append({
            "schema_version": 1,
            "repo": repo,
            "source_run_id": run_id,
            "period": period,
            "period_start": f"{period}-01T00:00:00Z",
            "period_end": f"{next_year:04d}-{next_month:02d}-01T00:00:00Z",
            "commit_count": 1 if index == 0 else 0,
            "issue_opened_count": 0,
            "issue_closed_count": 0,
            "pr_opened_count": 0,
            "pr_closed_count": 0,
            "pr_merged_count": 0,
            "pr_merge_rate": None,
            "active_contributor_count": 1 if index == 0 else 0,
            "release_count": 0,
            "issue_closed_duration_sample_count": 0,
            "issue_closed_median_days": None,
            "pr_merged_duration_sample_count": 0,
            "pr_merged_median_days": None,
        })
    totals = {
        field: sum(int(row[field]) for row in rows)
        for field in (
            "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
            "pr_closed_count", "pr_merged_count", "release_count",
            "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
        )
    }
    totals.update({"pr_merge_rate": None, "active_contributor_peak": 1})
    summary = {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "generated_at": collected_at,
        "granularity": "month",
        "period_start": rows[0]["period_start"],
        "period_end": rows[-1]["period_end"],
        "period_count": len(rows),
        "totals": totals,
        "snapshot": {"contributor_count": 1, "contribution_total": 1, "collected_at": collected_at},
    }
    _write_json(curated / "summary.json", summary)
    _write_jsonl(curated / "metrics.jsonl", rows)
    partial_periods: list[str] = []
    window_start, window_end = date.fromisoformat(since), end_date
    for row in rows:
        row_year, row_month = (int(part) for part in str(row["period"]).split("-"))
        next_year, next_month = _month_end(row_year, row_month)
        if (
            date(row_year, row_month, 1) < window_start
            or date(next_year, next_month, 1) > window_end
        ):
            partial_periods.append(str(row["period"]))
    report_path = root / f"{experiment_id}.json"
    report = {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "batch_id": f"batch-{experiment_id}",
        "generated_at": collected_at,
        "status": "success",
        "provisional": True,
        "repository_count": 1,
        "eligible_repository_count": 1,
        "excluded_repository_count": 0,
        "window": window,
        "items": [{
            "repo": repo,
            "source_run_id": run_id,
            "eligible": True,
            "data_quality": {
                "period_count": len(rows),
                "partial_window_periods": partial_periods,
            },
        }],
    }
    _write_json(report_path, report)
    return report_path, processed_root, curated_root, curated


def _csv(rows: list[dict[str, object]], fields: tuple[str, ...]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(
        {key: "\\N" if value is None else value for key, value in row.items()}
        for row in rows
    )
    return output.getvalue()


def _query_results(stage: Path) -> dict[str, str]:
    manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))
    counts: list[dict[str, object]] = []
    summaries: list[dict[str, object]] = []
    metrics: list[dict[str, object]] = []
    grouped: list[dict[str, object]] = []
    stage_keys = {item["experiment_id"]: item["stage_key"] for item in manifest["experiments"]}
    for run in manifest["runs"]:
        exp_id, repo, run_id = run["experiment_id"], run["repo"], run["source_run_id"]
        partition = stage / "tables" / "run_summaries" / f"experiment_key={stage_keys[exp_id]}"
        summary = json.loads((partition / f"{run['file_key']}.jsonl").read_text(encoding="utf-8"))
        for table, count in run["resource_counts"].items():
            if count:
                counts.append({"dataset": table, "experiment_id": exp_id, "repo": repo, "row_count": count})
        counts.append({"dataset": "run_summaries", "experiment_id": exp_id, "repo": repo, "row_count": 1})
        counts.append({"dataset": "monthly_metrics", "experiment_id": exp_id, "repo": repo, "row_count": run["monthly_metric_rows"]})
        summary_row: dict[str, object] = {
            "experiment_id": exp_id,
            "repo": repo,
            "source_run_id": run_id,
            "period_count": summary["period_count"],
            "period_start": summary["period_start"],
            "period_end": summary["period_end"],
            **{f"total_{key}": summary["totals"][key] for key in SUMMARY_TOTAL_FIELDS},
            "contributor_count": summary["snapshot"]["contributor_count"],
            "contribution_total": summary["snapshot"]["contribution_total"],
            "collected_at": summary["snapshot"]["collected_at"],
        }
        summaries.append(summary_row)
        metric_path = stage / "tables" / "monthly_metrics" / f"experiment_key={stage_keys[exp_id]}" / f"{run['file_key']}.jsonl"
        monthly = [json.loads(line) for line in metric_path.read_text(encoding="utf-8").splitlines() if line]
        for row in monthly:
            metrics.append({"experiment_id": exp_id, **{field: row[field] for field in (
                "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS,
            )}})
        grouped.append({
            "experiment_id": exp_id,
            "repo": repo,
            "month_count": summary["period_count"],
            **{field: summary["totals"][field] for field in (
                "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
                "pr_closed_count", "pr_merged_count", "release_count",
                "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
            )},
            "active_contributor_peak": summary["totals"]["active_contributor_peak"],
            "pr_merge_rate": summary["totals"]["pr_merge_rate"],
        })
    return {
        "counts": _csv(counts, ("dataset", "experiment_id", "repo", "row_count")),
        "summaries": _csv(summaries, (
            "experiment_id", "repo", "source_run_id", "period_count", "period_start", "period_end",
            *(f"total_{field}" for field in SUMMARY_TOTAL_FIELDS),
            "contributor_count", "contribution_total", "collected_at",
        )),
        "metrics": _csv(metrics, ("experiment_id", "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS)),
        "grouped": _csv(grouped, (
            "experiment_id", "repo", "month_count", "commit_count", "issue_opened_count", "issue_closed_count",
            "pr_opened_count", "pr_closed_count", "pr_merged_count", "release_count",
            "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
            "active_contributor_peak", "pr_merge_rate",
        )),
    }


def _stage(tmp_path: Path) -> tuple[Path, Path, Path, Path, Path]:
    report, processed, curated, curated_run = _run_fixture(tmp_path)
    stage = tmp_path / "staging"
    prepare_hive_stage_v2(
        experiment_reports=[report],
        processed_root=processed,
        curated_root=curated,
        staging_dir=stage,
        attempt_id="attempt-v2-001",
    )
    return stage, report, processed, curated, curated_run


def test_v2_stages_cross_year_partial_months_and_strips_raw(tmp_path: Path) -> None:
    stage, report_path, _, _, _ = _stage(tmp_path)
    manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))
    run = manifest["runs"][0]

    assert manifest["schema_version"] == 2
    assert manifest["experiment_ids"] == ["health-custom-cross-year"]
    assert run["periods"] == [
        "2024-09", "2024-10", "2024-11", "2024-12", "2025-01", "2025-02", "2025-03"
    ]
    assert run["partial_window_periods"] == ["2024-09", "2025-03"]
    assert len(manifest["input_hashes"]) == 8
    staged_commit = next((stage / "tables" / "commits").rglob("*.jsonl"))
    commit = json.loads(staged_commit.read_text(encoding="utf-8"))
    assert "raw" not in commit
    assert commit["sha"] == "sha-001"
    assert str(tmp_path) not in (stage / "stage_manifest.json").read_text(encoding="utf-8")
    assert report_path.name in (stage / "stage_manifest.json").read_text(encoding="utf-8")


def test_v2_queries_partition_by_attempt_and_experiment(tmp_path: Path) -> None:
    stage, _, _, _, _ = _stage(tmp_path)
    manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))

    partition_sql = render_partition_sql_v2(manifest)
    assert partition_sql.count("ALTER TABLE") == 7
    assert f"ALTER TABLE {HIVE_V2_DATABASE}." in partition_sql
    assert HIVE_V2_BASE_URI in partition_sql
    assert "experiment_id='health-custom-cross-year'" in partition_sql
    queries = render_validation_queries_v2(manifest)
    assert all(f"{HIVE_V2_DATABASE}." in query for query in queries.values())
    assert "attempt_id='attempt-v2-001'" in queries["metrics"]
    assert "experiment_id IN ('health-custom-cross-year')" in queries["metrics"]


def test_v2_verification_checks_all_monthly_fields_and_input_hashes(tmp_path: Path) -> None:
    stage, _, processed, curated, _ = _stage(tmp_path)
    query = _query_results(stage)
    report = verify_hive_results_v2(
        staging_dir=stage,
        counts_csv=query["counts"],
        summaries_csv=query["summaries"],
        metrics_csv=query["metrics"],
        grouped_csv=query["grouped"],
        processed_root=processed,
        curated_root=curated,
        versions=EXPECTED_STACK_VERSIONS,
    )

    assert report["schema_version"] == 2
    assert report["status"] == "success", report["comparison"]
    assert report["experiment_count"] == 1
    assert report["run_count"] == 1
    assert report["monthly_metric_rows"] == 7
    assert report["record_counts"]["by_repository"][0]["partial_window_periods"] == ["2024-09", "2025-03"]
    assert report["comparison"]["metric_fields"] == list(METRIC_FIELDS)
    assert report["comparison"]["mismatch_count"] == 0
    assert report["comparison"]["source_hashes_unchanged"] is True

    wrong_rows = list(csv.DictReader(io.StringIO(query["metrics"])))
    wrong_rows[0]["commit_count"] = "9"
    wrong = _csv(
        wrong_rows,
        ("experiment_id", "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS),
    )
    bad = verify_hive_results_v2(
        staging_dir=stage,
        counts_csv=query["counts"],
        summaries_csv=query["summaries"],
        metrics_csv=wrong,
        grouped_csv=query["grouped"],
        processed_root=processed,
        curated_root=curated,
        versions=EXPECTED_STACK_VERSIONS,
    )
    assert bad["status"] == "failed"
    assert bad["comparison"]["mismatch_count"] > 0

    wrong_groups = list(csv.DictReader(io.StringIO(query["grouped"])))
    wrong_groups[0]["active_contributor_peak"] = "2"
    bad_grouped = verify_hive_results_v2(
        staging_dir=stage,
        counts_csv=query["counts"],
        summaries_csv=query["summaries"],
        metrics_csv=query["metrics"],
        grouped_csv=_csv(wrong_groups, (
            "experiment_id", "repo", "month_count", "commit_count", "issue_opened_count",
            "issue_closed_count", "pr_opened_count", "pr_closed_count", "pr_merged_count",
            "release_count", "issue_closed_duration_sample_count",
            "pr_merged_duration_sample_count", "active_contributor_peak", "pr_merge_rate",
        )),
        processed_root=processed,
        curated_root=curated,
        versions=EXPECTED_STACK_VERSIONS,
    )
    assert bad_grouped["status"] == "failed"
    assert any(
        item.get("field") == "active_contributor_peak"
        for item in bad_grouped["comparison"]["mismatches"]
    )


def test_v2_rejects_bad_windows_mismatched_summary_and_short_runs(tmp_path: Path) -> None:
    report, processed, curated, curated_run = _run_fixture(tmp_path)
    document = json.loads(report.read_text(encoding="utf-8"))
    document["window"]["end_exclusive"] = "2025-03-10T00:00:00Z"
    _write_json(report, document)
    with pytest.raises(HiveWarehouseError, match="boundaries are inconsistent"):
        prepare_hive_stage_v2(
            experiment_reports=[report], processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "bad-window", attempt_id="attempt-v2-002",
        )
    assert not (tmp_path / "bad-window").exists()

    report, processed, curated, curated_run = _run_fixture(tmp_path / "summary")
    summary_path = curated_run / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["period_start"] = "2024-10-01T00:00:00Z"
    _write_json(summary_path, summary)
    with pytest.raises(HiveWarehouseError, match="summary range does not match metrics"):
        prepare_hive_stage_v2(
            experiment_reports=[report], processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "bad-summary", attempt_id="attempt-v2-003",
        )
    assert not (tmp_path / "bad-summary").exists()
    assert not list(tmp_path.glob("hive-v2-stage-*"))

    report, processed, curated, _ = _run_fixture(tmp_path / "short")
    document = json.loads(report.read_text(encoding="utf-8"))
    document["items"][0]["data_quality"]["period_count"] = 5
    _write_json(report, document)
    with pytest.raises(HiveWarehouseError, match="ineligible repository"):
        prepare_hive_stage_v2(
            experiment_reports=[report], processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "short-stage", attempt_id="attempt-v2-004",
        )
    assert not (tmp_path / "short-stage").exists()


def test_v2_rejects_month_buckets_outside_experiment_window(tmp_path: Path) -> None:
    report, processed, curated, _ = _run_fixture(tmp_path)
    document = json.loads(report.read_text(encoding="utf-8"))
    document["window"] = {
        "since": "2024-01-01",
        "until": "2024-07-31",
        "start": "2024-01-01T00:00:00Z",
        "end_exclusive": "2024-08-01T00:00:00Z",
    }
    _write_json(report, document)
    processed_manifest_path = (
        processed / "example-org__tool" / "run-custom-001" / "manifest.json"
    )
    processed_manifest = json.loads(processed_manifest_path.read_text(encoding="utf-8"))
    processed_manifest["window"] = {
        "start": "2024-01-01T00:00:00Z",
        "end_exclusive": "2024-08-01T00:00:00Z",
    }
    _write_json(processed_manifest_path, processed_manifest)

    with pytest.raises(HiveWarehouseError, match="does not intersect"):
        prepare_hive_stage_v2(
            experiment_reports=[report],
            processed_root=processed,
            curated_root=curated,
            staging_dir=tmp_path / "outside-window-stage",
            attempt_id="attempt-v2-outside",
        )
    assert not (tmp_path / "outside-window-stage").exists()


def test_v2_rejects_duplicate_source_run_failed_report_and_unsafe_identity(tmp_path: Path) -> None:
    report_a, processed, curated, _ = _run_fixture(tmp_path / "a", experiment_id="experiment-a")
    report_b, _, _, _ = _run_fixture(tmp_path / "b", experiment_id="experiment-b")
    _write_json(report_b, json.loads(report_b.read_text(encoding="utf-8")) | {"items": [
        json.loads(report_a.read_text(encoding="utf-8"))["items"][0]
    ]})
    with pytest.raises(HiveWarehouseError, match="source run appears in multiple"):
        prepare_hive_stage_v2(
            experiment_reports=[report_a, report_b], processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "duplicate", attempt_id="attempt-v2-005",
        )

    report, processed, curated, _ = _run_fixture(tmp_path / "failed")
    document = json.loads(report.read_text(encoding="utf-8"))
    document["status"] = "failed"
    _write_json(report, document)
    with pytest.raises(HiveWarehouseError, match="failed, incomplete, or invalid"):
        prepare_hive_stage_v2(
            experiment_reports=[report], processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "failed-stage", attempt_id="attempt-v2-006",
        )

    report, processed, curated, _ = _run_fixture(tmp_path / "unsafe")
    document = json.loads(report.read_text(encoding="utf-8"))
    document["items"][0]["repo"] = "../outside"
    _write_json(report, document)
    with pytest.raises(HiveWarehouseError, match="invalid or ineligible"):
        prepare_hive_stage_v2(
            experiment_reports=[report], processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "unsafe-stage", attempt_id="attempt-v2-007",
        )


def test_v2_accepts_multiple_dynamic_cohorts_and_rejects_existing_stage(tmp_path: Path) -> None:
    shared_data_root = tmp_path / "shared-data"
    report_a, processed_a, curated_a, _ = _run_fixture(
        tmp_path / "a", experiment_id="exp-2024-q4", repo="alpha/tool", run_id="run-alpha-001",
        data_root=shared_data_root,
    )
    report_b, processed_b, curated_b, _ = _run_fixture(
        tmp_path / "b", experiment_id="exp-2025-q1", repo="beta/service", run_id="run-beta-001",
        since="2025-01-10", until="2025-07-05", first_period="2025-01", month_count=7,
        data_root=shared_data_root,
    )
    target = tmp_path / "dynamic-stage"
    prepare_hive_stage_v2(
        experiment_reports=[report_a, report_b],
        processed_root=processed_a,
        curated_root=curated_a,
        staging_dir=target,
        attempt_id="attempt-v2-dynamic",
    )
    manifest = json.loads((target / "stage_manifest.json").read_text(encoding="utf-8"))
    assert manifest["experiment_ids"] == ["exp-2024-q4", "exp-2025-q1"]
    assert len(manifest["runs"]) == 2
    assert manifest["table_experiment_counts"]["monthly_metrics"] == {
        "exp-2024-q4": 7,
        "exp-2025-q1": 7,
    }
    query = _query_results(target)
    report = verify_hive_results_v2(
        staging_dir=target,
        counts_csv=query["counts"],
        summaries_csv=query["summaries"],
        metrics_csv=query["metrics"],
        grouped_csv=query["grouped"],
        processed_root=processed_a,
        curated_root=curated_a,
        versions=EXPECTED_STACK_VERSIONS,
    )
    assert report["status"] == "success", report["comparison"]
    assert report["experiment_count"] == 2
    assert report["run_count"] == 2
    assert report["monthly_metric_rows"] == 14
    assert len(report["record_counts"]["by_experiment"]) == 2
    with pytest.raises(HiveWarehouseError, match="staging target already exists"):
        prepare_hive_stage_v2(
            experiment_reports=[report_a, report_b],
            processed_root=processed_a,
            curated_root=curated_a,
            staging_dir=target,
            attempt_id="attempt-v2-dynamic",
        )
    assert processed_a.exists() and processed_b.exists()
    assert curated_a.exists() and curated_b.exists()


def test_v2_accepts_github_repository_names_up_to_one_hundred_characters(tmp_path: Path) -> None:
    repo = f"example-org/{'r' * 80}"
    report, processed, curated, _ = _run_fixture(
        tmp_path, experiment_id="long-repository-name", repo=repo
    )
    stage = prepare_hive_stage_v2(
        experiment_reports=[report],
        processed_root=processed,
        curated_root=curated,
        staging_dir=tmp_path / "long-repository-stage",
        attempt_id="attempt-v2-long-repo",
    )
    manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))
    assert manifest["runs"][0]["repo"] == repo


def test_v2_report_write_is_atomic_and_never_overwrites(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "report.json"
    with pytest.raises(ValueError):
        write_hive_v2_report_atomic(output, {"invalid_number": float("nan")})
    assert not output.exists()
    assert not list(output.parent.glob(f".{output.name}.*.tmp"))

    write_hive_v2_report_atomic(output, {"schema_version": 2, "status": "success"})
    original = output.read_bytes()
    with pytest.raises(HiveWarehouseError, match="already exists"):
        write_hive_v2_report_atomic(output, {"schema_version": 2, "status": "failed"})
    assert output.read_bytes() == original
