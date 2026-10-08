"""Build temporary, read-only explanations for persisted health scores."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from .health import (
    HealthError,
    HealthModelConfig,
    _capped_score,
    _component_scores,
    _duration_score,
    _weighted_score,
)


_COMPONENTS = ("activity", "collaboration", "responsiveness")
_COMPONENT_LABELS = {
    "activity": "活动",
    "collaboration": "协作",
    "responsiveness": "响应",
}
_ACTIVITY_INPUTS = (
    ("commit_count", "提交数", "次/月"),
    ("issue_opened_count", "新建 Issue 数", "个/月"),
    ("pr_opened_count", "新建 PR 数", "个/月"),
    ("release_count", "Release 数", "次/月"),
)
_NON_SCORING_METRICS = (
    {"key": "issue_closed_count", "label": "Issue 关闭数", "role": "仅作展示，不直接参与分项评分。"},
    {"key": "pr_closed_count", "label": "PR 关闭数", "role": "作为 PR 合并率的分母，不直接参与分项评分。"},
    {"key": "pr_merged_count", "label": "PR 合并数", "role": "作为 PR 合并率的分子，不直接参与分项评分。"},
    {
        "key": "issue_closed_duration_sample_count",
        "label": "Issue 关闭时长样本数",
        "role": "说明时长样本是否可用，不直接计分。",
    },
    {
        "key": "pr_merged_duration_sample_count",
        "label": "PR 合并时长样本数",
        "role": "说明时长样本是否可用，不直接计分。",
    },
)


def explain_health(
    metrics_rows: Iterable[Mapping[str, Any]],
    health_document: Mapping[str, Any],
) -> dict[str, Any]:
    """Explain selected health periods using only their embedded model config."""

    model = health_document.get("model")
    model_id = model.get("name") if isinstance(model, Mapping) else None
    if not isinstance(model_id, str):
        model_id = None
    config = _model_config(model, model_id)
    provisional = health_document.get("provisional")
    if not isinstance(provisional, bool):
        provisional = None

    limitations = [
        "本解释还原内嵌参数下的数值计算过程，不代表模型校准可信度。",
        "其余 5 项月度指标仅用于展示或样本基数，不直接参与分项评分。",
    ]
    if provisional is None:
        limitations.insert(0, "源健康度结果未提供 provisional 标记，本解释不推断其状态。")

    source_periods = health_document.get("periods")
    if not isinstance(source_periods, list):
        source_periods = []
        limitations.append("源健康度结果未包含可读取的月份记录。")

    indexed_rows, duplicate_periods = _index_metrics(metrics_rows)
    explained: list[dict[str, Any]] = []
    previous: Mapping[str, Any] | None = None
    for source_period in source_periods:
        period = source_period if isinstance(source_period, Mapping) else {}
        period_key = period.get("period")
        row = indexed_rows.get(period_key) if isinstance(period_key, str) else None
        if period_key in duplicate_periods:
            row = None
            reason = "metrics_period_ambiguous"
        elif config is None:
            reason = "embedded_model_unavailable"
        elif row is None:
            reason = "metrics_missing"
        elif not _metrics_row_is_valid(row, config):
            reason = "metrics_invalid"
        else:
            reason = None

        item = _explain_period(period, row, config, reason)
        item["change"] = _change(item, previous)
        explained.append(item)
        previous = item

    return {
        "version": 1,
        "model_id": model_id,
        "configuration_source": "embedded",
        "provisional": provisional,
        "limitations": limitations,
        "non_scoring_metrics": [dict(item) for item in _NON_SCORING_METRICS],
        "periods": explained,
    }


def _model_config(model: Any, model_id: str | None) -> HealthModelConfig | None:
    if not isinstance(model, Mapping) or model_id is None:
        return None
    try:
        config = HealthModelConfig.from_mapping(
            model_id,
            model,
            allow_legacy_active_cap=True,
        )
    except (HealthError, TypeError, ValueError, OverflowError):
        return None
    caps = (*config.activity_caps.values(), config.active_contributor_cap)
    return config if all(_finite_number(cap, minimum=1.0) for cap in caps) else None


def _index_metrics(
    rows: Iterable[Mapping[str, Any]],
) -> tuple[dict[str, Mapping[str, Any]], set[str]]:
    indexed: dict[str, Mapping[str, Any]] = {}
    duplicates: set[str] = set()
    if isinstance(rows, (str, bytes, Mapping)):
        return indexed, duplicates
    try:
        iterator = iter(rows)
    except TypeError:
        return indexed, duplicates
    for row in iterator:
        if not isinstance(row, Mapping) or not isinstance(row.get("period"), str):
            continue
        period = row["period"]
        if period in indexed:
            duplicates.add(period)
        else:
            indexed[period] = row
    return indexed, duplicates


def _metrics_row_is_valid(row: Mapping[str, Any], config: HealthModelConfig) -> bool:
    count_fields = (*config.activity_caps, "active_contributor_count")
    for field in count_fields:
        value = row.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
            or not _finite_number(value, minimum=0.0)
        ):
            return False

    rate = row.get("pr_merge_rate")
    if rate is not None and not _finite_number(rate, minimum=0.0, maximum=1.0):
        return False
    for field in ("issue_closed_median_days", "pr_merged_median_days"):
        duration = row.get(field)
        if duration is not None and not _finite_number(duration, minimum=0.0):
            return False
    return True


def _explain_period(
    period: Mapping[str, Any],
    row: Mapping[str, Any] | None,
    config: HealthModelConfig | None,
    reason: str | None,
) -> dict[str, Any]:
    inputs = _input_explanations(row, config, calculate=reason is None) if row is not None else []
    stored_score = period.get("score")
    stored_components = period.get("components")
    calculated: dict[str, float | None] | None = None

    if reason is None and row is not None and config is not None:
        try:
            calculated = _component_scores(row, config)
        except (KeyError, TypeError, ValueError, OverflowError):
            reason = "metrics_invalid"
        else:
            if period.get("period") != row.get("period"):
                reason = "metrics_period_mismatch"
            elif not _components_match(stored_components, calculated):
                reason = "stored_components_mismatch"
            elif not _scores_match(stored_score, _weighted_score(calculated, config)):
                reason = "stored_score_mismatch"

    if reason is None and config is not None and calculated is not None:
        components = _component_explanations(stored_components, config)
        contributions = [
            item["contribution"]
            for item in components
            if item["contribution"] is not None
        ]
        contribution_sum = round(math.fsum(contributions), 6) if contributions else None
        rounding_difference = (
            round(float(stored_score) - contribution_sum, 6)
            if contribution_sum is not None and _finite_number(stored_score)
            else None
        )
        return {
            "period": period.get("period"),
            "available": True,
            "reason": None,
            "inputs": inputs,
            "components": components,
            "score": stored_score,
            "contribution_sum": contribution_sum,
            "rounding_difference": rounding_difference,
        }

    return {
        "period": period.get("period"),
        "available": False,
        "reason": reason or "embedded_model_unavailable",
        "inputs": inputs,
        "components": _unavailable_components(stored_components, config),
        "score": stored_score,
        "contribution_sum": None,
        "rounding_difference": None,
    }


def _input_explanations(
    row: Mapping[str, Any],
    config: HealthModelConfig | None,
    *,
    calculate: bool,
) -> list[dict[str, Any]]:
    inputs: list[dict[str, Any]] = []
    for field, label, unit in _ACTIVITY_INPUTS:
        value = row.get(field)
        cap = config.activity_caps.get(field) if config is not None else None
        inputs.append(
            _input(
                field,
                label,
                unit,
                value,
                cap,
                "min(value / cap, 1) × 100" if cap is not None else None,
                _capped_score(value, cap) if calculate and cap is not None else None,
            )
        )

    value = row.get("active_contributor_count")
    cap = config.active_contributor_cap if config is not None else None
    inputs.append(
        _input(
            "active_contributor_count",
            "活跃贡献者数",
            "人/月",
            value,
            cap,
            "min(value / cap, 1) × 100" if cap is not None else None,
            _capped_score(value, cap) if calculate and cap is not None else None,
        )
    )

    rate = row.get("pr_merge_rate")
    inputs.append(
        _input(
            "pr_merge_rate",
            "PR 合并率",
            "比例 (0–1)",
            rate,
            None,
            "value × 100" if config is not None else None,
            round(float(rate) * 100, 2) if calculate and rate is not None else None,
            sample_count=row.get("pr_closed_count"),
        )
    )

    for field, label, count_field in (
        ("issue_closed_median_days", "已关闭 Issue 中位时长", "issue_closed_duration_sample_count"),
        ("pr_merged_median_days", "已合并 PR 中位时长", "pr_merged_duration_sample_count"),
    ):
        value = row.get(field)
        cap = config.duration_cap_days if config is not None else None
        inputs.append(
            _input(
                field,
                label,
                "天",
                value,
                cap,
                "max(0, 1 - value / cap) × 100" if cap is not None else None,
                _duration_score(value, cap) if calculate and cap is not None else None,
                sample_count=row.get(count_field),
            )
        )
    return inputs


def _input(
    key: str,
    label: str,
    unit: str,
    value: Any,
    cap: int | float | None,
    rule: str | None,
    score: float | None,
    *,
    sample_count: Any = None,
) -> dict[str, Any]:
    result = {
        "key": key,
        "label": label,
        "unit": unit,
        "value": value,
        "cap": cap,
        "rule": rule or "内嵌模型参数无法恢复",
        "score": score,
        "available": value is not None,
    }
    if sample_count is not None:
        result["sample_count"] = sample_count
    return result


def _components_match(stored: Any, calculated: Mapping[str, float | None]) -> bool:
    if not isinstance(stored, Mapping):
        return False
    for key, expected in calculated.items():
        if key not in stored or not _scores_match(stored[key], expected):
            return False
    return True


def _scores_match(stored: Any, calculated: float | None) -> bool:
    if calculated is None:
        return stored is None
    return _finite_number(stored) and math.isclose(
        float(stored), calculated, rel_tol=0.0, abs_tol=1e-9
    )


def _component_explanations(
    stored: Mapping[str, Any],
    config: HealthModelConfig,
) -> list[dict[str, Any]]:
    available = {
        key for key in _COMPONENTS if stored.get(key) is not None
    }
    available_weight = math.fsum(config.component_weights[key] for key in available)
    result = []
    for key in _COMPONENTS:
        score = stored.get(key)
        is_available = key in available
        effective_weight = (
            config.component_weights[key] / available_weight
            if is_available and available_weight > 0
            else None
        )
        contribution = (
            round(float(score) * effective_weight, 6)
            if is_available and effective_weight is not None
            else None
        )
        result.append(
            {
                "key": key,
                "label": _COMPONENT_LABELS[key],
                "score": score,
                "configured_weight": config.component_weights[key],
                "effective_weight": (
                    round(effective_weight, 6) if effective_weight is not None else None
                ),
                "contribution": contribution,
                "available": is_available,
            }
        )
    return result


def _unavailable_components(
    stored: Any,
    config: HealthModelConfig | None,
) -> list[dict[str, Any]]:
    values = stored if isinstance(stored, Mapping) else {}
    return [
        {
            "key": key,
            "label": _COMPONENT_LABELS[key],
            "score": values.get(key),
            "configured_weight": (
                config.component_weights[key] if config is not None else None
            ),
            "effective_weight": None,
            "contribution": None,
            "available": values.get(key) is not None,
        }
        for key in _COMPONENTS
    ]


def _change(
    current: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
) -> dict[str, Any]:
    change = {
        "previous_period": previous.get("period") if previous is not None else None,
        "score_delta": None,
        "rounding_delta": None,
        "weight_redistributed": False,
        "components": [],
    }
    if previous is None:
        return change

    current_score = current.get("score")
    previous_score = previous.get("score")
    if _finite_number(current_score) and _finite_number(previous_score):
        change["score_delta"] = round(float(current_score) - float(previous_score), 2)

    current_rounding = current.get("rounding_difference")
    previous_rounding = previous.get("rounding_difference")
    if _finite_number(current_rounding) and _finite_number(previous_rounding):
        change["rounding_delta"] = round(
            float(current_rounding) - float(previous_rounding), 6
        )

    current_components = _component_map(current.get("components"))
    previous_components = _component_map(previous.get("components"))
    deltas = []
    comparable = bool(current.get("available") and previous.get("available"))
    for key in _COMPONENTS:
        current_item = current_components.get(key, {})
        previous_item = previous_components.get(key, {})
        current_contribution = current_item.get("contribution")
        previous_contribution = previous_item.get("contribution")
        if comparable:
            current_contribution = current_contribution or 0.0
            previous_contribution = previous_contribution or 0.0
            delta = round(float(current_contribution) - float(previous_contribution), 6)
        else:
            current_contribution = previous_contribution = delta = None
        current_weight = current_item.get("effective_weight")
        previous_weight = previous_item.get("effective_weight")
        if comparable:
            current_weight = current_weight or 0.0
            previous_weight = previous_weight or 0.0
            weight_delta = round(float(current_weight) - float(previous_weight), 6)
        else:
            current_weight = previous_weight = weight_delta = None
        deltas.append(
            {
                "key": key,
                "label": _COMPONENT_LABELS[key],
                "previous_contribution": previous_contribution,
                "current_contribution": current_contribution,
                "delta": delta,
                "previous_effective_weight": previous_weight,
                "current_effective_weight": current_weight,
                "effective_weight_delta": weight_delta,
                "previous_available": bool(previous_item.get("available")),
                "current_available": bool(current_item.get("available")),
            }
        )
    change["components"] = deltas

    if comparable:
        current_available = {
            key for key, item in current_components.items() if item.get("available")
        }
        previous_available = {
            key for key, item in previous_components.items() if item.get("available")
        }
        change["weight_redistributed"] = current_available != previous_available or any(
            not _optional_numbers_equal(
                current_components.get(key, {}).get("effective_weight"),
                previous_components.get(key, {}).get("effective_weight"),
            )
            for key in _COMPONENTS
        )
    return change


def _component_map(values: Any) -> dict[str, Mapping[str, Any]]:
    if not isinstance(values, list):
        return {}
    return {
        item["key"]: item
        for item in values
        if isinstance(item, Mapping) and isinstance(item.get("key"), str)
    }


def _optional_numbers_equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    return _finite_number(left) and _finite_number(right) and math.isclose(
        float(left), float(right), rel_tol=0.0, abs_tol=1e-9
    )


def _finite_number(
    value: Any,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        number = float(value)
    except OverflowError:
        return False
    return (
        math.isfinite(number)
        and (minimum is None or number >= minimum)
        and (maximum is None or number <= maximum)
    )
