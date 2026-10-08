from __future__ import annotations

from copy import deepcopy
from typing import Any

from project_health.analytics.health_explanation import explain_health


def _model() -> dict[str, Any]:
    return {
        "name": "baseline-v1",
        "score_range": [0, 100],
        "component_weights": {
            "activity": 0.4,
            "collaboration": 0.35,
            "responsiveness": 0.25,
        },
        "activity_caps": {
            "commit_count": 10,
            "issue_opened_count": 10,
            "pr_opened_count": 10,
            "release_count": 1,
        },
        "active_contributor_cap": 5,
        "duration_cap_days": 20,
        "level_thresholds": {"healthy": 80, "stable": 60, "warning": 40},
        "trend_threshold": 5,
    }


def _row(period: str, **values: Any) -> dict[str, Any]:
    row = {
        "period": period,
        "commit_count": 0,
        "issue_opened_count": 0,
        "pr_opened_count": 0,
        "release_count": 0,
        "active_contributor_count": 0,
        "pr_merge_rate": None,
        "pr_closed_count": 0,
        "issue_closed_median_days": None,
        "issue_closed_duration_sample_count": 0,
        "pr_merged_median_days": None,
        "pr_merged_duration_sample_count": 0,
    }
    row.update(values)
    return row


def _period(
    period: str,
    score: float | None,
    activity: float | None,
    collaboration: float | None,
    responsiveness: float | None,
) -> dict[str, Any]:
    return {
        "period": period,
        "score": score,
        "components": {
            "activity": activity,
            "collaboration": collaboration,
            "responsiveness": responsiveness,
        },
    }


def _document(*periods: dict[str, Any]) -> dict[str, Any]:
    return {"model": _model(), "periods": list(periods)}


def test_explains_embedded_parameters_contributions_and_reallocation() -> None:
    rows = [
        _row(
            "2026-01",
            commit_count=10,
            issue_opened_count=5,
            pr_opened_count=5,
            release_count=1,
            active_contributor_count=3,
            pr_merge_rate=0.5,
            pr_closed_count=2,
        ),
        _row(
            "2026-02",
            active_contributor_count=5,
            issue_closed_median_days=10.0,
            issue_closed_duration_sample_count=1,
            pr_merged_median_days=10.0,
            pr_merged_duration_sample_count=1,
        ),
    ]
    document = _document(
        _period("2026-01", 65.67, 75.0, 55.0, None),
        _period("2026-02", 47.5, 0.0, 100.0, 50.0),
    )
    document["provisional"] = True

    result = explain_health(rows, document)

    assert result["version"] == 1
    assert result["model_id"] == "baseline-v1"
    assert result["configuration_source"] == "embedded"
    assert result["provisional"] is True
    assert [item["key"] for item in result["non_scoring_metrics"]] == [
        "issue_closed_count",
        "pr_closed_count",
        "pr_merged_count",
        "issue_closed_duration_sample_count",
        "pr_merged_duration_sample_count",
    ]
    first, second = result["periods"]
    assert first["available"] is True
    assert first["score"] == 65.67
    assert first["contribution_sum"] == 65.666667
    assert first["rounding_difference"] == 0.003333
    assert first["change"]["previous_period"] is None
    assert first["components"][0]["effective_weight"] == 0.533333
    assert first["components"][1]["effective_weight"] == 0.466667
    commit = next(item for item in first["inputs"] if item["key"] == "commit_count")
    issue_duration = next(
        item for item in first["inputs"] if item["key"] == "issue_closed_median_days"
    )
    assert commit["unit"] == "次/月"
    assert commit["cap"] == 10
    assert commit["score"] == 100.0
    assert issue_duration["cap"] == 20
    assert issue_duration["available"] is False
    assert second["available"] is True
    assert second["score"] == 47.5
    assert second["change"]["previous_period"] == "2026-01"
    assert second["change"]["score_delta"] == -18.17
    assert second["change"]["rounding_delta"] == -0.003333
    assert second["change"]["weight_redistributed"] is True
    component_changes = {item["key"]: item for item in second["change"]["components"]}
    assert component_changes["activity"]["delta"] == -40.0
    assert component_changes["collaboration"]["delta"] == 9.333333
    assert component_changes["responsiveness"]["delta"] == 12.5
    explained_delta = sum(
        item["delta"] or 0 for item in second["change"]["components"]
    ) + second["change"]["rounding_delta"]
    assert abs(explained_delta - second["change"]["score_delta"]) <= 1e-6
    assert any("校准可信度" in item for item in result["limitations"])


