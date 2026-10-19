"""Regression repros from the independent M2 read-only review."""
from copy import deepcopy

import pytest

from project_health.analytics.activity_alerts import (
    _EVIDENCE_MODEL, _replay_metrics, build_activity_alerts, evaluate_alert_replay,
)
from project_health.analytics.health import HealthModelConfig, _build_result
from test_activity_alerts import full_run


def test_transient_collapse_is_a_false_alarm_not_a_late_discovery():
    summary, rows = full_run([(100, 20)] * 3 + [(20, 4), (100, 20), (100, 20)])
    result = evaluate_alert_replay(summary, rows)
    assert result["deduplicated_events"] == 0
    assert result["late_alerts"] == 0
    assert result["false_alarms"] == 1
    assert result["metrics"]["precision"] == 0
    assert result["metrics"]["false_alerts_per_repo_year"] == 12


def test_negative_outcome_windows_cannot_overlap_positive_outcomes():
    origins = [
        {"period": "2026-04", "event_start": "2026-05", "end_period": "2026-06", "late": False, "future_low": True},
        {"period": "2026-05", "event_start": None, "end_period": "2026-07", "late": False, "future_low": False},
        {"period": "2026-06", "event_start": None, "end_period": "2026-08", "late": False, "future_low": False},
    ]
    result = _replay_metrics(origins, set())
    assert result["deduplicated_events"] == 1
    assert result["nonoverlap_negative_windows"] == 1  # July/August only.


def test_negative_windows_use_future_interval_not_input_origin():
    origins = [{"period": period, "event_start": None, "end_period": end, "late": False, "future_low": False}
               for period, end in (("2026-04", "2026-06"), ("2026-06", "2026-08"))]
    assert _replay_metrics(origins, set())["nonoverlap_negative_windows"] == 2


def test_repeated_late_signals_share_one_event_denominator():
    origins = [
        {"period": "2026-04", "event_start": "2026-04", "end_period": "2026-06", "late": True, "future_low": True},
        {"period": "2026-05", "event_start": "2026-05", "end_period": "2026-07", "late": True, "future_low": True},
    ]
    result = _replay_metrics(origins, {"2026-04", "2026-05"})
    assert result["late_alerts"] == 1
    assert result["duplicate_signals"] == 1
    assert result["early_hits"] == 0
    assert result["metrics"]["precision"] == 0


def test_explicit_null_source_remains_unknown():
    summary, rows = full_run([(100, 20)] * 3 + [(0, 0)] * 2)
    summary["source"] = None
    result = build_activity_alerts(summary, rows)
    assert all(p["status"] == "unknown" for p in result["periods"])
    assert result["periods"][-1]["reason"] == "source_metadata_unavailable"


def test_baseline_comparison_uses_embedded_threshold_not_current_config(monkeypatch):
    summary, rows = full_run([(100, 20)] * 3 + [(20, 4), (100, 20), (100, 20)])
    parameters = deepcopy(_EVIDENCE_MODEL)
    del parameters["candidate_scoring"]
    parameters["trend_threshold"] = 99
    saved = _build_result(summary, rows, HealthModelConfig.from_mapping("baseline-v1", parameters))
    from project_health.analytics import health
    monkeypatch.setattr(health, "load_model_config", lambda *args, **kwargs: pytest.fail("must not load current model"))
    strict = evaluate_alert_replay(summary, rows, baseline_health=saved)
    assert strict["comparison"]["saved_baseline_decline"]["metrics"]["precision"] is None
    parameters["trend_threshold"] = 1
    different_saved = _build_result(summary, rows, HealthModelConfig.from_mapping("baseline-v1", parameters))
    sensitive = evaluate_alert_replay(summary, rows, baseline_health=different_saved)
    assert sensitive["comparison"]["saved_baseline_decline"]["false_alarms"] == 1


def test_saved_baseline_wrong_run_is_not_accepted_as_comparison():
    summary, rows = full_run([(100, 20)] * 6)
    parameters = deepcopy(_EVIDENCE_MODEL)
    del parameters["candidate_scoring"]
    saved = _build_result(summary, rows, HealthModelConfig.from_mapping("baseline-v1", parameters))
    saved["source_run_id"] = "another-run"
    with pytest.raises(ValueError):
        evaluate_alert_replay(summary, rows, baseline_health=saved)
