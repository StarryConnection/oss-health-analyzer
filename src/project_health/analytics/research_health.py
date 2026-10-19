"""Bounded research-only scoring variants derived from verified candidate-v1 evidence."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import json
import math
from typing import Any


PROTOTYPE_VERSION = "model-quality-research-v1"
WEIGHT_SETS = (
    {"activity": 0.40, "collaboration": 0.35, "responsiveness": 0.25},
    {"activity": 0.50, "collaboration": 0.30, "responsiveness": 0.20},
    {"activity": 0.35, "collaboration": 0.45, "responsiveness": 0.20},
)
REFERENCE_MULTIPLIERS = (0.5, 1.0, 2.0)
_ACTIVITY_ANCHORS = {
    "commit_count": 10,
    "issue_opened_count": 10,
    "pr_opened_count": 10,
    "release_count": 1,
}
_ACTIVITY_ITEMS = tuple(_ACTIVITY_ANCHORS)
_COMPONENTS = ("activity", "collaboration", "responsiveness")
_LEVEL_THRESHOLDS = {"healthy": 80.0, "stable": 60.0, "warning": 40.0}


def research_variants() -> tuple[dict[str, Any], ...]:
    """Return the fixed, non-extensible 3-by-3 approved research grid."""

    variants = []
    for weight_index, weights in enumerate(WEIGHT_SETS, start=1):
        for multiplier in REFERENCE_MULTIPLIERS:
            multiplier_label = str(multiplier).replace(".", "p")
            variants.append(
                {
                    "variant_id": f"research-w{weight_index}-r{multiplier_label}",
                    "weights": dict(weights),
                    "reference_multiplier": multiplier,
                    "reference_counts": _reference_counts(multiplier),
                    "minimum_available_weight": 0.60,
                    "minimum_samples": 3,
                    "duration_cap_days": 30.0,
                    "level_thresholds": dict(_LEVEL_THRESHOLDS),
                }
            )
    return tuple(variants)


def research_variant_grid_sha256() -> str:
    """Fingerprint the bounded grid and scoring contract for freeze receipts."""

    payload = json.dumps(
        {"version": PROTOTYPE_VERSION, "variants": research_variants()},
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def score_research_variants(
    candidate_document: Mapping[str, Any],
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, dict[str, Any]]]:
    """Strictly rebuild candidate-v1, then rescore its verified evidence for all nine variants.

    The result is research output, not a health document. It contains no new
    source interpretation: candidate-v1 validates the curated rows, source
    provenance, evidence availability, and frozen embedded parameters first.
    """

    from .candidate_health import validate_candidate_document

    validate_candidate_document(candidate_document, summary, metric_rows)
    periods = candidate_document.get("periods")
    if not isinstance(periods, list):
        raise ValueError("candidate periods are invalid")
    output: dict[str, dict[str, dict[str, Any]]] = {
        variant["variant_id"]: {} for variant in research_variants()
    }
    variants = {variant["variant_id"]: variant for variant in research_variants()}
    for period in periods:
        month = period["period"]
        evidence = period["evidence"]
        subitems = evidence["subitems"]
        for variant_id, variant in variants.items():
            output[variant_id][month] = _score_period(subitems, variant)
    return output


def _candidate_prediction_records(
    candidate_document: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Extract results already strict-validated by curated import."""

    periods = candidate_document.get("periods")
    if not isinstance(periods, list):
        raise ValueError("candidate periods are invalid")
    records = {}
    for period in periods:
        evidence = period.get("evidence", {})
        components = evidence.get("components", {})
        subitems = evidence.get("subitems", {})
        records[period["period"]] = {
            "score": period.get("score"),
            "level": period.get("level", "unknown"),
            "component_availability": tuple(
                name for name in _COMPONENTS
                if isinstance(components.get(name), Mapping)
                and components[name].get("available") is True
            ),
            "subitem_availability": tuple(
                name for name, item in sorted(subitems.items())
                if isinstance(item, Mapping) and item.get("available") is True
            ),
            "available_weight": evidence.get("available_weight"),
            "abstention_reason": evidence.get("total_score_limitation"),
        }
    return records


