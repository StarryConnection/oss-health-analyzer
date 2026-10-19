"""Only synthetic evidence; diagnostics are not efficacy validation."""
from copy import deepcopy

import pytest

from project_health.analytics.activity_alerts import (
    RULE_VERSION, _POLICY, _evaluate_series, build_activity_alerts,
    evaluate_alert_replay, evaluate_alert_research_grid, _replay_metrics,
    research_alert_grid, select_activity_periods,
)
from test_health_candidate import _row, _summary, _v1_source


def points(values):
    return [{"period": f"2026-{index:02d}", "values": {"commit_count": c, "active_contributor_count": a},
             "basis_signature": "known-basis", "reason": None}
            for index, (c, a) in enumerate(values, 1)]


def series(values):
    return _evaluate_series(points(values), _POLICY)


def full_run(values):
    rows = [_row(p["period"], **p["values"]) for p in points(values)]
    return _summary(rows, source=_v1_source(rows[0]["period_start"], rows[-1]["period_end"])), rows


def test_cold_start_then_watch_then_sustained():
    result = series([(100, 20)] * 3 + [(60, 12), (40, 8), (40, 8)])
    assert [r["status"] for r in result] == ["unknown"] * 3 + ["watch", "watch", "sustained_decline"]
    assert result[-1]["event_start"] == "2026-04"
    assert result[-1]["event_anchor"]["medians"] == {"commit_count": 100, "active_contributor_count": 20}


def test_very_low_first_month_is_not_already_sustained():
    result = series([(100, 20)] * 3 + [(0, 0), (0, 0)])
    assert result[3]["status"] == "watch"
    assert result[3]["severe_streak"] == 1
    assert result[4]["status"] == "sustained_decline"


def test_frozen_anchor_prevents_low_baseline_pseudo_recovery():
    result = series([(100, 20)] * 3 + [(20, 4)] * 6)
    assert all(r["status"] == "sustained_decline" for r in result[4:])
    assert result[-1]["history_basis"]["medians"]["commit_count"] == 20
    assert result[-1]["ratios"]["commit_count"] == 0.2


def test_two_month_recovery_and_hysteresis():
    result = series([(100, 20)] * 3 + [(20, 4), (20, 4), (80, 16), (80, 16)])
    assert result[5]["status"] == "sustained_decline"
    assert result[5]["recovery_streak"] == 1
    assert result[6]["status"] == "recovered"


def test_recovery_streak_resets_on_dip():
    result = series([(100, 20)] * 3 + [(20, 4), (20, 4), (80, 16), (70, 14), (80, 16)])
    assert result[-1]["status"] == "sustained_decline"
    assert result[-1]["recovery_streak"] == 1


@pytest.mark.parametrize("current,status", [((70, 14), "no_signal"), ((69, 13), "watch"), ((0, 20), "no_signal")])
def test_watch_is_strict_and_requires_both_inputs(current, status):
    assert series([(100, 20)] * 3 + [current])[-1]["status"] == status


def test_severe_threshold_equality_does_not_count():
    result = series([(100, 20)] * 3 + [(50, 10), (50, 10)])
    assert result[-1]["status"] == "watch"
    assert result[-1]["severe_streak"] == 0


@pytest.mark.parametrize("baseline", [(0, 0), (4, 10), (10, 2)])
def test_zero_or_small_baseline_is_unknown(baseline):
    row = series([baseline] * 3 + [(0, 0)])[-1]
    assert row["status"] == "unknown"
    assert row["reason"] == "baseline_too_low"
    assert row["ratios"] is None


def test_gap_resets_episode_and_requires_new_history():
    data = points([(100, 20)] * 3 + [(20, 4), (20, 4), (20, 4), (20, 4)])
    del data[4]
    result = _evaluate_series(data, _POLICY)
    assert result[4]["status"] == "unknown"
    assert result[4]["reason"] == "calendar_month_gap"
    assert result[4]["event_start"] is None
    assert result[5]["reason"] == "insufficient_history"


def test_unknown_metric_is_not_zero_or_healthy():
    data = points([(100, 20)] * 3 + [(20, 4)] * 3)
    data[4].update(reason="actor_identity_incomplete", values={"commit_count": 20, "active_contributor_count": None})
    result = _evaluate_series(data, _POLICY)
    assert result[4]["status"] == "unknown"
    assert result[4]["reason"] == "actor_identity_incomplete"
    assert result[4]["values"]["active_contributor_count"] is None
    assert result[5]["reason"] == "insufficient_history"


def test_changed_basis_cannot_continue_or_recover_episode():
    data = points([(100, 20)] * 3 + [(20, 4)] * 2)
    data[-1]["basis_signature"] = "new-commit-time"
    result = _evaluate_series(data, _POLICY)
    assert result[-1]["reason"] == "input_basis_changed"
    assert result[-1]["event_start"] is None


