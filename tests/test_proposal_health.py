import pytest

from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.analytics.proposal_health import classify_trend, high_risk_marker, score_dimensions, score_normalized_batches, score_observations
from project_health.analytics.proposal_normalization import normalize_batch


def dimensions(value=50):
    return {name: {"score": value, "quality": "observed"} for name in DIMENSIONS}


@pytest.mark.parametrize("value, level", [(80, "非常健康"), (60, "健康"),
                                        (40, "一般"), (39, "存在维护风险")])
def test_thresholds(value, level):
    result = score_dimensions(dimensions(value), allow_imputed=False)
    assert result["score"] == pytest.approx(value)
    assert result["level"] == level


def test_imputation_decision_is_explicit_and_preserved():
    values = dimensions()
    values["IM"] = {"score": 100, "quality": "missing_filled_zero"}
    rejected = score_dimensions(values, allow_imputed=False)
    assert rejected["score"] is None
    assert rejected["unavailable_reason"] == "imputed_dimensions"
    accepted = score_dimensions(values, allow_imputed=True)
    assert accepted["score"] > 50
    assert accepted["imputed_dimensions"] == ["IM"]
    assert accepted["dimensions"]["IM"]["quality"] == "missing_filled_zero"


def test_unavailable_dimension_and_invalid_input():
    values = dimensions()
    values["PR"]["score"] = None
    assert score_dimensions(values, allow_imputed=True)["unavailable_reason"] == "unavailable_dimensions"
    values["PR"]["score"] = float("nan")
    with pytest.raises(ValueError):
        score_dimensions(values, allow_imputed=True)


def test_high_risk_requires_three_consecutive_declines_and_below_40():
    history = [{"period": "2025-11", "score": 50},
               {"period": "2025-12", "score": 42},
               {"period": "2026-01", "score": 39}]
    assert high_risk_marker(history) is True
    history[-1]["score"] = 40
    assert high_risk_marker(history) is False
    history[-1]["score"] = 39
    history[1]["period"] = "2025-10"
    with pytest.raises(ValueError):
        high_risk_marker(history)
    history[1]["period"] = "2025-12"
    history[0]["period"] = "2025-10"
    assert high_risk_marker(history) is None
    history[0]["period"] = "2025-11"
    history[1]["score"] = None
    assert high_risk_marker(history) is None


def test_five_observations_preserve_bounds_and_imputation_through_scoring():
    specs = {name: {"iqr_lower": 0, "iqr_upper": 100, "reference_min": 0,
                    "reference_max": 100, "count_metric": False, "reverse": False}
             for name in DIMENSIONS}
    observations = {name: 50 for name in DIMENSIONS}
    observations["IM"] = None
    result = score_observations(observations, specs, allow_imputed=False)
    assert result["score"] is None
    assert result["dimensions"]["IM"]["normalization"]["original"] is None
    assert result["dimensions"]["IM"]["parameters"] == specs["IM"]
    result = score_observations(observations, specs, allow_imputed=True)
    assert result["score"] == pytest.approx(50 * (1 - result["dimensions"]["IM"]["weight"]))
    assert result["imputed_dimensions"] == ["IM"]


def test_unavailable_dimension_keeps_specific_normalization_reason():
    values = dimensions()
    values["IM"] = {"score": None, "quality": "observed",
                    "unavailable_reason": "equal_reference_bounds"}
    result = score_dimensions(values, allow_imputed=False)
    assert result["unavailable_reason"] == "unavailable_dimensions"
    assert result["dimensions"]["IM"]["unavailable_reason"] == "equal_reference_bounds"


def test_combine_five_project_batches_without_losing_reference_quality():
    values = {"a": None, "b": 2, "c": 4, "d": 6, "e": 8}
    batches = {name: normalize_batch(values, count_metric=True, reverse=False,
                                     period="2026-01", batch_id="batch-1")
               for name in DIMENSIONS}
    result = score_normalized_batches(batches, allow_imputed=False)
    assert result["projects"]["a"]["score"] is None
    assert result["projects"]["e"]["score"] == pytest.approx(100)
    assert result["batch_parameters"]["DA"]["imputed_projects"] == ["a"]
    assert result["batch_imputed_dimensions"] == list(DIMENSIONS)
    assert result["projects"]["a"]["dimensions"]["DA"]["normalization"]["original"] is None
    batches["DA"]["imputed_projects"] = []
    with pytest.raises(ValueError, match="imputation metadata mismatch"):
        score_normalized_batches(batches, allow_imputed=False)
    batches["DA"]["imputed_projects"] = ["a"]
    batches["IM"] = normalize_batch({"a": 1, "b": 2, "c": 3, "d": 4, "other": 5},
                                    count_metric=True, reverse=False, period="2026-01", batch_id="batch-1")
    with pytest.raises(ValueError, match="same projects"):
        score_normalized_batches(batches, allow_imputed=False)
    batches["IM"] = normalize_batch(values, count_metric=True, reverse=False,
                                    period="2026-02", batch_id="batch-1")
    with pytest.raises(ValueError, match="batch ID and period"):
        score_normalized_batches(batches, allow_imputed=False)


@pytest.mark.parametrize("current,expected", [
    (56, "up"), (55, "stable"), (45, "stable"), (44, "slow_decline"),
    (40, "fast_decline"), (0, "fast_decline"),
])
def test_four_trends_use_explicit_caller_thresholds(current, expected):
    result = classify_trend(50, current, stable_threshold=5,
                            fast_decline_threshold=10, comparable=True)
    assert result["trend"] == expected
    assert result["change"] == current - 50


def test_trend_rejects_implicit_thresholds_and_incomparable_scores():
    assert classify_trend(None, 20, stable_threshold=2, fast_decline_threshold=5,
                          comparable=True)["reason"] == "missing_score"
    result = classify_trend(30, 20, stable_threshold=2, fast_decline_threshold=5,
                            comparable=False)
    assert result["trend"] == "unknown"
    assert result["change"] is None
    assert result["reason"] == "not_comparable"
    assert result["stable_threshold"] == 2
    assert result["fast_decline_threshold"] == 5
    assert result["comparable"] is False
    assert result["previous_score"] == 30
    assert result["current_score"] == 20
    assert result["comparison_basis"] == "caller_declared"
    for stable, fast in ((5, 5), (-1, 5), (1, 101)):
        with pytest.raises(ValueError):
            classify_trend(30, 20, stable_threshold=stable,
                           fast_decline_threshold=fast, comparable=True)


def test_decimal_trend_thresholds_do_not_drift_at_the_boundary():
    kwargs = {"stable_threshold": 0.1, "fast_decline_threshold": 1, "comparable": True}
    assert classify_trend(50, 50.1, **kwargs)["trend"] == "stable"
    assert classify_trend(50, 49.9, **kwargs)["trend"] == "stable"
    assert classify_trend(50, 50.100000000001, **kwargs)["trend"] == "up"
    assert classify_trend(50, 49.899999999999, **kwargs)["trend"] == "slow_decline"
    extreme = classify_trend(0.1, 1e-300, stable_threshold=0,
                             fast_decline_threshold=0.1, comparable=True)
    assert extreme["trend"] == "slow_decline"
    assert extreme["change_decimal"] != "-0.1"


@pytest.mark.parametrize("invalid", [True, float("nan"), float("inf"), -1, 101])
def test_trend_rejects_invalid_scores(invalid):
    with pytest.raises(ValueError):
        classify_trend(50, invalid, stable_threshold=1, fast_decline_threshold=5, comparable=True)
