"""Calculate a transparent baseline health score from monthly metrics."""

from __future__ import annotations

import json
import math
import re
import statistics
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any

from project_health.platforms import validate_repository_identity
from .coverage import validate_source


DEFAULT_MODEL_NAME = "baseline-v1"
MODEL_NAME = DEFAULT_MODEL_NAME
SCORE_MIN = 0.0
SCORE_MAX = 100.0
TREND_THRESHOLD = 5.0
DURATION_CAP_DAYS = 30.0
COMPONENT_WEIGHTS = {
    "activity": 0.40,
    "collaboration": 0.35,
    "responsiveness": 0.25,
}
LEVEL_THRESHOLDS = {
    "healthy": 80.0,
    "stable": 60.0,
    "warning": 40.0,
}
ACTIVITY_CAPS = {
    "commit_count": 10,
    "issue_opened_count": 10,
    "pr_opened_count": 10,
    "release_count": 1,
}
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
_COUNT_FIELDS = (
    "commit_count",
    "issue_opened_count",
    "issue_closed_count",
    "pr_opened_count",
    "pr_closed_count",
    "pr_merged_count",
    "active_contributor_count",
    "release_count",
    "issue_closed_duration_sample_count",
    "pr_merged_duration_sample_count",
)
_OPTIONAL_NUMBER_FIELDS = (
    "pr_merge_rate",
    "issue_closed_median_days",
    "pr_merged_median_days",
)
_COMPONENT_NAMES = ("activity", "collaboration", "responsiveness")
_LEVEL_NAMES = ("healthy", "stable", "warning")
_MODEL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_DEFAULT_CONFIG_FILE = (
    Path(__file__).resolve().parents[3] / "config" / "health_models.json"
)


class HealthError(RuntimeError):
    """Raised when a curated metrics run cannot be scored."""


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


@dataclass(frozen=True)
class HealthModelConfig:
    """Validated, immutable parameters for one health scoring model."""

    name: str
    component_weights: Mapping[str, float]
    activity_caps: Mapping[str, int]
    active_contributor_cap: int
    duration_cap_days: float
    level_thresholds: Mapping[str, float]
    trend_threshold: float
    relative_scoring: Mapping[str, Any] | None = None
    candidate_scoring: Mapping[str, Any] | None = None

    @classmethod
    def from_mapping(
        cls,
        name: str,
        value: Mapping[str, Any],
        *,
        allow_legacy_active_cap: bool = False,
    ) -> "HealthModelConfig":
        if not isinstance(value, Mapping):
            raise HealthError(f"model {name} must be an object")
        if not isinstance(name, str) or _MODEL_NAME_PATTERN.fullmatch(name) is None:
            raise HealthError("model name is invalid")

        component_weights = _validated_number_mapping(
            value.get("component_weights"),
            "component_weights",
            _COMPONENT_NAMES,
            minimum=0.0,
            maximum=1.0,
        )
        if not math.isclose(
            sum(component_weights.values()),
            1.0,
            rel_tol=0.0,
            abs_tol=1e-6,
        ):
            raise HealthError(f"model {name} component weights must sum to 1")

        activity_caps = _validated_integer_mapping(
            value.get("activity_caps"),
            "activity_caps",
            tuple(ACTIVITY_CAPS),
            minimum=1,
        )
        if "active_contributor_cap" not in value:
            if not allow_legacy_active_cap:
                raise HealthError(f"model {name} active_contributor_cap is missing")
            active_cap = 5
        else:
            active_cap = value["active_contributor_cap"]
        _validate_positive_integer(active_cap, "active_contributor_cap")

        duration_cap = value.get("duration_cap_days")
        _validate_positive_number(duration_cap, "duration_cap_days")

        level_thresholds = _validated_number_mapping(
            value.get("level_thresholds"),
            "level_thresholds",
            _LEVEL_NAMES,
            minimum=0.0,
            maximum=100.0,
        )
        if not (
            level_thresholds["healthy"]
            > level_thresholds["stable"]
            > level_thresholds["warning"]
        ):
            raise HealthError(f"model {name} level thresholds must be descending")

        trend_threshold = value.get("trend_threshold")
        _validate_positive_number(trend_threshold, "trend_threshold")

        relative_scoring = _validated_relative_scoring(
            value.get("relative_scoring"), name
        )

        candidate_scoring = None
        if name == "candidate-v1":
            from .candidate_health import validate_candidate_config
            try:
                candidate_scoring = MappingProxyType(
                    validate_candidate_config(value.get("candidate_scoring"))
                )
            except (TypeError, ValueError) as exc:
                raise HealthError("candidate-v1 candidate_scoring is invalid") from exc
            if relative_scoring is not None:
                raise HealthError("candidate-v1 cannot use relative_scoring")
        elif "candidate_scoring" in value:
            raise HealthError("candidate_scoring is only supported by candidate-v1")

        return cls(
            name=name,
            component_weights=MappingProxyType(component_weights),
            activity_caps=MappingProxyType(activity_caps),
            active_contributor_cap=int(active_cap),
            duration_cap_days=float(duration_cap),
            level_thresholds=MappingProxyType(level_thresholds),
            trend_threshold=float(trend_threshold),
            relative_scoring=relative_scoring,
            candidate_scoring=candidate_scoring,
        )

    def as_output(self) -> dict[str, Any]:
        """Return JSON-serializable model metadata embedded in health output."""

        output = {
            "name": self.name,
            "score_range": [SCORE_MIN, SCORE_MAX],
            "component_weights": dict(self.component_weights),
            "activity_caps": dict(self.activity_caps),
            "active_contributor_cap": self.active_contributor_cap,
            "duration_cap_days": self.duration_cap_days,
            "level_thresholds": dict(self.level_thresholds),
            "trend_threshold": self.trend_threshold,
        }
        if self.relative_scoring is not None:
            output["relative_scoring"] = dict(self.relative_scoring)
        if self.candidate_scoring is not None:
            output["candidate_scoring"] = dict(self.candidate_scoring)
        return output


