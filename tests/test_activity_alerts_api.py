"""Synthetic API/transport behavior only, not evidence of warning efficacy."""
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from project_health.api.main import app
from project_health.platforms import repository_identity
from test_candidate_api import _write_v1_candidate_run
from test_health_candidate import _row, _v2_source
from test_platform_application import READ, client_for

URL = "/api/v1/projects/example/project/runs/run-candidate/activity-alerts"


@pytest.fixture
def run(tmp_path, monkeypatch):
    root = tmp_path / "curated"
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    rows = [_row(f"2026-{i:02d}", commit_count=100 if i < 4 else 20,
                 active_contributor_count=20 if i < 4 else 4) for i in range(1, 5)]
    return _write_v1_candidate_run(root, rows=rows)


def test_projection_keeps_history_and_does_not_write_or_read_current_config(run, monkeypatch):
    from project_health.analytics import health
    monkeypatch.setattr(health, "load_model_config", lambda *a, **k: pytest.fail("current config read"))
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir()}
    with TestClient(app) as client:
        full = client.get(URL)
        assert full.status_code == 200, full.text
        selected = client.get(URL, params={"start_period": "2026-04", "end_period": "2026-04"})
        assert selected.status_code == 200, selected.text
        assert selected.json()["periods"] == full.json()["periods"][3:]
        assert selected.json()["periods"][0]["status"] == "watch"
        assert selected.json()["periods"][0]["event_anchor"]["periods"] == ["2026-01", "2026-02", "2026-03"]
        assert selected.json()["calibration_status"] == "unvalidated"
        assert selected.json()["selection"] == {"start_period": "2026-04", "end_period": "2026-04"}
        assert client.get(URL, params={"start_period": "2027-01"}).json()["periods"] == []
    assert before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir()}


@pytest.mark.parametrize("params", [{"rule_version": "activity-alert-v2"}, {"start_period": "2026-13"},
    {"start_period": "2026-04", "end_period": "2026-01"}])
def test_unknown_rule_and_bad_range_fail_closed(run, params):
    with TestClient(app) as client:
        assert client.get(URL, params=params).status_code == 400


def test_mysql_is_explicitly_unsupported_without_default_root_fallback(monkeypatch):
    from project_health.api import curated
    monkeypatch.setenv("API_DATA_BACKEND", "mysql")
    monkeypatch.setattr(curated, "_curated_root", lambda: pytest.fail("files fallback"))
    with TestClient(app) as client:
        assert client.get(URL).status_code == 501


def test_unknown_source_is_not_healthy_and_invalid_snapshot_is_not_missing(run):
    summary_path = run / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary.pop("source")
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    with TestClient(app) as client:
        result = client.get(URL)
        assert result.status_code == 200, result.text
        assert all(row["status"] == "unknown" for row in result.json()["periods"])
        summary_path.write_text('{"schema_version": 1, "schema_version": 2}', encoding="utf-8")
        assert client.get(URL).status_code == 500
        assert client.get(URL.replace("run-candidate", "missing-run")).status_code == 404


def test_large_count_is_decimal_text_not_silently_rounded(tmp_path, monkeypatch):
    root = tmp_path / "curated"
    monkeypatch.setenv("CURATED_DATA_ROOT", str(root))
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    huge = 2 ** 60 + 1
    rows = [_row(f"2026-{i:02d}", commit_count=huge, active_contributor_count=20) for i in range(1, 5)]
    _write_v1_candidate_run(root, rows=rows)
    with TestClient(app) as client:
        result = client.get(URL)
        assert result.status_code == 200, result.text
        assert result.json()["periods"][3]["values"]["commit_count"] == str(huge)
        assert result.json()["periods"][3]["history_basis"]["medians"]["commit_count"] == str(huge)


def test_platform_route_is_guarded_and_workspace_scoped(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    run = _write_v1_candidate_run(root / "data/curated", candidate=False)
    identity = repository_identity("gitee", "https://gitee.com", "27", "example/project", "public")
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    summary.update(schema_version=2, repository_identity=identity,
                   source=_v2_source("2026-01-01T00:00:00Z", "2026-05-01T00:00:00Z"))
    rows = [json.loads(line) for line in (run / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row.update(schema_version=2, repository_id=identity["repository_id"])
    for path in run.glob("health*.json"):
        path.unlink()
    (run / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (run / "metrics.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    target = run.parent.parent / identity["repository_id"] / run.name
    target.parent.mkdir()
    run.rename(target)
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    monkeypatch.setenv("CURATED_DATA_ROOT", str(tmp_path / "must-not-read"))
    client, _ = client_for(root)
    url = f"/api/v1/control/repositories/{identity['repository_id']}/runs/{target.name}/activity-alerts"
    with client:
        assert client.get(url).status_code == 401
        response = client.get(url, headers=READ)
        assert response.status_code == 200, response.text
        assert response.json()["repository_identity"] == identity
        assert client.get(url, headers=READ, params={"rule_version": "unknown"}).status_code == 400
