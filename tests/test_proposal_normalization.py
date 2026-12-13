import math

import pytest

from project_health.analytics.proposal_normalization import iqr_fences, normalize_batch, normalize_observation, reference_bounds


def test_fill_zero_keeps_missing_distinct_from_observed_zero() -> None:
    kwargs = dict(iqr_lower=0, iqr_upper=10, reference_min=0, reference_max=10,
                  count_metric=False, reverse=True)
    missing = normalize_observation(None, **kwargs)
    observed = normalize_observation(0, **kwargs)
    negative = normalize_observation(-3, **kwargs)
    assert observed["score"] == 100
    assert missing["score"] == negative["score"] == 0
    assert normalize_observation(None, legacy_imputation=True, **kwargs)["score"] == 100
    assert normalize_observation(-3, legacy_imputation=True, **kwargs)["score"] == 100
    assert [missing["quality"], observed["quality"], negative["quality"]] == [
        "missing_filled_zero", "observed", "negative_filled_zero"
    ]


def test_iqr_before_log_then_minmax_and_reference_clamp() -> None:
    result = normalize_observation(
        100, iqr_lower=0, iqr_upper=9, reference_min=0,
        reference_max=math.log1p(19), count_metric=True, reverse=False,
    )
    assert result["clipped"] == 9
    assert result["transformed"] == pytest.approx(math.log1p(9))
    assert result["score"] == pytest.approx(100 * math.log1p(9) / math.log1p(19))
    result = normalize_observation(
        100, iqr_lower=0, iqr_upper=100, reference_min=0, reference_max=2,
        count_metric=False, reverse=False,
    )
    assert result["score"] == 100


def test_equal_reference_and_invalid_values_are_explicit() -> None:
    kwargs = dict(iqr_lower=0, iqr_upper=10, reference_min=3, reference_max=3,
                  count_metric=False, reverse=False)
    result = normalize_observation(5, **kwargs)
    assert result["score"] is None
    assert result["unavailable_reason"] == "equal_reference_bounds"
    for invalid in (True, float("nan"), float("inf"), "1"):
        with pytest.raises(ValueError):
            normalize_observation(invalid, **kwargs)
    with pytest.raises(ValueError):
        normalize_observation(1e308, iqr_lower=0, iqr_upper=1e308,
                              reference_min=-1e308, reference_max=1e308,
                              count_metric=False, reverse=False)
    extreme = normalize_observation(5e307, iqr_lower=0, iqr_upper=1e308,
                                    reference_min=0, reference_max=1e308,
                                    count_metric=False, reverse=False)
    assert extreme["score"] == pytest.approx(50)


def test_frozen_iqr_and_batch_or_historical_reference_bounds() -> None:
    assert iqr_fences([0, 2, 4, 6, 8]) == (-4, 12)
    assert reference_bounds([5, 1, 4, 2, 3]) == {"source": "batch", "minimum": 1, "maximum": 5}
    bounds = reference_bounds([1, 2, 3, 4], historical_values=[0, 10, 20, 30, 40])
    assert bounds["source"] == "historical"
    assert bounds["minimum"] == pytest.approx(2)
    assert bounds["maximum"] == pytest.approx(38)
    with pytest.raises(ValueError, match="historical values"):
        reference_bounds([1, 2, 3, 4])
    with pytest.raises(ValueError, match="at least two"):
        reference_bounds([1], historical_values=[0])


def test_batch_orders_filling_clipping_log_and_reference_selection() -> None:
    batch = {"a": None, "b": 2, "c": 4, "d": 6, "e": 100}
    result = normalize_batch(batch, count_metric=True, reverse=False, period="2026-01", batch_id="batch-1")
    assert result["iqr_lower"] == -4
    assert result["iqr_upper"] == 12
    assert result["reference"]["source"] == "batch"
    assert result["imputed_projects"] == ["a"]
    assert result["observations"]["a"]["quality"] == "missing_filled_zero"
    assert result["observations"]["e"]["clipped"] == 12
    assert result["observations"]["e"]["score"] == pytest.approx(100)
    with pytest.raises(ValueError, match="historical values"):
        normalize_batch({"a": 1, "b": 2}, count_metric=True, reverse=False, period="2026-01", batch_id="batch-1")
    result = normalize_batch({"a": 1, "b": 2}, count_metric=True, reverse=False,
                             period="2026-01", batch_id="batch-1", historical_baseline_id="baseline-1",
                             historical_values=[0, math.log1p(10)])
    assert result["reference"]["source"] == "historical"
    assert result["reference"]["baseline_id"] == "baseline-1"
    assert len(result["reference"]["sample_sha256"]) == 64


def test_no_credit_preserves_equal_bounds_and_clipped_imputation_evidence():
    kwargs = dict(iqr_lower=2, iqr_upper=10, reference_min=0, reference_max=10,
                  count_metric=False, reverse=False)
    result = normalize_observation(None, **kwargs)
    assert result["clipped"] == 2 and result["score"] == 0
    assert normalize_observation(0, **kwargs)["score"] == 20
    kwargs.update(reference_min=10, reverse=True)
    assert normalize_observation(None, **kwargs)["unavailable_reason"] == "equal_reference_bounds"
