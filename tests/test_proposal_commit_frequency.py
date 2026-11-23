from copy import deepcopy
import pytest
from project_health.analytics.proposal_curated import _metric_value
from test_proposal_batch_api import setup_client, request_body, headers
from test_proposal_curated import add_source
from test_curated_backup import _make_v1_run
from test_proposal_curated_trend import client_for, request


def test_calendar_and_null_semantics():
    assert _metric_value({"period":"2024-02","commit_count":29}, "commit_frequency_per_day") == 1
    assert _metric_value({"period":"2025-02","commit_count":28}, "commit_frequency_per_day") == 1
    assert _metric_value({"period":"2025-04","commit_count":0}, "commit_frequency_per_day") == 0
    assert _metric_value({"period":"2025-01","commit_count":None}, "commit_frequency_per_day") is None
    for period in ("2025-01", "2025-02", "2024-02", "2025-04"):
        assert _metric_value({"period":period,"commit_count":2**52}, "commit_frequency_per_day") > _metric_value({"period":period,"commit_count":2**52-1}, "commit_frequency_per_day")
    for count in (2**52 + 1, 10**400):
        with pytest.raises(ValueError):
            _metric_value({"period":"2025-01","commit_count":count}, "commit_frequency_per_day")


def test_guarded_batch_and_fixed_trend(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    for name in ("a", "b"):
        run = _make_v1_run(tmp_path, repo=f"example/{name}")
        add_source(run)
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace)
    body["dimensions"]["DA"]["metric"] = "commit_frequency_per_day"
    response = client.post("/api/v1/control/proposal/batch", json=body, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["metric_selections"]["DA"]["unit"] == "commits_per_day"
    assert result["batch_parameters"]["DA"]["count_metric"] is False
    assert result["sources"]["a"]["commit_time_basis"] == "authored_with_committer_fallback"
    assert result["projects"]["a"]["dimensions"]["DA"]["normalization"]["original"] == pytest.approx(1/31)
    assert "not an independent observation" in result["limitations"][-1]
    trend_client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend["dimensions"]["DA"][0]["metric"] = "commit_frequency_per_day"
    response = trend_client.post("/api/v1/control/proposal/fixed-trend", json=trend, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["months"][0]["metrics"]["DA"][0]["normalization"]["original"] == pytest.approx(1/31)
    assert result["months"][1]["metrics"]["DA"][0]["normalization"]["original"] == pytest.approx(1/28)
    assert result["basis"]["dimensions"]["DA"][0]["count_metric"] is False
    assert result["source"]["commit_time_basis"] == "authored_with_committer_fallback"
    assert "The historical baseline commit time basis is unknown and not independently verified." in result["limitations"]
    trend["end_period"] = "2025-03"
    assert trend_client.post("/api/v1/control/proposal/fixed-trend", json=trend, headers=headers()).status_code == 400


def test_mixed_and_unknown_commit_basis_fail_closed(tmp_path, monkeypatch):
    import json
    from test_curated_backup import _make_v2_run
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    a = _make_v1_run(tmp_path, repo="example/a"); add_source(a)
    b, identity = _make_v2_run(tmp_path, platform="gitee", instance_url="https://gitee.com", remote_id=42, repo="other/b")
    path = b / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["source"]["commit_time_basis"] = "committed_at"
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "commit.committer.date"
    path.write_text(json.dumps(summary), encoding="utf-8")
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace)
    body["projects"][1] = {"project_id":"b", "schema_version":2, "repository_id":identity["repository_id"], "run_id":b.name}
    assert client.post("/api/v1/control/proposal/batch", json=body, headers=headers()).status_code == 400
    body["dimensions"]["DA"]["metric"] = "issue_opened_count"
    assert client.post("/api/v1/control/proposal/batch", json=body, headers=headers()).status_code == 400
    body["dimensions"]["CA"]["metric"] = "pr_opened_count"
    assert client.post("/api/v1/control/proposal/batch", json=body, headers=headers()).status_code == 200
    summary["source"].pop("commit_time_basis")
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "unrecognized"
    path.write_text(json.dumps(summary), encoding="utf-8")
    body["dimensions"]["DA"]["metric"] = "commit_count"
    assert client.post("/api/v1/control/proposal/batch", json=body, headers=headers()).status_code == 400
    body["dimensions"]["DA"]["metric"] = "issue_opened_count"
    assert client.post("/api/v1/control/proposal/batch", json=body, headers=headers()).status_code == 200
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "author_time"
    path.write_text(json.dumps(summary), encoding="utf-8")
    body["dimensions"]["DA"]["metric"] = "commit_count"
    response = client.post("/api/v1/control/proposal/batch", json=body, headers=headers())
    assert response.status_code == 200, response.text
    assert response.json()["result"]["sources"]["b"]["commit_time_basis"] == "authored_with_committer_fallback"
    trend_client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend["project"] = body["projects"][1]
    summary["source"]["resources"]["commits"]["collection"]["time_field"] = "unrecognized"
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert trend_client.post("/api/v1/control/proposal/fixed-trend", json=trend, headers=headers()).status_code == 400
    for values in trend["dimensions"].values(): values[0]["metric"] = "issue_opened_count"
    assert trend_client.post("/api/v1/control/proposal/fixed-trend", json=trend, headers=headers()).status_code == 200


def test_oversize_commit_count_api_is_safe_error(tmp_path, monkeypatch):
    import json
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    for name in ("a", "b"):
        run = _make_v1_run(tmp_path, repo=f"example/{name}"); add_source(run)
        if name == "a":
            path = run / "metrics.jsonl"
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            rows[0]["commit_count"] = 10**400
            path.write_text("".join(json.dumps(row)+"\n" for row in rows), encoding="utf-8")
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace); body["dimensions"]["DA"]["metric"] = "commit_frequency_per_day"
    response = client.post("/api/v1/control/proposal/batch", json=body, headers=headers())
    assert response.status_code == 400 and str(tmp_path) not in response.text
