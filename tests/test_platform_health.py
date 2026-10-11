"""Null-aware v2 scoring contracts with hand-calculated examples."""

from __future__ import annotations

from project_health.analytics.health import (
    _component_scores,
    _weighted_score,
    load_model_config,
)


def _row() -> dict[str, int | float | None]:
    return {
        "commit_count": 5,
        "issue_opened_count": 5,
        "issue_closed_count": 0,
        "pr_opened_count": 5,
        "pr_closed_count": 2,
        "pr_merged_count": 1,
        "pr_merge_rate": 0.5,
        "active_contributor_count": 2,
        "release_count": 1,
        "issue_closed_duration_sample_count": 1,
        "issue_closed_median_days": 2.0,
        "pr_merged_duration_sample_count": 1,
        "pr_merged_median_days": 10.0,
    }


def test_required_activity_nulls_entire_component_then_renormalizes_weights() -> None:
    config = load_model_config()
    scored = _component_scores(_row(), config)
    assert scored == {
        "activity": 62.5,
        "collaboration": 45.0,
        "responsiveness": 80.0,
    }
    assert _weighted_score(scored, config) == 60.75

    missing_commit = _row()
    missing_commit["commit_count"] = None
    scored = _component_scores(missing_commit, config)
    assert scored["activity"] is None
    # Remaining configured weights .35 and .25 are normalized to .5833/.4167.
    assert _weighted_score(scored, config) == 59.58


def test_unknown_active_identity_nulls_collaboration_even_with_merge_rate() -> None:
    config = load_model_config()
    row = _row()
    row["active_contributor_count"] = None
    scored = _component_scores(row, config)
    assert scored == {
        "activity": 62.5,
        "collaboration": None,
        "responsiveness": 80.0,
    }
    # Activity and responsiveness use weights .40 and .25, normalized to .6154/.3846.
    assert _weighted_score(scored, config) == 69.23


def test_all_missing_components_produce_null_score() -> None:
    config = load_model_config()
    row = _row()
    for field in config.activity_caps:
        row[field] = None
    row["active_contributor_count"] = None
    row["issue_closed_median_days"] = None
    row["pr_merged_median_days"] = None
    scored = _component_scores(row, config)
    assert scored == {
        "activity": None,
        "collaboration": None,
        "responsiveness": None,
    }
    assert _weighted_score(scored, config) is None

