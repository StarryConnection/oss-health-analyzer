from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

import pytest

from project_health.analytics.candidate_health import (
    build_candidate_result,
    explain_candidate_health,
    select_candidate_periods,
    validate_candidate_config,
    validate_candidate_document,
)
from project_health.platforms import repository_identity


DEFAULT_SCORING = {
    "version": 1,
    "curve": "rational-anchor75-v1",
    "min_samples": 3,
    "minimum_weight": 0.6,
    "history_months": 3,
}


@dataclass
class CandidateConfig:
    candidate_scoring: dict[str, Any]

    def as_output(self) -> dict[str, Any]:
        return {
            "name": "candidate-v1",
            "score_range": [0.0, 100.0],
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
            "duration_cap_days": 30.0,
            "level_thresholds": {"healthy": 80.0, "stable": 60.0, "warning": 40.0},
            "trend_threshold": 5.0,
            "candidate_scoring": dict(self.candidate_scoring),
        }


def _v1_source(
    start: str = "2026-01-01T00:00:00Z",
    end: str = "2026-06-01T00:00:00Z",
) -> dict[str, Any]:
    resources = {}
    for name in ("commits", "issues", "pull_requests", "contributors", "releases"):
        resources[name] = {
            "collection": {
                "status": "success",
                "page_count": 1,
                "fetched": 0,
                "written": 0,
                "skipped": 0,
            },
            "processing": {
                "status": "success",
                "input_records": 0,
                "written": 0,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
            },
        }
    return {
        "schema_version": 1,
        "requested_window": {"start": start, "end_exclusive": end},
        "resources": resources,
    }


def _v2_source(
    start: str,
    end: str,
    *,
    actor_status: str = "complete",
    pr_status: str = "complete",
) -> dict[str, Any]:
    resources: dict[str, Any] = {}
    for name in ("commits", "issues", "pull_requests", "contributors", "releases"):
        status = pr_status if name == "pull_requests" else "complete"
        resources[name] = {
            "collection": {
                "status": status,
                "page_count": 1,
                "fetched": 0,
                "written": 0,
                "skipped": 0,
                "end_reached": status == "complete",
                **({"reason": "synthetic partial collection"} if status != "complete" else {}),
            },
            "processing": {
                "status": "success",
                "input_records": 0,
                "written": 0,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
                "filtered": 0,
                "filter_reasons": {},
            },
            "actor_identity": {
                "status": actor_status if name in {"commits", "issues", "pull_requests", "releases"} else "complete",
                "reason": "synthetic identity gap" if actor_status != "complete" and name in {"commits", "issues", "pull_requests", "releases"} else None,
            },
        }
    return {
        "schema_version": 2,
        "requested_window": {"start": start, "end_exclusive": end},
        "resources": resources,
        "commit_time_basis": "authored_with_committer_fallback",
    }


def _row(period: str, **changes: Any) -> dict[str, Any]:
    year, month = (int(part) for part in period.split("-"))
    end_year, end_month = (year + 1, 1) if month == 12 else (year, month + 1)
    row: dict[str, Any] = {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-candidate",
        "period": period,
        "period_start": f"{year:04d}-{month:02d}-01T00:00:00Z",
        "period_end": f"{end_year:04d}-{end_month:02d}-01T00:00:00Z",
        "commit_count": 10,
        "issue_opened_count": 10,
        "issue_closed_count": 0,
        "pr_opened_count": 10,
        "pr_closed_count": 0,
        "pr_merged_count": 0,
        "pr_merge_rate": None,
        "active_contributor_count": 5,
        "release_count": 1,
        "issue_closed_duration_sample_count": 0,
        "issue_closed_median_days": None,
        "pr_merged_duration_sample_count": 0,
        "pr_merged_median_days": None,
    }
    row.update(changes)
    if row["pr_closed_count"]:
        row["pr_merge_rate"] = round(row["pr_merged_count"] / row["pr_closed_count"], 4)
    else:
        row["pr_merge_rate"] = None
    return row


def _summary(rows: list[dict[str, Any]], *, source: dict[str, Any] | None = None) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "schema_version": 1,
        "repo": "example/project",
        "source_run_id": "run-candidate",
        "generated_at": "2026-06-01T00:00:00Z",
        "granularity": "month",
        "period_start": rows[0]["period_start"] if rows else None,
        "period_end": rows[-1]["period_end"] if rows else None,
        "period_count": len(rows),
        "totals": {},
        "snapshot": {"contributor_count": 999, "contribution_total": 9999},
    }
    if source is not None:
        summary["source"] = source
    return summary


