"""Synthetic tests for the fixed model-quality research scorer."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from project_health.analytics.candidate_health import (
    CandidateHealthError,
    build_candidate_result,
)
from project_health.analytics.health import HealthModelConfig
from project_health.analytics.research_health import (
    REFERENCE_MULTIPLIERS,
    WEIGHT_SETS,
    research_variants,
    score_research_variants,
)
from test_platform_validation import _create_curated_run


def _candidate_config() -> HealthModelConfig:
    return HealthModelConfig.from_mapping(
        "candidate-v1",
        {
            "component_weights": {
                "activity": 0.40,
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
            "duration_cap_days": 30,
            "level_thresholds": {"healthy": 80, "stable": 60, "warning": 40},
            "trend_threshold": 5,
            "candidate_scoring": {
                "version": 1,
                "curve": "rational-anchor75-v1",
                "min_samples": 3,
                "minimum_weight": 0.6,
                "history_months": 3,
            },
        },
    )


def test_grid_is_exactly_three_weight_sets_by_three_half_up_reference_multipliers() -> None:
    variants = research_variants()
    assert len(variants) == 9
    assert tuple(REFERENCE_MULTIPLIERS) == (0.5, 1.0, 2.0)
    assert tuple(WEIGHT_SETS) == (
        {"activity": 0.40, "collaboration": 0.35, "responsiveness": 0.25},
        {"activity": 0.50, "collaboration": 0.30, "responsiveness": 0.20},
        {"activity": 0.35, "collaboration": 0.45, "responsiveness": 0.20},
    )
    half = next(item for item in variants if item["variant_id"] == "research-w1-r0p5")
    assert half["reference_counts"] == {
        "commit_count": 5,
        "issue_opened_count": 5,
        "pr_opened_count": 5,
        "release_count": 1,
        "active_contributor_count": 3,
    }
    doubled = next(item for item in variants if item["variant_id"] == "research-w1-r2p0")
    assert doubled["reference_counts"] == {
        "commit_count": 20,
        "issue_opened_count": 20,
        "pr_opened_count": 20,
        "release_count": 2,
        "active_contributor_count": 10,
    }
    assert all(item["minimum_samples"] == 3 for item in variants)
    assert all(item["minimum_available_weight"] == 0.60 for item in variants)
    assert all(item["duration_cap_days"] == 30 for item in variants)
    assert all(item["level_thresholds"] == {"healthy": 80, "stable": 60, "warning": 40} for item in variants)


def test_research_rescores_strict_candidate_evidence_without_mutating_v1(tmp_path: Path) -> None:
    curated, summary = _create_curated_run(
        tmp_path / "candidate-source", commit_count=4, run_id="research-source"
    )
    rows = [
        json.loads(line)
        for line in (curated / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    candidate = build_candidate_result(summary, rows, _candidate_config())
    before = deepcopy(candidate)

    scores = score_research_variants(candidate, summary, rows)

    assert len(scores) == 9
    assert candidate == before
    half = scores["research-w1-r0p5"]["2024-01"]
    doubled = scores["research-w1-r2p0"]["2024-01"]
    assert half["components"]["activity"] > doubled["components"]["activity"]
    assert half["reference_counts"]["active_contributor_count"] == 3
    assert doubled["reference_counts"]["active_contributor_count"] == 10
    assert half["component_availability"] == doubled["component_availability"]
    assert half["subitem_availability"] == doubled["subitem_availability"]
    assert scores["research-w1-r1p0"]["2024-01"]["weights"] == {
        "activity": 0.40,
        "collaboration": 0.35,
        "responsiveness": 0.25,
    }


def test_research_refuses_tampered_candidate_evidence(tmp_path: Path) -> None:
    curated, summary = _create_curated_run(
        tmp_path / "candidate-source", commit_count=3, run_id="tampered-source"
    )
    rows = [
        json.loads(line)
        for line in (curated / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    candidate = build_candidate_result(summary, rows, _candidate_config())
    tampered = deepcopy(candidate)
    tampered["periods"][0]["evidence"]["subitems"]["commit_count"]["value"] += 1

    with pytest.raises(CandidateHealthError):
        score_research_variants(tampered, summary, rows)
