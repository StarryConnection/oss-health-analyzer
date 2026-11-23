from copy import deepcopy
import json

import pytest
from pydantic import ValidationError

from project_health.api.proposal_fixed_trend import FixedTrendRequest
from test_curated_backup import _make_v1_run
from test_proposal_curated import add_source
from test_proposal_curated_trend import client_for, request
from test_proposal_batch_api import headers


def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    first = _make_v1_run(tmp_path, repo="example/a", run_id="run-001")
    second = _make_v1_run(tmp_path, repo="example/a", run_id="run-002")
    add_source(first)
    add_source(second)
    client, _, workspace = client_for(tmp_path)
    body = request(workspace)
    base_project = body["project"]
    body["project"] = {"project_id": "a", "monthly_sources": [
        {"project": base_project, "periods": ["2025-01"]},
        {"project": {**base_project, "run_id": "run-002"}, "periods": ["2025-02"]},
    ]}
    return client, workspace, body, first, second


def test_monthly_api_and_snapshot_recheck(tmp_path, monkeypatch):
    client, workspace, body, first, second = setup(tmp_path, monkeypatch)
    url = "/api/v1/control/proposal/fixed-trend"
    assert client.post(url, json=body).status_code in (401, 403)
    response = client.post(url, json=body, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["source"]["mode"] == "monthly_runs"
    assert [row["source"]["source_run_id"] for row in result["source"]["runs"]] == ["run-001", "run-002"]
    assert [row["period"] for row in result["months"]] == ["2025-01", "2025-02"]
    assert str(tmp_path) not in response.text
    base = url + "/snapshots"
    saved = client.post(base + "/single", json=body, headers=headers())
    assert saved.status_code == 200, saved.text
    snapshot = saved.json()
    assert snapshot["verification"] == "verified"
    params = {"workspace_id": workspace}
    snap_url = base + "/" + snapshot["snapshot_id"]
    file = client.get(snap_url + "/file", params=params, headers=headers())
    assert file.status_code == 200
    imported = client.post(base + "/import", params=params, content=file.content, headers=headers())
    assert imported.status_code == 200, imported.text
    second_summary = second / "summary.json"
    second_summary.write_bytes(second_summary.read_bytes() + b" ")
    loaded = client.get(snap_url, params=params, headers=headers())
    assert loaded.status_code == 200
    assert loaded.json()["verification"] == "source_changed_or_unavailable"


def test_invalid_monthly_selection_and_source_binding(tmp_path, monkeypatch):
    client, _, body, _, _ = setup(tmp_path, monkeypatch)
    url = "/api/v1/control/proposal/fixed-trend"
    variants = []
    bad = deepcopy(body); bad["project"]["monthly_sources"][1]["periods"] = ["2025-01"]; variants.append(bad)
    bad = deepcopy(body); bad["project"]["monthly_sources"][1]["project"]["run_id"] = "run-001"; variants.append(bad)
    bad = deepcopy(body); bad["project"]["monthly_sources"][1]["project"]["owner"] = "../secret"; variants.append(bad)
    bad = deepcopy(body); bad["project"]["monthly_sources"][1]["project"]["project_id"] = "other"; variants.append(bad)
    bad = deepcopy(body); bad["project"]["monthly_sources"][1]["periods"] = ["2025-03"]; variants.append(bad)
    bad = deepcopy(body); bad["project"]["path"] = str(tmp_path); variants.append(bad)
    bad = deepcopy(body); bad["project"]["monthly_sources"][1]["project"]["run_id"] = "missing"; variants.append(bad)
    for invalid in variants:
        response = client.post(url, json=invalid, headers=headers())
        assert response.status_code == 400, response.text
        assert str(tmp_path) not in response.text and "secret" not in response.text
    wrong_workspace = deepcopy(body); wrong_workspace["workspace_id"] = "workspace-" + "a" * 64
    assert client.post(url, json=wrong_workspace, headers=headers()).status_code == 409


def test_monthly_source_evidence_is_checked_against_each_selection(tmp_path, monkeypatch):
    from project_health.api import proposal_fixed_trend as module
    client, _, body, _, _ = setup(tmp_path, monkeypatch)
    evaluate = module.read_curated_trend
    def wrong_source(*args):
        result, contributor_basis = evaluate(*args)
        result["source"]["runs"][1]["source"]["source_run_id"] = "run-001"
        return result, contributor_basis
    monkeypatch.setattr(module, "read_curated_trend", wrong_source)
    response = client.post("/api/v1/control/proposal/fixed-trend", json=body, headers=headers())
    assert response.status_code == 400


def test_monthly_api_accepts_up_to_twenty_four_distinct_run_selections():
    body = request("workspace-" + "a" * 64)
    single = body["project"]
    groups = [{"project": {**single, "run_id": f"run-{year}-{month:02d}"}, "periods": [f"{year}-{month:02d}"]}
              for year in (2025, 2026) for month in range(1, 13)]
    body.update(start_period="2025-01", end_period="2026-12", project={"project_id": single["project_id"], "monthly_sources": groups})
    assert len(FixedTrendRequest.model_validate(body).project.monthly_sources) == 24
    groups.append({"project": {**single, "run_id": "run-2027-01"}, "periods": ["2027-01"]})
    with pytest.raises(ValidationError):
        FixedTrendRequest.model_validate(body)