def load_model_config(
    model_name: str = DEFAULT_MODEL_NAME,
    config_file: Path | None = None,
) -> HealthModelConfig:
    """Load and validate one model from the versioned JSON configuration."""

    if (
        not isinstance(model_name, str)
        or _MODEL_NAME_PATTERN.fullmatch(model_name) is None
    ):
        raise HealthError("model name is invalid")
    path = Path(config_file) if config_file is not None else _DEFAULT_CONFIG_FILE
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HealthError(f"unable to read model configuration: {path}") from exc
    if not isinstance(document, Mapping):
        raise HealthError("model configuration must be a JSON object")
    if document.get("schema_version") != 1:
        raise HealthError("model configuration schema_version must be 1")
    models = document.get("models")
    if not isinstance(models, Mapping):
        raise HealthError("model configuration models must be an object")
    model = models.get(model_name)
    if not isinstance(model, Mapping):
        raise HealthError(f"unknown health model: {model_name}")
    return HealthModelConfig.from_mapping(model_name, model)


def calculate_health(
    input_dir: Path,
    output_file: Path | None = None,
    model_name: str = DEFAULT_MODEL_NAME,
    config_file: Path | None = None,
) -> Path:
    """Calculate and atomically write health scores for one metrics run."""

    source_dir = Path(input_dir)
    summary, rows = _read_input(source_dir)
    config = load_model_config(model_name, config_file)
    target = (
        Path(output_file)
        if output_file is not None
        else source_dir / _default_output_name(config.name)
    )
    if target.exists():
        raise HealthError(f"output file already exists: {target}")

    result = _build_result(summary, rows, config, source_dir=source_dir)
    _write_json_atomic(target, result)
    return target


def select_health_periods(
    document: Mapping[str, Any],
    start_period: str | None = None,
    end_period: str | None = None,
) -> dict[str, Any]:
    """Return a health document rebuilt for an inclusive monthly range."""

    model = document.get("model")
    if isinstance(model, Mapping) and model.get("name") == "candidate-v1":
        from .candidate_health import select_candidate_periods
        return select_candidate_periods(document, start_period, end_period)
    periods = document.get("periods")
    if not isinstance(periods, list):
        raise HealthError("health document periods are invalid")
    if start_period is not None:
        _parse_period(start_period, "start_period")
    if end_period is not None:
        _parse_period(end_period, "end_period")
    if start_period is not None and end_period is not None and start_period > end_period:
        raise HealthError("start_period must not be after end_period")

    selected = [
        period
        for period in periods
        if (start_period is None or period.get("period", "") >= start_period)
        and (end_period is None or period.get("period", "") <= end_period)
    ]
    return _build_health_view(
        document,
        selected,
        _config_from_health_document(document),
    )


def _default_output_name(model_name: str) -> str:
    if model_name == DEFAULT_MODEL_NAME:
        return "health.json"
    if model_name == "calibrated-v1":
        return "health-calibrated.json"
    return f"health-{model_name}.json"


