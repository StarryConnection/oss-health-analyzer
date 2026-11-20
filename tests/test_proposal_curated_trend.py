import json
from copy import deepcopy

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.analytics.proposal_curated_trend import evaluate_curated_trend
from project_health.api.context import ProjectRootMiddleware
from project_health.api.control import create_control_router
from test_proposal_batch_api import setup_client, request_body, headers
from test_curated_backup import _make_v1_run, _make_v2_run
from test_control_api import BASE_URL
from test_proposal_curated import add_source


def request(workspace):
    spec = {"metric": "commit_count", "reverse": False, "iqr_lower": 0, "iqr_upper": 100,
            "reference_min": 0, "reference_max": 4}
    return {"workspace_id": workspace,
            "project": {"project_id": "a", "schema_version": 1, "owner": "example", "repo": "a", "run_id": "run-001"},
            "start_period": "2025-01", "end_period": "2025-02", "baseline_id": "declared",
            "baseline_end": "2024-12", "baseline_source": "synthetic", "allow_imputed": True,
            "stable_threshold": 2, "fast_decline_threshold": 5,
            "dimensions": {name: [deepcopy(spec)] for name in DIMENSIONS}}


def client_for(root):
    _, runtime, workspace = setup_client(root)
    parent = create_control_router(runtime)
    app = FastAPI()
    app.add_middleware(ProjectRootMiddleware, project_root=root)
    app.include_router(parent)
    return TestClient(app, base_url=BASE_URL), runtime, workspace


def test_guarded_fixed_trend_and_old_api(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    client, runtime, workspace = client_for(tmp_path)
    body = request(workspace)
    body["dimensions"]["DA"].append({"metric": "issue_closed_median_days", "reverse": True, "iqr_lower": 0,
                                     "iqr_upper": 100, "reference_min": 0, "reference_max": 100})
    response = client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert len(result["months"]) == 2 and result["source"]["run_id"] == run.name
    assert result["metric_units"]["DA"]["commit_count"] == "count"
    assert result["basis"]["dimensions"]["DA"][0]["count_metric"] is True
    assert result["basis"]["dimensions"]["DA"][1]["count_metric"] is False
    assert result["months"][0]["metrics"]["DA"][1]["normalization"]["quality"] == "missing_filled_zero"
    assert result["months"][0]["score"] is not None
    assert len(result["basis_sha256"]) == 64 and result["thresholds"]["status"] == "exploratory"
    assert client.post("/api/v1/control/proposal/fixed-trend", json=body).status_code in (401, 403)
    body["allow_imputed"] = False
    assert client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers()).json()["result"]["months"][0]["score"] is None
    body["workspace_id"] = "workspace-" + "a" * 64
    assert client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers()).status_code == 409
    old = request_body(workspace)
    old["projects"] = old["projects"][:1]
    assert client.post("/api/v1/control/proposal/batch", json=old, headers=headers()).status_code == 200


def test_rejects_coverage_identity_untrusted_fields_and_size(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    client, _, workspace = client_for(tmp_path)
    body = request(workspace)
    for change in (
        lambda x: x.update(end_period="2025-03"),
        lambda x: x.update(end_period="2027-01"),
        lambda x: x.update(baseline_end="2025-01"),
        lambda x: x["project"].update(repo="../SECRET"),
        lambda x: x["dimensions"]["DA"][0].update(count_metric=False),
        lambda x: x["dimensions"]["DA"].append(deepcopy(x["dimensions"]["DA"][0])),
    ):
        bad = deepcopy(body); change(bad)
        response = client.post("/api/v1/control/proposal/fixed-trend", json=bad, headers=headers())
        assert response.status_code == 400 and "SECRET" not in response.text
    response = client.post("/api/v1/control/proposal/fixed-trend", content=b" " * (128 * 1024 + 1), headers=headers())
    assert response.status_code == 413


def test_source_change_between_months_is_rejected(tmp_path, monkeypatch):
    import project_health.analytics.proposal_curated_trend as module
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    original = module._read_source_file
    calls = []
    def changing(path):
        result = original(path)
        calls.append(path.name)
        if len(calls) == 2:
            summary = run / "summary.json"
            summary.write_bytes(summary.read_bytes() + b" ")
        return result
    monkeypatch.setattr(module, "_read_source_file", changing)
    body = request("workspace-" + "0" * 64)
    body.pop("workspace_id"); body.pop("project")
    with pytest.raises(ValueError, match="changed"):
        evaluate_curated_trend(run, body)


def test_v2_identity_and_wrong_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    run, identity = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=123)
    client, _, workspace = client_for(tmp_path)
    body = request(workspace)
    body["project"] = {"project_id": "a", "schema_version": 2, "repository_id": identity["repository_id"], "run_id": run.name}
    assert client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers()).status_code == 200
    body["project"]["repository_id"] = "invalid"
    assert client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers()).status_code == 400


def test_quality_changes_from_real_monthly_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    path = run / "metrics.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[1]["issue_closed_duration_sample_count"] = 1
    rows[1]["issue_closed_median_days"] = 8
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    client, _, workspace = client_for(tmp_path)
    body = request(workspace)
    body["dimensions"]["DA"].append({"metric": "issue_closed_median_days", "reverse": True, "iqr_lower": 0,
                                     "iqr_upper": 100, "reference_min": 0, "reference_max": 100})
    response = client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["months"][1]["trend"]["reason"] == "quality_changed"
    assert str(tmp_path) not in response.text


def test_workspace_bound_root_mismatch_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    client, runtime, workspace = client_for(tmp_path)
    runtime.workspace_root = tmp_path / "different"
    response = client.post("/api/v1/control/proposal/fixed-trend", json=request(workspace), headers=headers())
    assert response.status_code == 503 and str(tmp_path) not in response.text


def test_reads_each_source_twice_for_multiple_months(tmp_path, monkeypatch):
    import project_health.analytics.proposal_curated_trend as module
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    original, calls = module._read_source_file, []
    def counted(path):
        calls.append(path.name)
        return original(path)
    monkeypatch.setattr(module, "_read_source_file", counted)
    body = request("workspace-" + "0" * 64)
    body.pop("workspace_id"); body.pop("project")
    assert len(evaluate_curated_trend(run, body)["months"]) == 2
    assert calls == ["summary.json", "metrics.jsonl", "summary.json", "metrics.jsonl"]


def test_missing_release_timing_in_trend_preserves_unknown(tmp_path):
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    body = request("workspace-" + "0" * 64)
    body.pop("workspace_id"); body.pop("project")
    body["dimensions"]["RM"][0]["metric"] = "days_since_latest_release"
    body["allow_imputed"] = False
    result = evaluate_curated_trend(run, body)
    assert result["source"]["release_timing"] is None
    assert result["metric_units"]["RM"]["days_since_latest_release"] == "days"
    assert result["basis"]["dimensions"]["RM"][0]["count_metric"] is False
    for month in result["months"]:
        assert month["metrics"]["RM"][0]["normalization"]["original"] is None
        assert month["score"] is None
