from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from project_health.api.main import app
from project_health.storage import mysql_store


client = TestClient(app)


def test_mysql_backend_routes_all_read_endpoints_without_changing_shapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")
    calls: list[tuple[str, tuple[Any, ...]]] = []
    summary = {"repo": "owner/project", "source_run_id": "run-01"}
    metric_response = {
        "repo": "owner/project",
        "source_run_id": "run-01",
        "period_start": "2025-02-01T00:00:00Z",
        "period_end": "2025-03-01T00:00:00Z",
        "period_count": 1,
        "items": [{"period": "2025-02"}],
    }
    baseline = {"model": {"name": "baseline-v1"}, "periods": []}
    calibrated = {"model": {"name": "calibrated-v1"}, "periods": []}
    experiment_list = [
        {
            "report_id": "exp.json",
            "experiment_id": "exp-v1",
            "batch_id": "batch-01",
            "generated_at": "2026-09-26T00:00:00Z",
            "status": "success",
            "provisional": True,
            "repository_count": 1,
            "eligible_repository_count": 1,
            "excluded_repository_count": 0,
        }
    ]
    annotation_list = [
        {
            "report_id": "ann.json",
            "experiment_id": "exp-v1",
            "batch_id": "batch-01",
            "generated_at": "2026-09-26T00:00:00Z",
            "status": "success",
            "provisional": True,
            "usable_for_calibration": True,
            "repository_count": 1,
            "period_count": 1,
            "expected_sample_count": 1,
            "annotated_sample_count": 1,
            "consensus_coverage": 1.0,
        }
    ]
    experiment_detail = {"report_id": "exp.json", "comparison": {}}
    annotation_detail = {"report_id": "ann.json", "agreement": {}}

    run_item = {
        "repo": "owner/project",
        "source_run_id": "run-01",
        "period_start": "2025-02-01T00:00:00Z",
        "period_end": "2025-03-01T00:00:00Z",
        "period_count": 1,
        "health_available": True,
    }
    monkeypatch.setattr(mysql_store, "list_runs", lambda: [run_item])
    monkeypatch.setattr(mysql_store, "get_summary", lambda *args: summary)

    def metrics(*args: Any) -> dict[str, Any]:
        calls.append(("metrics", args))
        return metric_response

    def health(*args: Any) -> dict[str, Any]:
        calls.append(("health", args))
        return calibrated if args[-1] == "calibrated-v1" else baseline

    monkeypatch.setattr(mysql_store, "get_metrics", metrics)
    monkeypatch.setattr(mysql_store, "get_health", health)
    monkeypatch.setattr(
        mysql_store,
        "list_reports",
        lambda kind: experiment_list if kind == "experiments" else annotation_list,
    )
    monkeypatch.setattr(
        mysql_store,
        "get_report",
        lambda kind, report_id: experiment_detail if kind == "experiments" else annotation_detail,
    )

    assert client.get("/api/v1/runs").json() == {"items": [run_item]}
    assert client.get("/api/v1/projects/owner/project/runs/run-01/summary").json() == summary
    selected_metrics = client.get(
        "/api/v1/projects/owner/project/runs/run-01/metrics",
        params={"start_period": "2025-02", "end_period": "2025-02"},
    )
    assert selected_metrics.json() == metric_response
    assert calls[-1] == ("metrics", ("owner", "project", "run-01", "2025-02", "2025-02"))
    assert client.get(
        "/api/v1/projects/owner/project/runs/run-01/health",
        params={"model": "baseline-v1"},
    ).json() == baseline
    assert client.get(
        "/api/v1/projects/owner/project/runs/run-01/health",
        params={"model": "calibrated-v1"},
    ).json() == calibrated
    assert client.get("/api/v1/reports/experiments").json() == {"items": experiment_list}
    assert client.get("/api/v1/reports/annotations").json() == {"items": annotation_list}
    assert client.get("/api/v1/reports/experiments/exp.json").json() == experiment_detail
    assert client.get("/api/v1/reports/annotations/ann.json").json() == annotation_detail


def test_mysql_unavailable_is_generic_503_but_liveness_remains_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")

    def unavailable() -> list[dict[str, Any]]:
        raise mysql_store.MySQLStoreError("secret-value-must-not-leak; C:\\private\\path")

    monkeypatch.setattr(mysql_store, "list_runs", unavailable)
    response = client.get("/api/v1/runs")
    liveness = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "MySQL query backend unavailable"}
    assert "secret-value-must-not-leak" not in response.text
    assert "private" not in response.text
    assert liveness.status_code == 200
    assert liveness.json() == {"status": "ok"}


def test_invalid_backend_configuration_is_not_silently_treated_as_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "mssql")
    response = client.get("/api/v1/runs")
    assert response.status_code == 500
    assert response.json() == {"detail": "invalid API data backend"}
