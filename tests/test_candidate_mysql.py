from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from project_health.api import curated, data_access
from project_health.api.main import app
from project_health.storage import importer, mysql_store
from test_candidate_import import _attach_candidate
from test_curated_import import _make_curated_source


def test_candidate_import_rejects_entire_batch_before_schema_or_database_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _make_curated_source(tmp_path, run_ids=("run-001", "run-002"))
    _attach_candidate(source / "example__project" / "run-002")
    reports = tmp_path / "reports"
    reports.mkdir()
    calls: list[str] = []
    monkeypatch.setattr(mysql_store, "check_schema", lambda: calls.append("schema"))
    monkeypatch.setattr(mysql_store, "save_run", lambda **kwargs: calls.append("run"))
    monkeypatch.setattr(mysql_store, "save_report", lambda **kwargs: calls.append("report"))

    with pytest.raises(mysql_store.MySQLStoreError, match="candidate-v1.*files backend"):
        importer.import_sources(source, reports)

    assert calls == []


def test_mysql_health_and_direct_run_save_reject_candidate_before_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        mysql_store,
        "_connection",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("database access forbidden")),
    )
    with pytest.raises(curated.CuratedDataError) as error:
        mysql_store.get_health("owner", "project", "run-1", model_name="candidate-v1")
    assert error.value.status_code == 501

    with pytest.raises(mysql_store.MySQLStoreError, match="candidate-v1"):
        mysql_store.save_run(
            repo="owner/project",
            run_id="run-1",
            summary={"schema_version": 1},
            metrics=[],
            health={"candidate-v1": {"model": {"name": "candidate-v1"}}},
            fingerprint="synthetic",
        )


def test_mysql_candidate_api_rejects_without_opening_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")
    monkeypatch.setattr(
        mysql_store,
        "_connection",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("database access forbidden")),
    )

    response = TestClient(app).get(
        "/api/v1/projects/owner/project/runs/run-1/health",
        params={"model": "candidate-v1"},
    )

    assert response.status_code == 501


def test_data_access_rejects_candidate_on_mysql_without_calling_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(data_access, "current_project_root", lambda: tmp_path)
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")
    monkeypatch.setattr(
        mysql_store,
        "get_health",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("store call forbidden")),
    )

    with pytest.raises(curated.CuratedDataError) as error:
        data_access.get_health("owner", "project", "run-1", model_name="candidate-v1")

    assert error.value.status_code == 501


def test_legacy_baseline_and_calibrated_models_remain_readable_for_mysql_import(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    repository_dir = source / "example__project"
    run_dir = repository_dir / "run-001"
    result = importer._read_run(run_dir, repository_dir)

    assert result is not None
    assert set(result["health"]) == {"baseline-v1", "calibrated-v1"}
