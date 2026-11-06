import json
import math
import subprocess
import sys
from copy import deepcopy

import pytest

from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.analytics.proposal_cli import evaluate_batch
from project_health.analytics.proposal_sensitivity import analyze_batch
from project_health.analytics.proposal_health import classify_score, score_dimensions
from project_health.analytics.proposal_normalization import normalize_observation


def batch(allow_imputed=True):
    rows = {
        "DA": [95, 20, 0, 100, 100, None],
        "IM": [45, 65, 0, 100, 100, 40],
        "PR": [45, 65, 0, 100, 100, 40],
        "CA": [45, 65, 0, 100, 100, 40],
        "RM": [45, 65, 0, 100, 100, 40],
    }
    return evaluate_batch({"batch_id": "synthetic", "period": "2024-01", "allow_imputed": allow_imputed,
                           "dimensions": {name: {"observations": dict(zip("abcdef", rows[name])),
                                                "count_metric": False, "reverse": False} for name in DIMENSIONS}})


def test_all_weights_ratio_and_rank_changes():
    source = batch()
    result = analyze_batch(source)
    schemes = result["scenario_weights"]
    assert len(schemes) == 12
    base = schemes["ahp"]
    for name in DIMENSIONS:
        for suffix, delta in (("minus", -0.05), ("plus", 0.05)):
            weights = schemes[f"{name}_{suffix}"]
            assert math.fsum(weights.values()) == pytest.approx(1)
            assert weights[name] == pytest.approx(base[name] + delta)
            others = [other for other in DIMENSIONS if other != name]
            assert weights[others[0]] / weights[others[1]] == pytest.approx(base[others[0]] / base[others[1]])
    assert result["projects"]["d"]["scenarios"]["ahp"]["rank"] == result["projects"]["e"]["scenarios"]["ahp"]["rank"]
    assert any(item["rank_change"] for project in result["projects"].values() for item in project["scenarios"].values() if item["rank_change"] is not None)
    assert any(item["level_changed"] for project in result["projects"].values() for item in project["scenarios"].values())
    assert result["projects"]["f"]["imputed_dimensions"] == ["DA"]


def test_unknown_and_invalid_dimensions_excluded():
    source = batch(False)
    result = analyze_batch(source)
    assert result["projects"]["f"]["status"] == "unknown"
    assert result["projects"]["f"]["scenarios"]["ahp"]["rank"] is None
    assert result["projects"]["f"]["dimension_quality"]["DA"] == "missing_filled_zero"
    json.dumps(result, allow_nan=False)
    source["projects"]["a"]["dimensions"]["DA"]["score"] = float("nan")
    with pytest.raises(ValueError):
        analyze_batch(source)


def test_identity_and_invalid_inputs():
    source = batch()
    bad = deepcopy(source)
    bad["batch_parameters"]["DA"]["period"] = "2024-02"
    with pytest.raises(ValueError, match="identity"):
        analyze_batch(bad)
    bad = deepcopy(source)
    bad["model"] = "other"
    with pytest.raises(ValueError):
        analyze_batch(bad)
    bad = deepcopy(source)
    bad["projects"]["a"]["dimensions"].pop("DA")
    with pytest.raises(ValueError):
        analyze_batch(bad)
    bad = deepcopy(source)
    bad["projects"]["a"]["allow_imputed"] = False
    with pytest.raises(ValueError, match="policies"):
        analyze_batch(bad)
    bad = deepcopy(source)
    bad["projects"]["a"]["score"] += 1
    with pytest.raises(ValueError, match="inconsistent"):
        analyze_batch(bad)


def test_full_score_and_exact_level_boundaries():
    source = batch()
    for boundary, below, at in ((40.0, "存在维护风险", "一般"), (60.0, "一般", "健康"), (80.0, "健康", "非常健康")):
        assert classify_score(math.nextafter(boundary, -math.inf)) == below
        assert classify_score(boundary) == at
        assert classify_score(math.nextafter(boundary, math.inf)) == at
    result = analyze_batch(source)["projects"]["d"]["scenarios"]
    for item in result.values():
        assert item["score"] == pytest.approx(100)
        assert item["level"] == classify_score(item["score"])


