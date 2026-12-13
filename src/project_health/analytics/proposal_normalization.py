"""Explicit, auditable normalization steps from the revised proposal.

The caller must supply frozen IQR fences and reference bounds. This module does
not infer batch membership or a historical baseline, and it does not decide
whether an imputed result is eligible for an overall health score.
"""

from __future__ import annotations

import math
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .proposal_metric_units import PROPOSAL_METRIC_UNITS

MAX_DIMENSION_METRICS = len(PROPOSAL_METRIC_UNITS)
IMPUTATION_POLICY = "zero_credit_v2"


def policy_metadata(legacy_imputation: bool) -> dict[str, str]:
    """Unversioned snapshots retain their original serialized representation."""
    return {} if legacy_imputation else {"imputation_policy": IMPUTATION_POLICY}


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def _values(values: Sequence[float], name: str) -> list[float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise ValueError(f"{name} must be a nonempty sequence")
    result = [_finite(value, name) for value in values]
    if any(value < 0 for value in result):
        raise ValueError(f"{name} must contain preprocessed nonnegative values")
    return sorted(result)


def _percentile(values: list[float], fraction: float) -> float:
    """Linearly interpolate sorted values at fraction * (n - 1)."""
    position = fraction * (len(values) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def iqr_fences(filled_values: Sequence[float]) -> tuple[float, float]:
    """Compute inclusive, linearly interpolated quartile IQR fences."""
    values = _values(filled_values, "filled_values")
    q1, q3 = _percentile(values, 0.25), _percentile(values, 0.75)
    distance = 1.5 * (q3 - q1)
    lower, upper = q1 - distance, q3 + distance
    if not math.isfinite(lower) or not math.isfinite(upper):
        raise ValueError("IQR fences exceed the supported numeric range")
    return lower, upper


def reference_bounds(
    batch_values: Sequence[float], *, historical_values: Sequence[float] | None = None
) -> dict[str, float | str]:
    """Freeze batch bounds, or historical 5th/95th percentiles below 5 projects.

    Inputs must already be imputed, clipped, and transformed as appropriate;
    the caller supplies one batch value per project and an explicit historical
    sample. No hidden historical baseline is inferred.
    """
    batch = _values(batch_values, "batch_values")
    if len(batch) >= 5:
        return {"source": "batch", "minimum": batch[0], "maximum": batch[-1]}
    if historical_values is None:
        raise ValueError("historical values are required for fewer than five projects")
    return historical_reference_bounds(historical_values)


def historical_reference_bounds(historical_values: Sequence[float]) -> dict[str, float | str]:
    """Use the historical P5 and P95 regardless of the calibration sample size."""
    history = _values(historical_values, "historical_values")
    if len(history) < 2:
        raise ValueError("at least two historical values are required")
    return {"source": "historical", "minimum": _percentile(history, 0.05),
            "maximum": _percentile(history, 0.95)}


def _impute(value: int | float | None) -> tuple[float | None, float, str]:
    original = None if value is None else _finite(value, "value")
    if original is None:
        return None, 0.0, "missing_filled_zero"
    if original < 0:
        return original, 0.0, "negative_filled_zero"
    return original, max(0.0, original), "observed"


def _transform(filled: float, lower: float, upper: float, count_metric: bool) -> tuple[float, float]:
    clipped = min(max(filled, lower), upper)
    return clipped, math.log1p(clipped) if count_metric else clipped


def fit_historical_metric(values: Sequence[int | float | None], *, count_metric: bool) -> tuple[dict, list[dict]]:
    """Freeze clipping and reference parameters and retain calibration quality."""
    if not isinstance(count_metric, bool):
        raise ValueError("count_metric must be boolean")
    filled = [_impute(value) for value in values]
    lower, upper = iqr_fences([item[1] for item in filled])
    observations = []
    for original, value, quality in filled:
        clipped, transformed = _transform(value, lower, upper, count_metric)
        observations.append({"original": original, "quality": quality, "filled": value,
                             "clipped": clipped, "transformed": transformed})
    bounds = historical_reference_bounds([item["transformed"] for item in observations])
    return {"iqr_lower": lower, "iqr_upper": upper, "reference_min": bounds["minimum"],
            "reference_max": bounds["maximum"]}, observations


def normalize_batch(
    observations: Mapping[str, int | float | None], *, count_metric: bool,
    reverse: bool, period: str, batch_id: str,
    historical_values: Sequence[float] | None = None,
    historical_baseline_id: str | None = None,
    legacy_imputation: bool = False,
) -> dict[str, Any]:
    """Normalize one metric for one frozen batch, retaining every input.

    Supply one value per project for a comparable period. Historical values,
    when needed, must already be clipped and transformed in the same scale.
    This does not select projects, metrics, periods or a historical baseline.
    """
    if not isinstance(observations, Mapping) or not observations:
        raise ValueError("observations must be a nonempty project mapping")
    if not isinstance(period, str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", period) or period.startswith("0000"):
        raise ValueError("period must be YYYY-MM")
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id is required")
    if not isinstance(count_metric, bool) or not isinstance(reverse, bool):
        raise ValueError("count_metric and reverse must be booleans")
    filled = []
    for project, value in observations.items():
        if not isinstance(project, str) or not project:
            raise ValueError("project IDs must be nonempty strings")
        filled.append(_impute(value)[1])
    lower, upper = iqr_fences(filled)
    transformed = [_transform(value, lower, upper, count_metric)[1] for value in filled]
    reference = reference_bounds(transformed, historical_values=historical_values)
    if reference["source"] == "historical":
        if not isinstance(historical_baseline_id, str) or not historical_baseline_id.strip():
            raise ValueError("historical_baseline_id is required for historical bounds")
        history = _values(historical_values, "historical_values")
        history_bytes = json.dumps(history, separators=(",", ":"), allow_nan=False).encode("utf-8")
        reference["baseline_id"] = historical_baseline_id
        reference["sample_count"] = len(history)
        reference["sample_sha256"] = hashlib.sha256(history_bytes).hexdigest()
    output = {
        project: normalize_observation(
            value, iqr_lower=lower, iqr_upper=upper,
            reference_min=reference["minimum"], reference_max=reference["maximum"],
            count_metric=count_metric, reverse=reverse, legacy_imputation=legacy_imputation,
        )
        for project, value in observations.items()
    }
    return {"period": period, "batch_id": batch_id,
            "iqr_lower": lower, "iqr_upper": upper, "reference": reference,
            "count_metric": count_metric, "reverse": reverse,
            "imputed_projects": [name for name, item in output.items() if item["quality"] != "observed"],
            "observations": output}


def normalize_observation(
    value: int | float | None,
    *,
    iqr_lower: float,
    iqr_upper: float,
    reference_min: float,
    reference_max: float,
    count_metric: bool,
    reverse: bool,
    legacy_imputation: bool = False,
) -> dict[str, Any]:
    """Apply fill, IQR clipping, optional log1p, and min-max to one value.

    IQR fences are in the original scale. Reference bounds must be frozen in
    the *transformed* scale, after log1p for count metrics. Equal reference
    bounds cannot yield a meaningful score and are reported as unavailable.
    """
    if not isinstance(count_metric, bool) or not isinstance(reverse, bool):
        raise ValueError("count_metric and reverse must be booleans")
    lower = _finite(iqr_lower, "iqr_lower")
    upper = _finite(iqr_upper, "iqr_upper")
    minimum = _finite(reference_min, "reference_min")
    maximum = _finite(reference_max, "reference_max")
    if lower > upper or upper < 0 or minimum < 0 or minimum > maximum:
        raise ValueError("invalid IQR fences or reference bounds")

    original, filled, quality = _impute(value)
    clipped, transformed = _transform(filled, lower, upper, count_metric)

    score = None
    if minimum < maximum:
        fraction = (transformed - minimum) / (maximum - minimum)
        fraction = min(1.0, max(0.0, fraction))
        score = 100.0 * (1.0 - fraction if reverse else fraction)
        # Zero days without a sample must not earn full credit for fast work.
        # Keep the original fitted bounds and measured zeros reproducible.
        if not legacy_imputation and quality != "observed":
            score = 0.0
    return {
        "original": original,
        "quality": quality,
        "filled": filled,
        "clipped": clipped,
        "transformed": transformed,
        "score": score,
        "unavailable_reason": "equal_reference_bounds" if score is None else None,
    }