def _v2_rows(
    periods: list[str],
    identity: dict[str, str],
    **changes: Any,
) -> list[dict[str, Any]]:
    rows = []
    for period in periods:
        row = _row(period)
        row.update(
            schema_version=2,
            repo=identity["path"],
            source_run_id="run-candidate",
            repository_id=identity["repository_id"],
        )
        row.update(changes)
        if row["pr_closed_count"]:
            row["pr_merge_rate"] = round(row["pr_merged_count"] / row["pr_closed_count"], 4)
        else:
            row["pr_merge_rate"] = None
        rows.append(row)
    return rows


def _v2_summary(
    rows: list[dict[str, Any]],
    source: dict[str, Any],
    identity: dict[str, str],
) -> dict[str, Any]:
    summary = _summary(rows)
    summary.update(schema_version=2, repo=identity["path"], repository_identity=identity, source=source)
    for row in rows:
        row["repo"] = identity["path"]
    return summary


def _config(**overrides: Any) -> CandidateConfig:
    return CandidateConfig({**DEFAULT_SCORING, **overrides})


def test_candidate_config_is_exact_and_enforces_frozen_minimums() -> None:
    assert validate_candidate_config(DEFAULT_SCORING) == DEFAULT_SCORING
    for invalid in (
        {**DEFAULT_SCORING, "extra": True},
        {**DEFAULT_SCORING, "curve": "future-curve"},
        {**DEFAULT_SCORING, "min_samples": 2},
        {**DEFAULT_SCORING, "minimum_weight": 0.59},
        {**DEFAULT_SCORING, "minimum_weight": float("nan")},
        {**DEFAULT_SCORING, "minimum_weight": 10**1000},
        {**DEFAULT_SCORING, "history_months": 4},
    ):
        with pytest.raises(ValueError):
            validate_candidate_config(invalid)


def test_rational_anchor_curve_is_hand_calculable_monotone_and_distinguishes_10_from_100() -> None:
    rows = [
        _row("2026-01", commit_count=0),
        _row("2026-02", commit_count=10),
        _row("2026-03", commit_count=100),
    ]
    result = build_candidate_result(_summary(rows, source=_v1_source()), rows, _config())
    scores = [
        period["evidence"]["subitems"]["commit_count"]["score"]
        for period in result["periods"]
    ]
    assert scores == [0.0, 75.0, 96.77]
    assert scores[0] < scores[1] < scores[2] <= 100
    assert result["periods"][1]["components"]["activity"] == 75.0
    assert result["periods"][1]["score"] == 75.0
    assert result["candidate"]["status"] == "candidate"
    assert result["candidate"]["calibration_status"] == "unvalidated"
    validate_candidate_document(result, _summary(rows, source=_v1_source()), rows)


def test_activity_requires_all_four_complete_count_items_and_known_source() -> None:
    identity = repository_identity("github", "https://github.com", "42", "example/project")
    rows = _v2_rows(["2026-01"], identity, release_count=None)
    summary = _v2_summary(
        rows,
        _v2_source("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"),
        identity,
    )
    result = build_candidate_result(summary, rows, _config())
    period = result["periods"][0]
    assert period["components"]["activity"] is None
    assert period["score"] is None
    assert period["evidence"]["subitems"]["release_count"]["reason"] == "metric_missing"

    unknown_summary = _summary([_row("2026-01")])
    unknown = build_candidate_result(unknown_summary, [_row("2026-01")], _config())
    assert unknown["periods"][0]["score"] is None
    assert unknown["periods"][0]["evidence"]["total_score_limitation"] == "source_metadata_unavailable"
    assert unknown["periods"][0]["evidence"]["subitems"]["commit_count"]["score"] == 75.0
    assert unknown["periods"][0]["evidence"]["subitems"]["commit_count"]["available"] is False


def test_complete_empty_month_stays_zero_and_minimum_weight_is_inclusive() -> None:
    empty = _row(
        "2026-01",
        commit_count=0,
        issue_opened_count=0,
        pr_opened_count=0,
        release_count=0,
        active_contributor_count=0,
    )
    result = build_candidate_result(_summary([empty], source=_v1_source()), [empty], _config())
    assert result["periods"][0]["score"] == 0.0
    assert result["periods"][0]["level"] == "risk"

    full = _row("2026-01")
    summary = _summary([full], source=_v1_source())
    at_boundary = build_candidate_result(summary, [full], _config(minimum_weight=0.75))
    above_boundary = build_candidate_result(summary, [full], _config(minimum_weight=0.75001))
    assert at_boundary["periods"][0]["evidence"]["available_weight"] == pytest.approx(0.75)
    assert at_boundary["periods"][0]["score"] == 75.0
    assert above_boundary["periods"][0]["score"] is None


