"""Versioned, past-only activity diagnostics; never alter saved health scores.

Public entry points rebuild strict evidence. The small internal state machine
consumes that evidence, not caller-provided completeness booleans.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
from statistics import median
from typing import Any

from .candidate_health import build_candidate_result
from .health import HealthModelConfig

RULE_VERSION = "activity-alert-v1"
_FIELDS = ("commit_count", "active_contributor_count")
_POLICY = {"history_months": 3, "watch_ratio": 0.7, "severe_ratio": 0.5,
           "recovery_ratio": 0.8, "streak_months": 2,
           "minimum_commit_baseline": 5, "minimum_contributor_baseline": 3}
# Immutable evidence policy, NOT a read of current config/health_models.json.
_EVIDENCE_MODEL = {
    "component_weights": {"activity": 0.4, "collaboration": 0.35, "responsiveness": 0.25},
    "activity_caps": {"commit_count": 10, "issue_opened_count": 10, "pr_opened_count": 10, "release_count": 1},
    "active_contributor_cap": 5, "duration_cap_days": 30,
    "level_thresholds": {"healthy": 80, "stable": 60, "warning": 40}, "trend_threshold": 5,
    "candidate_scoring": {"version": 1, "curve": "rational-anchor75-v1", "min_samples": 3,
                          "minimum_weight": 0.6, "history_months": 3},
}


def _signature(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _next_period(value: str) -> str:
    year, month = map(int, value.split("-"))
    return f"{year + (month == 12):04d}-{month % 12 + 1:02d}"


def _ratio(value: int, base: int) -> float | None:
    # Exact comparisons below remain meaningful even for extreme legal counts.
    try:
        return round(float(Fraction(value, base)), 6)
    except OverflowError:
        return None


def _below(values: Mapping[str, int], base: Mapping[str, int], ratio: float) -> bool:
    threshold = Fraction(str(ratio))
    return all(Fraction(values[field], base[field]) < threshold for field in _FIELDS)


def _recovered(values: Mapping[str, int], base: Mapping[str, int], ratio: float) -> bool:
    threshold = Fraction(str(ratio))
    return all(Fraction(values[field], base[field]) >= threshold for field in _FIELDS)


def _evaluate_series(points: Sequence[Mapping[str, Any]], policy: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Private state-machine seam; points must come from _validated_points."""
    history: list[Mapping[str, Any]] = []
    active: dict[str, Any] | None = None
    severe_streak = recovery_streak = 0
    previous_period: str | None = None
    previous_basis: str | None = None
    output = []
    for point in points:
        period, values = point["period"], point["values"]
        gap = previous_period is not None and _next_period(previous_period) != period
        basis_changed = previous_basis is not None and point["basis_signature"] != previous_basis
        reason = point["reason"]
        if gap or basis_changed or reason is not None:
            history, active = [], None
            severe_streak = recovery_streak = 0
        previous_period, previous_basis = period, point["basis_signature"]
        record = {"period": period, "status": "unknown", "reason": reason,
                  "values": deepcopy(values), "ratios": None, "ratio_status": "unavailable",
                  "history_basis": None, "event_anchor": None, "event_start": None,
                  "severe_streak": 0, "recovery_streak": 0,
                  "basis_signature": point["basis_signature"]}
        if reason is not None:
            pass
        elif gap or basis_changed:
            record["reason"] = "calendar_month_gap" if gap else "input_basis_changed"
            history.append(point)
        elif len(history) < policy["history_months"]:
            record["reason"] = "insufficient_history"
            history.append(point)
        else:
            past = history[-policy["history_months"]:]
            recent_base = {field: int(median(p["values"][field] for p in past)) for field in _FIELDS}
            recent_basis = {"periods": [p["period"] for p in past],
                            "values": [deepcopy(p["values"]) for p in past], "medians": recent_base}
            record["history_basis"] = recent_basis
            # While an episode is active, its original baseline never drifts down.
            base = active["anchor"]["medians"] if active else recent_base
            if base["commit_count"] < policy["minimum_commit_baseline"] or base["active_contributor_count"] < policy["minimum_contributor_baseline"]:
                record["reason"] = "baseline_too_low"
            else:
                record["ratios"] = {field: _ratio(values[field], base[field]) for field in _FIELDS}
                record["ratio_status"] = "finite" if all(v is not None for v in record["ratios"].values()) else "display_overflow_exact_comparison_used"
                record.update(status="no_signal", reason=None)
                if active is None and _below(values, base, policy["watch_ratio"]):
                    active = {"start": period, "anchor": deepcopy(recent_basis), "status": "watch"}
                if active is not None:
                    severe_streak = severe_streak + 1 if _below(values, base, policy["severe_ratio"]) else 0
                    recovery_streak = recovery_streak + 1 if _recovered(values, base, policy["recovery_ratio"]) else 0
                    if severe_streak >= policy["streak_months"]:
                        active["status"] = "sustained_decline"
                    record.update(status=active["status"], event_start=active["start"],
                                  event_anchor=deepcopy(active["anchor"]), severe_streak=severe_streak,
                                  recovery_streak=recovery_streak)
                    if recovery_streak >= policy["streak_months"]:
                        record["status"] = "recovered"
                        active = None
                        severe_streak = recovery_streak = 0
            history.append(point)
        history = history[-policy["history_months"]:]
        record["period_signature"] = _signature(record)
        output.append(record)
    return output


