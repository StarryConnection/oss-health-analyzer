"""Pure calculation and integrity checks for the provisional candidate-v1 model."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
import json
import math
import re
from statistics import median
from typing import Any


_CANDIDATE_VERSION = 1
_MODEL_NAME = "candidate-v1"
_CURVE = "rational-anchor75-v1"
_COMPONENTS = ("activity", "collaboration", "responsiveness")
_COMPONENT_WEIGHTS = {"activity": 0.40, "collaboration": 0.35, "responsiveness": 0.25}
_ACTIVITY_ITEMS = (
    ("commit_count", "commits", 10),
    ("issue_opened_count", "issues", 10),
    ("pr_opened_count", "pull_requests", 10),
    ("release_count", "releases", 1),
)
_ACTIVITY_FIELDS = tuple(item[0] for item in _ACTIVITY_ITEMS)
_ACTIVITY_RESOURCES = ("commits", "issues", "pull_requests", "releases")
_INPUT_LABELS = {
    "commit_count": "提交数",
    "issue_opened_count": "新建 Issue 数",
    "pr_opened_count": "新建 PR 数",
    "release_count": "Release 数",
    "active_contributor_count": "活跃贡献者数",
    "pr_merge_rate": "PR 合并率",
    "issue_closed_median_days": "已关闭 Issue 中位时长",
    "pr_merged_median_days": "已合并 PR 中位时长",
}
_INPUT_UNITS = {
    "commit_count": "次/月",
    "issue_opened_count": "个/月",
    "pr_opened_count": "个/月",
    "release_count": "次/月",
    "active_contributor_count": "人/月",
    "pr_merge_rate": "比例 (0–1)",
    "issue_closed_median_days": "天",
    "pr_merged_median_days": "天",
}
_COMPONENT_LABELS = {"activity": "活动", "collaboration": "协作", "responsiveness": "响应"}
_MODEL_FIELDS = frozenset(
    {
        "name",
        "score_range",
        "component_weights",
        "activity_caps",
        "active_contributor_cap",
        "duration_cap_days",
        "level_thresholds",
        "trend_threshold",
        "candidate_scoring",
    }
)
_BASE_MODEL_FIELDS = _MODEL_FIELDS - {"candidate_scoring"}
_ROOT_FIELDS = frozenset(
    {
        "schema_version",
        "repo",
        "source_run_id",
        "generated_at",
        "model",
        "period_start",
        "period_end",
        "period_count",
        "scored_period_count",
        "overall_score",
        "overall_level",
        "latest_score",
        "latest_period",
        "trend",
        "periods",
        "provisional",
        "candidate",
    }
)
_PERIOD_FIELDS = frozenset(
    {
        "period",
        "period_start",
        "period_end",
        "score",
        "level",
        "components",
        "trend",
        "score_change",
        "drivers",
        "evidence",
    }
)
_EVIDENCE_FIELDS = frozenset(
    {
        "version",
        "input_signature",
        "components",
        "subitems",
        "available_weight",
        "total_score_limitation",
        "history_basis",
        "comparison_basis",
        "period_signature",
    }
)
_HISTORY_FIELDS = frozenset(
    {"periods", "activity_scores", "activity_signatures", "median", "difference", "reason"}
)
_SIGNATURE_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
_SIGNATURE_MATERIAL_MAX_BYTES = 16 * 1024 * 1024


class CandidateHealthError(ValueError):
    """Raised when candidate inputs, configuration, or persisted evidence are invalid."""


def validate_candidate_config(value: Any) -> dict[str, Any]:
    """Validate and canonicalize the candidate_scoring configuration block."""

    if not isinstance(value, Mapping) or set(value) != {
        "version",
        "curve",
        "min_samples",
        "minimum_weight",
        "history_months",
    }:
        raise ValueError("candidate_scoring fields are invalid")
    version = value.get("version")
    curve = value.get("curve")
    samples = value.get("min_samples")
    minimum_weight = value.get("minimum_weight")
    history_months = value.get("history_months")
    if isinstance(version, bool) or not isinstance(version, int) or version != _CANDIDATE_VERSION:
        raise ValueError("candidate_scoring version is unsupported")
    if curve != _CURVE:
        raise ValueError("candidate_scoring curve is unsupported")
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 3:
        raise ValueError("candidate_scoring min_samples must be at least 3")
    if isinstance(minimum_weight, bool) or not isinstance(minimum_weight, (int, float)):
        raise ValueError("candidate_scoring minimum_weight must be in [0.6, 1]")
    try:
        normalized_weight = float(minimum_weight)
    except (OverflowError, ValueError) as exc:
        raise ValueError("candidate_scoring minimum_weight must be in [0.6, 1]") from exc
    if not math.isfinite(normalized_weight) or not 0.6 <= normalized_weight <= 1.0:
        raise ValueError("candidate_scoring minimum_weight must be in [0.6, 1]")
    if isinstance(history_months, bool) or not isinstance(history_months, int) or history_months != 3:
        raise ValueError("candidate_scoring history_months must be 3")
    return {
        "version": _CANDIDATE_VERSION,
        "curve": _CURVE,
        "min_samples": samples,
        "minimum_weight": normalized_weight,
        "history_months": 3,
    }


def build_candidate_result(
    summary: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    config: Any,
) -> dict[str, Any]:
    """Build a full health document from a validated run and candidate config."""

    model = _model_from_config(config)
    prepared_summary, prepared_rows = _validate_inputs(summary, rows)
    return _build_result(prepared_summary, prepared_rows, model)


def validate_candidate_document(
    document: Mapping[str, Any],
    summary: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> None:
    """Rebuild and compare a persisted candidate document from its embedded model."""

    _validate_document_shape(document)
    embedded_model = _model_from_document(document)
    generated_at = document.get("generated_at")
    _parse_timestamp(generated_at, "generated_at")
    expected = _build_result(*_validate_inputs(summary, rows), embedded_model)
    actual = deepcopy(dict(document))
    actual.pop("generated_at", None)
    expected.pop("generated_at", None)
    if _canonical_json(actual) != _canonical_json(expected):
        raise CandidateHealthError("candidate health document does not match rebuilt evidence")


def select_candidate_periods(
    document: Mapping[str, Any],
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Filter frozen monthly records and rebuild only their aggregate summary."""

    _validate_document_shape(document)
    if start_period is not None:
        _parse_period(start_period, "start_period")
    if end_period is not None:
        _parse_period(end_period, "end_period")
    if start_period is not None and end_period is not None and start_period > end_period:
        raise CandidateHealthError("start_period must not be after end_period")
    selected = [
        deepcopy(period)
        for period in document["periods"]
        if (start_period is None or period["period"] >= start_period)
        and (end_period is None or period["period"] <= end_period)
    ]
    result = deepcopy(dict(document))
    result["periods"] = selected
    _set_aggregates(result, selected, _model_from_document(document))
    return result


def candidate_signature_material(document: Mapping[str, Any]) -> dict[str, Any]:
    """Build bounded canonical JSON text for an already validated candidate view."""

    if not isinstance(document, Mapping):
        raise CandidateHealthError("candidate health document must be an object")
    model = _model_from_document(document)
    periods = document.get("periods")
    if not isinstance(periods, list):
        raise CandidateHealthError("candidate periods are invalid")

    model_text = _canonical_json(model)
    material_bytes = len(model_text.encode("utf-8"))
    period_texts: dict[str, str] = {}
    for period in periods:
        if not isinstance(period, Mapping):
            raise CandidateHealthError("candidate period is invalid")
        month = period.get("period")
        _parse_period(month, "period")
        if not isinstance(period.get("evidence"), Mapping):
            raise CandidateHealthError("candidate period evidence is invalid")
        if month in period_texts:
            raise CandidateHealthError("candidate period is duplicated")
        text = _canonical_json(_period_signature_payload(period))
        material_bytes += len(text.encode("utf-8"))
        if material_bytes > _SIGNATURE_MATERIAL_MAX_BYTES:
            raise CandidateHealthError("candidate signature material exceeds 16 MiB")
        period_texts[month] = text
    if material_bytes > _SIGNATURE_MATERIAL_MAX_BYTES:
        raise CandidateHealthError("candidate signature material exceeds 16 MiB")
    return {"version": 1, "model": model_text, "periods": period_texts}


