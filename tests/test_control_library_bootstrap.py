"""The protected startup response preserves strict reads with one enumeration."""
from __future__ import annotations

import json
import shutil

from fastapi.testclient import TestClient
import pytest

from project_health.api import data_access, platform_curated
from project_health.api.main import app as read_only_app
from project_health.application.curated_import import CuratedImportError
from test_curated_import import _make_curated_source
from test_platform_application import (
    BASE, READ, SESSION, client_for, isolated_platforms, run_synthetic,
)


def test_library_reads_v1_v2_and_trusted_identity_once(tmp_path, monkeypatch):
    source = _make_curated_source(tmp_path / "seed")
    shutil.copytree(source, tmp_path / "data/curated")
    run_synthetic(tmp_path, "gitee")
    calls = {"v1": 0, "v2": 0}
    original_v1, original_v2 = data_access.list_runs, platform_curated.list_platform_runs

    def v1():
        calls["v1"] += 1
        return original_v1()

    def v2():
        calls["v2"] += 1
        return original_v2()

    monkeypatch.setattr(data_access, "list_runs", v1)
    monkeypatch.setattr(platform_curated, "list_platform_runs", v2)
    client, _ = client_for(tmp_path)
    with client:
        expected_runs = client.get("/api/v1/control/runs", headers=READ).json()
        expected_workspace = client.get("/api/v1/control/workspace", headers=READ).json()
        calls.update(v1=0, v2=0)
        response = client.get("/api/v1/control/library", headers=READ)
    assert response.status_code == 200, response.text
    assert calls == {"v1": 1, "v2": 1}
    payload = response.json()
    assert payload["schema_version"] == 1
    assert payload["platform_results_included"] is True
    assert payload["items"] == expected_runs["items"]
    assert payload["platform_limitations"] == expected_runs["platform_limitations"]
    assert payload["workspace_status"] == expected_workspace
    assert len(payload["items"]) == 2
    assert payload["workspace_status"]["workspace"]["id"].startswith("workspace-")
    assert SESSION not in response.text


@pytest.mark.parametrize("headers,expected", [
    ({}, 401),
    ({**READ, "Host": "example.invalid"}, 403),
    ({**READ, "Origin": "https://example.invalid"}, 403),
    ({**READ, "X-Project-Health-Session": "different"}, 401),
])
def test_library_rejects_untrusted_reads_before_scanning(tmp_path, monkeypatch, headers, expected):
    client, _ = client_for(tmp_path)
    def forbidden():
        pytest.fail("untrusted request reached a run scanner")
    monkeypatch.setattr(data_access, "list_runs", forbidden)
    monkeypatch.setattr(platform_curated, "list_platform_runs", forbidden)
    with client:
        assert client.get("/api/v1/control/library", headers=headers).status_code == expected


@pytest.mark.parametrize("filename", ["summary.json", "metrics.jsonl", "health.json"])
def test_library_keeps_every_artifact_validation(tmp_path, filename):
    _, run_dir = run_synthetic(tmp_path, "gitee")
    if filename == "metrics.jsonl":
        document = json.loads((run_dir / filename).read_text(encoding="utf-8").splitlines()[0])
    else:
        document = json.loads((run_dir / filename).read_text(encoding="utf-8"))
    document["unexpected_secret"] = "must-not-echo-value"
    (run_dir / filename).write_text(json.dumps(document) + "\n", encoding="utf-8")
    client, _ = client_for(tmp_path)
    with client:
        old = client.get("/api/v1/control/runs", headers=READ)
        new = client.get("/api/v1/control/library", headers=READ)
    assert old.status_code >= 400
    assert new.status_code == old.status_code
    assert new.json() == old.json()
    assert "must-not-echo-value" not in new.text


def test_library_refresh_observes_added_and_removed_runs(tmp_path):
    _, first = run_synthetic(tmp_path, "gitee")
    client, _ = client_for(tmp_path)
    with client:
        first_rows = client.get("/api/v1/control/library", headers=READ).json()["items"]
        assert len(first_rows) == 1
        _, second = run_synthetic(tmp_path, "gitlab")
        rows = client.get("/api/v1/control/library", headers=READ).json()["items"]
        assert len(rows) == 2
        shutil.rmtree(first)
        rows = client.get("/api/v1/control/library", headers=READ).json()["items"]
        assert len(rows) == 1
        assert rows[0]["source_run_id"] == second.name
        assert rows[0]["repository_identity"]["platform"] == "gitlab"


def test_library_rechecks_workspace_guard_before_scanning(tmp_path, monkeypatch):
    client, runtime = client_for(tmp_path)
    def unsafe():
        raise CuratedImportError("unsafe_workspace_path", "工作区不可安全读取", status_code=409)
    def forbidden():
        pytest.fail("unsafe workspace reached scanner")
    monkeypatch.setattr(runtime, "ensure_workspace_paths_safe", unsafe)
    monkeypatch.setattr(data_access, "list_runs", forbidden)
    with client:
        response = client.get("/api/v1/control/library", headers=READ)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "unsafe_workspace_path"


def test_library_is_absent_on_anonymous_query_service():
    with TestClient(read_only_app, base_url=BASE) as client:
        assert client.get("/api/v1/control/library").status_code == 404