def _validated_points(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    config = HealthModelConfig.from_mapping("candidate-v1", deepcopy(_EVIDENCE_MODEL))
    document = build_candidate_result(summary, rows, config)
    points = []
    for period in document["periods"]:
        items = period["evidence"]["subitems"]
        reason = next((items[f]["reason"] for f in _FIELDS if not items[f]["available"]), None)
        basis = {"schema_version": summary["schema_version"],
                 "commit_time_basis": (summary.get("source") or {}).get("commit_time_basis", "legacy-v1"),
                 "subitem_signatures": {f: items[f]["signature"] for f in _FIELDS}}
        points.append({"period": period["period"], "values": {f: items[f]["value"] for f in _FIELDS},
                       "reason": reason, "basis_signature": _signature(basis)})
    return points


def build_activity_alerts(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                          *, rule_version: str = RULE_VERSION) -> dict[str, Any]:
    """Derive a version-pinned result from validated full history; never read config."""
    if rule_version != RULE_VERSION:
        raise ValueError("activity alert rule version is unsupported")
    points = _validated_points(summary, rows)
    result = {"schema_version": 1, "rule_version": RULE_VERSION, "parameters": deepcopy(_POLICY),
              "repo": summary["repo"], "source_run_id": summary["source_run_id"],
              "repository_identity": deepcopy(summary.get("repository_identity")),
              "provisional": True, "calibration_status": "unvalidated",
              "limitation_codes": ["rule_diagnostic_not_validated_early_warning", "retrospective_snapshot_not_live_forecast"],
              "input_signature": _signature({"repo": summary["repo"], "run": summary["source_run_id"],
                  "identity": summary.get("repository_identity"), "rule": RULE_VERSION, "points": points}),
              "periods": _evaluate_series(points, _POLICY)}
    return result


def select_activity_periods(document: Mapping[str, Any], start_period: str | None = None,
                            end_period: str | None = None) -> dict[str, Any]:
    """Project an already rebuilt result; callers must not pass untrusted JSON."""
    from .health import _parse_period
    if start_period is not None:
        _parse_period(start_period, "start_period")
    if end_period is not None:
        _parse_period(end_period, "end_period")
    if start_period and end_period and start_period > end_period:
        raise ValueError("start_period must not be after end_period")
    result = deepcopy(dict(document))
    result["periods"] = [deepcopy(p) for p in document["periods"]
                         if (start_period is None or p["period"] >= start_period)
                         and (end_period is None or p["period"] <= end_period)]
    return result


def research_alert_grid() -> list[dict[str, Any]]:
    """Six explicit research-only policies; never accepted as persisted rule v1."""
    return [{**_POLICY, "watch_ratio": watch, "severe_ratio": severe}
            for watch in (0.6, 0.7, 0.8) for severe in (0.4, 0.5)]


def _proxy_origins(points: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    origins = []
    for index in range(3, len(points) - 2):
        segment = points[index - 3:index + 3]
        if any(p["reason"] is not None for p in segment):
            continue
        if len({p["basis_signature"] for p in segment}) != 1 or any(
                _next_period(a["period"]) != b["period"] for a, b in zip(segment, segment[1:])):
            continue
        base = {field: int(median(p["values"][field] for p in segment[:3])) for field in _FIELDS}
        if base["commit_count"] < 5 or base["active_contributor_count"] < 3:
            continue
        current = points[index]
        future_low = all(_below(p["values"], base, 0.5) for p in points[index + 1:index + 3])
        late = _below(current["values"], base, 0.5)
        origins.append({"period": current["period"],
                        "event_start": (current["period"] if late else points[index + 1]["period"]) if future_low else None,
                        "end_period": points[index + 2]["period"], "late": late,
                        "future_low": future_low})
    return origins


def _month_distance(first: str, second: str) -> int:
    a, b = (tuple(map(int, p.split("-"))) for p in (first, second))
    return (b[0] - a[0]) * 12 + b[1] - a[1]


def _replay_metrics(origins: Sequence[Mapping[str, Any]], alert_periods: set[str]) -> dict[str, Any]:
    # Group target episodes BEFORE examining strategy signals. Do not discard late
    # or missed events from recall's denominator, or count repeated cards as hits.
    events: list[dict[str, Any]] = []
    event_for_origin: dict[str, int] = {}
    for origin in origins:
        if origin["future_low"]:
            if not events or origin["event_start"] > events[-1]["end_period"]:
                events.append({"start": origin["event_start"],
                               "outcome_start": _next_period(origin["period"]),
                               "end_period": origin["end_period"]})
            else:
                events[-1]["end_period"] = max(events[-1]["end_period"], origin["end_period"])
            event_for_origin[origin["period"]] = len(events) - 1
    # Negative outcome windows must be disjoint from ALL positive outcomes and
    # from each other. The origin itself is input, not part of its outcome window.
    negatives = []
    negative_end = ""
    for origin in origins:
        start, end = _next_period(origin["period"]), origin["end_period"]
        overlaps_positive = any(start <= e["end_period"] and end >= e["outcome_start"] for e in events)
        if not origin["future_low"] and not overlaps_positive and start > negative_end:
            negatives.append(origin)
            negative_end = end
    signals = [o for o in origins if o["period"] in alert_periods]
    matched: dict[int, str] = {}
    signaled_events: set[int] = set()
    false_alarms = 0
    for signal in signals:
        # A transient current collapse with no future target is a false alarm,
        # NOT a late discovery of a nonexistent target event.
        if not signal["future_low"]:
            false_alarms += 1
            continue
        event = event_for_origin[signal["period"]]
        signaled_events.add(event)
        if not signal["late"] and signal["period"] < events[event]["start"]:
            matched.setdefault(event, signal["period"])
    late_alerts = len(signaled_events - matched.keys())
    lead_months = [_month_distance(period, events[event]["start"]) for event, period in matched.items()]
    # Early and late signals for the same target episode share one denominator.
    distinct_attempts = len(signaled_events) + false_alarms
    return {"eligible_origins": len(origins), "deduplicated_events": len(events),
            "nonoverlap_negative_windows": len(negatives), "early_hits": len(matched),
            "late_alerts": late_alerts, "false_alarms": false_alarms,
            "duplicate_signals": len(signals) - distinct_attempts,
            "metrics": {"precision": len(matched) / distinct_attempts if distinct_attempts else None,
                        "recall": len(matched) / len(events) if events else None,
                        "false_alerts_per_repo_year": false_alarms * 12 / len(origins) if origins else None,
                        "median_lead_months": float(median(lead_months)) if lead_months else None}}


def evaluate_alert_replay(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                          *, baseline_health: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Frozen rule replay; future rows only define outcomes, never rule inputs."""
    points = _validated_points(summary, rows)
    periods = _evaluate_series(points, _POLICY)
    origins = _proxy_origins(points)
    alerts = {p["period"] for p in periods if p["event_start"] == p["period"]}
    comparison = {"never_alert": _replay_metrics(origins, set()), "saved_baseline_decline": None}
    if baseline_health is not None:
        from project_health.application.curated_import import _validate_health_document
        _validate_health_document(baseline_health, summary, rows, "baseline-v1")
        threshold = baseline_health["model"]["trend_threshold"]
        old_alerts = {p["period"] for p in baseline_health["periods"]
                      if p["score_change"] is not None and p["score_change"] <= -threshold}
        comparison["saved_baseline_decline"] = _replay_metrics(origins, old_alerts)
    return {"schema_version": 1, "kind": "activity-alert-proxy-replay", "rule_version": RULE_VERSION,
            "status": "insufficient", "decision": "not_assessed", "calibration_status": "unvalidated",
            "proxy_target": "two_future_months_both_counts_below_half_past3_median",
            **_replay_metrics(origins, alerts), "comparison": comparison, "confidence_interval": None,
            "limitations": ["single_repository_descriptive_replay", "no_live_as_of_snapshot_validation",
                            "proxy_activity_is_not_human_health_reference"]}


def evaluate_alert_research_grid(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Bounded development diagnostics, never select a winning rule on holdout."""
    points = _validated_points(summary, rows)
    origins = _proxy_origins(points)
    variants = []
    for policy in research_alert_grid():
        periods = _evaluate_series(points, policy)
        alerts = {p["period"] for p in periods if p["event_start"] == p["period"]}
        variants.append({"purpose": "research_sensitivity_only_not_validated_rule", "parameters": policy,
                         **_replay_metrics(origins, alerts)})
    return variants