def explain_candidate_health(
    metrics_rows: Sequence[Mapping[str, Any]],
    document: Mapping[str, Any],
) -> dict[str, Any]:
    """Rebuild full metric history before explaining the visible candidate periods."""

    _validate_document_shape(document)
    model = _model_from_document(document)
    summary = _summary_from_document(document)
    if isinstance(metrics_rows, (str, bytes, Mapping)) or not isinstance(metrics_rows, Sequence):
        raise CandidateHealthError("metrics rows must be a complete sequence")
    rows = list(metrics_rows)
    if any(not isinstance(row, Mapping) for row in rows):
        raise CandidateHealthError("metrics rows must contain objects")
    summary["period_count"] = len(rows)
    summary["period_start"] = rows[0].get("period_start") if rows else None
    summary["period_end"] = rows[-1].get("period_end") if rows else None
    prepared_summary, prepared_rows = _validate_inputs(summary, rows)
    rebuilt = _build_result(prepared_summary, prepared_rows, model)
    rebuilt_by_period = {period["period"]: period for period in rebuilt["periods"]}
    rebuilt_indexes = {period["period"]: index for index, period in enumerate(rebuilt["periods"])}
    explanations = []
    for period in document["periods"]:
        expected = rebuilt_by_period.get(period["period"])
        if expected is None or _canonical_json(period) != _canonical_json(expected):
            raise CandidateHealthError("candidate period does not match full metrics history")
        index = rebuilt_indexes[period["period"]]
        previous = rebuilt["periods"][index - 1] if index > 0 else None
        explanations.append(_explain_period(period, expected, None, model, previous))
    return {
        "version": 2 if document["schema_version"] == 2 else 1,
        "model_id": _MODEL_NAME,
        "configuration_source": "embedded",
        "provisional": True,
        "limitations": [
            "candidate-v1 是未完成真实准确性与平台校准的候选模型。",
            "计数曲线参考量是工程锚点，不代表拟合阈值或真实效果。",
            "响应分描述在采集的创建时间范围内观察到、按关闭／合并月归属的完成耗时，不代表首次响应时间。",
        ],
        "non_scoring_metrics": [
            {"key": "issue_closed_count", "label": "Issue 关闭数", "role": "仅作展示，不直接参与分项评分。"},
            {"key": "pr_closed_count", "label": "PR 关闭数", "role": "作为合并率样本分母；不足样本阈值时不计入协作分。"},
            {"key": "pr_merged_count", "label": "PR 合并数", "role": "作为合并率样本分子。"},
            {"key": "issue_closed_duration_sample_count", "label": "Issue 关闭时长样本数", "role": "用于判断响应分样本门槛。"},
            {"key": "pr_merged_duration_sample_count", "label": "PR 合并时长样本数", "role": "用于判断响应分样本门槛。"},
        ],
        "periods": explanations,
    }


def _model_from_config(config: Any) -> dict[str, Any]:
    if config is None or not callable(getattr(config, "as_output", None)):
        raise CandidateHealthError("candidate model configuration is invalid")
    try:
        supplied = config.as_output()
    except Exception as exc:
        raise CandidateHealthError("candidate model configuration is invalid") from exc
    if not isinstance(supplied, Mapping):
        raise CandidateHealthError("candidate model configuration is invalid")
    embedded_scoring = supplied.get("candidate_scoring")
    attribute_scoring = getattr(config, "candidate_scoring", None)
    if embedded_scoring is not None and attribute_scoring is not None:
        if _canonical_json(validate_candidate_config(embedded_scoring)) != _canonical_json(
            validate_candidate_config(attribute_scoring)
        ):
            raise CandidateHealthError("candidate_scoring configuration is inconsistent")
    scoring_value = embedded_scoring if embedded_scoring is not None else attribute_scoring
    scoring = validate_candidate_config(scoring_value)
    return _canonical_model(supplied, scoring)


def _model_from_document(document: Mapping[str, Any]) -> dict[str, Any]:
    model = document.get("model")
    if not isinstance(model, Mapping):
        raise CandidateHealthError("candidate health model is invalid")
    scoring = validate_candidate_config(model.get("candidate_scoring"))
    return _canonical_model(model, scoring)


def _canonical_model(value: Mapping[str, Any], scoring: Mapping[str, Any]) -> dict[str, Any]:
    if set(value) != _MODEL_FIELDS:
        raise CandidateHealthError("candidate health model fields are invalid")
    if value.get("name") != _MODEL_NAME:
        raise CandidateHealthError("candidate health model name is invalid")
    base = {key: item for key, item in value.items() if key != "candidate_scoring"}
    try:
        # The health import stays local to avoid coupling the legacy scorer to this module.
        from .health import HealthModelConfig

        parsed = HealthModelConfig.from_mapping(
            _MODEL_NAME,
            {**base, "candidate_scoring": dict(scoring)},
        )
        serialized = parsed.as_output()
    except Exception as exc:
        raise CandidateHealthError("candidate health model configuration is invalid") from exc
    if not isinstance(serialized, Mapping):
        raise CandidateHealthError("candidate health model configuration is invalid")
    canonical_base = {key: item for key, item in serialized.items() if key != "candidate_scoring"}
    if set(canonical_base) != _BASE_MODEL_FIELDS:
        raise CandidateHealthError("candidate health model fields are invalid")
    expected = {
        "name": _MODEL_NAME,
        "score_range": [0.0, 100.0],
        "component_weights": dict(_COMPONENT_WEIGHTS),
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
    }
    if _canonical_json(canonical_base) != _canonical_json(expected):
        raise CandidateHealthError("candidate health model uses unsupported scoring parameters")
    if _canonical_json(base) != _canonical_json(canonical_base):
        raise CandidateHealthError("candidate health model is not canonical")
    canonical_scoring = validate_candidate_config(scoring)
    return {**expected, "candidate_scoring": canonical_scoring}