def test_rejects_forged_normalization_and_non_mapping_dimension():
    source = batch()
    source["projects"]["a"]["dimensions"]["DA"] = None
    with pytest.raises(ValueError, match="dimension"):
        analyze_batch(source)
    source = batch()
    dimension = source["projects"]["a"]["dimensions"]["DA"]
    dimension["score"] = dimension["normalization"]["score"] = 50
    calculated = score_dimensions(source["projects"]["a"]["dimensions"], allow_imputed=True)
    for field in ("score", "level", "imputed_dimensions", "unavailable_dimensions", "unavailable_reason"):
        source["projects"]["a"][field] = calculated[field]
    with pytest.raises(ValueError, match="normalization"):
        analyze_batch(source)


def test_rejects_consistently_forged_batch_reference():
    source = batch()
    params = source["batch_parameters"]["DA"]
    params["reference"]["maximum"] += 100
    for project in source["projects"].values():
        dimension = project["dimensions"]["DA"]
        norm = normalize_observation(
            dimension["normalization"]["original"], iqr_lower=params["iqr_lower"],
            iqr_upper=params["iqr_upper"], reference_min=params["reference"]["minimum"],
            reference_max=params["reference"]["maximum"], count_metric=params["count_metric"],
            reverse=params["reverse"],
        )
        dimension["normalization"] = norm
        dimension["score"] = norm["score"]
        dimension["unavailable_reason"] = norm["unavailable_reason"]
        calculated = score_dimensions(project["dimensions"], allow_imputed=True)
        for field in ("score", "level", "imputed_dimensions", "unavailable_dimensions", "unavailable_reason"):
            project[field] = calculated[field]
    with pytest.raises(ValueError, match="reference boundaries"):
        analyze_batch(source)


def test_equal_reference_bounds_are_unknown():
    data = {"batch_id": "same", "period": "2024-01", "allow_imputed": True,
            "dimensions": {name: {"observations": {str(i): 1 for i in range(5)},
                                  "count_metric": False, "reverse": False} for name in DIMENSIONS}}
    result = analyze_batch(evaluate_batch(data))
    assert all(item["status"] == "unknown" and item["scenarios"]["ahp"]["score"] is None
               for item in result["projects"].values())


