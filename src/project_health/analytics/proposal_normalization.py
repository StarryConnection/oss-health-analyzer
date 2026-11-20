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

MAX_DIMENSION_METRICS = 23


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
    history = _values(historical_values, "historical_values")
    if len(history) < 2:
        raise ValueError("at least two historical values are required")
    return {"source": "historical", "minimum": _percentile(history, 0.05),
            "maximum": _percentile(history, 0.95)}


def normalize_batch(
    observations: Mapping[str, int | float | None], *, count_metric: bool,
    reverse: bool, period: str, batch_id: str,
    historical_values: Sequence[float] | None = None,
    historical_baseline_id: str | None = None,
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
        filled.append(max(0.0, _finite(value, "value")) if value is not None else 0.0)
    lower, upper = iqr_fences(filled)
    clipped = [min(max(value, lower), upper) for value in filled]
    transformed = [math.log1p(value) for value in clipped] if count_metric else clipped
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
            count_metric=count_metric, reverse=reverse,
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

    original = None if value is None else _finite(value, "value")
    quality = "missing_filled_zero" if original is None else (
        "negative_filled_zero" if original < 0 else "observed"
    )
    filled = max(0.0, original) if original is not None else 0.0
    clipped = min(max(filled, lower), upper)
    transformed = math.log1p(clipped) if count_metric else clipped

    score = None
    if minimum < maximum:
        fraction = (transformed - minimum) / (maximum - minimum)
        fraction = min(1.0, max(0.0, fraction))
        score = 100.0 * (1.0 - fraction if reverse else fraction)
    return {
        "original": original,
        "quality": quality,
        "filled": filled,
        "clipped": clipped,
        "transformed": transformed,
        "score": score,
        "unavailable_reason": "equal_reference_bounds" if score is None else None,
    }