def _validate_inputs(
    summary: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from .health import _validate_metric_row, _validate_period_range
    from .coverage import validate_source
    from project_health.platforms import validate_repository_identity

    if not isinstance(summary, Mapping):
        raise CandidateHealthError("summary must be an object")
    schema_version = summary.get("schema_version")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version not in {1, 2}:
        raise CandidateHealthError("summary schema_version is unsupported")
    repo = summary.get("repo")
    run_id = summary.get("source_run_id")
    if not isinstance(repo, str) or not repo.strip() or not isinstance(run_id, str) or not run_id:
        raise CandidateHealthError("summary identity is invalid")
    prepared_summary = dict(summary)
    identity = None
    if schema_version == 2:
        try:
            identity = validate_repository_identity(summary.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise CandidateHealthError("summary repository_identity is invalid") from exc
        if identity["path"] != repo:
            raise CandidateHealthError("summary repo does not match repository_identity")
    source_value = summary.get("source")
    if schema_version == 2 and source_value is None:
        raise CandidateHealthError("schema_version 2 summary source is required")
    if source_value is not None:
        try:
            source = validate_source(
                source_value,
                repository_identity=summary.get("repository_identity") if schema_version == 2 else None,
                repo=repo,
            )
        except (TypeError, ValueError) as exc:
            raise CandidateHealthError("summary source is invalid") from exc
        if source["schema_version"] != schema_version:
            raise CandidateHealthError("summary source schema_version does not match summary")
        prepared_summary["source"] = source
    if schema_version == 2:
        prepared_summary["repository_identity"] = identity
    if summary.get("granularity", "month") != "month":
        raise CandidateHealthError("summary granularity must be month")
    if isinstance(rows, (str, bytes, Mapping)) or not isinstance(rows, Sequence):
        raise CandidateHealthError("metrics rows must be a sequence")
    prepared_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, Mapping):
            raise CandidateHealthError("metrics row must be an object")
        row_version = row.get("schema_version")
        if isinstance(row_version, bool) or not isinstance(row_version, int) or row_version != schema_version:
            raise CandidateHealthError(f"metrics row {index} schema_version does not match summary")
        try:
            _validate_metric_row(
                row,
                repo,
                run_id,
                index,
                schema_version=schema_version,
                repository_id=identity["repository_id"] if identity else None,
            )
        except Exception as exc:
            raise CandidateHealthError(f"metrics row {index} is invalid") from exc
        _validate_merge_rate_consistency(row)
        prepared_rows.append(dict(row))
    count = summary.get("period_count")
    if isinstance(count, bool) or not isinstance(count, int) or count != len(prepared_rows):
        raise CandidateHealthError("summary period_count does not match metrics rows")
    try:
        _validate_period_range(prepared_summary, prepared_rows)
    except Exception as exc:
        raise CandidateHealthError("summary period range does not match metrics") from exc
    return prepared_summary, prepared_rows


def _validate_merge_rate_consistency(row: Mapping[str, Any]) -> None:
    closed = row.get("pr_closed_count")
    merged = row.get("pr_merged_count")
    stored = row.get("pr_merge_rate")
    if closed is None or merged is None:
        return
    if merged > closed:
        raise CandidateHealthError("metrics PR merge rate is inconsistent")
    expected = round(merged / closed, 4) if closed else None
    if stored != expected:
        raise CandidateHealthError("metrics PR merge rate is inconsistent")


def _build_result(
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
    model: Mapping[str, Any],
) -> dict[str, Any]:
    periods: list[dict[str, Any]] = []
    for row in rows:
        calculated = _score_month(summary, row, model)
        evidence = calculated["evidence"]
        previous = periods[-1] if periods else None
        evidence["history_basis"] = _history_basis(row["period"], periods, calculated, model)
        evidence["comparison_basis"] = _comparison_basis(previous)
        score = calculated["score"]
        score_change, trend, drivers = _month_change(calculated, evidence["comparison_basis"], model)
        period = {
            "period": row["period"],
            "period_start": row["period_start"],
            "period_end": row["period_end"],
            "score": score,
            "level": _level(score, model),
            "components": calculated["components"],
            "trend": trend,
            "score_change": score_change,
            "drivers": drivers,
            "evidence": evidence,
        }
        evidence["period_signature"] = _period_signature(period)
        periods.append(period)
    result = {
        "schema_version": summary["schema_version"],
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "generated_at": _format_now(),
        "model": dict(model),
        "period_start": rows[0]["period_start"] if rows else None,
        "period_end": rows[-1]["period_end"] if rows else None,
        "period_count": len(periods),
        "scored_period_count": sum(period["score"] is not None for period in periods),
        "overall_score": None,
        "overall_level": "unknown",
        "latest_score": None,
        "latest_period": None,
        "trend": {},
        "periods": periods,
        "provisional": True,
        "candidate": {
            "version": _CANDIDATE_VERSION,
            "status": "candidate",
            "calibration_status": "unvalidated",
            "parameter_signature": _model_signature(model),
        },
    }
    if summary["schema_version"] == 2:
        result["repository_identity"] = deepcopy(summary["repository_identity"])
    if summary.get("source") is not None:
        # The source summary is the only evidence root; no raw-data path is persisted.
        result["source"] = deepcopy(summary["source"])
    _set_aggregates(result, periods, model)
    return result


def _score_month(
    summary: Mapping[str, Any],
    row: Mapping[str, Any],
    model: Mapping[str, Any],
) -> dict[str, Any]:
    scoring = model["candidate_scoring"]
    source = summary.get("source")
    source_version = source.get("schema_version") if isinstance(source, Mapping) else None
    resource_facts = {
        resource: _resource_month_fact(summary, row["period"], resource)
        for resource in _ACTIVITY_RESOURCES
    }
    source_known = source_version == summary.get("schema_version")
    subitems: dict[str, dict[str, Any]] = {}
    for field, resource, anchor in _ACTIVITY_ITEMS:
        fact = resource_facts[resource]
        value = row.get(field)
        reason = fact["reason"]
        if reason is None and value is None:
            reason = "metric_missing"
        observed_score = _count_score(value, anchor) if _valid_count_or_none(value) else None
        available = source_known and reason is None and value is not None
        subitems[field] = _subitem(
            field,
            resource,
            value,
            observed_score,
            available,
            reason if reason is not None else (None if available else "source_metadata_unavailable"),
            formula=f"rational-anchor75-v1:{anchor}",
        )

    activity_available = all(subitems[field]["available"] for field in _ACTIVITY_FIELDS)
    activity_score = (
        _average(subitems[field]["score"] for field in _ACTIVITY_FIELDS)
        if activity_available
        else None
    )
    activity_reason = None if activity_available else _first_reason(
        subitems[field]["reason"] for field in _ACTIVITY_FIELDS
    )
    activity_signature = _hash({"component": "activity", "inputs": [subitems[field]["signature"] for field in _ACTIVITY_FIELDS]})
    component_records: dict[str, dict[str, Any]] = {
        "activity": _component(activity_score, activity_available, activity_reason, activity_signature)
    }

    active_value = row.get("active_contributor_count")
    identity_reasons = [resource_facts[name]["reason"] for name in _ACTIVITY_RESOURCES]
    identity_status_reason = None
    if not source_known:
        identity_status_reason = "source_metadata_unavailable"
    elif any(reason is not None for reason in identity_reasons):
        identity_status_reason = _first_reason(identity_reasons)
    elif source_version == 2:
        source_resources = source["resources"]
        incomplete_identity = [
            name
            for name in _ACTIVITY_RESOURCES
            if source_resources[name]["actor_identity"]["status"] != "complete"
        ]
        if incomplete_identity:
            identity_status_reason = "actor_identity_incomplete"
    if active_value is None and identity_status_reason is None:
        identity_status_reason = "active_identity_metric_missing"
    active_score = _count_score(active_value, 5) if _valid_count_or_none(active_value) else None
    active_available = identity_status_reason is None and active_value is not None
    subitems["active_contributor_count"] = _subitem(
        "active_contributor_count",
        "active_contributors",
        active_value,
        active_score,
        active_available,
        identity_status_reason,
        formula="rational-anchor75-v1:5;identity-required",
    )

    closed = row.get("pr_closed_count")
    merged = row.get("pr_merged_count")
    merge_fact_reason = resource_facts["pull_requests"]["reason"]
    merge_data_known = closed is not None and merged is not None
    merge_value = float(merged / closed) if merge_data_known and closed else (0.0 if merge_data_known else None)
    sample_qualified = merge_data_known and closed >= scoring["min_samples"]
    merge_score = round(float(merge_value) * 100, 2) if sample_qualified else None
    if not source_known:
        merge_reason = "source_metadata_unavailable"
    elif merge_fact_reason is not None:
        merge_reason = merge_fact_reason
    elif not merge_data_known:
        merge_reason = "metric_missing"
    elif not sample_qualified:
        merge_reason = "insufficient_samples"
    else:
        merge_reason = None
    merge_available = merge_reason is None
    subitems["pr_merge_rate"] = _subitem(
        "pr_merge_rate",
        "pull_requests",
        merge_value,
        merge_score,
        merge_available,
        merge_reason,
        formula=f"merged/closed;min_samples:{scoring['min_samples']}",
        sample_count=closed,
    )
    collaboration_available = active_available
    collaboration_inputs = [active_score] if active_available else []
    if merge_available:
        collaboration_inputs.append(merge_score)
    collaboration_score = _average(collaboration_inputs) if collaboration_available else None
    collaboration_reason = None if collaboration_available else identity_status_reason
    collaboration_signature = _hash({
        "component": "collaboration",
        "inputs": [subitems["active_contributor_count"]["signature"], subitems["pr_merge_rate"]["signature"]],
    })
    component_records["collaboration"] = _component(
        collaboration_score, collaboration_available, collaboration_reason, collaboration_signature
    )

    duration_specs = (
        ("issue_closed_median_days", "issue_closed_duration_sample_count", "issues"),
        ("pr_merged_median_days", "pr_merged_duration_sample_count", "pull_requests"),
    )
    response_scores: list[float] = []
    for duration_field, samples_field, resource in duration_specs:
        samples = row.get(samples_field)
        duration = row.get(duration_field)
        fact = resource_facts[resource]
        reason = fact["reason"]
        if not source_known:
            reason = "source_metadata_unavailable"
        elif reason is None and (samples is None or duration is None):
            reason = "duration_metric_missing"
        elif reason is None and samples < scoring["min_samples"]:
            reason = "insufficient_samples"
        score = _duration_score(duration) if _valid_number_or_none(duration) else None
        available = source_known and reason is None and score is not None
        subitems[duration_field] = _subitem(
            duration_field,
            resource,
            duration,
            score,
            available,
            reason,
            formula=f"max(0,1-days/30)*100;min_samples:{scoring['min_samples']}",
            sample_count=samples,
        )
        if available:
            response_scores.append(score)
    response_available = bool(response_scores)
    response_score = _average(response_scores) if response_available else None
    response_reason = None if response_available else _first_reason(
        subitems[field]["reason"] for field, _, _ in duration_specs
    )
    response_signature = _hash({
        "component": "responsiveness",
        "inputs": [subitems[field]["signature"] for field, _, _ in duration_specs],
    })
    component_records["responsiveness"] = _component(
        response_score, response_available, response_reason, response_signature
    )

    available_weight = math.fsum(
        model["component_weights"][name]
        for name, component in component_records.items()
        if component["available"]
    )
    if not source_known:
        total_limitation = "source_metadata_unavailable"
    elif not activity_available:
        total_limitation = "activity_component_unavailable"
    elif available_weight < scoring["minimum_weight"]:
        total_limitation = "minimum_available_weight_not_met"
    else:
        total_limitation = None
    score = None
    if total_limitation is None:
        numerator = math.fsum(
            float(component_records[name]["score"]) * model["component_weights"][name]
            for name in _COMPONENTS
            if component_records[name]["available"]
        )
        score = round(numerator / available_weight, 2)

    subitem_signatures = {name: item["signature"] for name, item in subitems.items()}
    input_signature = _hash({
        "version": _CANDIDATE_VERSION,
        "source_schema_version": source_version,
        "parameter_signature": _model_signature(model),
        "items": subitem_signatures,
    })
    evidence = {
        "version": _CANDIDATE_VERSION,
        "input_signature": input_signature,
        "components": component_records,
        "subitems": subitems,
        "available_weight": available_weight,
        "total_score_limitation": total_limitation,
        "history_basis": _empty_history("insufficient_history"),
        "comparison_basis": None,
        "period_signature": "0" * 64,
    }
    return {
        "score": score,
        "components": {name: component_records[name]["score"] for name in _COMPONENTS},
        "evidence": evidence,
    }


def _resource_month_fact(
    summary: Mapping[str, Any], period: str, resource: str
) -> dict[str, Any]:
    source = summary.get("source")
    if not isinstance(source, Mapping):
        return {"reason": "source_metadata_unavailable"}
    try:
        start, end = _source_window(source)
        month_start = _parse_period(period, "metrics period")
        month_end = _next_month(month_start)
    except (CandidateHealthError, KeyError, TypeError, ValueError):
        return {"reason": "source_window_invalid"}
    if month_start < start or month_end > end:
        if month_start < end and month_end > start:
            return {"reason": "partial_month_window"}
        return {"reason": "outside_requested_window"}
    resources = source.get("resources")
    entry = resources.get(resource) if isinstance(resources, Mapping) else None
    if not isinstance(entry, Mapping):
        return {"reason": "resource_evidence_missing"}
    collection = entry.get("collection")
    processing = entry.get("processing")
    if not isinstance(collection, Mapping) or not isinstance(processing, Mapping):
        return {"reason": "resource_evidence_missing"}
    status = collection.get("status")
    complete_statuses = {"complete"} if source.get("schema_version") == 2 else {"success"}
    if status not in complete_statuses or collection.get("undated_skipped", 0) > 0:
        return {"reason": "resource_unavailable" if status == "unavailable" else "collection_incomplete"}
    if processing.get("status") != "success":
        return {"reason": "processing_incomplete"}
    if processing.get("invalid", 0) > 0:
        return {"reason": "invalid_records_excluded"}
    provenance = source.get("resource_provenance")
    provenance_resources = provenance.get("resources") if isinstance(provenance, Mapping) else None
    resource_provenance = provenance_resources.get(resource) if isinstance(provenance_resources, Mapping) else None
    if isinstance(resource_provenance, Mapping) and resource_provenance.get("source") == "page_resumed":
        return {"reason": "pagination_drift_unknown"}
    return {"reason": None}


def _source_window(source: Mapping[str, Any]) -> tuple[datetime, datetime]:
    window = source.get("requested_window")
    if not isinstance(window, Mapping):
        raise CandidateHealthError("source requested_window is invalid")
    return _parse_timestamp(window.get("start"), "source window start"), _parse_timestamp(
        window.get("end_exclusive"), "source window end"
    )


def _subitem(
    name: str,
    resource: str,
    value: Any,
    score: float | None,
    available: bool,
    reason: str | None,
    *,
    formula: str,
    sample_count: Any = None,
) -> dict[str, Any]:
    signature = _hash({
        "name": name,
        "resource": resource,
        "formula": formula,
        "available": bool(available),
        "reason": reason,
        "sample_gate": "passed" if available and sample_count is not None else (
            "known" if sample_count is not None else None
        ),
    })
    return {
        "value": value,
        "score": score,
        "sample_count": sample_count,
        "available": bool(available),
        "reason": reason,
        "signature": signature,
    }


def _component(
    score: float | None,
    available: bool,
    reason: str | None,
    signature: str,
) -> dict[str, Any]:
    return {
        "score": score,
        "available": bool(available),
        "reason": reason,
        "signature": signature,
    }


def _history_basis(
    current_period: str,
    previous_periods: Sequence[Mapping[str, Any]],
    current: Mapping[str, Any],
    model: Mapping[str, Any],
) -> dict[str, Any]:
    required = model["candidate_scoring"]["history_months"]
    if len(previous_periods) < required:
        return _empty_history("insufficient_history")
    previous = list(previous_periods[-required:])
    expected_period = _parse_period(current_period, "metrics period")
    current_activity = current["evidence"]["components"]["activity"]
    for entry in reversed(previous):
        expected_period = _previous_month(expected_period)
        if entry.get("period") != expected_period.strftime("%Y-%m"):
            return _empty_history("history_gap")
        evidence = entry.get("evidence")
        if not isinstance(evidence, Mapping):
            return _empty_history("history_evidence_missing")
        component = evidence.get("components", {}).get("activity")
        if not isinstance(component, Mapping) or not component.get("available"):
            return _empty_history("activity_unavailable")
        if component.get("signature") != current_activity.get("signature"):
            return _empty_history("input_signature_mismatch")
    values = [float(entry["components"]["activity"]) for entry in previous]
    baseline = float(median(values))
    current_score = current["components"]["activity"]
    return {
        "periods": [entry["period"] for entry in previous],
        "activity_scores": values,
        "activity_signatures": [
            entry["evidence"]["components"]["activity"]["signature"]
            for entry in previous
        ],
        "median": baseline,
        "difference": round(float(current_score) - baseline, 2),
        "reason": None,
    }


def _empty_history(reason: str) -> dict[str, Any]:
    return {
        "periods": [],
        "activity_scores": [],
        "activity_signatures": [],
        "median": None,
        "difference": None,
        "reason": reason,
    }


def _comparison_basis(previous: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if previous is None:
        return None
    evidence = previous["evidence"]
    return {
        "period": previous["period"],
        "score": previous["score"],
        "components": deepcopy(previous["components"]),
        "input_signature": evidence["input_signature"],
        "component_signatures": {
            name: evidence["components"][name]["signature"] for name in _COMPONENTS
        },
    }


def _basis_comparable(current: Mapping[str, Any], basis: Mapping[str, Any]) -> bool:
    evidence = current["evidence"]
    signatures = basis["component_signatures"]
    return evidence["input_signature"] == basis["input_signature"] and all(
        evidence["components"][name]["signature"] == signatures[name]
        for name in _COMPONENTS
    )


def _month_change(
    current: Mapping[str, Any], basis: Mapping[str, Any] | None, model: Mapping[str, Any]
) -> tuple[float | None, str, list[dict[str, Any]]]:
    if basis is None:
        return None, "baseline", []
    if not _basis_comparable(current, basis):
        return None, "unknown", []
    before_score, score = basis["score"], current["score"]
    change = round(float(score) - float(before_score), 2) if score is not None and before_score is not None else None
    trend = _trend(change, model)
    drivers = []
    for name in _COMPONENTS:
        before, after = basis["components"][name], current["components"][name]
        if before is None or after is None:
            continue
        delta = round(float(after) - float(before), 2)
        if abs(delta) >= model["trend_threshold"]:
            drivers.append({"component": name, "change": delta, "direction": _trend(delta, model)})
    drivers.sort(key=lambda item: abs(item["change"]), reverse=True)
    return change, trend, drivers


def _period_signature_payload(period: Mapping[str, Any]) -> dict[str, Any]:
    value = deepcopy(dict(period))
    evidence = dict(value["evidence"])
    evidence.pop("period_signature", None)
    value["evidence"] = evidence
    return value


def _period_signature(period: Mapping[str, Any]) -> str:
    return _hash(_period_signature_payload(period))


def _periods_comparable(previous: Mapping[str, Any] | None, current: Mapping[str, Any]) -> bool:
    if previous is None:
        return False
    previous_evidence = previous.get("evidence")
    current_evidence = current.get("evidence")
    if not isinstance(previous_evidence, Mapping) or not isinstance(current_evidence, Mapping):
        return False
    if previous_evidence.get("input_signature") != current_evidence.get("input_signature"):
        return False
    previous_components = previous_evidence.get("components")
    current_components = current_evidence.get("components")
    return isinstance(previous_components, Mapping) and isinstance(current_components, Mapping) and all(
        previous_components.get(name, {}).get("signature") == current_components.get(name, {}).get("signature")
        for name in _COMPONENTS
    )


def _set_aggregates(
    result: dict[str, Any], periods: list[dict[str, Any]], model: Mapping[str, Any]
) -> None:
    scored = [period for period in periods if period.get("score") is not None]
    scores = [float(period["score"]) for period in scored]
    overall = round(math.fsum(scores) / len(scores), 2) if scores else None
    first = scored[0] if scored else None
    last = scored[-1] if scored else None
    overall_change = None
    if first is not None and last is not None and first is not last and _aggregate_comparable(periods, first, last):
        overall_change = round(float(last["score"]) - float(first["score"]), 2)
    result.update(
        {
            "period_start": periods[0]["period_start"] if periods else None,
            "period_end": periods[-1]["period_end"] if periods else None,
            "period_count": len(periods),
            "scored_period_count": len(scored),
            "overall_score": overall,
            "overall_level": _level(overall, model),
            "latest_score": last["score"] if last is not None else None,
            "latest_period": last["period"] if last is not None else None,
            "trend": {
                "direction": _trend(overall_change, model) if overall_change is not None else "unknown",
                "score_change": overall_change,
                "from_period": first["period"] if first is not None else None,
                "to_period": last["period"] if last is not None else None,
            },
        }
    )


def _aggregate_comparable(
    periods: Sequence[Mapping[str, Any]], first: Mapping[str, Any], last: Mapping[str, Any]
) -> bool:
    start = next((index for index, period in enumerate(periods) if period is first), None)
    end = next((index for index, period in enumerate(periods) if period is last), None)
    if start is None or end is None or end <= start:
        return False
    segment = periods[start : end + 1]
    signatures = [period.get("evidence", {}).get("input_signature") for period in segment]
    if not signatures or any(signature != signatures[0] for signature in signatures):
        return False
    if any(period.get("score") is None for period in segment):
        return False
    return all(
        _periods_consecutive(left.get("period"), right.get("period"))
        for left, right in zip(segment, segment[1:])
    )


def _explain_period(
    period: Mapping[str, Any],
    calculated: Mapping[str, Any] | None,
    reason: str | None,
    model: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
) -> dict[str, Any]:
    evidence = period["evidence"]
    inputs = []
    anchors = {field: anchor for field, _, anchor in _ACTIVITY_ITEMS}
    anchors["active_contributor_count"] = 5
    for name, item in evidence["subitems"].items():
        if name in anchors:
            reference = anchors[name]
            cap = None
            rule = "100 × 3 × value / (anchor + 3 × value)"
        elif name == "pr_merge_rate":
            reference = None
            cap = None
            rule = f"merged / closed × 100；样本数至少 {model['candidate_scoring']['min_samples']}"
        else:
            reference = None
            cap = 30.0
            rule = f"max(0, 1 - days / 30) × 100；样本数至少 {model['candidate_scoring']['min_samples']}"
        input_item = {
            "key": name,
            "label": _INPUT_LABELS[name],
            "unit": _INPUT_UNITS[name],
            "value": item["value"],
            "cap": cap,
            "rule": rule,
            "score": item["score"],
            "available": item["available"],
            "sample_count": item["sample_count"],
            "reason": item["reason"],
            "signature": item["signature"],
        }
        if reference is not None:
            input_item["reference"] = reference
        inputs.append(input_item)
    components, contribution_sum = _component_explanation_items(period, model)
    rounding_difference = (
        round(float(period["score"]) - contribution_sum, 6)
        if contribution_sum is not None and period["score"] is not None
        else None
    )
    change = _explain_change(period, previous, model, components, contribution_sum)
    return {
        "period": period["period"],
        "available": reason is None and calculated is not None,
        "reason": reason,
        "inputs": inputs,
        "components": components,
        "score": period["score"],
        "contribution_sum": contribution_sum,
        "rounding_difference": rounding_difference,
        "change": change,
    }


def _explain_change(
    period: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
    model: Mapping[str, Any],
    current_components: Sequence[Mapping[str, Any]],
    current_contribution_sum: float | None,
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
    previous_components, previous_contribution_sum = _component_explanation_items(previous, model)
    current_by_name = {item["key"]: item for item in current_components}
    previous_by_name = {item["key"]: item for item in previous_components}
    comparable = (
        _periods_comparable(previous, period)
        and previous.get("score") is not None
        and period.get("score") is not None
    )
    if comparable:
        change["score_delta"] = period.get("score_change")
        current_rounding = round(float(period["score"]) - float(current_contribution_sum), 6)
        previous_rounding = round(float(previous["score"]) - float(previous_contribution_sum), 6)
        change["rounding_delta"] = round(current_rounding - previous_rounding, 6)
    for name in _COMPONENTS:
        current_item = current_by_name[name]
        previous_item = previous_by_name[name]
        if comparable:
            current_contribution = current_item["contribution"]
            previous_contribution = previous_item["contribution"]
            current_weight = current_item["effective_weight"]
            previous_weight = previous_item["effective_weight"]
            delta = round(float(current_contribution or 0) - float(previous_contribution or 0), 6)
            weight_delta = round(float(current_weight or 0) - float(previous_weight or 0), 6)
        else:
            current_contribution = previous_contribution = delta = None
            current_weight = previous_weight = weight_delta = None
        change["components"].append({
            "key": name,
            "label": _COMPONENT_LABELS[name],
            "previous_contribution": previous_contribution,
            "current_contribution": current_contribution,
            "delta": delta,
            "previous_effective_weight": previous_weight,
            "current_effective_weight": current_weight,
            "effective_weight_delta": weight_delta,
            "previous_available": bool(previous_item["available"]),
            "current_available": bool(current_item["available"]),
        })
    return change


def _component_explanation_items(
    period: Mapping[str, Any], model: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], float | None]:
    evidence = period["evidence"]
    available_weight = float(evidence["available_weight"])
    result = []
    raw_contributions = []
    for name in _COMPONENTS:
        score = period["components"][name]
        available = score is not None
        weight = model["component_weights"][name]
        effective = (
            weight / available_weight
            if available and available_weight > 0 and period["score"] is not None
            else None
        )
        contribution = float(score) * effective if score is not None and effective is not None else None
        if contribution is not None:
            raw_contributions.append(contribution)
        result.append({
            "key": name,
            "label": _COMPONENT_LABELS[name],
            "score": score,
            "configured_weight": weight,
            "effective_weight": round(effective, 6) if effective is not None else None,
            "contribution": round(contribution, 6) if contribution is not None else None,
            "available": available,
            **({"unavailable_reason": evidence["components"][name]["reason"]} if not available else {}),
        })
    contribution_sum = round(math.fsum(raw_contributions), 6) if raw_contributions else None
    return result, contribution_sum


def _summary_from_document(document: Mapping[str, Any]) -> dict[str, Any]:
    summary = {
        "schema_version": document["schema_version"],
        "repo": document["repo"],
        "source_run_id": document["source_run_id"],
        "period_count": len(document["periods"]),
        "period_start": document["period_start"],
        "period_end": document["period_end"],
        "granularity": "month",
    }
    if "repository_identity" in document:
        summary["repository_identity"] = document["repository_identity"]
    if "source" in document:
        summary["source"] = document["source"]
    return summary


def _validate_document_shape(document: Mapping[str, Any]) -> None:
    if not isinstance(document, Mapping):
        raise CandidateHealthError("candidate health document must be an object")
    version = document.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int) or version not in {1, 2}:
        raise CandidateHealthError("candidate health schema_version is unsupported")
    expected_fields = set(_ROOT_FIELDS)
    if version == 2:
        expected_fields.add("repository_identity")
    if "source" in document:
        expected_fields.add("source")
    if set(document) != expected_fields:
        raise CandidateHealthError("candidate health document fields are invalid")
    if document.get("provisional") is not True:
        raise CandidateHealthError("candidate health provisional marker is invalid")
    candidate = document.get("candidate")
    if not isinstance(candidate, Mapping) or set(candidate) != {
        "version", "status", "calibration_status", "parameter_signature"
    }:
        raise CandidateHealthError("candidate metadata fields are invalid")
    if (
        isinstance(candidate.get("version"), bool)
        or not isinstance(candidate.get("version"), int)
        or candidate.get("version") != _CANDIDATE_VERSION
        or candidate.get("status") != "candidate"
        or candidate.get("calibration_status") != "unvalidated"
        or not isinstance(candidate.get("parameter_signature"), str)
        or not _SIGNATURE_PATTERN.fullmatch(candidate["parameter_signature"])
    ):
        raise CandidateHealthError("candidate metadata is invalid")
    model = _model_from_document(document)
    if candidate["parameter_signature"] != _model_signature(model):
        raise CandidateHealthError("candidate parameter signature is invalid")
    _parse_timestamp(document.get("generated_at"), "generated_at")
    if not isinstance(document.get("repo"), str) or not document["repo"].strip():
        raise CandidateHealthError("candidate repo is invalid")
    if not isinstance(document.get("source_run_id"), str) or not document["source_run_id"]:
        raise CandidateHealthError("candidate source_run_id is invalid")
    if version == 2:
        from project_health.platforms import validate_repository_identity

        if "source" not in document:
            raise CandidateHealthError("schema_version 2 candidate source is required")
        try:
            identity = validate_repository_identity(document.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise CandidateHealthError("candidate repository identity is invalid") from exc
        if identity["path"] != document.get("repo"):
            raise CandidateHealthError("candidate repository identity does not match repo")
    if "source" in document:
        from .coverage import validate_source

        try:
            source = validate_source(
                document["source"],
                repository_identity=document.get("repository_identity") if version == 2 else None,
                repo=document.get("repo"),
            )
        except (TypeError, ValueError) as exc:
            raise CandidateHealthError("candidate source evidence is invalid") from exc
        if source["schema_version"] != version:
            raise CandidateHealthError("candidate source schema_version does not match")
    if not isinstance(document.get("periods"), list):
        raise CandidateHealthError("candidate periods are invalid")
    _validate_scalar(document.get("period_count"), integer=True, minimum=0)
    _validate_scalar(document.get("scored_period_count"), integer=True, minimum=0)
    if document["period_count"] != len(document["periods"]):
        raise CandidateHealthError("candidate period_count is inconsistent")
    for period in document["periods"]:
        _validate_period_shape(period)
    trend = document.get("trend")
    if not isinstance(trend, Mapping) or set(trend) != {"direction", "score_change", "from_period", "to_period"}:
        raise CandidateHealthError("candidate aggregate trend is invalid")
    if trend.get("direction") not in {"up", "down", "stable", "unknown"}:
        raise CandidateHealthError("candidate aggregate trend direction is invalid")
    _validate_optional_change(trend.get("score_change"))
    for key in ("from_period", "to_period"):
        if trend.get(key) is not None:
            _parse_period(trend[key], key)
    _validate_optional_score(document.get("overall_score"))
    _validate_optional_score(document.get("latest_score"))
    if document.get("overall_level") not in {"healthy", "stable", "warning", "risk", "unknown"}:
        raise CandidateHealthError("candidate overall level is invalid")
    if document.get("latest_period") is not None:
        _parse_period(document["latest_period"], "latest_period")
    for key in ("period_start", "period_end"):
        value = document.get(key)
        if value is not None:
            _parse_timestamp(value, key)
    _validate_internal_document(document, model)


def _validate_internal_document(
    document: Mapping[str, Any], model: Mapping[str, Any]
) -> None:
    periods = document["periods"]
    for before, after in zip(periods, periods[1:]):
        if not _periods_consecutive(before["period"], after["period"]):
            raise CandidateHealthError("candidate periods are not continuous")
    expected_summary = _summary_from_document(document)
    required_history = model["candidate_scoring"]["history_months"]
    for index, period in enumerate(periods):
        evidence = period["evidence"]
        synthetic_row = _row_from_evidence(period)
        rebuilt = _score_month(expected_summary, synthetic_row, model)
        if (
            _canonical_json(_evidence_without_temporal(rebuilt["evidence"]))
            != _canonical_json(_evidence_without_temporal(evidence))
            or not _same_number_or_none(period["score"], rebuilt["score"])
            or _canonical_json(period["components"])
            != _canonical_json(rebuilt["components"])
            or period["level"] != _level(rebuilt["score"], model)
        ):
            raise CandidateHealthError("candidate period evidence is internally inconsistent")

        history = evidence["history_basis"]
        # An unavailable baseline has an empty periods list. Do not mistake
        # all([]) for complete history and rebuild it from zero predecessors.
        # A visible full prefix or three visible prior months supplies the
        # context; a filtered prefix retains its self-contained evidence.
        if index >= required_history or periods[0]["evidence"]["comparison_basis"] is None:
            expected_history = _history_basis(period["period"], periods[:index], rebuilt, model)
            if _canonical_json(history) != _canonical_json(expected_history):
                raise CandidateHealthError("candidate history basis does not match prior periods")
        else:
            _validate_history_basis_self_contained(period["period"], rebuilt, history, model)

        basis = evidence["comparison_basis"]
        if index > 0:
            previous_period = periods[index - 1]
            expected_basis = _comparison_basis(previous_period)
            if _canonical_json(basis) != _canonical_json(expected_basis):
                raise CandidateHealthError("candidate comparison basis does not match prior month")
        else:
            _validate_comparison_basis_shape(period["period"], basis)
        expected_change, expected_trend, expected_drivers = _month_change(rebuilt, basis, model)
        if (
            not _same_number_or_none(period["score_change"], expected_change)
            or period["trend"] != expected_trend
            or _canonical_json(period["drivers"]) != _canonical_json(expected_drivers)
        ):
            raise CandidateHealthError("candidate monthly trend evidence is inconsistent")
        if evidence["period_signature"] != _period_signature(period):
            raise CandidateHealthError("candidate period signature is invalid")
    expected = deepcopy(dict(document))
    _set_aggregates(expected, list(periods), model)
    aggregate_fields = (
        "period_start", "period_end", "period_count", "scored_period_count",
        "overall_score", "overall_level", "latest_score", "latest_period", "trend",
    )
    if any(
        _canonical_json(document.get(field)) != _canonical_json(expected.get(field))
        for field in aggregate_fields
    ):
        raise CandidateHealthError("candidate aggregate summary is inconsistent")


def _row_from_evidence(period: Mapping[str, Any]) -> dict[str, Any]:
    evidence = period["evidence"]
    row = {"period": period["period"]}
    for field in _ACTIVITY_FIELDS:
        row[field] = evidence["subitems"][field]["value"]
    row["active_contributor_count"] = evidence["subitems"]["active_contributor_count"]["value"]
    merge = evidence["subitems"]["pr_merge_rate"]
    closed = merge["sample_count"]
    rate = merge["value"]
    row["pr_closed_count"] = closed
    # Preserve the exact stored float ratio without coercing a huge count to
    # float. This synthetic count is used only for internal consistency rebuild.
    row["pr_merged_count"] = None if rate is None or closed is None else Fraction(rate) * closed
    for duration_field, sample_field in (
        ("issue_closed_median_days", "issue_closed_duration_sample_count"),
        ("pr_merged_median_days", "pr_merged_duration_sample_count"),
    ):
        item = evidence["subitems"][duration_field]
        row[duration_field] = item["value"]
        row[sample_field] = item["sample_count"]
    return row


def _evidence_without_temporal(evidence: Mapping[str, Any]) -> dict[str, Any]:
    result = deepcopy(dict(evidence))
    for key in ("history_basis", "comparison_basis", "period_signature"):
        result.pop(key, None)
    return result


def _validate_history_basis_self_contained(
    period: str,
    current: Mapping[str, Any],
    history: Mapping[str, Any],
    model: Mapping[str, Any],
) -> None:
    reason = history["reason"]
    if reason is not None:
        if reason not in {
            "insufficient_history", "history_gap", "history_evidence_missing",
            "activity_unavailable", "input_signature_mismatch",
        } or history["periods"] or history["activity_scores"] or history["activity_signatures"] or history["median"] is not None or history["difference"] is not None:
            raise CandidateHealthError("candidate unavailable history basis is inconsistent")
        return
    required = model["candidate_scoring"]["history_months"]
    expected = _parse_period(period, "period")
    expected_periods = []
    for _ in range(required):
        expected = _previous_month(expected)
        expected_periods.append(expected.strftime("%Y-%m"))
    expected_periods.reverse()
    current_activity = current["evidence"]["components"]["activity"]
    if (
        not current_activity["available"]
        or history["periods"] != expected_periods
        or len(history["activity_scores"]) != required
        or len(history["activity_signatures"]) != required
        or any(signature != current_activity["signature"] for signature in history["activity_signatures"])
    ):
        raise CandidateHealthError("candidate history basis periods or signatures are inconsistent")
    baseline = float(median(history["activity_scores"]))
    if (
        not _same_number_or_none(history["median"], baseline)
        or not _same_number_or_none(history["difference"], round(float(current["components"]["activity"]) - baseline, 2))
    ):
        raise CandidateHealthError("candidate history basis values are inconsistent")


def _validate_comparison_basis_shape(period: str, basis: Any) -> None:
    if basis is None:
        return
    if not isinstance(basis, Mapping) or set(basis) != {
        "period", "score", "components", "input_signature", "component_signatures"
    }:
        raise CandidateHealthError("candidate comparison basis fields are invalid")
    if basis.get("period") != _previous_month(_parse_period(period, "period")).strftime("%Y-%m"):
        raise CandidateHealthError("candidate comparison basis period is invalid")
    _validate_optional_score(basis.get("score"))
    components = basis.get("components")
    if not isinstance(components, Mapping) or set(components) != set(_COMPONENTS):
        raise CandidateHealthError("candidate comparison basis components are invalid")
    for value in components.values():
        _validate_optional_score(value)
    _require_signature(basis.get("input_signature"))
    signatures = basis.get("component_signatures")
    if not isinstance(signatures, Mapping) or set(signatures) != set(_COMPONENTS):
        raise CandidateHealthError("candidate comparison basis signatures are invalid")
    for signature in signatures.values():
        _require_signature(signature)


def _validate_period_shape(period: Any) -> None:
    if not isinstance(period, Mapping) or set(period) != _PERIOD_FIELDS:
        raise CandidateHealthError("candidate period fields are invalid")
    parsed = _parse_period(period.get("period"), "period")
    start = _parse_timestamp(period.get("period_start"), "period_start")
    end = _parse_timestamp(period.get("period_end"), "period_end")
    if start != parsed or end != _next_month(parsed):
        raise CandidateHealthError("candidate period boundaries are invalid")
    _validate_optional_score(period.get("score"))
    if period.get("level") not in {"healthy", "stable", "warning", "risk", "unknown"}:
        raise CandidateHealthError("candidate period level is invalid")
    components = period.get("components")
    if not isinstance(components, Mapping) or set(components) != set(_COMPONENTS):
        raise CandidateHealthError("candidate period components are invalid")
    for value in components.values():
        _validate_optional_score(value)
    if period.get("trend") not in {"baseline", "up", "down", "stable", "unknown"}:
        raise CandidateHealthError("candidate period trend is invalid")
    _validate_optional_change(period.get("score_change"))
    drivers = period.get("drivers")
    if not isinstance(drivers, list):
        raise CandidateHealthError("candidate period drivers are invalid")
    for driver in drivers:
        if not isinstance(driver, Mapping) or set(driver) != {"component", "change", "direction"}:
            raise CandidateHealthError("candidate period driver is invalid")
        if driver.get("component") not in _COMPONENTS or driver.get("direction") not in {"up", "down", "stable"}:
            raise CandidateHealthError("candidate period driver is invalid")
        _validate_scalar(driver.get("change"), minimum=-100, maximum=100)
    evidence = period.get("evidence")
    if not isinstance(evidence, Mapping) or set(evidence) != _EVIDENCE_FIELDS:
        raise CandidateHealthError("candidate period evidence fields are invalid")
    if (
        isinstance(evidence.get("version"), bool)
        or not isinstance(evidence.get("version"), int)
        or evidence.get("version") != _CANDIDATE_VERSION
    ):
        raise CandidateHealthError("candidate evidence version is invalid")
    _require_signature(evidence.get("input_signature"))
    components_evidence = evidence.get("components")
    if not isinstance(components_evidence, Mapping) or set(components_evidence) != set(_COMPONENTS):
        raise CandidateHealthError("candidate component evidence is invalid")
    for component in components_evidence.values():
        if not isinstance(component, Mapping) or set(component) != {"score", "available", "reason", "signature"}:
            raise CandidateHealthError("candidate component evidence fields are invalid")
        _validate_optional_score(component.get("score"))
        if not isinstance(component.get("available"), bool):
            raise CandidateHealthError("candidate component evidence availability is invalid")
        if component.get("reason") is not None and not isinstance(component.get("reason"), str):
            raise CandidateHealthError("candidate component evidence reason is invalid")
        _require_signature(component.get("signature"))
    subitems = evidence.get("subitems")
    expected_items = {
        *_ACTIVITY_FIELDS,
        "active_contributor_count",
        "pr_merge_rate",
        "issue_closed_median_days",
        "pr_merged_median_days",
    }
    if not isinstance(subitems, Mapping) or set(subitems) != expected_items:
        raise CandidateHealthError("candidate subitem evidence is invalid")
    for item in subitems.values():
        if not isinstance(item, Mapping) or set(item) != {
            "value", "score", "sample_count", "available", "reason", "signature"
        }:
            raise CandidateHealthError("candidate subitem evidence fields are invalid")
        _validate_json_number_or_none(item.get("value"))
        _validate_optional_score(item.get("score"))
        if item.get("sample_count") is not None:
            _validate_scalar(item["sample_count"], integer=True, minimum=0)
        if not isinstance(item.get("available"), bool):
            raise CandidateHealthError("candidate subitem availability is invalid")
        if item.get("reason") is not None and not isinstance(item.get("reason"), str):
            raise CandidateHealthError("candidate subitem reason is invalid")
        _require_signature(item.get("signature"))
    _validate_scalar(evidence.get("available_weight"), minimum=0, maximum=1)
    limitation = evidence.get("total_score_limitation")
    if limitation is not None and not isinstance(limitation, str):
        raise CandidateHealthError("candidate score limitation is invalid")
    history = evidence.get("history_basis")
    if not isinstance(history, Mapping) or set(history) != _HISTORY_FIELDS:
        raise CandidateHealthError("candidate history basis is invalid")
    if not all(isinstance(history.get(field), list) for field in ("periods", "activity_scores", "activity_signatures")):
        raise CandidateHealthError("candidate history basis lists are invalid")
    if not (len(history["periods"]) == len(history["activity_scores"]) == len(history["activity_signatures"])):
        raise CandidateHealthError("candidate history basis length is inconsistent")
    for value in history["periods"]:
        _parse_period(value, "history period")
    for value in history["activity_scores"]:
        _validate_scalar(value, minimum=0, maximum=100)
    for value in history["activity_signatures"]:
        _require_signature(value)
    _validate_optional_score(history.get("median"))
    _validate_optional_change(history.get("difference"))
    if history.get("reason") is not None and not isinstance(history.get("reason"), str):
        raise CandidateHealthError("candidate history basis reason is invalid")
    _validate_comparison_basis_shape(period["period"], evidence.get("comparison_basis"))
    _require_signature(evidence.get("period_signature"))


def _count_score(value: Any, anchor: int) -> float | None:
    if not _valid_count_or_none(value) or value is None:
        return None
    if value == 0:
        return 0.0
    # Algebraically equivalent to 100*3*x/(a+3*x), without overflowing 3*x.
    ratio = anchor / (3 * value)
    return round(100.0 / (1.0 + ratio), 2)


def _duration_score(value: Any) -> float | None:
    if not _valid_number_or_none(value) or value is None:
        return None
    return round(max(0.0, 1.0 - float(value) / 30.0) * 100.0, 2)


def _valid_count_or_none(value: Any) -> bool:
    return value is None or (
        not isinstance(value, bool) and isinstance(value, int) and value >= 0
    )


def _valid_number_or_none(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value)) and float(value) >= 0
    except OverflowError:
        return False


def _average(values: Sequence[float] | Any) -> float | None:
    values = list(values)
    return round(math.fsum(float(value) for value in values) / len(values), 2) if values else None


def _first_reason(reasons: Any) -> str:
    for reason in reasons:
        if reason is not None:
            return str(reason)
    return "evidence_unavailable"


def _level(score: float | None, model: Mapping[str, Any]) -> str:
    if score is None:
        return "unknown"
    thresholds = model["level_thresholds"]
    if score >= thresholds["healthy"]:
        return "healthy"
    if score >= thresholds["stable"]:
        return "stable"
    if score >= thresholds["warning"]:
        return "warning"
    return "risk"


def _trend(change: float | None, model: Mapping[str, Any]) -> str:
    if change is None:
        return "unknown"
    threshold = model["trend_threshold"]
    if change >= threshold:
        return "up"
    if change <= -threshold:
        return "down"
    return "stable"


def _format_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_timestamp(value: Any, location: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise CandidateHealthError(f"{location} must be a timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise CandidateHealthError(f"{location} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise CandidateHealthError(f"{location} must use UTC")
    return parsed.astimezone(timezone.utc)


def _parse_period(value: Any, location: str) -> datetime:
    if not isinstance(value, str):
        raise CandidateHealthError(f"{location} must use YYYY-MM")
    match = _PERIOD_PATTERN.fullmatch(value)
    if match is None:
        raise CandidateHealthError(f"{location} must use YYYY-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise CandidateHealthError(f"{location} month is invalid")
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)


def _previous_month(value: datetime) -> datetime:
    if value.month == 1:
        return datetime(value.year - 1, 12, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month - 1, 1, tzinfo=timezone.utc)


def _periods_consecutive(first: Any, second: Any) -> bool:
    try:
        return _next_month(_parse_period(first, "period")) == _parse_period(second, "period")
    except CandidateHealthError:
        return False


def _validate_scalar(
    value: Any,
    *,
    integer: bool = False,
    minimum: float | int | None = None,
    maximum: float | int | None = None,
) -> None:
    if integer:
        if isinstance(value, bool) or not isinstance(value, int):
            raise CandidateHealthError("candidate numeric field is invalid")
        number: int | float = value
    else:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise CandidateHealthError("candidate numeric field is invalid")
        try:
            number = float(value)
        except OverflowError as exc:
            raise CandidateHealthError("candidate numeric field is invalid") from exc
        if not math.isfinite(number):
            raise CandidateHealthError("candidate numeric field is out of range")
    if minimum is not None and number < minimum or maximum is not None and number > maximum:
        raise CandidateHealthError("candidate numeric field is out of range")


def _validate_json_number_or_none(value: Any) -> None:
    if value is None:
        return
    _validate_scalar(value, integer=isinstance(value, int) and not isinstance(value, bool))


def _validate_optional_score(value: Any) -> None:
    if value is not None:
        _validate_scalar(value, minimum=0, maximum=100)


def _validate_optional_change(value: Any) -> None:
    if value is not None:
        _validate_scalar(value, minimum=-100, maximum=100)


def _require_signature(value: Any) -> None:
    if not isinstance(value, str) or _SIGNATURE_PATTERN.fullmatch(value) is None:
        raise CandidateHealthError("candidate evidence signature is invalid")


def _model_signature(model: Mapping[str, Any]) -> str:
    return sha256(_canonical_json(model).encode("utf-8")).hexdigest()


def _hash(value: Any) -> str:
    return sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise CandidateHealthError("candidate JSON value is invalid") from exc


def _same_number_or_none(first: Any, second: Any) -> bool:
    if first is None or second is None:
        return first is None and second is None
    return not isinstance(first, bool) and not isinstance(second, bool) and isinstance(first, (int, float)) and isinstance(second, (int, float)) and math.isclose(float(first), float(second), rel_tol=0.0, abs_tol=1e-9)
