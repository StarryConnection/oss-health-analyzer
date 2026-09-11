"""Prepare and validate manual health annotations for a fixed experiment."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from typing import Any

from .health import _write_json_atomic


ANNOTATION_FIELDS = (
    "repo",
    "period",
    "expert_level",
    "confidence",
    "reason",
    "annotator",
)
HEALTH_LEVELS = ("healthy", "stable", "warning", "risk", "unknown")
EVALUATION_LEVELS = ("healthy", "stable", "warning", "risk")
MODEL_NAMES = ("baseline-v1", "calibrated-v1")
EXPECTED_REPOSITORY_COUNT = 5
EXPECTED_PERIOD_COUNT = 12
EXPECTED_SAMPLE_COUNT = 60

_REPOSITORY_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$"
)
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_PERIOD_PATTERN = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


class AnnotationError(RuntimeError):
    """Raised when an annotation input cannot be handled safely."""


@dataclass(frozen=True)
class AnnotationContext:
    """Validated experiment identity and repository-month sample keys."""

    experiment_id: str
    batch_id: str
    repositories: tuple[str, ...]
    samples: tuple[tuple[str, str], ...]
    repository_runs: tuple[tuple[str, str], ...] = ()


def prepare_annotation_template(
    experiment_report: Path,
    output_file: Path,
) -> Path:
    """Create an empty annotation CSV for every eligible experiment month."""

    target = Path(output_file)
    if target.exists():
        raise AnnotationError("annotation template file already exists")

    context = _load_experiment_context(Path(experiment_report))
    rows = [
        {
            "repo": repo,
            "period": period,
            "expert_level": "",
            "confidence": "",
            "reason": "",
            "annotator": "",
        }
        for repo, period in context.samples
    ]
    _write_csv_atomic(target, rows)
    return target


def load_annotation_records(
    annotations_file: Path,
    expected_samples: Sequence[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Read completed annotation rows and reject structural CSV errors."""

    expected = set(expected_samples)
    path = Path(annotations_file)
    if not path.is_file():
        raise AnnotationError("annotation file does not exist")

    records: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except (OSError, UnicodeDecodeError) as exc:
        raise AnnotationError("unable to read annotation file") from exc

    try:
        with handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != ANNOTATION_FIELDS:
                raise AnnotationError("annotation CSV header is invalid")
            for line_number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    raise AnnotationError(
                        f"annotation CSV row {line_number} has an invalid column count"
                    )
                values = {
                    field: str(row[field]).strip()
                    for field in ANNOTATION_FIELDS
                }
                repo = values["repo"]
                period = values["period"]
                if (repo, period) not in expected:
                    raise AnnotationError(
                        f"annotation CSV row {line_number} has an unexpected sample"
                    )
                if _PERIOD_PATTERN.fullmatch(period) is None:
                    raise AnnotationError(
                        f"annotation CSV row {line_number} has an invalid period"
                    )

                expert_level = values["expert_level"]
                confidence_text = values["confidence"]
                reason = values["reason"]
                annotator = values["annotator"]
                if not expert_level:
                    if confidence_text or reason or annotator:
                        raise AnnotationError(
                            f"annotation CSV row {line_number} is partially filled"
                        )
                    key = (repo, period, "")
                    if key in seen_keys:
                        raise AnnotationError(
                            f"annotation CSV row {line_number} is duplicated"
                        )
                    seen_keys.add(key)
                    continue

                if expert_level not in HEALTH_LEVELS:
                    raise AnnotationError(
                        f"annotation CSV row {line_number} has an invalid expert_level"
                    )
                if not confidence_text:
                    raise AnnotationError(
                        f"annotation CSV row {line_number} is missing confidence"
                    )
                confidence = _parse_confidence(confidence_text, line_number)
                if not annotator:
                    raise AnnotationError(
                        f"annotation CSV row {line_number} is missing annotator"
                    )
                key = (repo, period, annotator)
                if key in seen_keys:
                    raise AnnotationError(
                        f"annotation CSV row {line_number} is duplicated"
                    )
                seen_keys.add(key)
                records.append(
                    {
                        "repo": repo,
                        "period": period,
                        "expert_level": expert_level,
                        "confidence": confidence,
                        "reason": reason,
                        "annotator": annotator,
                    }
                )
    except (OSError, UnicodeDecodeError) as exc:
        raise AnnotationError("unable to read annotation file") from exc
    return records