def _config_from_health_document(
    document: Mapping[str, Any],
) -> HealthModelConfig:
    model = document.get("model")
    if not isinstance(model, Mapping):
        raise HealthError("health document model is invalid")
    name = model.get("name")
    if not isinstance(name, str):
        raise HealthError("health document model name is invalid")
    return HealthModelConfig.from_mapping(
        name,
        model,
        allow_legacy_active_cap=True,
    )


def _validated_number_mapping(
    value: Any,
    field_name: str,
    expected_keys: tuple[str, ...],
    *,
    minimum: float,
    maximum: float,
) -> dict[str, float]:
    if not isinstance(value, Mapping) or set(value) != set(expected_keys):
        raise HealthError(f"{field_name} has invalid keys")
    result: dict[str, float] = {}
    for key in expected_keys:
        number = value.get(key)
        if (
            not _is_finite_number(number)
            or not minimum <= number <= maximum
        ):
            raise HealthError(f"{field_name}.{key} is invalid")
        result[key] = float(number)
    return result


def _validated_integer_mapping(
    value: Any,
    field_name: str,
    expected_keys: tuple[str, ...],
    *,
    minimum: int,
) -> dict[str, int]:
    if not isinstance(value, Mapping) or set(value) != set(expected_keys):
        raise HealthError(f"{field_name} has invalid keys")
    result: dict[str, int] = {}
    for key in expected_keys:
        number = value.get(key)
        if isinstance(number, bool) or not isinstance(number, int) or number < minimum:
            raise HealthError(f"{field_name}.{key} is invalid")
        result[key] = number
    return result