def test_pr_and_duration_sample_gates_are_three_and_activity_is_mandatory() -> None:
    row_two = _row(
        "2026-01",
        pr_closed_count=2,
        pr_merged_count=1,
        issue_closed_duration_sample_count=2,
        issue_closed_median_days=5.0,
        pr_merged_duration_sample_count=0,
    )
    row_three = _row(
        "2026-01",
        pr_closed_count=3,
        pr_merged_count=2,
        issue_closed_duration_sample_count=3,
        issue_closed_median_days=5.0,
        pr_merged_duration_sample_count=0,
    )
    summary_two = _summary([row_two], source=_v1_source())
    summary_three = _summary([row_three], source=_v1_source())
    result_two = build_candidate_result(summary_two, [row_two], _config())["periods"][0]
    result_three = build_candidate_result(summary_three, [row_three], _config())["periods"][0]
    assert result_two["evidence"]["subitems"]["pr_merge_rate"]["reason"] == "insufficient_samples"
    assert result_two["evidence"]["subitems"]["issue_closed_median_days"]["available"] is False
    assert result_three["evidence"]["subitems"]["pr_merge_rate"]["available"] is True
    assert result_three["evidence"]["subitems"]["issue_closed_median_days"]["available"] is True

    identity = repository_identity("github", "https://github.com", "42", "example/project")
    only_activity = _v2_rows(["2026-01"], identity, active_contributor_count=None)[0]
    only_activity_summary = _v2_summary(
        [only_activity],
        _v2_source("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"),
        identity,
    )
    activity_only_result = build_candidate_result(
        only_activity_summary, [only_activity], _config()
    )["periods"][0]
    assert activity_only_result["evidence"]["available_weight"] == pytest.approx(0.4)
    assert activity_only_result["score"] is None
    response_without_activity = _v2_rows(
        ["2026-01"], identity, commit_count=None,
        issue_closed_duration_sample_count=3, issue_closed_median_days=1.0,
    )[0]
    response_summary = _v2_summary(
        [response_without_activity],
        _v2_source("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"),
        identity,
    )
    response_only_result = build_candidate_result(
        response_summary, [response_without_activity], _config()
    )["periods"][0]
    assert response_only_result["components"]["responsiveness"] == 96.67
    assert response_only_result["score"] is None
    assert response_only_result["evidence"]["total_score_limitation"] == "activity_component_unavailable"


def test_schema2_identity_quality_gates_monthly_active_count_without_erasing_count_scores() -> None:
    identity = repository_identity("github", "https://github.com", "42", "example/project")
    rows = _v2_rows(["2026-01"], identity, active_contributor_count=0)
    summary = _v2_summary(
        rows,
        _v2_source("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z", actor_status="incomplete"),
        identity,
    )
    result = build_candidate_result(summary, rows, _config())
    period = result["periods"][0]
    assert period["components"]["activity"] == 75.0
    assert period["components"]["collaboration"] is None
    assert period["evidence"]["subitems"]["active_contributor_count"]["reason"] == "actor_identity_incomplete"
    assert period["score"] is None
    assert result["repository_identity"] == identity
    assert result["source"] == summary["source"]
    assert "raw" not in result


def test_history_basis_uses_exact_prior_three_months_and_is_future_invariant() -> None:
    rows = [
        _row("2026-01"),
        _row("2026-02", commit_count=20),
        _row("2026-03", commit_count=30),
        _row("2026-04", commit_count=100),
    ]
    summary = _summary(rows, source=_v1_source())
    initial = build_candidate_result(summary, rows, _config())
    history = initial["periods"][3]["evidence"]["history_basis"]
    assert history["periods"] == ["2026-01", "2026-02", "2026-03"]
    assert history["activity_scores"] == [75.0, 77.68, 78.75]
    assert history["median"] == 77.68
    assert history["difference"] == 2.76
    assert initial["periods"][0]["evidence"]["history_basis"]["reason"] == "insufficient_history"
    assert all(item["available"] for item in explain_candidate_health(rows, initial)["periods"])

    zero_rows = [
        _row("2026-01", commit_count=0, issue_opened_count=0, pr_opened_count=0, release_count=0, active_contributor_count=0),
        _row("2026-02", commit_count=0, issue_opened_count=0, pr_opened_count=0, release_count=0, active_contributor_count=0),
        _row("2026-03", commit_count=0, issue_opened_count=0, pr_opened_count=0, release_count=0, active_contributor_count=0),
        _row("2026-04", commit_count=0, issue_opened_count=0, pr_opened_count=0, release_count=0, active_contributor_count=0),
    ]
    zero_result = build_candidate_result(
        _summary(zero_rows, source=_v1_source()), zero_rows, _config()
    )
    zero_history = zero_result["periods"][3]["evidence"]["history_basis"]
    assert zero_history["median"] == 0.0
    assert zero_history["difference"] == 0.0
    assert "ratio" not in zero_history

    future_rows = [*rows, _row("2026-05", commit_count=999)]
    future = build_candidate_result(_summary(future_rows, source=_v1_source()), future_rows, _config())
    for before, after in zip(initial["periods"], future["periods"]):
        assert before == after


