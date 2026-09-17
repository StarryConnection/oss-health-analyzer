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
        "totals": {},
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
        },
        {
            "repo": "zeta/project",
            "source_run_id": "run-002",
            "period_start": "2026-01-01T00:00:00Z",
            "period_end": "2026-03-01T00:00:00Z",
            "period_count": 2,
            "health_available": True,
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
