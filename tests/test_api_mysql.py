from __future__ import annotations

import sys
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient

from project_health.api import curated
from project_health.api.main import app
from project_health.storage import mysql_store


client = TestClient(app)


def _install_connector(
    monkeypatch: pytest.MonkeyPatch,
    connect: Any,
) -> None:
    mysql_module = ModuleType("mysql")
    connector_module = ModuleType("mysql.connector")
    connector_module.connect = connect  # type: ignore[attr-defined]
    mysql_module.connector = connector_module  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "mysql", mysql_module)
    monkeypatch.setitem(sys.modules, "mysql.connector", connector_module)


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
        "coverage_status": "unknown",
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


def test_mysql_api_query_uses_dedicated_reader_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key, value in {
        "API_DATA_BACKEND": "mysql",
        "MYSQL_HOST": "db.example.test",
        "MYSQL_PORT": "3307",
        "MYSQL_DATABASE": "health",
        "MYSQL_USER": "writer-account",
        "MYSQL_PASSWORD": "writer-secret",
        "MYSQL_API_USER": "reader-account",
        "MYSQL_API_PASSWORD": "reader-secret",
    }.items():
        monkeypatch.setenv(key, value)

    calls: list[dict[str, Any]] = []

    class EmptyCursor:
        def execute(self, statement: str, params: Any = None) -> None:
            pass

        def fetchall(self) -> list[Any]:
            return []

        def close(self) -> None:
            pass

    class EmptyConnection:
        def cursor(self) -> EmptyCursor:
            return EmptyCursor()

        def close(self) -> None:
            pass

    def connect(**kwargs: Any) -> EmptyConnection:
        calls.append(kwargs)
        return EmptyConnection()

    _install_connector(monkeypatch, connect)

    response = client.get("/api/v1/runs")

    assert response.status_code == 200
    assert response.json() == {"items": []}
    assert len(calls) == 1
    assert calls[0]["user"] == "reader-account"
    assert calls[0]["password"] == "reader-secret"


def test_files_backend_does_not_require_or_open_mysql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    for key in (
        "MYSQL_HOST",
        "MYSQL_DATABASE",
        "MYSQL_USER",
        "MYSQL_PASSWORD",
        "MYSQL_API_USER",
        "MYSQL_API_PASSWORD",
    ):
        monkeypatch.setenv(key, "")
    monkeypatch.setattr(curated, "list_runs", lambda: [])

    calls: list[dict[str, Any]] = []
    _install_connector(monkeypatch, lambda **kwargs: calls.append(kwargs))

    response = client.get("/api/v1/runs")

    assert response.status_code == 200
    assert response.json() == {"items": []}
    assert calls == []


@pytest.mark.parametrize("missing", ["MYSQL_API_USER", "MYSQL_API_PASSWORD"])
def test_mysql_api_missing_reader_credential_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    missing: str,
) -> None:
    for key, value in {
        "API_DATA_BACKEND": "mysql",
        "MYSQL_HOST": "db.example.test",
        "MYSQL_PORT": "3307",
        "MYSQL_DATABASE": "health",
        "MYSQL_USER": "writer-account",
        "MYSQL_PASSWORD": "writer-secret",
        "MYSQL_API_USER": "reader-account",
        "MYSQL_API_PASSWORD": "reader-secret",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv(missing, "")

    calls: list[dict[str, Any]] = []
    _install_connector(monkeypatch, lambda **kwargs: calls.append(kwargs))

    response = client.get("/api/v1/runs")

    assert response.status_code == 503
    assert response.json() == {"detail": "MySQL query backend unavailable"}
    assert calls == []


def test_mysql_connector_failure_is_sanitized_in_response_and_logs(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    for key, value in {
        "API_DATA_BACKEND": "mysql",
        "MYSQL_HOST": "db.example.test",
        "MYSQL_PORT": "3307",
        "MYSQL_DATABASE": "health",
        "MYSQL_USER": "writer-account",
        "MYSQL_PASSWORD": "writer-secret",
        "MYSQL_API_USER": "reader-account",
        "MYSQL_API_PASSWORD": "reader-secret",
    }.items():
        monkeypatch.setenv(key, value)

    def connect(**kwargs: Any) -> Any:
        raise RuntimeError("driver detail with reader-secret writer-secret")

    _install_connector(monkeypatch, connect)

    response = client.get("/api/v1/runs")

    assert response.status_code == 503
    assert response.json() == {"detail": "MySQL query backend unavailable"}
    for secret in ("reader-secret", "writer-secret"):
        assert secret not in response.text
        assert secret not in caplog.text


def test_invalid_backend_configuration_is_not_silently_treated_as_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "mssql")
    response = client.get("/api/v1/runs")
    assert response.status_code == 500
    assert response.json() == {"detail": "invalid API data backend"}