def test_document_rebuild_rejects_tampering_unknown_fields_and_bad_signature_but_checks_timestamp_only() -> None:
    rows = [_row("2026-01")]
    summary = _summary(rows, source=_v1_source())
    document = build_candidate_result(summary, rows, _config())
    validate_candidate_document(document, summary, rows)

    changed_timestamp = deepcopy(document)
    changed_timestamp["generated_at"] = "2001-01-01T00:00:00Z"
    validate_candidate_document(changed_timestamp, summary, rows)

    for mutation in (
        lambda value: value["periods"][0].update(score=77.0),
        lambda value: value["periods"][0].update(unapproved=True),
        lambda value: value["periods"][0]["evidence"].update(unapproved=True),
        lambda value: value["candidate"].update(parameter_signature="0" * 64),
        lambda value: value["model"]["candidate_scoring"].update(min_samples=4),
    ):
        changed = deepcopy(document)
        mutation(changed)
        with pytest.raises(ValueError):
            validate_candidate_document(changed, summary, rows)

    bad_time = deepcopy(document)
    bad_time["generated_at"] = "not-a-time"
    with pytest.raises(ValueError):
        validate_candidate_document(bad_time, summary, rows)


def test_period_filter_preserves_month_score_evidence_and_noncomparable_edge() -> None:
    rows = [
        _row("2026-01", pr_closed_count=2, pr_merged_count=1),
        _row("2026-02", pr_closed_count=3, pr_merged_count=1),
        _row("2026-03", pr_closed_count=3, pr_merged_count=2),
    ]
    summary = _summary(rows, source=_v1_source())
    document = build_candidate_result(summary, rows, _config())
    assert document["periods"][1]["trend"] == "unknown"
    assert document["periods"][1]["score_change"] is None
    selected = select_candidate_periods(document, "2026-02", "2026-03")
    assert selected["periods"] == document["periods"][1:]
    assert selected["periods"][0]["trend"] == "unknown"
    assert selected["periods"][0]["score_change"] is None
    assert selected["periods"][0]["evidence"] == document["periods"][1]["evidence"]


def test_candidate_explanation_uses_embedded_configuration_and_revalidates_metric_evidence() -> None:
    rows = [_row("2026-01", issue_closed_duration_sample_count=3, issue_closed_median_days=5.0)]
    summary = _summary(rows, source=_v1_source())
    document = build_candidate_result(summary, rows, _config())
    explanation = explain_candidate_health(rows, document)
    assert explanation["version"] == 1
    assert explanation["model_id"] == "candidate-v1"
    assert explanation["configuration_source"] == "embedded"
    assert explanation["provisional"] is True
    assert explanation["periods"][0]["available"] is True
    assert explanation["periods"][0]["score"] == document["periods"][0]["score"]
    assert explanation["periods"][0]["contribution_sum"] is not None

    changed_rows = [dict(rows[0], commit_count=100)]
    with pytest.raises(ValueError, match="full metrics history"):
        explain_candidate_health(changed_rows, document)
    assert any(
        "在采集的创建时间范围" in limitation and "按关闭／合并月归属" in limitation
        for limitation in explanation["limitations"]
    )


def _history_and_trend_rows() -> list[dict[str, Any]]:
    baseline = _row("2026-01")
    rising = _row(
        "2026-02",
        commit_count=100,
        issue_opened_count=100,
        pr_opened_count=100,
        release_count=10,
        active_contributor_count=10,
    )
    march = _row("2026-03", commit_count=20, issue_opened_count=20)
    april = _row("2026-04", commit_count=30, issue_opened_count=30)
    return [baseline, rising, march, april]