def build_consensus(
    records: Sequence[Mapping[str, Any]],
    expected_samples: Sequence[tuple[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build deterministic majority-vote results without copying PII."""

    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[(str(record["repo"]), str(record["period"]))].append(record)

    ordered_samples = sorted(set(expected_samples))
    items: list[dict[str, Any]] = []
    conflicting = 0
    unresolved_ties = 0
    multi_annotated = 0
    unanimous = 0
    unknown_consensus = 0
    usable_consensus = 0
    pending = 0
    agreement_groups = 0
    unanimous_agreement_groups = 0

    for repo, period in ordered_samples:
        sample_records = grouped.get((repo, period), [])
        levels = [str(record["expert_level"]) for record in sample_records]
        conflict = len(set(levels)) > 1
        if conflict:
            conflicting += 1

        tie = False
        consensus_level: str | None = None
        if not levels:
            pending += 1
        else:
            counts = Counter(levels)
            highest = max(counts.values())
            winners = [level for level, count in counts.items() if count == highest]
            tie = len(winners) > 1
            if tie:
                unresolved_ties += 1
                consensus_level = "unknown"
            else:
                consensus_level = winners[0]
            if consensus_level == "unknown":
                unknown_consensus += 1
            else:
                usable_consensus += 1

        if len(sample_records) > 1:
            multi_annotated += 1
            agreement_groups += 1
            if not conflict:
                unanimous += 1
                unanimous_agreement_groups += 1

        items.append(
            {
                "repo": repo,
                "period": period,
                "annotation_count": len(sample_records),
                "consensus_level": consensus_level,
                "conflict": conflict,
                "unresolved_tie": tie,
            }
        )

    expected_count = len(ordered_samples)
    stats = {
        "annotation_count": len(records),
        "annotated_sample_count": expected_count - pending,
        "pending_sample_count": pending,
        "unknown_consensus_count": unknown_consensus,
        "conflicting_sample_count": conflicting,
        "unresolved_tie_count": unresolved_ties,
        "multi_annotated_sample_count": multi_annotated,
        "unanimous_sample_count": unanimous,
        "raw_agreement_rate": (
            _round_ratio(unanimous_agreement_groups / agreement_groups)
            if agreement_groups
            else None
        ),
        "consensus_coverage": (
            _round_ratio(usable_consensus / expected_count)
            if expected_count
            else None
        ),
        "usable_consensus_count": usable_consensus,
        "distinct_consensus_levels": sorted(
            {
                str(item["consensus_level"])
                for item in items
                if item["consensus_level"] in EVALUATION_LEVELS
            }
        ),
    }
    return items, stats


def load_annotation_context(experiment_report: Path) -> AnnotationContext:
    """Expose validated experiment sample keys for the evaluation layer."""

    return _load_experiment_context(Path(experiment_report))


def evaluate_annotations(
    experiment_report: Path,
    annotations_file: Path,
    output_file: Path,
    curated_root: Path = Path("data/curated"),
) -> Path:
    """Compare existing health levels against human annotation consensus."""

    target = Path(output_file)
    if target.exists():
        raise AnnotationError("annotation evaluation report already exists")

    context = _load_experiment_context(Path(experiment_report))
    records = load_annotation_records(annotations_file, context.samples)
    consensus_items, annotation_stats = build_consensus(records, context.samples)

    expected_periods = _periods_by_repository(context.samples)
    predictions: dict[str, dict[tuple[str, str], str]] = {}
    for model_name, filename in (
        ("baseline-v1", "health.json"),
        ("calibrated-v1", "health-calibrated.json"),
    ):
        model_predictions: dict[tuple[str, str], str] = {}
        for repo, run_id in context.repository_runs:
            health_path = _safe_curated_file(
                Path(curated_root),
                repo,
                run_id,
                filename,
            )
            model_predictions.update(
                {
                    (repo, period): level
                    for period, level in _read_health_levels(
                        health_path,
                        repo,
                        run_id,
                        model_name,
                        expected_periods[repo],
                    ).items()
                }
            )
        predictions[model_name] = model_predictions

    report_items = []
    for item in consensus_items:
        key = (item["repo"], item["period"])
        report_items.append(
            {
                **item,
                "baseline_level": predictions["baseline-v1"][key],
                "calibrated_level": predictions["calibrated-v1"][key],
            }
        )

    model_reports = {
        model_name: _classification_metrics(
            report_items,
            model_name,
        )
        for model_name in MODEL_NAMES
    }
    comparison = _compare_annotation_models(report_items, model_reports)
    readiness = _build_readiness(annotation_stats)
    report = {
        "schema_version": 1,
        "experiment_id": context.experiment_id,
        "batch_id": context.batch_id,
        "generated_at": _format_timestamp(datetime.now(timezone.utc)),
        "provisional": True,
        "status": "success" if readiness["ready"] else "draft",
        "usable_for_calibration": readiness["ready"],
        "cohort": {
            "repository_count": len(context.repositories),
            "period_count": EXPECTED_PERIOD_COUNT,
            "expected_sample_count": len(context.samples),
        },
        "readiness": readiness,
        "coverage": annotation_stats,
        "agreement": {
            key: annotation_stats[key]
            for key in (
                "annotation_count",
                "annotated_sample_count",
                "pending_sample_count",
                "unknown_consensus_count",
                "consensus_coverage",
            )
        },
        "items": report_items,
        "models": model_reports,
        "comparison": comparison,
    }
    _write_json_atomic(target, report)
    return target


def _load_experiment_context(path: Path) -> AnnotationContext:
    payload = _read_json_object(path, "experiment report")
    if payload.get("schema_version") != 1:
        raise AnnotationError("experiment report schema_version must be 1")
    if payload.get("status") != "success":
        raise AnnotationError("experiment report status must be success")

    experiment_id = payload.get("experiment_id")
    batch_id = payload.get("batch_id")
    if not _is_safe_name(experiment_id) or not _is_safe_name(batch_id):
        raise AnnotationError("experiment report identity is invalid")

    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise AnnotationError("experiment report items are invalid")
    if payload.get("repository_count") != len(raw_items):
        raise AnnotationError("experiment report repository count is invalid")
    if payload.get("eligible_repository_count") != len(raw_items):
        raise AnnotationError("experiment report contains excluded repositories")
    if len(raw_items) != EXPECTED_REPOSITORY_COUNT:
        raise AnnotationError("experiment report must contain five repositories")

    repositories: list[str] = []
    samples: list[tuple[str, str]] = []
    repository_runs: list[tuple[str, str]] = []
    seen_repositories: set[str] = set()
    for item in raw_items:
        if not isinstance(item, Mapping) or item.get("eligible") is not True:
            raise AnnotationError("experiment report contains an ineligible repository")
        repo = item.get("repo")
        run_id = item.get("source_run_id")
        if not isinstance(repo, str) or _REPOSITORY_PATTERN.fullmatch(repo) is None:
            raise AnnotationError("experiment report repository is invalid")
        if not _is_safe_name(run_id):
            raise AnnotationError("experiment report run identity is invalid")
        if repo in seen_repositories:
            raise AnnotationError("experiment report contains duplicate repositories")
        seen_repositories.add(repo)
        metrics = item.get("metrics")
        models = item.get("models")
        if not isinstance(metrics, Mapping) or not isinstance(models, Mapping):
            raise AnnotationError("experiment report metrics are invalid")
        period_count = metrics.get("period_count")
        if not _positive_integer(period_count):
            raise AnnotationError("experiment report period count is invalid")
        for model_name in MODEL_NAMES:
            model = models.get(model_name)
            if not isinstance(model, Mapping) or model.get("period_count") != period_count:
                raise AnnotationError("experiment report model periods are invalid")

        period_start = _parse_timestamp(metrics.get("period_start"))
        period_end = _parse_timestamp(metrics.get("period_end"))
        periods = _month_range(period_start, period_end)
        if len(periods) != period_count:
            raise AnnotationError("experiment report month range is invalid")
        repositories.append(repo)
        repository_runs.append((repo, run_id))
        samples.extend((repo, period) for period in periods)

    if len(samples) != EXPECTED_SAMPLE_COUNT:
        raise AnnotationError("experiment report must contain 60 monthly samples")
    return AnnotationContext(
        experiment_id=experiment_id,
        batch_id=batch_id,
        repositories=tuple(sorted(repositories)),
        samples=tuple(sorted(samples)),
        repository_runs=tuple(sorted(repository_runs)),
    )


def _periods_by_repository(
    samples: Sequence[tuple[str, str]],
) -> dict[str, tuple[str, ...]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for repo, period in samples:
        grouped[repo].append(period)
    return {repo: tuple(periods) for repo, periods in grouped.items()}


def _safe_curated_file(
    root: Path,
    repo: str,
    run_id: str,
    filename: str,
) -> Path:
    if _REPOSITORY_PATTERN.fullmatch(repo) is None or not _is_safe_name(run_id):
        raise AnnotationError("health result identity is invalid")
    root_path = root.resolve()
    candidate = (
        root_path / repo.replace("/", "__", 1) / run_id / filename
    ).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as exc:
        raise AnnotationError("health result path is unsafe") from exc
    return candidate


def _read_health_levels(
    path: Path,
    repo: str,
    run_id: str,
    model_name: str,
    expected_periods: Sequence[str],
) -> dict[str, str]:
    payload = _read_json_object(path, "health result")
    if payload.get("schema_version") != 1:
        raise AnnotationError("health result schema_version is invalid")
    if payload.get("repo") != repo or payload.get("source_run_id") != run_id:
        raise AnnotationError("health result identity is invalid")
    model = payload.get("model")
    if not isinstance(model, Mapping) or model.get("name") != model_name:
        raise AnnotationError("health result model is invalid")
    periods = payload.get("periods")
    if not isinstance(periods, list) or payload.get("period_count") != len(periods):
        raise AnnotationError("health result periods are invalid")

    levels: dict[str, str] = {}
    for period in periods:
        if not isinstance(period, Mapping):
            raise AnnotationError("health result period is invalid")
        period_name = period.get("period")
        level = period.get("level")
        if (
            not isinstance(period_name, str)
            or _PERIOD_PATTERN.fullmatch(period_name) is None
            or level not in HEALTH_LEVELS
            or period_name in levels
        ):
            raise AnnotationError("health result period is invalid")
        levels[period_name] = level

    if set(levels) != set(expected_periods):
        raise AnnotationError("health result months do not match experiment")
    return levels


def _classification_metrics(
    items: Sequence[Mapping[str, Any]],
    model_name: str,
) -> dict[str, Any]:
    level_field = "baseline_level" if model_name == "baseline-v1" else "calibrated_level"
    label_indexes = {label: index for index, label in enumerate(EVALUATION_LEVELS)}
    matrix = [
        [0 for _ in EVALUATION_LEVELS]
        for _ in EVALUATION_LEVELS
    ]
    human_label_count = 0
    unscored_prediction_count = 0
    for item in items:
        actual = item.get("consensus_level")
        if actual not in label_indexes:
            continue
        human_label_count += 1
        predicted = item.get(level_field)
        if predicted not in label_indexes:
            unscored_prediction_count += 1
            continue
        matrix[label_indexes[actual]][label_indexes[predicted]] += 1

    sample_count = sum(sum(row) for row in matrix)
    per_class: dict[str, dict[str, Any]] = {}
    f1_values: list[float] = []
    for index, label in enumerate(EVALUATION_LEVELS):
        true_positive = matrix[index][index]
        predicted_total = sum(row[index] for row in matrix)
        actual_total = sum(matrix[index])
        precision = (
            _round_ratio(true_positive / predicted_total)
            if predicted_total
            else (0.0 if actual_total else None)
        )
        recall = (
            _round_ratio(true_positive / actual_total)
            if actual_total
            else (0.0 if predicted_total else None)
        )
        false_positive = predicted_total - true_positive
        false_negative = actual_total - true_positive
        f1 = (
            _round_ratio(
                2 * true_positive
                / (2 * true_positive + false_positive + false_negative)
            )
            if actual_total or predicted_total
            else None
        )
        if f1 is not None:
            f1_values.append(f1)
        per_class[label] = {
            "support": actual_total,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    correct = sum(matrix[index][index] for index in range(len(EVALUATION_LEVELS)))
    return {
        "sample_count": sample_count,
        "human_label_count": human_label_count,
        "unscored_prediction_count": unscored_prediction_count,
        "accuracy": _round_ratio(correct / sample_count) if sample_count else None,
        "macro_f1": _round_ratio(sum(f1_values) / len(f1_values)) if f1_values else None,
        "per_class": per_class,
        "confusion_matrix": {
            "labels": list(EVALUATION_LEVELS),
            "rows": matrix,
        },
    }


def _compare_annotation_models(
    items: Sequence[Mapping[str, Any]],
    model_reports: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    accuracy_delta = _difference(
        model_reports["calibrated-v1"].get("accuracy"),
        model_reports["baseline-v1"].get("accuracy"),
    )
    macro_f1_delta = _difference(
        model_reports["calibrated-v1"].get("macro_f1"),
        model_reports["baseline-v1"].get("macro_f1"),
    )
    prediction_changes = 0
    baseline_better = 0
    calibrated_better = 0
    ties = 0
    for item in items:
        actual = item.get("consensus_level")
        if actual not in EVALUATION_LEVELS:
            continue
        baseline = item.get("baseline_level")
        calibrated = item.get("calibrated_level")
        if baseline != calibrated:
            prediction_changes += 1
        baseline_correct = baseline == actual
        calibrated_correct = calibrated == actual
        if baseline_correct and not calibrated_correct:
            baseline_better += 1
        elif calibrated_correct and not baseline_correct:
            calibrated_better += 1
        else:
            ties += 1
    return {
        "accuracy_delta": accuracy_delta,
        "macro_f1_delta": macro_f1_delta,
        "prediction_change_count": prediction_changes,
        "baseline_better_count": baseline_better,
        "calibrated_better_count": calibrated_better,
        "tie_count": ties,
    }


def _build_readiness(stats: Mapping[str, Any]) -> dict[str, Any]:
    usable_count = int(stats["usable_consensus_count"])
    levels = list(stats["distinct_consensus_levels"])
    all_samples_labeled = usable_count == EXPECTED_SAMPLE_COUNT
    at_least_three_levels = len(levels) >= 3
    reasons: list[str] = []
    if not all_samples_labeled:
        reasons.append("annotation_incomplete")
    if not at_least_three_levels:
        reasons.append("fewer_than_three_health_levels")
    return {
        "expected_sample_count": EXPECTED_SAMPLE_COUNT,
        "usable_label_count": usable_count,
        "distinct_levels": levels,
        "all_samples_labeled": all_samples_labeled,
        "at_least_three_levels": at_least_three_levels,
        "ready": all_samples_labeled and at_least_three_levels,
        "reasons": reasons,
    }


def _difference(current: Any, previous: Any) -> float | None:
    if current is None or previous is None:
        return None
    return _round_ratio(float(current) - float(previous))


def _format_timestamp(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _read_json_object(path: Path, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AnnotationError(f"{label} is unavailable") from exc
    if not isinstance(value, Mapping):
        raise AnnotationError(f"{label} is invalid")
    return value


def _parse_confidence(value: str, line_number: int) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise AnnotationError(
            f"annotation CSV row {line_number} has an invalid confidence"
        ) from exc
    if not math.isfinite(number) or not 0 <= number <= 1:
        raise AnnotationError(
            f"annotation CSV row {line_number} has an invalid confidence"
        )
    return number


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise AnnotationError("experiment report timestamp is invalid")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise AnnotationError("experiment report timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise AnnotationError("experiment report timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _month_range(start: datetime, end: datetime) -> list[str]:
    if (
        start.day != 1
        or start.hour != 0
        or start.minute != 0
        or start.second != 0
        or start.microsecond != 0
    ):
        raise AnnotationError("experiment report period start is not a month boundary")
    if (
        end.day != 1
        or end.hour != 0
        or end.minute != 0
        or end.second != 0
        or end.microsecond != 0
    ):
        raise AnnotationError("experiment report period end is not a month boundary")
    if start >= end:
        raise AnnotationError("experiment report period range is invalid")

    periods: list[str] = []
    year, month = start.year, start.month
    while (year, month) < (end.year, end.month):
        periods.append(f"{year:04d}-{month:02d}")
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return periods


def _write_csv_atomic(target: Path, rows: Sequence[Mapping[str, str]]) -> None:
    partial = target.with_suffix(f"{target.suffix}.partial")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with partial.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=ANNOTATION_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        partial.replace(target)
    except OSError as exc:
        partial.unlink(missing_ok=True)
        raise AnnotationError("unable to write annotation template") from exc


def _is_safe_name(value: Any) -> bool:
    return isinstance(value, str) and _SAFE_NAME_PATTERN.fullmatch(value) is not None


def _positive_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _round_ratio(value: float) -> float:
    return round(float(value), 4)
