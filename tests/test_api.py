from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from project_health.analytics.health import calculate_health
from project_health.api.main import app


client = TestClient(app)


def metric_row(
    period: str,
    period_start: str,
    period_end: str,
    **values: Any,
) -> dict[str, Any]:
    row = {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-001",
        "period": period,
        "period_start": period_start,
        "period_end": period_end,
        "commit_count": 0,
        "issue_opened_count": 0,
        "issue_closed_count": 0,
        "pr_opened_count": 0,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "active_contributor_count": 0,
        "release_count": 0,
        "issue_closed_duration_sample_count": 0,
        "issue_closed_median_days": None,
        "pr_merged_duration_sample_count": 0,
        "pr_merged_median_days": None,
    }
    row.update(values)
    return row


def make_run(
    root: Path,
    *,
    repo: str = "example/project",
    run_id: str = "run-001",
    rows: list[dict[str, Any]] | None = None,
    with_health: bool = True,
) -> Path:
    rows = rows or [
        metric_row(
            "2026-01",
            "2026-01-01T00:00:00Z",
            "2026-02-01T00:00:00Z",
            commit_count=10,
            issue_opened_count=5,
            pr_opened_count=5,
            pr_closed_count=2,
            pr_merged_count=1,
            pr_merge_rate=0.5,
            active_contributor_count=3,
            release_count=1,
            issue_closed_duration_sample_count=1,
            issue_closed_median_days=5.0,
            pr_merged_duration_sample_count=1,
            pr_merged_median_days=10.0,
        ),
        metric_row(
            "2026-02",
            "2026-02-01T00:00:00Z",
            "2026-03-01T00:00:00Z",
            commit_count=1,
            pr_opened_count=1,
            active_contributor_count=1,
        ),
    ]
    rows = [dict(row, repo=repo, source_run_id=run_id) for row in rows]
    run_dir = root / repo.replace("/", "__", 1) / run_id
    run_dir.mkdir(parents=True)
    summary = {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "generated_at": "2026-03-01T00:00:00Z",
        "granularity": "month",
        "period_start": rows[0]["period_start"] if rows else None,
        "period_end": rows[-1]["period_end"] if rows else None,
        "period_count": len(rows),
        "totals": {
            "pr_closed_count": sum(row["pr_closed_count"] for row in rows),
            "pr_merged_count": sum(row["pr_merged_count"] for row in rows),
            "pr_merge_rate": (
                round(
                    sum(row["pr_merged_count"] for row in rows)
                    / sum(row["pr_closed_count"] for row in rows),
                    4,
                )
                if sum(row["pr_closed_count"] for row in rows)
                else None
            ),
        },
        "snapshot": {},
    }
    (run_dir / "summary.json").write_text(
        json.dumps(summary), encoding="utf-8"
    )
    (run_dir / "metrics.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    if with_health:
        calculate_health(run_dir)
    return run_dir


def test_existing_health_endpoint_is_unchanged() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_run_list_is_sorted_and_skips_incomplete_runs(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    make_run(root, repo="zeta/project", run_id="run-002", with_health=True)
    make_run(root, repo="alpha/project", run_id="run-001", with_health=False)
    (root / "incomplete__project" / "run-003").mkdir(parents=True)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    response = client.get("/api/v1/runs")

    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "repo": "alpha/project",
            "source_run_id": "run-001",
            "period_start": "2026-01-01T00:00:00Z",
            "period_end": "2026-03-01T00:00:00Z",
            "period_count": 2,
            "health_available": False,
            "coverage_status": "unknown",
        },
        {
            "repo": "zeta/project",
            "source_run_id": "run-002",
            "period_start": "2026-01-01T00:00:00Z",
            "period_end": "2026-03-01T00:00:00Z",
            "period_count": 2,
            "health_available": True,
            "coverage_status": "unknown",
        },
    ]