@pytest.mark.parametrize("mutation", ["history_basis", "trend", "score_change", "drivers"])
def test_period_history_and_trend_tampering_is_rejected_by_selection_and_explanation(mutation: str) -> None:
    rows = _history_and_trend_rows()
    summary = _summary(rows, source=_v1_source())
    document = build_candidate_result(summary, rows, _config())
    assert document["periods"][1]["drivers"]
    corrupted = deepcopy(document)
    if mutation == "history_basis":
        corrupted["periods"][3]["evidence"]["history_basis"]["activity_scores"][0] += 1
    elif mutation == "trend":
        corrupted["periods"][1]["trend"] = "unknown"
    elif mutation == "score_change":
        corrupted["periods"][1]["score_change"] += 1
    else:
        corrupted["periods"][1]["drivers"][0]["change"] += 1
    with pytest.raises(ValueError):
        select_candidate_periods(corrupted, "2026-02", "2026-04")
    with pytest.raises(ValueError):
        explain_candidate_health(rows, corrupted)


def test_filter_then_explain_and_repeat_filter_preserve_full_run_history() -> None:
    rows = [*_history_and_trend_rows(), _row("2026-05", commit_count=50)]
    document = build_candidate_result(_summary(rows, source=_v1_source()), rows, _config())
    first_view = select_candidate_periods(document, "2026-02", "2026-04")
    explanation = explain_candidate_health(rows, first_view)
    assert all(period["available"] for period in explanation["periods"])
    assert explanation["periods"][0]["change"]["previous_period"] == "2026-01"
    assert first_view["periods"][2]["evidence"]["history_basis"]["periods"] == [
        "2026-01", "2026-02", "2026-03"
    ]

    repeated_view = select_candidate_periods(first_view, "2026-03", "2026-04")
    direct_view = select_candidate_periods(document, "2026-03", "2026-04")
    assert repeated_view == direct_view
    assert all(
        period["available"]
        for period in explain_candidate_health(rows, repeated_view)["periods"]
    )


@pytest.mark.parametrize("source_kind", ["unknown", "incomplete"])
def test_unavailable_multimonth_history_is_valid_and_never_becomes_a_score(source_kind):
    periods = [f"2026-{month:02d}" for month in range(1, 6)]
    if source_kind == "unknown":
        rows = [_row(period) for period in periods]
        summary = _summary(rows)
    else:
        identity = repository_identity("github", "https://github.com", "42", "example/project")
        rows = _v2_rows(periods, identity)
        source = _v2_source("2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z", pr_status="incomplete")
        summary = _v2_summary(rows, source, identity)
    document = build_candidate_result(summary, rows, _config())
    assert document["periods"][3]["evidence"]["history_basis"]["reason"] == "activity_unavailable"
    validate_candidate_document(document, summary, rows)
    selected = select_candidate_periods(document, "2026-04", "2026-05")
    repeated = select_candidate_periods(selected, "2026-05", "2026-05")
    assert all(period["score"] is None for period in repeated["periods"])
    assert explain_candidate_health(rows, repeated)["periods"][0]["available"] is True


def test_schema2_incomplete_activity_collection_keeps_known_counts_as_diagnostics_only() -> None:
    identity = repository_identity("github", "https://github.com", "42", "example/project")
    rows = _v2_rows(["2026-01"], identity)
    source = _v2_source(
        "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z", pr_status="incomplete"
    )
    result = build_candidate_result(_v2_summary(rows, source, identity), rows, _config())
    period = result["periods"][0]
    assert period["evidence"]["subitems"]["commit_count"]["score"] == 75.0
    assert period["components"]["activity"] is None
    assert period["score"] is None
    assert period["evidence"]["subitems"]["pr_opened_count"]["reason"] == "collection_incomplete"


def test_page_resume_resource_reason_and_precedence():
    from project_health.analytics.candidate_health import _resource_month_fact
    source = _v1_source()
    source["resource_provenance"] = {"resources": {"commits": {"source": "page_resumed"}}}
    summary = {"source": source}
    assert _resource_month_fact(summary, "2026-01", "commits")["reason"] == "pagination_drift_unknown"
    assert _resource_month_fact(summary, "2026-01", "issues")["reason"] is None
    source["resources"]["commits"]["processing"]["invalid"] = 1
    assert _resource_month_fact(summary, "2026-01", "commits")["reason"] == "invalid_records_excluded"
    assert _resource_month_fact(summary, "2025-12", "commits")["reason"] == "outside_requested_window"
