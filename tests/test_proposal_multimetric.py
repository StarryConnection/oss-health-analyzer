import copy
import asyncio
import httpx
import pytest

from project_health.analytics.proposal_cli import evaluate_batch
from project_health.analytics.proposal_ahp import DIMENSIONS
from test_proposal_batch_api import setup_client, request_body, headers
from test_proposal_curated import add_source
from test_curated_backup import _make_v1_run


def metric(values, metric, reverse=False, history=None):
    return {"metric": metric, "unit": "count", "observations": values, "count_metric": True,
            "reverse": reverse, "historical_values": history or [0.0, 2.0], "historical_baseline_id": "synthetic"}


def batch(allow=True):
    obs = {"a": 1, "b": 3}
    dimensions = {name: {"observations": obs, "count_metric": True, "reverse": False,
                          "historical_values": [0.0, 2.0], "historical_baseline_id": "synthetic"} for name in DIMENSIONS}
    dimensions["DA"] = {"metrics": [metric(obs, "commit_count"), metric({"a": None, "b": 2}, "release_count", True, [0.0, 3.0])]}
    return {"batch_id": "x", "period": "2025-01", "allow_imputed": allow, "dimensions": dimensions}


def test_equal_mean_quality_and_policy():
    data = batch()
    result = evaluate_batch(data)
    dim = result["projects"]["a"]["dimensions"]["DA"]
    assert dim["score"] == pytest.approx(sum(m["normalization"]["score"] for m in dim["metrics"]) / 2)
    assert dim["metrics"][1]["normalization"]["quality"] == "missing_filled_zero"
    assert dim["metrics"][1]["reverse"] is True
    assert result["batch_parameters"]["DA"]["metrics"][1]["reference"]["baseline_id"] == "synthetic"
    assert result["projects"]["a"]["score"] is not None
    data["allow_imputed"] = False
    assert evaluate_batch(data)["projects"]["a"]["unavailable_reason"] == "imputed_dimensions"


def test_multiple_quality_and_ahp():
    data = batch()
    data["dimensions"]["DA"]["metrics"][0]["observations"]["a"] = -1
    result = evaluate_batch(data)["projects"]["a"]
    dim = result["dimensions"]["DA"]
    assert dim["quality"] == "missing_filled_zero"
    assert [m["normalization"]["quality"] for m in dim["metrics"]] == ["negative_filled_zero", "missing_filled_zero"]
    assert result["score"] == pytest.approx(sum(item["score"] * item["weight"] for item in result["dimensions"].values()))
    assert sum(item["weight"] for item in result["dimensions"].values()) == pytest.approx(1)


def test_equal_bounds_never_redistribute_and_invalid_inputs():
    data = batch()
    data["dimensions"]["DA"]["metrics"][1]["historical_values"] = [0.0, 0.0]
    result = evaluate_batch(data)["projects"]["a"]
    assert result["dimensions"]["DA"]["score"] is None
    assert result["unavailable_reason"] == "unavailable_dimensions"
    for mutate in (
        lambda x: x["dimensions"]["DA"]["metrics"].append(copy.deepcopy(x["dimensions"]["DA"]["metrics"][0])),
        lambda x: x["dimensions"]["DA"]["metrics"][0]["observations"].pop("a"),
        lambda x: x["dimensions"]["DA"]["metrics"][0].pop("historical_baseline_id"),
    ):
        data = batch(); mutate(data)
        with pytest.raises(ValueError): evaluate_batch(data)


def test_protected_api_multimetric_and_rejections(tmp_path, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    for name in ("a", "b"):
        run = _make_v1_run(tmp_path, repo=f"example/{name}")
        add_source(run)
    client, _, workspace = setup_client(tmp_path)
    data = request_body(workspace)
    data["allow_imputed"] = True
    data["dimensions"]["DA"] = {"metrics": [data["dimensions"]["DA"], {"metric": "issue_closed_median_days", "reverse": True, "historical_values": [0, 2], "historical_baseline_id": "synthetic"}]}
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app), base_url=str(client.base_url)) as async_client:
            response = await async_client.post("/api/v1/control/proposal/batch", json=data, headers=headers())
            assert response.status_code == 200, response.text
            result = response.json()["result"]
            assert result["model"] == "proposal-multimetric-v1"
            assert len(result["projects"]["a"]["dimensions"]["DA"]["metrics"]) == 2
            assert result["sources"]["a"]["period_coverage"]["status"] == "full"
            assert (await async_client.post("/api/v1/control/proposal/batch", json=data)).status_code in (401, 403)
            data["dimensions"]["DA"]["metrics"].append(data["dimensions"]["DA"]["metrics"][0])
            assert (await async_client.post("/api/v1/control/proposal/batch", json=data, headers=headers())).status_code == 400
    asyncio.run(check())


def test_reverse_missing_versioned_sensitivity_and_legacy_replay():
    from project_health.analytics.proposal_sensitivity import analyze_batch

    current = evaluate_batch(batch())
    legacy = evaluate_batch(batch(), legacy_imputation=True)
    assert current['imputation_policy'] == 'zero_credit_v2'
    assert 'imputation_policy' not in legacy
    for result, expected in [(current, 0), (legacy, 100)]:
        row = result['projects']['a']
        assert row['dimensions']['DA']['metrics'][1]['normalization']['score'] == expected
        assert analyze_batch(result)['projects']['a']['scenarios']['ahp']['score'] == pytest.approx(row['score'])
    assert current['projects']['b'] == legacy['projects']['b']
    with pytest.raises(ValueError):
        analyze_batch({**legacy, 'imputation_policy': 'zero_credit_v2'})
    with pytest.raises(ValueError, match='unknown imputation policy'):
        analyze_batch({**current, 'imputation_policy': 'unknown'})