def test_summary_and_metrics_endpoints_support_inclusive_filter(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = make_run(root, with_health=True)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    summary_response = client.get(
        "/api/v1/projects/example/project/runs/run-001/summary"
    )
    metrics_response = client.get(
        "/api/v1/projects/example/project/runs/run-001/metrics",
        params={"start_period": "2026-02", "end_period": "2026-02"},
    )

    assert summary_response.status_code == 200
    assert summary_response.json()["repo"] == "example/project"
    assert summary_response.json()["period_count"] == 2
    assert metrics_response.status_code == 200
    assert metrics_response.json()["period_count"] == 1
    assert metrics_response.json()["items"][0]["period"] == "2026-02"
    assert metrics_response.json()["period_start"] == "2026-02-01T00:00:00Z"
    assert metrics_response.json()["period_end"] == "2026-03-01T00:00:00Z"
    assert (run_dir / "health.json").is_file()


def test_summary_endpoint_rejects_merge_rate_that_disagrees_with_counts(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = make_run(root, with_health=False)
    summary_path = run_dir / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["totals"]["pr_merge_rate"] = 0.6
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    response = client.get("/api/v1/projects/example/project/runs/run-001/summary")

    assert response.status_code == 500


def test_metrics_endpoint_rejects_merge_rate_that_disagrees_with_counts(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = make_run(root, with_health=False)
    metrics_path = run_dir / "metrics.jsonl"
    rows = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines()]
    rows[0]["pr_merge_rate"] = 0.6
    metrics_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    response = client.get("/api/v1/projects/example/project/runs/run-001/metrics")

    assert response.status_code == 500


def test_health_filter_rebuilds_summary_and_trend(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    make_run(root, with_health=True)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    full_response = client.get("/api/v1/projects/example/project/runs/run-001/health")
    filtered_response = client.get(
        "/api/v1/projects/example/project/runs/run-001/health",
        params={"start_period": "2026-02", "end_period": "2026-02"},
    )
    empty_response = client.get(
        "/api/v1/projects/example/project/runs/run-001/health",
        params={"start_period": "2027-01", "end_period": "2027-01"},
    )

    assert full_response.status_code == 200
    assert full_response.json()["trend"]["direction"] == "down"
    assert filtered_response.status_code == 200
    filtered = filtered_response.json()
    assert filtered["period_count"] == 1
    assert filtered["overall_score"] == 12.0
    assert filtered["overall_level"] == "risk"
    assert filtered["trend"]["direction"] == "unknown"
    assert filtered["periods"][0]["trend"] == "baseline"
    assert filtered["periods"][0]["score_change"] is None
    assert filtered["periods"][0]["drivers"] == []
    assert empty_response.status_code == 200
    assert empty_response.json()["periods"] == []
    assert empty_response.json()["overall_score"] is None
    assert empty_response.json()["overall_level"] == "unknown"


def test_health_endpoint_supports_explicit_calibrated_model(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = make_run(root, with_health=True)
    calculate_health(run_dir, model_name="calibrated-v1")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    response = client.get(
        "/api/v1/projects/example/project/runs/run-001/health",
        params={"model": "calibrated-v1"},
    )

    assert response.status_code == 200
    assert response.json()["model"]["name"] == "calibrated-v1"


def test_missing_or_invalid_health_model_is_rejected(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    make_run(root, with_health=True)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    invalid = client.get(
        "/api/v1/projects/example/project/runs/run-001/health",
        params={"model": "unknown-v1"},
    )
    missing = client.get(
        "/api/v1/projects/example/project/runs/run-001/health",
        params={"model": "calibrated-v1"},
    )

    assert invalid.status_code == 400
    assert missing.status_code == 404


def experiment_report() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "experiment_id": "health-v1-2025",
        "batch_id": "batch-001",
        "generated_at": "2026-09-01T00:00:00Z",
        "provisional": True,
        "status": "success",
        "input_status": "success",
        "window": {
            "since": "2025-01-01",
            "until": "2025-12-31",
            "start": "2025-01-01T00:00:00Z",
            "end_exclusive": "2026-01-01T00:00:00Z",
        },
        "repository_count": 1,
        "eligible_repository_count": 1,
        "excluded_repository_count": 0,
        "items": [
            {
                "repo": "example/project",
                "source_run_id": "run-001",
                "eligible": True,
                "exclusion_reasons": [],
                "data_quality": {"period_count": 12},
                "metrics": {"totals": {}, "snapshot": {}},
                "models": {
                    "baseline-v1": {"overall_score": 72.5},
                    "calibrated-v1": {"overall_score": 74.0},
                },
                "score_delta": 1.5,
                "warnings": [],
            }
        ],
        "comparison": {
            "models": [],
            "score_deltas": [],
            "private_reason": "do not expose",
        },
    }


def annotation_report() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "experiment_id": "health-v1-2025",
        "batch_id": "batch-001",
        "generated_at": "2026-09-02T00:00:00Z",
        "provisional": True,
        "status": "success",
        "usable_for_calibration": True,
        "cohort": {
            "repository_count": 1,
            "period_count": 12,
            "expected_sample_count": 12,
        },
        "readiness": {"ready": True},
        "coverage": {
            "annotation_count": 2,
            "annotated_sample_count": 1,
            "consensus_coverage": 1.0,
        },
        "agreement": {"raw_agreement_rate": 1.0},
        "items": [
            {
                "repo": "example/project",
                "period": "2025-01",
                "reason": "private reason",
                "annotator": "private annotator",
            }
        ],
        "models": {"baseline-v1": {}, "calibrated-v1": {}},
        "comparison": {"accuracy_delta": 0.1},
    }


def hive_v1_report() -> dict[str, Any]:
    years = {"2024": 1, "2025": 2}
    metric_fields = [
        "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
        "pr_closed_count", "pr_merged_count", "pr_merge_rate",
        "active_contributor_count", "release_count",
        "issue_closed_duration_sample_count", "issue_closed_median_days",
        "pr_merged_duration_sample_count", "pr_merged_median_days",
    ]
    return {
        "schema_version": 1,
        "attempt_id": "attempt-v1",
        "generated_at": "2026-09-26T16:00:07Z",
        "status": "success",
        "provisional": True,
        "experiment_ids": ["health-v1-2024", "health-v1-2025"],
        "batch_ids": {"2024": "batch-2024", "2025": "batch-2025"},
        "windows": {
            "2024": {
                "since": "2024-01-01", "until": "2024-12-31",
                "start": "2024-01-01T00:00:00Z", "end_exclusive": "2025-01-01T00:00:00Z",
            },
            "2025": {
                "since": "2025-01-01", "until": "2025-12-31",
                "start": "2025-01-01T00:00:00Z", "end_exclusive": "2026-01-01T00:00:00Z",
            },
        },
        "repository_count": 5,
        "run_count": 10,
        "summary_rows": 10,
        "monthly_metric_rows": 120,
        "metric_fields_compared": metric_fields,
        "stack": {"hive": "4.2.1", "hadoop": "3.4.1", "postgres": "17.11-bookworm"},
        "table_counts": {
            table: dict(years)
            for table in (
                "commits", "issues", "pull_requests", "contributors", "releases",
                "run_summaries", "monthly_metrics",
            )
        },
        "comparison": {
            "count_mismatch_count": 0,
            "summary_mismatch_count": 0,
            "monthly_mismatch_count": 0,
            "grouped_mismatch_count": 0,
            "source_hash_mismatch_count": 0,
            "source_hashes_unchanged": True,
            "mismatch_count": 0,
            "mismatches": [{"path": "D:\\private\\input.json", "token": "never expose"}],
        },
    }


def hive_v2_report() -> dict[str, Any]:
    tables = {
        "commits": 4,
        "issues": 3,
        "pull_requests": 2,
        "contributors": 5,
        "releases": 1,
        "run_summaries": 1,
        "monthly_metrics": 6,
    }
    window = {
        "since": "2024-08-15", "until": "2025-02-10",
        "start": "2024-08-15T00:00:00Z", "end_exclusive": "2025-02-11T00:00:00Z",
    }
    metric_fields = [
        "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
        "pr_closed_count", "pr_merged_count", "pr_merge_rate",
        "active_contributor_count", "release_count",
        "issue_closed_duration_sample_count", "issue_closed_median_days",
        "pr_merged_duration_sample_count", "pr_merged_median_days",
    ]
    return {
        "schema_version": 2,
        "attempt_id": "attempt-v2",
        "generated_at": "2026-09-27T10:00:00Z",
        "status": "success",
        "provisional": True,
        "experiment_count": 1,
        "experiment_ids": ["custom-window"],
        "repository_count": 1,
        "run_count": 1,
        "summary_rows": 1,
        "monthly_metric_rows": 6,
        "stack": {"hive": "4.2.1", "hadoop": "3.4.1", "private_path": "D:\\secret"},
        "record_counts": {
            "by_experiment": [{
                "experiment_id": "custom-window", "batch_id": "batch-custom", "window": window,
                "repository_count": 1, "run_count": 1, "summary_rows": 1,
                "monthly_metric_rows": 6, "partial_window_period_count": 2,
                "table_record_counts": tables,
            }],
            "by_repository": [{
                "experiment_id": "custom-window", "repo": "example/project",
                "source_run_id": "run-custom", "period_count": 6,
                "partial_window_periods": ["2024-08", "2025-02"],
                "table_record_counts": tables,
                "source_file": "D:\\private\\raw.jsonl",
            }],
        },
        "comparison": {
            "metric_fields": metric_fields,
            "mismatch_count": 0, "mismatches": [{"password": "never expose"}],
            "source_hashes_unchanged": True, "source_hash_count": 80, "changed_hash_count": 0,
        },
    }


def write_report(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_report_lists_are_sorted_and_skip_corrupt_files(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "reports"
    older = experiment_report()
    newer = experiment_report()
    older["generated_at"] = "2026-09-01T00:00:00Z"
    newer["generated_at"] = "2026-09-03T00:00:00Z"
    write_report(root / "experiments" / "older.json", older)
    write_report(root / "experiments" / "newer.json", newer)
    write_report(root / "experiments" / "broken.json", {"not": "a report"})
    write_report(root / "annotations" / "labels.json", annotation_report())
    monkeypatch.setenv("REPORTS_ROOT", str(root))

    experiments = client.get("/api/v1/reports/experiments")
    annotations = client.get("/api/v1/reports/annotations")

    assert experiments.status_code == 200
    assert [item["report_id"] for item in experiments.json()["items"]] == [
        "newer.json",
        "older.json",
    ]
    assert annotations.status_code == 200
    assert annotations.json()["items"][0]["usable_for_calibration"] is True


def test_report_details_are_aggregate_only_and_paths_are_safe(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "reports"
    write_report(root / "experiments" / "experiment.json", experiment_report())
    write_report(root / "annotations" / "labels.json", annotation_report())
    monkeypatch.setenv("REPORTS_ROOT", str(root))

    experiment_response = client.get(
        "/api/v1/reports/experiments/experiment.json"
    )
    annotation_response = client.get(
        "/api/v1/reports/annotations/labels.json"
    )
    traversal = client.get(
        "/api/v1/reports/experiments/%2E%2E.json"
    )

    assert experiment_response.status_code == 200
    assert annotation_response.status_code == 200
    assert "private_reason" not in experiment_response.text
    assert "reason" not in annotation_response.text
    assert "annotator" not in annotation_response.text
    assert str(root) not in experiment_response.text
    assert traversal.status_code == 400


def test_corrupt_report_details_return_500(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "reports"
    path = root / "experiments" / "broken.json"
    path.parent.mkdir(parents=True)
    path.write_text("not-json", encoding="utf-8")
    monkeypatch.setenv("REPORTS_ROOT", str(root))

    response = client.get("/api/v1/reports/experiments/broken.json")

    assert response.status_code == 500
    assert response.json() == {"detail": "report JSON is invalid"}


def test_hive_report_list_includes_valid_v1_and_v2_and_skips_invalid(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "reports"
    write_report(root / "hive" / "older.json", hive_v1_report())
    write_report(root / "hive-v2" / "newer.json", hive_v2_report())
    write_report(root / "hive-v2" / "corrupt.json", {"schema_version": 9})
    monkeypatch.setenv("REPORTS_ROOT", str(root))

    before = {path: path.read_bytes() for path in root.rglob("*.json")}
    response = client.get("/api/v1/reports/hive")

    assert response.status_code == 200
    items = response.json()["items"]
    assert [(item["version"], item["report_id"]) for item in items] == [
        ("v2", "newer.json"),
        ("v1", "older.json"),
    ]
    assert items[0]["partial_window_period_count"] == 2
    assert items[0]["metric_field_count"] == 13
    assert items[0]["mismatch_count"] == 0
    assert {path: path.read_bytes() for path in root.rglob("*.json")} == before


def test_hive_report_details_are_versioned_and_aggregate_only(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "reports"
    v1_path = root / "hive" / "v1.json"
    v2_path = root / "hive-v2" / "v2.json"
    write_report(v1_path, hive_v1_report())
    write_report(v2_path, hive_v2_report())
    monkeypatch.setenv("REPORTS_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")

    v1 = client.get("/api/v1/reports/hive/v1/v1.json")
    v2 = client.get("/api/v1/reports/hive/v2/v2.json")

    assert v1.status_code == 200
    assert v1.json()["table_counts"]["commits"] == {"2024": 1, "2025": 2}
    assert "mismatches" not in v1.json()["comparison"]
    assert v2.status_code == 200
    assert v2.json()["experiment_summaries"][0]["window"]["since"] == "2024-08-15"
    assert v2.json()["repository_summaries"][0]["partial_window_periods"] == [
        "2024-08", "2025-02",
    ]
    assert v2.json()["comparison"]["source_hash_count"] == 80
    assert "mismatches" not in v2.json()["comparison"]
    assert "D:\\private" not in v1.text + v2.text
    assert "D:\\secret" not in v1.text + v2.text
    assert "password" not in v1.text + v2.text
    assert v1_path.read_text(encoding="utf-8") == json.dumps(hive_v1_report())
    assert v2_path.read_text(encoding="utf-8") == json.dumps(hive_v2_report())


def test_hive_report_details_reject_unsafe_missing_and_corrupt_reports(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "reports"
    write_report(root / "hive-v2" / "broken.json", {"schema_version": 2})
    monkeypatch.setenv("REPORTS_ROOT", str(root))

    bad_version = client.get("/api/v1/reports/hive/v3/report.json")
    traversal = client.get("/api/v1/reports/hive/v2/%2E%2E.json")
    missing = client.get("/api/v1/reports/hive/v1/missing.json")
    corrupt = client.get("/api/v1/reports/hive/v2/broken.json")

    assert bad_version.status_code == 400
    assert traversal.status_code == 400
    assert missing.status_code == 404
    assert corrupt.status_code == 500
    assert str(root) not in corrupt.text


def test_invalid_filters_missing_health_and_path_traversal_are_rejected(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    make_run(root, with_health=False)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    invalid_month = client.get(
        "/api/v1/projects/example/project/runs/run-001/metrics",
        params={"start_period": "2026-13"},
    )
    reversed_range = client.get(
        "/api/v1/projects/example/project/runs/run-001/metrics",
        params={"start_period": "2026-03", "end_period": "2026-01"},
    )
    missing_health = client.get(
        "/api/v1/projects/example/project/runs/run-001/health"
    )
    traversal = client.get(
        "/api/v1/projects/%2E%2E/project/runs/run-001/summary"
    )

    assert invalid_month.status_code == 400
    assert reversed_range.status_code == 400
    assert missing_health.status_code == 404
    assert traversal.status_code == 400


def test_invalid_json_returns_500_without_leaking_path(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = root / "example__project" / "run-001"
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text("not-json", encoding="utf-8")
    (run_dir / "metrics.jsonl").write_text("", encoding="utf-8")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    response = client.get(
        "/api/v1/projects/example/project/runs/run-001/summary"
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "summary.json is invalid"}
    assert str(root) not in response.text


def test_api_does_not_modify_curated_files(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = make_run(root, with_health=True)
    before = {
        name: (run_dir / name).read_bytes()
        for name in ("summary.json", "metrics.jsonl", "health.json")
    }
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))

    response = client.get(
        "/api/v1/projects/example/project/runs/run-001/health",
        params={"start_period": "2026-01", "end_period": "2026-02"},
    )

    assert response.status_code == 200
    for name, content in before.items():
        assert (run_dir / name).read_bytes() == content


def test_coverage_endpoint_keeps_legacy_unknown_and_reports_missing_materialized_month(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    from project_health.analytics.coverage import RESOURCE_NAMES

    root = tmp_path / "curated"
    run_dir = make_run(root)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    path = "/api/v1/projects/example/project/runs/run-001/coverage"
    legacy = client.get(path)
    assert legacy.status_code == 200
    assert legacy.json()["status"] == "unknown"
    assert legacy.json()["requested_window"] is None
    assert [item["period"] for item in legacy.json()["periods"]] == ["2026-01", "2026-02"]

    summary_path = run_dir / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["source"] = {
        "schema_version": 1,
        "requested_window": {
            "start": "2026-01-15T00:00:00Z", "end_exclusive": "2026-04-01T00:00:00Z",
        },
        "resources": {
            name: {
                "collection": {"status": "success", "page_count": 1, "fetched": 20,
                               "written": 20, "skipped": 0},
                "processing": {"status": "success", "input_records": 20, "written": 20,
                               "invalid": 0, "duplicates": 0, "skipped": 0, "invalid_reasons": {}},
            } for name in RESOURCE_NAMES
        },
    }
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    before = (run_dir / "metrics.jsonl").read_bytes()
    response = client.get(path)
    assert response.status_code == 200
    periods = response.json()["periods"]
    assert [(item["period"], item["window_status"], item["status"], item["has_metrics"])
            for item in periods] == [
        ("2026-01", "partial", "partial", True),
        ("2026-02", "full", "full", True),
        ("2026-03", "full", "full", False),
    ]
    assert (run_dir / "metrics.jsonl").read_bytes() == before
    filtered = client.get(path, params={"start_period": "2026-03", "end_period": "2026-03"})
    assert filtered.status_code == 200
    assert len(filtered.json()["periods"]) == 1
    assert filtered.json()["periods"][0]["has_metrics"] is False
    assert client.get(path, params={"start_period": "2026-13"}).status_code == 400


def test_scoring_explanation_endpoint_preserves_scores_and_uses_selected_periods(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    root = tmp_path / "curated"
    run_dir = make_run(root)
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    before = {item.name: item.read_bytes() for item in run_dir.iterdir() if item.is_file()}
    base = "/api/v1/projects/example/project/runs/run-001/"
    original = client.get(base + "health").json()
    response = client.get(base + "health-explanation")
    assert response.status_code == 200
    explanation = response.json()
    assert explanation["repo"] == "example/project"
    assert explanation["source_run_id"] == "run-001"
    assert explanation["model_id"] == original["model"]["name"]
    assert explanation["configuration_source"] == "embedded"
    assert [item["score"] for item in explanation["periods"]] == [
        item["score"] for item in original["periods"]
    ]
    for item in explanation["periods"]:
        assert item["available"] is True
        assert abs(item["contribution_sum"] + item["rounding_difference"] - item["score"]) < 1e-6
    filtered = client.get(base + "health-explanation",
                          params={"start_period": "2026-02", "end_period": "2026-02"})
    assert filtered.status_code == 200
    assert [item["period"] for item in filtered.json()["periods"]] == ["2026-02"]
    assert filtered.json()["periods"][0]["change"]["previous_period"] is None
    assert client.get(base + "health-explanation", params={"model": "calibrated-v1"}).status_code == 404
    assert {item.name: item.read_bytes() for item in run_dir.iterdir() if item.is_file()} == before
