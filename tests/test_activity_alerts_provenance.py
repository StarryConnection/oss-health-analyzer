"""Synthetic v2 identity/coverage integration for independent activity signals."""
from copy import deepcopy

import pytest

from project_health.analytics.activity_alerts import build_activity_alerts
from project_health.platforms import repository_identity
from test_health_candidate import _row, _summary, _v2_source


def platform_run(*, actor_status="complete", pr_status="complete"):
    identity = repository_identity("gitlab", "https://gitlab.com", 123, "fixture/project", "public")
    rows = []
    for month in range(1, 7):
        row = _row(f"2026-{month:02d}", commit_count=100 if month < 4 else 0,
                   active_contributor_count=20 if month < 4 else 0)
        row.update(schema_version=2, repo=identity["path"], repository_id=identity["repository_id"])
        rows.append(row)
    source = _v2_source(rows[0]["period_start"], rows[-1]["period_end"],
                        actor_status=actor_status, pr_status=pr_status)
    summary = _summary(rows, source=source)
    summary.update(schema_version=2, repo=identity["path"], repository_identity=identity)
    return summary, rows


def test_complete_v2_identity_produces_independent_signal():
    summary, rows = platform_run()
    result = build_activity_alerts(summary, rows)
    assert result["repository_identity"] == summary["repository_identity"]
    assert result["periods"][-1]["status"] == "sustained_decline"


def test_incomplete_actor_identity_does_not_turn_observed_counts_into_zero():
    summary, rows = platform_run(actor_status="incomplete")
    result = build_activity_alerts(summary, rows)
    assert all(p["status"] == "unknown" for p in result["periods"])
    assert result["periods"][-1]["values"]["commit_count"] == 0
    assert result["periods"][-1]["reason"] == "actor_identity_incomplete"


def test_partial_pr_resource_blocks_combined_identity_signal():
    summary, rows = platform_run(pr_status="incomplete")
    result = build_activity_alerts(summary, rows)
    assert all(p["status"] == "unknown" for p in result["periods"])
    assert all(p["event_start"] is None for p in result["periods"])


def test_partial_last_month_does_not_rewrite_previous_full_months():
    summary, rows = platform_run()
    before = build_activity_alerts(summary, rows)
    partial = deepcopy(summary)
    partial["source"]["requested_window"]["end_exclusive"] = "2026-06-15T00:00:00Z"
    after = build_activity_alerts(partial, rows)
    assert before["periods"][:5] == after["periods"][:5]
    assert after["periods"][-1]["status"] == "unknown"
    assert after["periods"][-1]["reason"] == "partial_month_window"


def test_cross_repository_metric_tampering_is_an_error():
    summary, rows = platform_run()
    rows[-1]["repository_id"] = "another-repository"
    with pytest.raises(ValueError):
        build_activity_alerts(summary, rows)
