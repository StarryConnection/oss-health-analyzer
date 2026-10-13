"""baseline-v2 相对评分模型的测试。

覆盖：相对值映射、连续低活跃判定、配置校验、资源适用性三分法、
中位数为 0 的绝对口径回退、响应样本门槛，以及 v1 的向后兼容。
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from project_health.analytics.health import (
    HealthError,
    _load_applicability,
    _low_activity_streak,
    _relative_activity_fields,
    _relative_component_scores,
    _relative_score,
    _validated_relative_scoring,
    load_model_config,
)

LEGAL = {
    "basis": "window_median",
    "midpoint_score": 75,
    "min_duration_samples": 3,
    "low_activity_streak_months": 3,
    "low_activity_ratio": 0.5,
}
RUN_DIR = Path("/check/data/curated/owner__repo/run1")
NOT_USED = {"issues": "not_used", "releases": "absent"}


@pytest.mark.parametrize(
    ("value", "median", "expected"),
    [
        (100, 100, 75.0),   # 中位数 -> 75
        (0, 100, 0.0),      # 零 -> 0
        (50, 100, 37.5),    # 一半 -> 37.5
        (200, 100, 100.0),  # 两倍 -> 100
        (300, 100, 100.0),  # 超过两倍封顶
    ],
)
def test_relative_score_mapping(value: int, median: int, expected: float) -> None:
    assert _relative_score(value, median, 75.0) == expected


@pytest.mark.parametrize(
    ("flags", "index", "months", "expected"),
    [
        ([True, True, True], 2, 3, True),
        ([True, True], 1, 3, False),
        ([True, False, True], 2, 3, False),
        ([True, True, True], 0, 3, False),
    ],
)
def test_low_activity_streak(
    flags: list[bool], index: int, months: int, expected: bool
) -> None:
    assert _low_activity_streak(flags, index, months) is expected


@pytest.mark.parametrize(
    "mutation",
    [
        {"basis": "other"},
        {"midpoint_score": 0},
        {"min_duration_samples": 0},
        {"low_activity_ratio": 2.0},
    ],
)
def test_invalid_relative_scoring_is_rejected(mutation: dict) -> None:
    with pytest.raises(HealthError):
        _validated_relative_scoring({**LEGAL, **mutation}, "test-model")


def test_legal_relative_scoring_is_accepted() -> None:
    result = _validated_relative_scoring(LEGAL, "test-model")
    assert result is not None
    assert result["basis"] == "window_median"
    assert result["midpoint_score"] == 75.0


def test_v1_keeps_absolute_scoring_only() -> None:
    config = load_model_config("baseline-v1")
    assert config.relative_scoring is None
    assert "relative_scoring" not in config.as_output()


def test_v2_declares_relative_scoring() -> None:
    config = load_model_config("baseline-v2")
    assert config.relative_scoring is not None
    assert config.as_output()["relative_scoring"]["midpoint_score"] == 75.0


def _applicability(manifest_text: str) -> dict[str, str]:
    with mock.patch.object(Path, "is_file", return_value=True), mock.patch.object(
        Path, "read_text", return_value=manifest_text
    ):
        return _load_applicability(RUN_DIR, {"repo": "owner/repo"})


@pytest.mark.parametrize(
    ("fetched", "written", "expected"),
    [(0, 0, "absent"), (40, 0, "not_used"), (40, 7, "applicable")],
)
def test_applicability_classification(
    fetched: int, written: int, expected: str
) -> None:
    payload = json.dumps(
        {"resources": {"issues": {"fetched": fetched, "written": written}}}
    )
    assert _applicability(payload)["issues"] == expected


def test_missing_manifest_keeps_everything_applicable() -> None:
    with mock.patch.object(Path, "is_file", return_value=False):
        assert _load_applicability(RUN_DIR, {}) == {}


def test_activity_fields_follow_applicability() -> None:
    config = load_model_config("baseline-v2")
    assert _relative_activity_fields(config, NOT_USED) == (
        "commit_count",
        "pr_opened_count",
    )
    assert _relative_activity_fields(
        config, {"issues": "applicable", "releases": "applicable"}
    ) == (
        "commit_count",
        "pr_opened_count",
        "issue_opened_count",
        "release_count",
    )


def test_zero_median_median_falls_back_to_absolute_cap() -> None:
    """中位数为 0 的字段回退 v1 绝对口径，而不是丢掉整个组件。"""

    config = load_model_config("baseline-v2")
    settings = dict(config.relative_scoring)
    row = {
        "commit_count": 4,
        "pr_opened_count": 6,
        "active_contributor_count": 3,
        "pr_merge_rate": 0.5,
        "pr_merged_median_days": 10.0,
        "pr_merged_duration_sample_count": 10,
        "issue_closed_median_days": None,
        "issue_closed_duration_sample_count": 0,
    }
    medians = {"commit_count": 0.0, "pr_opened_count": 6.0, "active_contributor_count": 3.0}
    components = _relative_component_scores(
        row, ("commit_count", "pr_opened_count"), medians, NOT_USED, config, settings
    )
    # commit 回退绝对口径 4/10 -> 40；PR 正好是中位数 -> 75；平均 57.5
    assert components["activity"] == 57.5


def test_duration_requires_minimum_samples() -> None:
    config = load_model_config("baseline-v2")
    settings = dict(config.relative_scoring)
    row = {
        "commit_count": 4,
        "pr_opened_count": 6,
        "active_contributor_count": 3,
        "pr_merge_rate": 0.5,
        "pr_merged_median_days": 10.0,
        "pr_merged_duration_sample_count": 2,
    }
    medians = {"commit_count": 4.0, "pr_opened_count": 6.0, "active_contributor_count": 3.0}
    components = _relative_component_scores(
        row, ("commit_count", "pr_opened_count"), medians, NOT_USED, config, settings
    )
    assert components["responsiveness"] is None


def test_excluded_issue_duration_is_ignored() -> None:
    """issues 标记为 not_used 时，即使有 issue 时长样本也不计入响应度。"""

    config = load_model_config("baseline-v2")
    settings = dict(config.relative_scoring)
    row = {
        "commit_count": 4,
        "pr_opened_count": 6,
        "active_contributor_count": 3,
        "pr_merge_rate": 0.5,
        "issue_closed_median_days": 1.0,
        "issue_closed_duration_sample_count": 99,
        "pr_merged_median_days": None,
        "pr_merged_duration_sample_count": 0,
    }
    medians = {"commit_count": 4.0, "pr_opened_count": 6.0, "active_contributor_count": 3.0}
    components = _relative_component_scores(
        row, ("commit_count", "pr_opened_count"), medians, NOT_USED, config, settings
    )
    assert components["responsiveness"] is None
