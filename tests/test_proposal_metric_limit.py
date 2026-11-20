from copy import deepcopy

import pytest
from pydantic import ValidationError

from project_health.analytics.proposal_fixed_trend import evaluate_fixed_trend
from project_health.api.proposal_batch import MultiDimensionSelection
from project_health.api.proposal_fixed_trend import FixedTrendRequest
from test_proposal_fixed_trend import fixture


def test_seventeen_unique_indicators_are_accepted_but_eighteen_rejected():
    items = [{"metric": f"metric_{i}", "reverse": False} for i in range(18)]
    assert len(MultiDimensionSelection(metrics=items[:17]).metrics) == 17
    with pytest.raises(ValidationError):
        MultiDimensionSelection(metrics=items)
    data = fixture()
    for index in range(15):
        name = f"extra_{index}"
        extra = dict(data["dimensions"]["DA"][0], metric=name)
        data["dimensions"]["DA"].append(extra)
        for month in data["months"]:
            month["values"]["DA"][name] = 50
    assert len(evaluate_fixed_trend(data)["basis"]["dimensions"]["DA"]) == 17
    extra = deepcopy(data["dimensions"]["DA"][0])
    extra["metric"] = "eighteenth"
    data["dimensions"]["DA"].append(extra)
    with pytest.raises(ValueError, match="17"):
        evaluate_fixed_trend(data)


def test_fixed_trend_request_accepts_seventeen_per_dimension():
    spec = {"metric": "any", "reverse": False, "iqr_lower": 0.0, "iqr_upper": 1.0,
            "reference_min": 0.0, "reference_max": 1.0}
    request = {"workspace_id": "workspace-" + "a" * 64,
        "project": {"project_id": "p", "schema_version": 1, "run_id": "run", "owner": "owner", "repo": "repo"},
        "start_period": "2025-01", "end_period": "2025-01", "baseline_id": "history",
        "baseline_end": "2024-12", "baseline_source": "synthetic", "allow_imputed": True,
        "stable_threshold": 2.0, "fast_decline_threshold": 5.0,
        "dimensions": {name: [dict(spec, metric=str(i)) for i in range(17)] for name in ("DA", "IM", "PR", "CA", "RM")}}
    assert len(FixedTrendRequest.model_validate(request).dimensions["DA"]) == 17
    request["dimensions"]["DA"].append(dict(spec))
    with pytest.raises(ValidationError):
        FixedTrendRequest.model_validate(request)
