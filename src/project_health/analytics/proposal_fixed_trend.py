"""Exploratory monthly trends on one caller-declared frozen historical basis.

This calculation does not fetch or authenticate baseline samples or project
observations. Every metric uses exactly the same frozen clipping/reference
parameters in every month; missing months are never interpreted as zero.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .proposal_ahp import DIMENSIONS
from .proposal_cli import _unique_object
from .proposal_health import classify_trend, high_risk_marker, score_dimensions
from .proposal_normalization import MAX_DIMENSION_METRICS, normalize_observation, policy_metadata


def _month(value: Any) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?!0000)[0-9]{4}-(0[1-9]|1[0-2])", value):
        raise ValueError("period must be YYYY-MM")
    return int(value[:4]) * 12 + int(value[5:])


def evaluate_fixed_trend(data: Mapping[str, Any], *, legacy_imputation: bool = False) -> dict[str, Any]:
    """Score ordered months on frozen metric bounds and classify changes.

    The baseline's origin and historical cutoff are caller declarations, not
    externally authenticated evidence. Thresholds are explicit score points per
    month; omitted months break comparison rather than being filled with zero.
    """
    keys = {"baseline_id", "baseline_end", "baseline_source", "dimensions", "months",
            "allow_imputed", "stable_threshold", "fast_decline_threshold"}
    if not isinstance(data, Mapping) or set(data) != keys:
        raise ValueError("fixed trend input fields are invalid")
    for key in ("baseline_id", "baseline_source"):
        if not isinstance(data[key], str) or not data[key].strip() or len(data[key]) > 256:
            raise ValueError("baseline identity and source are required")
    baseline_end = _month(data["baseline_end"])
    allow_imputed = data["allow_imputed"]
    if not isinstance(allow_imputed, bool):
        raise ValueError("allow_imputed must be explicit")
    # Validate thresholds even for a one-month or empty-score sequence.
    classify_trend(None, None, stable_threshold=data["stable_threshold"],
                   fast_decline_threshold=data["fast_decline_threshold"], comparable=False)
    dimensions = data["dimensions"]
    if not isinstance(dimensions, Mapping) or set(dimensions) != set(DIMENSIONS):
        raise ValueError("exactly five dimensions are required")
    required = {"metric", "count_metric", "reverse", "iqr_lower", "iqr_upper", "reference_min", "reference_max"}
    specs: dict[str, list[dict[str, Any]]] = {}
    for name in DIMENSIONS:
        items = dimensions[name]
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_DIMENSION_METRICS:
            raise ValueError(f"one to {MAX_DIMENSION_METRICS} metrics are required per dimension")
        if any(not isinstance(item, Mapping) or set(item) != required for item in items):
            raise ValueError("invalid frozen metric parameters")
        if any(not isinstance(item["metric"], str) or not item["metric"].strip()
               or len(item["metric"]) > 128 for item in items):
            raise ValueError("metric identity is invalid")
        if len({item["metric"] for item in items}) != len(items):
            raise ValueError("duplicate metric in dimension")
        specs[name] = [dict(item) for item in items]
        for item in specs[name]:
            normalize_observation(None, **{k: v for k, v in item.items() if k != "metric"})
    months = data["months"]
    if not isinstance(months, list) or not 1 <= len(months) <= 1200:
        raise ValueError("one to 1200 monthly observations are required")
    previous_period = baseline_end
    periods = []
    for item in months:
        if not isinstance(item, Mapping) or set(item) != {"period", "values"}:
            raise ValueError("invalid monthly observation")
        period = _month(item["period"])
        if period <= previous_period:
            raise ValueError("periods must follow the baseline and be strictly increasing")
        previous_period = period
        values = item["values"]
        if not isinstance(values, Mapping) or set(values) != set(DIMENSIONS):
            raise ValueError("monthly values require all five dimensions")
        for name in DIMENSIONS:
            if not isinstance(values[name], Mapping) or set(values[name]) != {spec["metric"] for spec in specs[name]}:
                raise ValueError("monthly metric identity mismatch")
        periods.append(period)

    basis = {**policy_metadata(legacy_imputation), "baseline_id": data["baseline_id"], "baseline_end": data["baseline_end"],
             "baseline_source": data["baseline_source"], "dimensions": specs,
             "allow_imputed": allow_imputed}
    try:
        encoded = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("invalid fixed basis") from exc
    result = []
    quality_signatures = []
    for index, item in enumerate(months):
        normalized = {}
        metric_details = {}
        for name in DIMENSIONS:
            details = []
            for spec in specs[name]:
                norm = normalize_observation(item["values"][name][spec["metric"]],
                                             legacy_imputation=legacy_imputation,
                                             **{k: v for k, v in spec.items() if k != "metric"})
                details.append({"metric": spec["metric"], "normalization": norm})
            qualities = [detail["normalization"]["quality"] for detail in details]
            quality = ("missing_filled_zero" if "missing_filled_zero" in qualities else
                       "negative_filled_zero" if "negative_filled_zero" in qualities else "observed")
            scores = [detail["normalization"]["score"] for detail in details]
            normalized[name] = {"score": None if any(value is None for value in scores) else math.fsum(scores) / len(scores),
                                "quality": quality,
                                "unavailable_reason": "unavailable_metrics" if any(value is None for value in scores) else None}
            metric_details[name] = details
        score = score_dimensions(normalized, allow_imputed=allow_imputed)
        contiguous = index > 0 and periods[index] == periods[index - 1] + 1
        signature = tuple((name, detail["metric"], detail["normalization"]["quality"])
                          for name in DIMENSIONS for detail in metric_details[name])
        same_quality = index > 0 and signature == quality_signatures[-1]
        prior = result[-1]["score"] if index else None
        trend = classify_trend(prior, score["score"], stable_threshold=data["stable_threshold"],
                               fast_decline_threshold=data["fast_decline_threshold"], comparable=contiguous and same_quality)
        if contiguous and not same_quality and trend["reason"] == "not_comparable":
            trend["reason"] = "quality_changed"
        record = {"period": item["period"], **score, "metrics": metric_details, "trend": trend}
        result.append(record)
        quality_signatures.append(signature)
        risk = high_risk_marker([{"period": r["period"], "score": r["score"]} for r in result[-3:]])
        if risk is not None and score["score"] is not None and score["score"] < 40:
            if len(quality_signatures) < 3 or len(set(quality_signatures[-3:])) != 1:
                risk = None
        record["high_risk"] = risk
    return {**policy_metadata(legacy_imputation), "model": "proposal-fixed-history-trend-v1", "basis": basis,
            "basis_sha256": hashlib.sha256(encoded).hexdigest(),
            "thresholds": {"stable": data["stable_threshold"], "fast_decline": data["fast_decline_threshold"],
                           "status": "exploratory", "unit": "score_points_per_month"},
            "months": result,
            "limitations": ["Historical baseline, its cutoff, and input observations are caller supplied and not authenticated.",
                            "Fixed historical clipping and reference bounds differ from per-month batch normalization.",
                            "Trend and risk are unknown when individual metric quality changes between compared months.",
                            "This calculation does not establish model accuracy or causation."]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate explicit frozen-basis exploratory monthly trends.")
    parser.add_argument("--input-file", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        with args.input_file.open("rb") as handle:
            raw = handle.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("input too large")
        payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                             parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON number")))
        print(json.dumps(evaluate_fixed_trend(payload), ensure_ascii=True, allow_nan=False, indent=2))
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError, RecursionError, KeyError):
        print("Fixed-basis trend failed: invalid or unreadable input.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