def _score_period(
    subitems: Mapping[str, Mapping[str, Any]],
    variant: Mapping[str, Any],
) -> dict[str, Any]:
    from .candidate_health import _count_score, _duration_score

    anchors = variant["reference_counts"]
    activity_values: list[float] = []
    for name in _ACTIVITY_ITEMS:
        item = subitems[name]
        if item.get("available") is not True:
            activity_values = []
            break
        value = item.get("value")
        score = _count_score(value, anchors[name])
        if score is None:
            activity_values = []
            break
        activity_values.append(score)
    activity_score = _mean(activity_values) if activity_values else None
    activity_available = activity_score is not None

    active = subitems["active_contributor_count"]
    active_score = (
        _count_score(active.get("value"), anchors["active_contributor_count"])
        if active.get("available") is True
        else None
    )
    merge = subitems["pr_merge_rate"]
    merge_score = merge.get("score") if merge.get("available") is True else None
    collaboration_score = (
        _mean([active_score, merge_score] if merge_score is not None else [active_score])
        if active_score is not None
        else None
    )

    response_scores = []
    for name in ("issue_closed_median_days", "pr_merged_median_days"):
        item = subitems[name]
        if item.get("available") is True:
            value = _duration_score(item.get("value"))
            if value is not None:
                response_scores.append(value)
    responsiveness_score = _mean(response_scores) if response_scores else None

    component_scores = {
        "activity": activity_score,
        "collaboration": collaboration_score,
        "responsiveness": responsiveness_score,
    }
    available_components = tuple(
        name for name in _COMPONENTS if component_scores[name] is not None
    )
    available_weight = math.fsum(
        variant["weights"][name] for name in available_components
    )
    if not activity_available:
        score = None
        limitation = "activity_component_unavailable"
    elif available_weight < variant["minimum_available_weight"]:
        score = None
        limitation = "minimum_available_weight_not_met"
    else:
        score = round(
            math.fsum(
                float(component_scores[name]) * variant["weights"][name]
                for name in available_components
            ) / available_weight,
            2,
        )
        limitation = None
    level = _level(score)
    return {
        "score": score,
        "level": level,
        "components": component_scores,
        "component_availability": available_components,
        "subitem_availability": tuple(
            name for name, item in sorted(subitems.items())
            if item.get("available") is True
        ),
        "available_weight": available_weight,
        "abstention_reason": limitation,
        "variant_id": variant["variant_id"],
        "weights": dict(variant["weights"]),
        "reference_multiplier": variant["reference_multiplier"],
        "reference_counts": dict(anchors),
    }


def _reference_counts(multiplier: float) -> dict[str, int]:
    result = {
        name: max(1, _round_half_up(anchor, multiplier))
        for name, anchor in _ACTIVITY_ANCHORS.items()
    }
    result["active_contributor_count"] = max(1, _round_half_up(5, multiplier))
    return result


def _round_half_up(anchor: int, multiplier: float) -> int:
    if multiplier == 0.5:
        return (anchor + 1) // 2
    if multiplier == 1.0:
        return anchor
    if multiplier == 2.0:
        return anchor * 2
    raise ValueError("unsupported research reference multiplier")


def _mean(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return round(math.fsum(float(value) for value in values) / len(values), 2)


def _level(score: float | None) -> str:
    if score is None:
        return "unknown"
    if score >= 80.0:
        return "healthy"
    if score >= 60.0:
        return "stable"
    if score >= 40.0:
        return "warning"
    return "risk"


__all__ = [
    "PROTOTYPE_VERSION",
    "REFERENCE_MULTIPLIERS",
    "WEIGHT_SETS",
    "research_variant_grid_sha256",
    "research_variants",
    "score_research_variants",
]
