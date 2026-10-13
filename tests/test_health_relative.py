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
    _build_result,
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
    "low_activity_absolute_floor": 5,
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


def _month(period: str, commit: int = 1, pr: int = 1, issue: int = 1) -> dict:
    """构造一个最小的月度指标行。"""

    return {
        "period": period,
        "period_start": f"{period}-01T00:00:00Z",
        "period_end": f"{period}-01T00:00:00Z",
        "commit_count": commit,
        "issue_opened_count": issue,
        "issue_closed_count": 0,
        "pr_opened_count": pr,
        "pr_closed_count": pr,
        "pr_merged_count": pr,
        "active_contributor_count": 1,
        "release_count": 0,
        "issue_closed_duration_sample_count": 0,
        "pr_merged_duration_sample_count": 10,
        "pr_merge_rate": 1.0,
        "issue_closed_median_days": None,
        "pr_merged_median_days": 1.0,
    }


def _summary(months: int) -> dict:
    return {
        "schema_version": 1,
        "repo": "owner/repo",
        "source_run_id": "run-1",
        "period_start": "2025-01-01T00:00:00Z",
        "period_end": f"2025-{months + 1:02d}-01T00:00:00Z",
    }


def test_absolute_floor_caps_chronically_low_project() -> None:
    """长期低迷的项目：自身中位数很低，绝对下限仍然要拦住。"""

    rows = [_month(f"2025-{month:02d}") for month in range(1, 7)]
    result = _build_result(_summary(6), rows, load_model_config("baseline-v2"))

    # 每月活跃量 3：相对线只有 1.5，必须靠绝对下限 5 才拦得住
    assert result["relative_basis"]["low_activity_line"] == 5.0
    assert result["relative_basis"]["low_activity_absolute_floor"] == 5.0

    capped = [p for p in result["periods"] if p.get("low_activity_capped")]
    assert len(capped) == 4                       # 从第 3 个月起连续满足
    assert all(p["level"] == "warning" for p in capped)
    assert all(p["score"] >= 60 for p in capped)  # 分数本身达标，是封顶压到 warning
    assert result["periods"][0]["low_activity_capped"] is False


def test_active_project_is_not_capped() -> None:
    """活跃项目不应触发低活跃封顶。"""

    rows = [_month(f"2025-{month:02d}", commit=40, pr=30, issue=20) for month in range(1, 7)]
    result = _build_result(_summary(6), rows, load_model_config("baseline-v2"))
    assert all(p["low_activity_capped"] is False for p in result["periods"])


def test_baseline_v1_periods_keep_their_shape() -> None:
    rows = [_month(f"2025-{month:02d}") for month in range(1, 5)]
    result = _build_result(_summary(4), rows, load_model_config("baseline-v1"))
    assert all("low_activity_capped" not in p for p in result["periods"])
    assert "relative_basis" not in result