def test_cli_json_and_sanitized_error(tmp_path):
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(batch()), encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "project_health.analytics.proposal_sensitivity", "--input-file", str(path)],
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0 and len(json.loads(result.stdout)["scenario_weights"]) == 12
    unified = subprocess.run([sys.executable, "-m", "project_health", "proposal-sensitivity", "--input-file", str(path)],
                             capture_output=True, text=True, encoding="utf-8")
    assert unified.returncode == 0 and json.loads(unified.stdout) == json.loads(result.stdout)
    missing = tmp_path / "sensitive-name.json"
    result = subprocess.run([sys.executable, "-m", "project_health.analytics.proposal_sensitivity", "--input-file", str(missing)],
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1 and "sensitive-name" not in result.stderr


def multimetric_batch(allow_imputed=True):
    observations = {name: value for name, value in zip("abcdef", [0, 1, 2, 3, 4, None])}
    first = {"metric": "commit_count", "unit": "count", "observations": observations,
             "count_metric": True, "reverse": False}
    second = {"metric": "release_count", "unit": "count", "observations": dict(zip("abcdef", [3, 4, 8, 2, 1, -1])),
              "count_metric": True, "reverse": True}
    dimensions = {name: {"metrics": [deepcopy(first), deepcopy(second)]} for name in DIMENSIONS}
    return evaluate_batch({"batch_id": "multi", "period": "2024-01", "allow_imputed": allow_imputed, "dimensions": dimensions})


def test_multimetric_real_output_quality_and_policies():
    result = analyze_batch(multimetric_batch())
    assert len(result["scenario_weights"]) == 12
    entry = result["projects"]["f"]
    assert entry["status"] == "scored"
    assert [x["quality"] for x in entry["metric_inputs"]["DA"]] == ["missing_filled_zero", "negative_filled_zero"]
    assert entry["metric_inputs"]["DA"][0]["original"] is None
    assert analyze_batch(multimetric_batch(False))["projects"]["f"]["status"] == "unknown"


def test_multimetric_forgery_and_unavailable():
    source = multimetric_batch()
    edits = [
        lambda b: b["projects"]["a"]["dimensions"]["DA"]["metrics"][0]["normalization"].__setitem__("filled", 50),
        lambda b: b["projects"]["a"]["dimensions"]["DA"].__setitem__("score", 50),
        lambda b: b["projects"]["a"]["dimensions"]["DA"]["metrics"][0].__setitem__("metric", "forged"),
        lambda b: b["batch_parameters"]["DA"]["metrics"][0].__setitem__("iqr_upper", 500),
        lambda b: b["batch_parameters"]["DA"]["metrics"][0]["reference"].__setitem__("maximum", 500),
        lambda b: b["projects"]["f"]["dimensions"]["DA"].__setitem__("quality", "negative_filled_zero"),
    ]
    for edit in edits:
        forged = deepcopy(source); edit(forged)
        with pytest.raises(ValueError):
            analyze_batch(forged)
    observations = {str(i): 1 for i in range(5)}
    data = {"batch_id": "same", "period": "2024-01", "allow_imputed": True,
            "dimensions": {name: {"metrics": [{"metric": "commit_count", "unit": "count", "observations": observations,
                                                "count_metric": True, "reverse": False}]} for name in DIMENSIONS}}
    assert all(p["status"] == "unknown" for p in analyze_batch(evaluate_batch(data))["projects"].values())


def test_curated_multimetric_response(tmp_path):
    from test_curated_backup import _make_v1_run
    from test_proposal_curated import add_source, selections
    from project_health.analytics.proposal_curated_cli import evaluate_curated_config
    runs = {}
    for name in ("a", "b"):
        run = _make_v1_run(tmp_path, repo=f"example/{name}")
        add_source(run)
        runs[name] = str(run)
    dimensions = selections()
    dimensions["DA"] = {"metrics": [dimensions["DA"], {"metric": "release_count", "reverse": True,
                        "historical_values": [0.0, 2.0], "historical_baseline_id": "synthetic"}]}
    output = evaluate_curated_config({"batch_id": "curated", "period": "2025-01", "allow_imputed": True,
                                      "runs": runs, "dimensions": dimensions})
    result = analyze_batch(output)
    assert result["projects"]["a"]["metric_inputs"]["DA"][1]["metric"] == "release_count"
    assert "cannot be independently verified" in result["limitations"][2]
    forged = deepcopy(output)
    forged["metric_selections"]["DA"]["metrics"][0]["metric"] = "forged"
    with pytest.raises(ValueError, match="selections"):
        analyze_batch(forged)
    forged = deepcopy(output)
    forged["batch_parameters"]["DA"]["metrics"][0]["reference"]["sample_sha256"] = "not-a-hash"
    with pytest.raises(ValueError, match="historical"):
        analyze_batch(forged)
    forged = deepcopy(output)
    del forged["batch_parameters"]["DA"]["metrics"][0]["reverse"]
    with pytest.raises(ValueError, match="direction"):
        analyze_batch(forged)
    path = tmp_path / "malformed.json"
    path.write_text(json.dumps(forged), encoding="utf-8")
    command = subprocess.run([sys.executable, "-m", "project_health", "proposal-sensitivity", "--input-file", str(path)],
                             capture_output=True, text=True, encoding="utf-8")
    assert command.returncode == 1 and "Traceback" not in command.stderr