def _validate_positive_integer(value: Any, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise HealthError(f"{field_name} must be a positive integer")


def _validate_positive_number(value: Any, field_name: str) -> None:
    if (
        not _is_finite_number(value)
        or value <= 0
    ):
        raise HealthError(f"{field_name} must be a positive number")


def _build_health_view(
    document: Mapping[str, Any],
    source_periods: list[Any],
    config: HealthModelConfig,
) -> dict[str, Any]:
    periods: list[dict[str, Any]] = []
    previous_components: dict[str, float | None] | None = None
    previous_score: float | None = None
    has_previous_period = False

    for source_period in source_periods:
        if not isinstance(source_period, Mapping):
            raise HealthError("health document period is invalid")
        components = source_period.get("components")
        if not isinstance(components, Mapping):
            raise HealthError("health document period components are invalid")
        current_components = {
            name: components.get(name)
            for name in config.component_weights
        }
        score = source_period.get("score")
        if score is not None and (
            isinstance(score, bool) or not isinstance(score, (int, float))
        ):
            raise HealthError("health document period score is invalid")
        score_change = _difference(score, previous_score)
        period = dict(source_period)
        period["components"] = current_components
        period["trend"] = (
            _trend(score_change, config) if has_previous_period else "baseline"
        )
        period["score_change"] = score_change
        period["drivers"] = _drivers(previous_components, current_components, config)
        periods.append(period)
        previous_components = current_components
        previous_score = float(score) if score is not None else None
        has_previous_period = True

    scored_periods = [period for period in periods if period.get("score") is not None]
    scores = [float(period["score"]) for period in scored_periods]
    overall_score = _rounded(sum(scores) / len(scores)) if scores else None
    first = scored_periods[0] if scored_periods else None
    last = scored_periods[-1] if scored_periods else None
    overall_change = (
        _difference(last["score"], first["score"])
        if first is not None and last is not None and len(scored_periods) > 1
        else None
    )

    result = dict(document)
    result.update(
        {
            "period_start": periods[0]["period_start"] if periods else None,
            "period_end": periods[-1]["period_end"] if periods else None,
            "period_count": len(periods),
            "scored_period_count": len(scored_periods),
            "overall_score": overall_score,
            "overall_level": _level(overall_score, config),
            "latest_score": last["score"] if last is not None else None,
            "latest_period": last["period"] if last is not None else None,
            "trend": {
                "direction": (
                    _trend(overall_change, config)
                    if overall_change is not None
                    else "unknown"
                ),
                "score_change": overall_change,
                "from_period": first["period"] if first is not None else None,
                "to_period": last["period"] if last is not None else None,
            },
            "periods": periods,
        }
    )
    return result


def _read_input(source_dir: Path) -> tuple[Mapping[str, Any], list[dict[str, Any]]]:
    if not source_dir.is_dir():
        raise HealthError(f"input directory does not exist: {source_dir}")

    summary = _read_json_object(source_dir / "summary.json", "summary")
    metrics_path = source_dir / "metrics.jsonl"
    if not metrics_path.is_file():
        raise HealthError(f"metrics file does not exist: {metrics_path}")

    repo = summary.get("repo")
    source_run_id = summary.get("source_run_id")
    if not isinstance(repo, str) or not repo.strip():
        raise HealthError("summary repo is missing")
    if not isinstance(source_run_id, str) or not source_run_id:
        raise HealthError("summary source_run_id is missing")
    if source_run_id != source_dir.name:
        raise HealthError("source_run_id does not match the input directory")
    schema_version = summary.get("schema_version")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        raise HealthError("summary schema_version is invalid")
    if schema_version == 1:
        if _REPOSITORY_PATTERN.fullmatch(repo) is None:
            raise HealthError("summary repo must use the owner/name format")
        expected_parent = repo.replace("/", "__", 1)
        if source_dir.parent.name != expected_parent:
            raise HealthError("repository directory does not match summary repo")
        repository_identity = None
        source = summary.get("source")
        if isinstance(source, Mapping) and "commit_time_basis" in source:
            try:
                if validate_source(source, repo=repo)["schema_version"] != 1:
                    raise ValueError("summary source schema does not match")
            except (TypeError, ValueError) as exc:
                raise HealthError("summary source is invalid") from exc
    elif schema_version == 2:
        try:
            repository_identity = validate_repository_identity(summary.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise HealthError("summary repository_identity is invalid") from exc
        if repository_identity["path"] != repo:
            raise HealthError("summary repo does not match repository_identity")
        if source_dir.parent.name != repository_identity["repository_id"]:
            raise HealthError("repository directory does not match repository_identity")
        try:
            if summary.get("source") is None:
                raise ValueError("v2 summary source is missing")
            validate_source(summary.get("source"), repository_identity=summary.get("repository_identity"), repo=summary.get("repo"))
        except (TypeError, ValueError) as exc:
            raise HealthError("summary source is invalid") from exc
    else:
        raise HealthError("summary schema_version is unsupported")
    if summary.get("granularity") != "month":
        raise HealthError("summary granularity must be month")

    period_count = _non_negative_int(summary.get("period_count"), "period_count")
    rows = _read_metric_rows(
        metrics_path,
        repo,
        source_run_id,
        schema_version=schema_version,
        repository_id=repository_identity["repository_id"] if repository_identity else None,
    )
    if period_count != len(rows):
        raise HealthError("summary period_count does not match metrics rows")

    _validate_period_range(summary, rows)
    return summary, rows


def _read_json_object(path: Path, name: str) -> Mapping[str, Any]:
    if not path.is_file():
        raise HealthError(f"{name} file does not exist: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HealthError(f"unable to read {name} file: {path}") from exc
    if not isinstance(value, Mapping):
        raise HealthError(f"{name} must be a JSON object")
    return value


def _read_metric_rows(
    path: Path,
    repo: str,
    source_run_id: str,
    *,
    schema_version: int = 1,
    repository_id: str | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        handle = path.open("r", encoding="utf-8")
    except OSError as exc:
        raise HealthError(f"unable to read metrics file: {path}") from exc

    with handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise HealthError(f"metrics.jsonl:{line_number} is empty")
            try:
                row = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise HealthError(
                    f"metrics.jsonl:{line_number} is not valid JSON"
                ) from exc
            if not isinstance(row, dict):
                raise HealthError(f"metrics.jsonl:{line_number} must be an object")
            _validate_metric_row(
                row,
                repo,
                source_run_id,
                line_number,
                schema_version=schema_version,
                repository_id=repository_id,
            )
            rows.append(row)
    return rows


def _validate_metric_row(
    row: Mapping[str, Any],
    repo: str,
    source_run_id: str,
    line_number: int,
    *,
    schema_version: int = 1,
    repository_id: str | None = None,
) -> None:
    location = f"metrics.jsonl:{line_number}"
    if row.get("schema_version") != schema_version:
        raise HealthError(f"{location} schema_version does not match the summary")
    if row.get("repo") != repo:
        raise HealthError(f"{location} has an unexpected repo")
    if row.get("source_run_id") != source_run_id:
        raise HealthError(f"{location} has an unexpected source_run_id")
    if schema_version == 2 and row.get("repository_id") != repository_id:
        raise HealthError(f"{location} has an unexpected repository_id")

    period = row.get("period")
    period_start = _parse_timestamp(row.get("period_start"), "period_start", location)
    period_end = _parse_timestamp(row.get("period_end"), "period_end", location)
    month_start = _parse_period(period, location)
    if period_start != month_start or period_end != _next_month(month_start):
        raise HealthError(f"{location} period boundaries are invalid")

    for field_name in _COUNT_FIELDS:
        value = row.get(field_name)
        if schema_version == 2 and value is None:
            continue
        _non_negative_int(value, field_name, location)
    for field_name in _OPTIONAL_NUMBER_FIELDS:
        value = row.get(field_name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HealthError(f"{location} {field_name} must be a number or null")
        if not _is_finite_number(value) or value < 0:
            raise HealthError(f"{location} {field_name} must be non-negative and finite")
        if field_name == "pr_merge_rate" and value > 1:
            raise HealthError(f"{location} pr_merge_rate must be between 0 and 1")

    for sample_field, median_field in (
        ("issue_closed_duration_sample_count", "issue_closed_median_days"),
        ("pr_merged_duration_sample_count", "pr_merged_median_days"),
    ):
        if row[sample_field] is None and row[median_field] is not None:
            raise HealthError(f"{location} {median_field} cannot exist without sample coverage")

    if row["issue_closed_duration_sample_count"] == 0 and row["issue_closed_median_days"] is not None:
        raise HealthError(f"{location} issue duration has no samples")
    if row["pr_merged_duration_sample_count"] == 0 and row["pr_merged_median_days"] is not None:
        raise HealthError(f"{location} PR duration has no samples")
    if row["issue_closed_duration_sample_count"] is not None and row["issue_closed_duration_sample_count"] > 0 and row["issue_closed_median_days"] is None:
        raise HealthError(f"{location} issue duration is missing its median")
    if row["pr_merged_duration_sample_count"] is not None and row["pr_merged_duration_sample_count"] > 0 and row["pr_merged_median_days"] is None:
        raise HealthError(f"{location} PR duration is missing its median")


def _validate_period_range(
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
) -> None:
    period_start = summary.get("period_start")
    period_end = summary.get("period_end")
    if not rows:
        if period_start is not None or period_end is not None:
            raise HealthError("empty metrics must have an empty summary period")
        return

    first_start = _parse_timestamp(period_start, "period_start", "summary")
    last_end = _parse_timestamp(period_end, "period_end", "summary")
    if first_start != _parse_timestamp(rows[0]["period_start"], "period_start"):
        raise HealthError("summary period_start does not match metrics")
    if last_end != _parse_timestamp(rows[-1]["period_end"], "period_end"):
        raise HealthError("summary period_end does not match metrics")

    for previous, current in zip(rows, rows[1:]):
        if previous["period_end"] != current["period_start"]:
            raise HealthError("metrics periods must be ordered and contiguous")


def _build_result(
    summary: Mapping[str, Any],
    rows: list[dict[str, Any]],
    config: HealthModelConfig,
    *,
    source_dir: Path | None = None,
) -> dict[str, Any]:
    if config.name == "candidate-v1":
        from .candidate_health import build_candidate_result
        return build_candidate_result(summary, rows, config)
    relative = config.relative_scoring
    applicability: dict[str, str] = {}
    activity_fields: tuple[str, ...] = tuple(config.activity_caps)
    medians: dict[str, float] = {}
    low_flags: list[bool] = []
    low_line: float | None = None

    if relative is not None:
        if source_dir is not None:
            applicability = _load_applicability(source_dir, summary)
        activity_fields = _relative_activity_fields(config, applicability)
        medians = _window_medians(
            rows, activity_fields + ("active_contributor_count",)
        )
        totals = [_activity_total(row, applicability) for row in rows]
        median_total = statistics.median(totals) if totals else 0.0
        low_line = max(
            median_total * float(relative["low_activity_ratio"]),
            float(relative["low_activity_absolute_floor"]),
        )
        low_flags = [total < low_line for total in totals]

    periods: list[dict[str, Any]] = []
    previous_components: dict[str, float | None] | None = None
    previous_score: float | None = None

    for index, row in enumerate(rows):
        if relative is None:
            components = _component_scores(row, config)
        else:
            components = _relative_component_scores(
                row, activity_fields, medians, applicability, config, relative
            )
        score = _weighted_score(components, config)
        score_change = _difference(score, previous_score)
        level = _level(score, config)
        capped = False
        if relative is not None and _low_activity_streak(
            low_flags, index, int(relative["low_activity_streak_months"])
        ):
            if level in ("healthy", "stable"):
                level = "warning"
                capped = True
        entry = {
            "period": row["period"],
            "period_start": row["period_start"],
            "period_end": row["period_end"],
            "score": score,
            "level": level,
            "components": components,
            "trend": (
                "baseline"
                if previous_score is None
                else _trend(score_change, config)
            ),
            "score_change": score_change,
            "drivers": _drivers(previous_components, components, config),
        }
        if relative is not None:
            entry["low_activity_capped"] = capped
        periods.append(entry)
        previous_components = components
        previous_score = score

    scored_periods = [item for item in periods if item["score"] is not None]
    scores = [item["score"] for item in scored_periods]
    overall_score = _rounded(sum(scores) / len(scores)) if scores else None
    first = scored_periods[0] if scored_periods else None
    last = scored_periods[-1] if scored_periods else None
    overall_change = (
        _difference(last["score"], first["score"])
        if first is not None and last is not None and first is not last
        else None
    )

    result = {
        "schema_version": summary.get("schema_version", 1),
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "model": config.as_output(),
        "period_start": summary.get("period_start"),
        "period_end": summary.get("period_end"),
        "period_count": len(periods),
        "scored_period_count": len(scored_periods),
        "overall_score": overall_score,
        "overall_level": _level(overall_score, config),
        "latest_score": last["score"] if last is not None else None,
        "latest_period": last["period"] if last is not None else None,
        "trend": {
            "direction": (
                _trend(overall_change, config)
                if overall_change is not None
                else "unknown"
            ),
            "score_change": overall_change,
            "from_period": first["period"] if first is not None else None,
            "to_period": last["period"] if last is not None else None,
        },
        "periods": periods,
    }
    if relative is not None:
        result["applicability"] = dict(applicability)
        result["relative_basis"] = {
            "basis": relative["basis"],
            "midpoint_score": relative["midpoint_score"],
            "activity_fields": list(activity_fields),
            "medians": dict(medians),
            "low_activity_line": low_line,
            "low_activity_absolute_floor": relative["low_activity_absolute_floor"],
        }
    if summary.get("schema_version") == 2:
        result["repository_identity"] = summary["repository_identity"]
    source = summary.get("source")
    if isinstance(source, Mapping) and (summary.get("schema_version") == 2 or "commit_time_basis" in source):
        result["source"] = source
    return result


def _component_scores(
    row: Mapping[str, Any],
    config: HealthModelConfig,
) -> dict[str, float | None]:
    activity_inputs = [row.get(field_name) for field_name in config.activity_caps]
    activity = (
        _average(
            _capped_score(row[field_name], cap)
            for field_name, cap in config.activity_caps.items()
        )
        if all(value is not None for value in activity_inputs)
        else None
    )

    active_contributor_count = row.get("active_contributor_count")
    collaboration_values = (
        [_capped_score(active_contributor_count, config.active_contributor_cap)]
        if active_contributor_count is not None
        else []
    )
    if row.get("pr_merge_rate") is not None:
        collaboration_values.append(round(float(row["pr_merge_rate"]) * 100, 2))

    responsiveness_values = [
        _duration_score(row["issue_closed_median_days"], config.duration_cap_days),
        _duration_score(row["pr_merged_median_days"], config.duration_cap_days),
    ]
    responsiveness = _average(value for value in responsiveness_values if value is not None)
    return {
        "activity": activity,
        "collaboration": (
            _average(collaboration_values)
            if active_contributor_count is not None
            else None
        ),
        "responsiveness": responsiveness,
    }


def _weighted_score(
    components: Mapping[str, float | None],
    config: HealthModelConfig,
) -> float | None:
    available = [
        (value, config.component_weights[name])
        for name, value in components.items()
        if value is not None
    ]
    if not available:
        return None
    weight_total = sum(weight for _, weight in available)
    if weight_total <= 0:
        return None
    if weight_total < sys.float_info.min:
        # Normalize before multiplying when the available weights are subnormal.
        return _rounded(math.fsum(value * (weight / weight_total) for value, weight in available))
    # Keep ordinary arithmetic/rounding identical to existing frozen results.
    weighted_total = sum(value * weight for value, weight in available)
    return _rounded(weighted_total / weight_total)


def _capped_score(value: int | float, cap: int | float) -> float:
    if value >= cap:
        return SCORE_MAX
    try:
        ratio = value / cap
    except OverflowError:
        # A finite float divided by an unbounded integer cap cannot coerce the
        # denominator to float. The exact ratio is <1, so its float is bounded.
        ratio = float(Fraction(value) / Fraction(cap))
    return _rounded(ratio * 100)


def _duration_score(
    value: int | float | None,
    duration_cap_days: float,
) -> float | None:
    if value is None:
        return None
    return _rounded(max(0.0, 1.0 - float(value) / duration_cap_days) * 100)


_RELATIVE_BASIS = "window_median"


def _validated_relative_scoring(
    value: Any, model_name: str
) -> Mapping[str, Any] | None:
    """Validate the optional relative-scoring block of one model definition."""

    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise HealthError(f"model {model_name} relative_scoring must be an object")
    if value.get("basis") != _RELATIVE_BASIS:
        raise HealthError(
            f"model {model_name} relative_scoring basis must be {_RELATIVE_BASIS!r}"
        )
    midpoint = value.get("midpoint_score")
    _validate_positive_number(midpoint, "relative_scoring.midpoint_score")
    if not SCORE_MIN < float(midpoint) < SCORE_MAX:
        raise HealthError("relative_scoring.midpoint_score must be between 0 and 100")
    samples = value.get("min_duration_samples")
    _validate_positive_integer(samples, "relative_scoring.min_duration_samples")
    streak = value.get("low_activity_streak_months")
    _validate_positive_integer(streak, "relative_scoring.low_activity_streak_months")
    ratio = value.get("low_activity_ratio")
    _validate_positive_number(ratio, "relative_scoring.low_activity_ratio")
    if not 0.0 < float(ratio) <= 1.0:
        raise HealthError("relative_scoring.low_activity_ratio must be in (0, 1]")
    floor = value.get("low_activity_absolute_floor")
    _validate_positive_number(floor, "relative_scoring.low_activity_absolute_floor")
    return MappingProxyType(
        {
            "basis": _RELATIVE_BASIS,
            "midpoint_score": float(midpoint),
            "min_duration_samples": int(samples),
            "low_activity_streak_months": int(streak),
            "low_activity_ratio": float(ratio),
            "low_activity_absolute_floor": float(floor),
        }
    )


def _load_applicability(
    source_dir: Path, summary: Mapping[str, Any]
) -> dict[str, str]:
    """Classify issues/releases applicability from the collection manifest.

    ``absent``     the platform has no such resource (fetched == 0)
    ``not_used``   the resource exists but nothing new fell inside the window
    ``applicable`` normal

    An empty mapping means no manifest could be read; every field then stays
    applicable and the absolute scoring path is preserved.
    """

    run_id = source_dir.name
    slug = source_dir.parent.name
    data_root = source_dir.parents[2] if len(source_dir.parents) > 2 else source_dir.parent
    manifest_path = data_root / "raw" / slug / run_id / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    resources = document.get("resources")
    if not isinstance(resources, Mapping):
        return {}
    result: dict[str, str] = {}
    for resource in ("issues", "releases"):
        entry = resources.get(resource)
        if not isinstance(entry, Mapping):
            continue
        fetched = entry.get("fetched")
        written = entry.get("written")
        if not isinstance(fetched, int) or not isinstance(written, int):
            continue
        if fetched == 0:
            result[resource] = "absent"
        elif written == 0:
            result[resource] = "not_used"
        else:
            result[resource] = "applicable"
    return result


def _relative_activity_fields(
    config: HealthModelConfig, applicability: Mapping[str, str]
) -> tuple[str, ...]:
    """Activity fields that remain in the score after applicability filtering."""

    fields = ["commit_count", "pr_opened_count"]
    if applicability.get("issues", "applicable") == "applicable":
        fields.append("issue_opened_count")
    if applicability.get("releases", "applicable") == "applicable":
        fields.append("release_count")
    return tuple(fields)


def _window_medians(
    rows: list[dict[str, Any]], fields: tuple[str, ...]
) -> dict[str, float]:
    medians: dict[str, float] = {}
    for field in fields:
        values = [row[field] for row in rows if row.get(field) is not None]
        medians[field] = statistics.median(values) if values else 0.0
    return medians


def _relative_score(value: int | float, median: float, midpoint: float) -> float:
    """Map value/median onto a score: 0 -> 0, 1 (median) -> midpoint, >=2 -> 100."""

    ratio = float(value) / float(median)
    if ratio <= 1.0:
        return _rounded(ratio * midpoint)
    return _rounded(min(midpoint + (ratio - 1.0) * (SCORE_MAX - midpoint), SCORE_MAX))


def _activity_total(row: Mapping[str, Any], applicability: Mapping[str, str]) -> int:
    total = int(row.get("commit_count") or 0) + int(row.get("pr_opened_count") or 0)
    if applicability.get("issues", "applicable") == "applicable":
        total += int(row.get("issue_opened_count") or 0)
    return total


def _low_activity_streak(flags: list[bool], index: int, months: int) -> bool:
    if months <= 0 or index + 1 < months:
        return False
    return all(flags[index - offset] for offset in range(months))


def _relative_component_scores(
    row: Mapping[str, Any],
    fields: tuple[str, ...],
    medians: Mapping[str, float],
    applicability: Mapping[str, str],
    config: HealthModelConfig,
    settings: Mapping[str, Any],
) -> dict[str, float | None]:
    """Component scores on the window-median basis.

    A field whose window median is zero falls back to the absolute capped score
    instead of dropping the whole component, so projects without a stable
    activity level are still measured against the v1 baseline.
    """

    midpoint = float(settings["midpoint_score"])
    min_samples = int(settings["min_duration_samples"])

    activity_values: list[float] = []
    for field in fields:
        value = row.get(field)
        if value is None:
            continue
        median = medians.get(field, 0.0)
        if median <= 0:
            cap = config.activity_caps.get(field)
            if cap is None:
                continue
            activity_values.append(_capped_score(value, cap))
        else:
            activity_values.append(_relative_score(value, median, midpoint))
    activity = _average(activity_values)

    collaboration_values: list[float] = []
    contributor = row.get("active_contributor_count")
    if contributor is not None:
        median = medians.get("active_contributor_count", 0.0)
        if median <= 0:
            collaboration_values.append(
                _capped_score(contributor, config.active_contributor_cap)
            )
        else:
            collaboration_values.append(_relative_score(contributor, median, midpoint))
    if row.get("pr_merge_rate") is not None:
        collaboration_values.append(round(float(row["pr_merge_rate"]) * 100, 2))
    collaboration = _average(collaboration_values)

    responsiveness_values: list[float | None] = []
    if applicability.get("issues", "applicable") == "applicable":
        issue_samples = row.get("issue_closed_duration_sample_count")
        if issue_samples is not None and int(issue_samples) >= min_samples:
            responsiveness_values.append(
                _duration_score(
                    row.get("issue_closed_median_days"), config.duration_cap_days
                )
            )
    pr_samples = row.get("pr_merged_duration_sample_count")
    if pr_samples is not None and int(pr_samples) >= min_samples:
        responsiveness_values.append(
            _duration_score(row.get("pr_merged_median_days"), config.duration_cap_days)
        )
    responsiveness = _average(
        value for value in responsiveness_values if value is not None
    )

    return {
        "activity": activity,
        "collaboration": collaboration,
        "responsiveness": responsiveness,
    }


def _average(values: Any) -> float | None:
    values = list(values)
    if not values:
        return None
    return _rounded(sum(values) / len(values))


def _difference(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None:
        return None
    return _rounded(current - previous)


def _drivers(
    previous: Mapping[str, float | None] | None,
    current: Mapping[str, float | None],
    config: HealthModelConfig,
) -> list[dict[str, Any]]:
    if previous is None:
        return []
    changes = []
    for component in config.component_weights:
        change = _difference(current[component], previous[component])
        if change is not None and abs(change) >= config.trend_threshold:
            changes.append(
                {
                    "component": component,
                    "change": change,
                    "direction": _trend(change, config),
                }
            )
    return sorted(changes, key=lambda item: abs(item["change"]), reverse=True)


def _level(score: float | None, config: HealthModelConfig) -> str:
    if score is None:
        return "unknown"
    for level, threshold in config.level_thresholds.items():
        if score >= threshold:
            return level
    return "risk"


def _trend(change: float | None, config: HealthModelConfig) -> str:
    if change is None:
        return "unknown"
    if change >= config.trend_threshold:
        return "up"
    if change <= -config.trend_threshold:
        return "down"
    return "stable"


def _parse_period(value: Any, location: str) -> datetime:
    if not isinstance(value, str):
        raise HealthError(f"{location} period must be YYYY-MM")
    match = _PERIOD_PATTERN.fullmatch(value)
    if match is None:
        raise HealthError(f"{location} period must be YYYY-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise HealthError(f"{location} period month is invalid")
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _next_month(value: datetime) -> datetime:
    if value.month == 12:
        return datetime(value.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(value.year, value.month + 1, 1, tzinfo=timezone.utc)


def _parse_timestamp(value: Any, field_name: str, location: str = "") -> datetime:
    if not isinstance(value, str) or not value.strip():
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} must be a timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} is invalid") from exc
    if parsed.tzinfo is None:
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _non_negative_int(value: Any, field_name: str, location: str = "") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        detail = f"{location} " if location else ""
        raise HealthError(f"{detail}{field_name} must be a non-negative integer")
    return value


def _rounded(value: float) -> float:
    return round(float(value), 2)


def _format_timestamp(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _write_json_atomic(target: Path, value: Mapping[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(f"{target.suffix}.partial")
    try:
        with partial.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        partial.replace(target)
    except OSError:
        partial.unlink(missing_ok=True)
        raise