def test_zero_is_available_while_null_duration_is_not() -> None:
    row = _row("2026-03")
    document = _document(_period("2026-03", 0.0, 0.0, 0.0, None))

    result = explain_health([row], document)["periods"][0]

    assert result["available"] is True
    assert result["score"] == 0.0
    commit = next(item for item in result["inputs"] if item["key"] == "commit_count")
    duration = next(
        item for item in result["inputs"] if item["key"] == "pr_merged_median_days"
    )
    assert commit["value"] == 0
    assert commit["score"] == 0.0
    assert commit["available"] is True
    assert duration["value"] is None
    assert duration["score"] is None
    assert duration["available"] is False


def test_duration_score_reverses_days_and_floors_at_cap() -> None:
    row = _row(
        "2026-04",
        issue_closed_median_days=30.0,
        issue_closed_duration_sample_count=1,
        pr_merged_median_days=40.0,
        pr_merged_duration_sample_count=1,
    )
    document = _document(_period("2026-04", 0.0, 0.0, 0.0, 0.0))

    result = explain_health([row], document)["periods"][0]

    assert result["available"] is True
    assert all(
        item["score"] == 0.0 and item["cap"] == 20
        for item in result["inputs"]
        if item["key"] in {"issue_closed_median_days", "pr_merged_median_days"}
    )


def test_missing_model_parameters_and_mismatched_scores_keep_stored_score() -> None:
    row = _row("2026-01", commit_count=10, issue_opened_count=5, pr_opened_count=5,
               release_count=1, active_contributor_count=3, pr_merge_rate=0.5)
    source = _document(_period("2026-01", 65.67, 75.0, 55.0, None))

    missing_parameters = deepcopy(source)
    del missing_parameters["model"]["duration_cap_days"]
    unavailable = explain_health([row], missing_parameters)["periods"][0]
    assert unavailable["available"] is False
    assert unavailable["reason"] == "embedded_model_unavailable"
    assert unavailable["score"] == 65.67
    assert unavailable["contribution_sum"] is None
    assert missing_parameters.get("provisional") is None

    mismatched = deepcopy(source)
    mismatched["periods"][0]["score"] = 66.0
    mismatch_result = explain_health([row], mismatched)["periods"][0]
    assert mismatch_result["available"] is False
    assert mismatch_result["reason"] == "stored_score_mismatch"
    assert mismatch_result["score"] == 66.0
    assert mismatch_result["rounding_difference"] is None


def test_unrepresentable_metric_and_model_values_fail_closed() -> None:
    row = _row("2026-01", commit_count=10**1000)
    document = _document(_period("2026-01", 65.67, 75.0, 55.0, None))

    metric_result = explain_health([row], document)["periods"][0]
    assert metric_result["available"] is False
    assert metric_result["reason"] == "metrics_invalid"
    assert metric_result["score"] == 65.67

    huge_configuration = deepcopy(document)
    huge_configuration["model"]["duration_cap_days"] = 10**1000
    configuration_result = explain_health(
        [_row("2026-01")], huge_configuration
    )["periods"][0]
    assert configuration_result["available"] is False
    assert configuration_result["reason"] == "embedded_model_unavailable"
    assert configuration_result["score"] == 65.67

    huge_activity_cap = deepcopy(document)
    huge_activity_cap["model"]["activity_caps"]["commit_count"] = 10**1000
    cap_result = explain_health([_row("2026-01")], huge_activity_cap)["periods"][0]
    assert cap_result["available"] is False
    assert cap_result["reason"] == "embedded_model_unavailable"
    assert cap_result["score"] == 65.67


def test_only_selected_periods_participate_in_monthly_change() -> None:
    rows = [
        _row("2026-01", commit_count=10, issue_opened_count=5, pr_opened_count=5,
             release_count=1, active_contributor_count=3, pr_merge_rate=0.5),
        _row("2026-02", commit_count=1, pr_opened_count=1, active_contributor_count=1),
    ]
    document = _document(_period("2026-02", 12.0, 5.0, 20.0, None))

    result = explain_health(rows, document)["periods"][0]

    assert result["available"] is True
    assert result["change"]["previous_period"] is None
    assert result["change"]["score_delta"] is None
    assert result["change"]["components"] == []


def test_missing_and_duplicate_metrics_are_unavailable_without_replacing_score() -> None:
    document = _document(_period("2026-01", 12.0, 5.0, 20.0, None))

    missing = explain_health([], document)["periods"][0]
    duplicate = explain_health([_row("2026-01"), _row("2026-01")], document)["periods"][0]

    assert missing["available"] is False
    assert missing["reason"] == "metrics_missing"
    assert missing["score"] == 12.0
    assert duplicate["available"] is False
    assert duplicate["reason"] == "metrics_period_ambiguous"
    assert duplicate["score"] == 12.0
