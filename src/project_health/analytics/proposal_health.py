"""Score explicit five-dimensional inputs using the revised proposal matrix.

This pure calculation does not load runs or select metrics, batch bounds or a
historical baseline. A caller must provide those separately and choose how
imputed values affect eligibility; it must not present this as validated
health accuracy.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from decimal import Decimal, localcontext
from typing import Any

from .proposal_ahp import DIMENSIONS, evaluate_proposal_matrix
from .proposal_normalization import normalize_observation


def score_normalized_batches(
    batches: Mapping[str, Mapping[str, Any]], *, allow_imputed: bool
) -> dict[str, Any]:
    """Combine already-normalized five-dimension batches with identical projects.

    Each batch is returned by ``normalize_batch`` for the same period. The
    caller still defines the five source metrics and any historical baseline.
    ``batch_imputed_dimensions`` identifies dimensions where filled values
    participate in the current batch's IQR calculation; it does not imply that
    independently supplied historical percentile bounds contain imputation.
    """
    if not isinstance(batches, Mapping) or set(batches) != set(DIMENSIONS):
        raise ValueError("exactly the five proposal batches are required")
    if not isinstance(allow_imputed, bool):
        raise ValueError("allow_imputed must be a boolean")
    projects = None
    batch_identity = None
    batch_metadata = {}
    for name in DIMENSIONS:
        batch = batches[name]
        if not isinstance(batch, Mapping) or not isinstance(batch.get("observations"), Mapping):
            raise ValueError(f"invalid batch: {name}")
        identity = (batch.get("batch_id"), batch.get("period"))
        if not all(isinstance(value, str) and value.strip() for value in identity):
            raise ValueError(f"missing batch identity: {name}")
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", identity[1]) or identity[1].startswith("0000"):
            raise ValueError(f"invalid batch period: {name}")
        if batch_identity is None:
            batch_identity = identity
        elif batch_identity != identity:
            raise ValueError("all dimension batches must share a batch ID and period")
        batch_projects = set(batch["observations"])
        if not batch_projects or any(not isinstance(project, str) or not project for project in batch_projects):
            raise ValueError(f"invalid projects: {name}")
        entries = batch["observations"]
        if any(not isinstance(entry, Mapping) for entry in entries.values()):
            raise ValueError(f"invalid observations: {name}")
        actual_imputed = {project for project, entry in entries.items() if entry.get("quality") != "observed"}
        declared_imputed = batch.get("imputed_projects")
        if (not isinstance(declared_imputed, list)
                or any(not isinstance(item, str) for item in declared_imputed)
                or len(declared_imputed) != len(actual_imputed)
                or set(declared_imputed) != actual_imputed):
            raise ValueError(f"imputation metadata mismatch: {name}")
        if projects is None:
            projects = batch_projects
        elif projects != batch_projects:
            raise ValueError("all dimension batches must contain the same projects")
        batch_metadata[name] = {key: value for key, value in batch.items() if key != "observations"}
    results = {}
    for project in sorted(projects):
        normalized = {name: batches[name]["observations"][project] for name in DIMENSIONS}
        result = score_dimensions(normalized, allow_imputed=allow_imputed)
        for name in DIMENSIONS:
            result["dimensions"][name]["normalization"] = dict(normalized[name])
        results[project] = result
    affected = [name for name in DIMENSIONS if batches[name].get("imputed_projects")]
    return {"batch_id": batch_identity[0], "period": batch_identity[1],
            "batch_parameters": batch_metadata, "projects": results,
            "batch_imputed_dimensions": affected}


def score_observations(
    observations: Mapping[str, int | float | None],
    parameters: Mapping[str, Mapping[str, Any]],
    *,
    allow_imputed: bool,
) -> dict[str, Any]:
    """Normalize and score five explicit observations using frozen bounds."""
    if not isinstance(observations, Mapping) or set(observations) != set(DIMENSIONS):
        raise ValueError("exactly the five proposal observations are required")
    if not isinstance(parameters, Mapping) or set(parameters) != set(DIMENSIONS):
        raise ValueError("exactly the five proposal parameter sets are required")
    required = {"iqr_lower", "iqr_upper", "reference_min", "reference_max", "count_metric", "reverse"}
    normalized = {}
    for name in DIMENSIONS:
        spec = parameters[name]
        if not isinstance(spec, Mapping) or set(spec) != required:
            raise ValueError(f"invalid normalization parameters: {name}")
        normalized[name] = normalize_observation(observations[name], **spec)
    result = score_dimensions(normalized, allow_imputed=allow_imputed)
    for name in DIMENSIONS:
        result["dimensions"][name]["normalization"] = normalized[name]
        result["dimensions"][name]["parameters"] = dict(parameters[name])
    return result


def classify_score(score: float | None) -> str | None:
    """Classify the actual aggregate score without recomputing its value."""
    if score is None:
        return None
    if score >= 80:
        return "非常健康"
    if score >= 60:
        return "健康"
    if score >= 40:
        return "一般"
    return "存在维护风险"


def score_dimensions(
    dimensions: Mapping[str, Mapping[str, Any]], *, allow_imputed: bool
) -> dict[str, Any]:
    """Combine five scores and preserve imputation and unavailable reasons."""
    if not isinstance(allow_imputed, bool):
        raise ValueError("allow_imputed must be a boolean")
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ValueError("exactly the five proposal dimensions are required")
    weights = evaluate_proposal_matrix()["computed_weights"]
    details = {}
    unavailable = []
    imputed = []
    for name in DIMENSIONS:
        entry = dimensions[name]
        if not isinstance(entry, Mapping):
            raise ValueError(f"invalid dimension: {name}")
        value = entry.get("score")
        quality = entry.get("quality")
        if quality not in ("observed", "missing_filled_zero", "negative_filled_zero"):
            raise ValueError(f"invalid dimension quality: {name}")
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"invalid dimension score: {name}")
            try:
                value = float(value)
            except OverflowError as exc:
                raise ValueError(f"invalid dimension score: {name}") from exc
            if not math.isfinite(value) or not 0 <= value <= 100:
                raise ValueError(f"invalid dimension score: {name}")
        else:
            unavailable.append(name)
        if quality != "observed":
            imputed.append(name)
        details[name] = {
            "score": value,
            "quality": quality,
            "weight": weights[name],
            "unavailable_reason": entry.get("unavailable_reason") if value is None else None,
        }

    reason = "unavailable_dimensions" if unavailable else (
        "imputed_dimensions" if imputed and not allow_imputed else None
    )
    score = None if reason else math.fsum(
        details[name]["score"] * weights[name] for name in DIMENSIONS
    )
    level = classify_score(score)
    return {
        "score": score,
        "level": level,
        "dimensions": details,
        "imputed_dimensions": imputed,
        "unavailable_dimensions": unavailable,
        "unavailable_reason": reason,
        "allow_imputed": allow_imputed,
    }


def high_risk_marker(history: list[Mapping[str, Any]]) -> bool | None:
    """Mark the proposal's <40 and three consecutive declining months rule.

    Records must be chronological and consecutive. A missing value or month
    yields unknown instead of treating an absence as no risk.
    """
    if not isinstance(history, list):
        raise ValueError("history must be a list")
    if not history:
        return None
    parsed = []
    for item in history:
        if not isinstance(item, Mapping):
            raise ValueError("invalid history record")
        period = item.get("period")
        match = re.fullmatch(r"([0-9]{4})-(0[1-9]|1[0-2])", period) if isinstance(period, str) else None
        if match is None or int(match.group(1)) == 0:
            raise ValueError("invalid history period")
        month = int(match.group(1)) * 12 + int(match.group(2))
        if parsed and month <= parsed[-1][0]:
            raise ValueError("history periods must be strictly increasing")
        value = item.get("score")
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("invalid history score")
            try:
                value = float(value)
            except OverflowError as exc:
                raise ValueError("invalid history score") from exc
            if not math.isfinite(value) or not 0 <= value <= 100:
                raise ValueError("invalid history score")
        parsed.append((month, value))

    latest = parsed[-1][1]
    if latest is None:
        return None
    if latest >= 40:
        return False
    last_three = parsed[-3:]
    if len(last_three) < 3 or any(value is None for _, value in last_three):
        return None
    if any(last_three[i + 1][0] != last_three[i][0] + 1 for i in range(2)):
        return None
    return last_three[0][1] > last_three[1][1] > last_three[2][1]


def classify_trend(
    previous: int | float | None,
    current: int | float | None,
    *,
    stable_threshold: int | float,
    fast_decline_threshold: int | float,
    comparable: bool,
) -> dict[str, Any]:
    """Classify score change with explicitly supplied thresholds.

    The proposal does not define the two thresholds. Callers must establish
    whether scores use comparable metrics, weights, reference bounds, and
    periods; this function never infers comparability from numbers alone.
    """
    def finite_number(value: Any, label: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"invalid {label}")
        try:
            result = float(value)
        except OverflowError as exc:
            raise ValueError(f"invalid {label}") from exc
        if not math.isfinite(result):
            raise ValueError(f"invalid {label}")
        return result

    stable = finite_number(stable_threshold, "stable threshold")
    fast = finite_number(fast_decline_threshold, "fast decline threshold")
    if not 0 <= stable < fast <= 100:
        raise ValueError("thresholds must satisfy 0 <= stable < fast <= 100")
    if not isinstance(comparable, bool):
        raise ValueError("comparable must be a boolean")
    values = []
    for label, value in (("previous score", previous), ("current score", current)):
        if value is None:
            values.append(None)
        else:
            number = finite_number(value, label)
            if not 0 <= number <= 100:
                raise ValueError(f"invalid {label}")
            values.append(number)
    basis = {"previous_score": values[0], "current_score": values[1],
             "stable_threshold": stable, "fast_decline_threshold": fast,
             "comparable": comparable, "comparison_basis": "caller_declared"}
    if any(value is None for value in values):
        return {"trend": "unknown", "change": None, "change_decimal": None,
                "reason": "missing_score", **basis}
    if not comparable:
        return {"trend": "unknown", "change": None, "change_decimal": None,
                "reason": "not_comparable", **basis}
    # Compare the user-visible decimal values rather than a binary subtraction
    # artifact; size the decimal context for exact subtraction even when one
    # finite float is subnormal and the other is close to 100.
    previous_exact, current_exact = Decimal(str(values[0])), Decimal(str(values[1]))
    stable_exact, fast_exact = Decimal(str(stable)), Decimal(str(fast))
    operands = (previous_exact, current_exact, stable_exact, fast_exact)
    with localcontext() as context:
        context.prec = max(28, max(value.adjusted() for value in operands)
                           - min(value.as_tuple().exponent for value in operands) + 4)
        change_exact = current_exact - previous_exact
    if change_exact > stable_exact:
        trend = "up"
    elif change_exact >= -stable_exact:
        trend = "stable"
    elif change_exact > -fast_exact:
        trend = "slow_decline"
    else:
        trend = "fast_decline"
    return {"trend": trend, "change": float(change_exact),
            "change_decimal": str(change_exact), "reason": None, **basis}
