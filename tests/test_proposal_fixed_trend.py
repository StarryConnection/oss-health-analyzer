from copy import deepcopy
import json
import subprocess
import sys

import pytest

from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.analytics.proposal_fixed_trend import evaluate_fixed_trend


def fixture():
    spec = {"count_metric": False, "reverse": False, "iqr_lower": 0, "iqr_upper": 100,
            "reference_min": 0, "reference_max": 100}
    dimensions = {name: [{"metric": name, **spec}] for name in DIMENSIONS}
    dimensions["DA"].append({"metric": "DA2", **spec})
    def month(period, value):
        return {"period": period, "values": {name: {item["metric"]: value for item in dimensions[name]}
                                                for name in DIMENSIONS}}
    return {"baseline_id": "history", "baseline_end": "2023-12", "baseline_source": "caller supplied",
            "dimensions": dimensions, "months": [month("2024-01", 80), month("2024-02", 30), month("2024-03", 20)],
            "allow_imputed": True, "stable_threshold": 2, "fast_decline_threshold": 5}


def test_fixed_basis_multimetric_and_risk():
    data = fixture()
    data["months"][0]["values"]["DA"]["DA2"] = 60
    result = evaluate_fixed_trend(data)
    assert len(result["basis_sha256"]) == 64
    assert result["months"][0]["dimensions"]["DA"]["score"] == 70
    assert result["months"][1]["trend"]["trend"] == "fast_decline"
    assert result["months"][2]["high_risk"] is True
    assert result["thresholds"]["status"] == "exploratory"
    assert data["months"][0]["values"]["DA"]["DA2"] == 60


def test_missing_months_and_imputation_are_not_hidden():
    data = fixture()
    data["months"][1]["period"] = "2024-03"
    data["months"][2]["period"] = "2024-04"
    data["months"][1]["values"]["DA"]["DA2"] = None
    data["allow_imputed"] = False
    result = evaluate_fixed_trend(data)
    assert result["months"][1]["score"] is None
    assert result["months"][1]["dimensions"]["DA"]["quality"] == "missing_filled_zero"
    assert result["months"][1]["trend"]["trend"] == "unknown"
    assert result["months"][2]["high_risk"] is None
    data["allow_imputed"] = True
    assert evaluate_fixed_trend(data)["months"][1]["score"] is not None


def test_fixed_basis_gap_and_invalid_identity():
    data = fixture()
    data["months"][1]["period"] = "2024-03"
    data["months"][2]["period"] = "2024-04"
    assert evaluate_fixed_trend(data)["months"][1]["trend"]["reason"] == "not_comparable"
    invalid = deepcopy(data)
    invalid["baseline_end"] = "2024-01"
    with pytest.raises(ValueError, match="baseline"):
        evaluate_fixed_trend(invalid)
    invalid = deepcopy(data)
    invalid["dimensions"]["DA"].append(dict(invalid["dimensions"]["DA"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_fixed_trend(invalid)
    invalid = deepcopy(data)
    invalid["stable_threshold"] = 5
    with pytest.raises(ValueError, match="threshold"):
        evaluate_fixed_trend(invalid)


def test_equal_bounds_propagate_unknown_without_redistribution():
    data = fixture()
    data["dimensions"]["DA"][0]["reference_min"] = 4
    data["dimensions"]["DA"][0]["reference_max"] = 4
    row = evaluate_fixed_trend(data)["months"][0]
    assert row["dimensions"]["DA"]["score"] is None
    assert row["score"] is None


def test_quality_changes_prevent_false_trends_and_risk():
    data = fixture()
    data["months"][0]["values"]["DA"]["DA2"] = None
    data["months"][1]["values"]["DA"]["DA"] = None
    result = evaluate_fixed_trend(data)
    assert result["months"][0]["score"] is not None
    assert result["months"][1]["score"] is not None
    assert result["months"][1]["trend"]["trend"] == "unknown"
    assert result["months"][1]["trend"]["reason"] == "quality_changed"
    assert result["months"][2]["trend"]["reason"] == "quality_changed"
    assert result["months"][2]["high_risk"] is None


def test_unified_cli_uses_supplied_fixed_basis_and_hides_input_path(tmp_path):
    path = tmp_path / "fixed.json"
    path.write_text(json.dumps(fixture()), encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "project_health", "proposal-trend", "--input-file", str(path)],
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert len(json.loads(result.stdout)["months"]) == 3
    missing = tmp_path / "sensitive-name.json"
    result = subprocess.run([sys.executable, "-m", "project_health", "proposal-trend", "--input-file", str(missing)],
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1 and "sensitive-name" not in result.stderr
