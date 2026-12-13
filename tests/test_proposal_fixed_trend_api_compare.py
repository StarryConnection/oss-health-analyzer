from copy import deepcopy
import json

import pytest

from test_curated_backup import _make_v1_run, _make_v2_run
from test_proposal_batch_api import headers
from test_proposal_curated import add_source
from test_proposal_curated_trend import client_for, request


URL = "/api/v1/control/proposal/fixed-trend/compare"


def setup_comparison(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    for name in ("a", "b"):
        add_source(_make_v1_run(tmp_path, repo=f"example/{name}"))
    client, runtime, workspace = client_for(tmp_path)
    body = request(workspace)
    first = body.pop("project")
    second = {**first, "project_id": "b", "repo": "b"}
    body["projects"] = [first, second]
    return client, runtime, body


def test_compare_shared_basis_and_guards(tmp_path, monkeypatch):
    client, runtime, body = setup_comparison(tmp_path, monkeypatch)
    response = client.post(URL, json=body, headers=headers())
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["workspace_id"] == body["workspace_id"]
    assert [x["project_id"] for x in data["projects"]] == ["a", "b"]
    a, b = (x["result"] for x in data["projects"])
    assert a["basis_sha256"] == b["basis_sha256"]
    assert a["source"]["repo"] == "example/a" and b["source"]["repo"] == "example/b"
    assert "not authenticated" in a["limitations"][0]
    assert client.post(URL, json=body).status_code in (401, 403)
    bad = deepcopy(body); bad["workspace_id"] = "workspace-" + "a" * 64
    assert client.post(URL, json=bad, headers=headers()).status_code == 409
    runtime.workspace_root = tmp_path / "other"
    assert client.post(URL, json=body, headers=headers()).status_code == 503


def test_compare_rejects_duplicates_and_missing_coverage(tmp_path, monkeypatch):
    client, _, body = setup_comparison(tmp_path, monkeypatch)
    bad = deepcopy(body); bad["projects"][1]["project_id"] = "a"
    assert client.post(URL, json=bad, headers=headers()).status_code == 400
    bad = deepcopy(body); bad["projects"][1]["repo"] = "a"
    assert client.post(URL, json=bad, headers=headers()).status_code == 400
    bad = deepcopy(body); bad["end_period"] = "2025-03"
    assert client.post(URL, json=bad, headers=headers()).status_code == 400
    bad = deepcopy(body); bad["projects"][1]["repo"] = "missing"
    assert client.post(URL, json=bad, headers=headers()).status_code == 400


@pytest.mark.parametrize("metric", ["commit_count", "commit_mean_interval_days", "commit_author_retention_rate", "active_contributor_count"])
def test_compare_rejects_mixed_and_unknown_commit_time(tmp_path, monkeypatch, metric):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    selections = []
    for number in (1, 2):
        run, identity = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=number, repo=f"example/r{number}")
        selections.append({"project_id": str(number), "schema_version": 2, "repository_id": identity["repository_id"], "run_id": run.name})
    client, _, workspace = client_for(tmp_path)
    body = request(workspace); body.pop("project"); body["projects"] = selections
    for values in body["dimensions"].values():
        values[0]["metric"] = "issue_opened_count"
    body["dimensions"]["DA"][0]["metric"] = metric
    path = run / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["source"]["commit_time_basis"] = "committed_at"
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "commit.committer.date"
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert client.post(URL, json=body, headers=headers()).status_code == 400
    summary["source"].pop("commit_time_basis")
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "unrecognized"
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert client.post(URL, json=body, headers=headers()).status_code == 400
    for values in body["dimensions"].values(): values[0]["metric"] = "issue_opened_count"
    assert client.post(URL, json=body, headers=headers()).status_code == 200
    add_source(_make_v1_run(tmp_path, repo="example/a"))
    body["projects"][0] = {"project_id": "legacy", "schema_version": 1, "owner": "example", "repo": "a", "run_id": "run-001"}
    assert client.post(URL, json=body, headers=headers()).status_code == 200
    add_source(_make_v1_run(tmp_path, repo="example/r2"))
    body["projects"][0]["repo"] = "r2"
    assert client.post(URL, json=body, headers=headers()).status_code == 400


def test_compare_release_basis_mismatch_and_missing_evidence(tmp_path, monkeypatch):
    import project_health.api.proposal_fixed_trend as api

    client, _, body = setup_comparison(tmp_path, monkeypatch)
    for values in body["dimensions"].values():
        values[0]["metric"] = "days_since_latest_release"
    bases = {"a": "published_at", "b": "released_at"}

    def evaluate(item, _root, _history, *, legacy_imputation=False):
        assert not legacy_imputation
        project = item.project
        basis = bases[project.project_id]
        return {"project_id": project.project_id, "result": {"source": {
            "repo": f"{project.owner}/{project.repo}", "repository_identity": None,
            "release_timing": {"basis": basis} if basis else None,
        }}}, None

    monkeypatch.setattr(api, "_read_in_workspace", evaluate)
    assert client.post(URL, json=body, headers=headers()).status_code == 400
    bases["b"] = None
    assert client.post(URL, json=body, headers=headers()).status_code == 200
    bases["b"] = "published_at"
    assert client.post(URL, json=body, headers=headers()).status_code == 200