def test_full_validation_and_selection_do_not_mutate_or_use_config(monkeypatch):
    summary, rows = full_run([(100, 20)] * 3 + [(20, 4)] * 2)
    before = deepcopy((summary, rows))
    from project_health.analytics import health
    monkeypatch.setattr(health, "load_model_config", lambda *args, **kwargs: pytest.fail("current config must not be read"))
    result = build_activity_alerts(summary, rows)
    assert (summary, rows) == before
    assert result["rule_version"] == RULE_VERSION
    assert result["calibration_status"] == "unvalidated"
    assert result["periods"][-1]["status"] == "sustained_decline"
    selected = select_activity_periods(result, "2026-05", "2026-05")
    assert selected["periods"] == [result["periods"][-1]]
    assert selected["periods"][0]["event_anchor"]["periods"] == ["2026-01", "2026-02", "2026-03"]
    selected["periods"][0]["event_anchor"]["medians"]["commit_count"] = 1
    assert result["periods"][-1]["event_anchor"]["medians"]["commit_count"] == 100


def test_future_append_does_not_change_saved_monthly_diagnostics():
    summary, rows = full_run([(100, 20)] * 3 + [(20, 4)] * 2)
    prior = build_activity_alerts(summary, rows)
    full_summary, full_rows = full_run([(100, 20)] * 3 + [(20, 4)] * 3 + [(80, 16)] * 2)
    later = build_activity_alerts(full_summary, full_rows)
    assert prior["periods"] == later["periods"][:5]


def test_unknown_source_cannot_produce_signal():
    summary, rows = full_run([(100, 20)] * 3 + [(0, 0)] * 2)
    del summary["source"]
    result = build_activity_alerts(summary, rows)
    assert all(p["status"] == "unknown" for p in result["periods"])
    assert result["periods"][-1]["reason"] == "source_metadata_unavailable"


def test_bad_metrics_and_unsupported_rule_are_errors_not_missing_data():
    summary, rows = full_run([(100, 20)] * 4)
    with pytest.raises(ValueError, match="unsupported"):
        build_activity_alerts(summary, rows, rule_version="activity-alert-v99")
    rows[-1]["commit_count"] = -1
    with pytest.raises(ValueError):
        build_activity_alerts(summary, rows)


def test_research_grid_is_bounded_and_not_product_parameters():
    grid = research_alert_grid()
    assert len(grid) == 6
    grid[0]["watch_ratio"] = 0
    assert research_alert_grid()[0]["watch_ratio"] == 0.6


def test_replay_last_two_months_are_not_negative_targets():
    summary, rows = full_run([(100, 20)] * 3 + [(60, 12), (20, 4), (20, 4)])
    result = evaluate_alert_replay(summary, rows)
    assert result["eligible_origins"] == 1
    assert result["deduplicated_events"] == 1
    assert result["early_hits"] == 1
    assert result["metrics"]["median_lead_months"] == 1
    assert result["status"] == "insufficient"
    assert result["calibration_status"] == "unvalidated"


def test_no_alert_strategy_precision_is_null_not_perfect():
    summary, rows = full_run([(100, 20)] * 6)
    result = evaluate_alert_replay(summary, rows)
    assert result["metrics"]["precision"] is None
    assert result["metrics"]["recall"] is None
    assert result["false_alarms"] == 0


def test_late_collapse_is_not_credited_as_early_warning():
    summary, rows = full_run([(100, 20)] * 3 + [(20, 4)] * 3)
    result = evaluate_alert_replay(summary, rows)
    assert result["late_alerts"] == 1
    assert result["early_hits"] == 0
    assert result["metrics"]["median_lead_months"] is None
    assert result["metrics"]["recall"] == 0  # Already-low events are not dropped.


def test_overlapping_targets_and_duplicate_alerts_are_not_extra_true_positives():
    origins = [
        {"period": "2026-04", "event_start": "2026-05", "end_period": "2026-06", "late": False, "future_low": True},
        {"period": "2026-05", "event_start": "2026-06", "end_period": "2026-07", "late": False, "future_low": True},
        {"period": "2026-06", "event_start": None, "end_period": "2026-08", "late": False, "future_low": False},
    ]
    result = _replay_metrics(origins, {"2026-04", "2026-05", "2026-06"})
    assert result["deduplicated_events"] == 1
    assert result["early_hits"] == 1
    assert result["duplicate_signals"] == 1
    assert result["false_alarms"] == 1
    assert result["metrics"]["precision"] == 0.5


def test_research_grid_does_not_relabel_product_rule_or_auto_select_winner():
    summary, rows = full_run([(100, 20)] * 3 + [(60, 12), (20, 4), (20, 4)])
    result = evaluate_alert_research_grid(summary, rows)
    assert len(result) == 6
    assert all("research_sensitivity" in r["purpose"] for r in result)
    assert all("rule_version" not in r and "decision" not in r for r in result)


def test_private_state_machine_extreme_count_keeps_exact_recovery_semantics():
    result = series([(100, 20)] * 3 + [(0, 0), (0, 0), (10**400, 10**400), (10**400, 10**400)])
    assert result[-1]["status"] == "recovered"
    assert result[-1]["ratio_status"] == "display_overflow_exact_comparison_used"
    assert result[-1]["ratios"] == {"commit_count": None, "active_contributor_count": None}
