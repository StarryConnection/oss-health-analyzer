"""Strict offline evaluation of frozen platform repository-month samples.

This tool reads selected curated runs and declared reference labels only. It
does not recalibrate models, infer repository identities, or make an efficacy
decision while the research preconditions remain unfrozen.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any

from project_health.analytics.annotations import (
    EVALUATION_LEVELS,
    HEALTH_LEVELS,
    _classification_metrics,
    _compare_annotation_models,
    build_consensus,
)
from project_health.analytics.coverage import coverage_summary_status
from project_health.analytics.health import HealthError, HealthModelConfig
from project_health.platforms import validate_repository_identity


STUDY_SCHEMA_VERSION = 2
REPORT_SCHEMA_VERSION = 2
STUDY_KIND = "platform-health-validation-study"
REPORT_KIND = "platform-health-validation-report"
PROTOCOL_VERSION = "platform-validation-v1"
MODEL_QUALITY_PROTOCOL_VERSION = "model-quality-v1"
REFERENCE_VERSION = "reference-bundle-v1"
SPLIT_VERSION = 1
ASSIGNMENT_VERSION = "explicit-group-temporal-v1"
REFERENCE_FIELDS = (
    "sample_id",
    "reference_status",
    "reference_origin",
    "expert_level",
    "confidence",
    "annotator_token",
)

_STUDY_FIELDS = frozenset(
    {
        "schema_version",
        "kind",
        "study_id",
        "protocol_version",
        "reference_version",
        "window",
        "split",
        "samples",
        "synthetic_fixture",
    }
)
_WINDOW_FIELDS = frozenset({"start", "end_exclusive"})
_SPLIT_FIELDS = frozenset(
    {"split_version", "assignment_version", "temporal_cutoff", "groups"}
)
_SAMPLE_V1_FIELDS = frozenset(
    {"sample_id", "repo", "source_run_id", "period", "curated_schema_version"}
)
_SAMPLE_V2_FIELDS = _SAMPLE_V1_FIELDS | frozenset({"repository_identity"})
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_STUDY_ID = re.compile(r"^study-[a-f0-9]{16,64}$")
_GROUP_KEY = re.compile(r"^[a-f0-9]{64}$")
_PERIOD = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_V1_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$")
_ANNOTATOR_TOKEN = re.compile(r"^a-[a-f0-9]{16}$")
_REFERENCE_ORIGINS = frozenset(
    {"independent_human", "ai_generated", "synthetic_fixture"}
)
_MODEL_NAMES = ("baseline-v1", "calibrated-v1")
_MODEL_FILES = {"baseline-v1": "health.json", "calibrated-v1": "health-calibrated.json"}
_CANDIDATE_FILE = "health-candidate-v1.json"
_COMPONENTS = ("activity", "collaboration", "responsiveness")
_MAX_STUDY_BYTES = 1024 * 1024
_MAX_REFERENCE_ROWS = 50_000
_SYNTHETIC_MIN_VALIDATION_GROUPS = 1
_SYNTHETIC_MIN_PAIRED_SAMPLES = 1
_RESEARCH_PRECONDITIONS_PENDING = (
    "independent_reference_quality_not_verified",
    "minimum_sample_and_stratum_thresholds_unfrozen",
    "acceptance_criteria_unfrozen",
    "component_comparability_policy_unfrozen",
    "model_tuning_exposure_not_audited",
)


class PlatformValidationError(ValueError):
    """Raised for invalid study input or a curated run that fails strict checks."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def repository_group_key(
    *,
    curated_schema_version: int,
    repo: str,
    repository_identity: Mapping[str, Any] | None = None,
) -> str:
    """Return an opaque, stable group key for a v1 path or v2 identity."""

    if not _exact_integer(curated_schema_version):
        raise PlatformValidationError("curated_schema_unsupported")
    if curated_schema_version == 1:
        if not isinstance(repo, str) or _V1_REPO.fullmatch(repo) is None:
            raise PlatformValidationError("legacy_repository_invalid")
        payload = "legacy-v1\n" + repo
    elif curated_schema_version == 2:
        try:
            identity = validate_repository_identity(repository_identity)
        except (TypeError, ValueError) as exc:
            raise PlatformValidationError("repository_identity_invalid") from exc
        if repo != identity["path"]:
            raise PlatformValidationError("repository_identity_mismatch")
        payload = "v2\n" + "\n".join(
            identity[field]
            for field in ("platform", "instance_url", "remote_id", "repository_id")
        )
    else:
        raise PlatformValidationError("curated_schema_unsupported")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def evaluate_platform_validation(
    study_manifest: Path,
    curated_root: Path,
    references: Path | None = None,
    *,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Read a frozen study and produce an aggregate-only draft report."""

    study_path = Path(study_manifest)
    if study_path.name != "study-manifest.json":
        raise PlatformValidationError("study_filename_invalid")
    try:
        study_bytes = _read_plain_file(study_path, _MAX_STUDY_BYTES)
        parsed_study = _parse_json_object(study_bytes, "study")
        study = _validate_study(parsed_study)
        curated_path = Path(curated_root)
        from project_health.application.curated_import import _is_link_or_junction

        if not curated_path.is_dir() or _is_link_or_junction(curated_path):
            raise PlatformValidationError("curated_root_invalid")
        samples = [
            _read_selected_sample(curated_path, sample)
            for sample in study["samples"]
        ]
        reference_data = _read_references(references, study)
        return _build_report(study, samples, reference_data, generated_at=generated_at)
    except PlatformValidationError:
        raise
    except HealthError as exc:
        raise PlatformValidationError("historical_model_parameters_invalid") from exc
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, OverflowError, csv.Error) as exc:
        raise PlatformValidationError("study_or_curated_input_invalid") from exc


def evaluate_study(
    study_manifest: Path,
    curated_root: Path,
    references: Path | None = None,
    *,
    model_quality_handler: Callable[..., dict[str, Any]] | None = None,
    development_freeze: Path | None = None,
    output_file: Path | None = None,
    study_design: Path | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Dispatch only the frozen v1 protocol or the fixed model-quality-v1 evaluator."""

    study_path = Path(study_manifest)
    if study_path.name != "study-manifest.json":
        raise PlatformValidationError("study_filename_invalid")
    study = _parse_json_object(_read_plain_file(study_path, _MAX_STUDY_BYTES), "study")
    # Preserve the legacy CLI's malformed-manifest error before protocol dispatch.
    if "protocol_version" not in study:
        raise PlatformValidationError("study_fields_invalid")
    protocol = study.get("protocol_version")
    if protocol == PROTOCOL_VERSION:
        if development_freeze is not None or study_design is not None:
            raise PlatformValidationError("research_freeze_not_supported_for_legacy_protocol")
        return evaluate_platform_validation(
            study_path, curated_root, references, generated_at=generated_at
        )
    if protocol != MODEL_QUALITY_PROTOCOL_VERSION:
        raise PlatformValidationError("protocol_version_unsupported")
    if model_quality_handler is None:
        raise PlatformValidationError("model_quality_handler_required")
    return model_quality_handler(
        study_path,
        curated_root,
        references,
        development_freeze=development_freeze,
        output_file=output_file,
        study_design=study_design,
        generated_at=generated_at,
    )


def write_platform_validation_report(report: Mapping[str, Any], output_file: Path) -> Path:
    """Atomically create a new JSON report without replacing an existing file."""

    target = Path(output_file)
    if target.suffix.casefold() != ".json" or not target.parent.is_dir():
        raise PlatformValidationError("output_path_invalid")
    if os.path.lexists(target):
        raise PlatformValidationError("output_already_exists")
    try:
        body = (json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode(
            "utf-8"
        )
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(body)
                handle.flush()
                os.fsync(handle.fileno())
            if os.name == "nt":
                # Windows rename is atomic and fails if the destination exists.
                os.rename(temporary, target)
            else:
                # A hard link is an atomic create-if-absent operation.
                os.link(temporary, target)
                temporary.unlink()
        finally:
            temporary.unlink(missing_ok=True)
    except FileExistsError as exc:
        raise PlatformValidationError("output_already_exists") from exc
    except OSError as exc:
        raise PlatformValidationError("report_write_failed") from exc
    return target


def _validate_study(value: Mapping[str, Any]) -> dict[str, Any]:
    if set(value) != _STUDY_FIELDS:
        raise PlatformValidationError("study_fields_invalid")
    if (
        not _exact_integer(value.get("schema_version"))
        or value.get("schema_version") != STUDY_SCHEMA_VERSION
        or value.get("kind") != STUDY_KIND
    ):
        raise PlatformValidationError("study_version_unsupported")
    study_id = value.get("study_id")
    if not isinstance(study_id, str) or _STUDY_ID.fullmatch(study_id) is None:
        raise PlatformValidationError("study_id_invalid")
    if value.get("protocol_version") != PROTOCOL_VERSION:
        raise PlatformValidationError("protocol_version_unsupported")
    reference_version = value.get("reference_version")
    if reference_version is not None and reference_version != REFERENCE_VERSION:
        raise PlatformValidationError("reference_version_unsupported")
    synthetic = value.get("synthetic_fixture")
    if not isinstance(synthetic, bool):
        raise PlatformValidationError("synthetic_flag_invalid")

    window = value.get("window")
    if not isinstance(window, Mapping) or set(window) != _WINDOW_FIELDS:
        raise PlatformValidationError("study_window_invalid")
    start = _parse_utc(window.get("start"), "window_start")
    end = _parse_utc(window.get("end_exclusive"), "window_end")
    if start >= end or not _is_month_boundary(start) or not _is_month_boundary(end):
        raise PlatformValidationError("study_window_invalid")

    split = value.get("split")
    if not isinstance(split, Mapping) or set(split) != _SPLIT_FIELDS:
        raise PlatformValidationError("study_split_invalid")
    if (
        not _exact_integer(split.get("split_version"))
        or split.get("split_version") != SPLIT_VERSION
        or split.get("assignment_version") != ASSIGNMENT_VERSION
    ):
        raise PlatformValidationError("study_split_unsupported")
    cutoff = split.get("temporal_cutoff")
    cutoff_start, _ = _period_range(cutoff)
    groups = split.get("groups")
    if not isinstance(groups, Mapping):
        raise PlatformValidationError("study_split_invalid")
    if any(
        not isinstance(key, str)
        or _GROUP_KEY.fullmatch(key) is None
        or not isinstance(value, str)
        or value not in {"development", "validation"}
        for key, value in groups.items()
    ):
        raise PlatformValidationError("study_split_invalid")

    rows = value.get("samples")
    if not isinstance(rows, list) or len(rows) > 5000:
        raise PlatformValidationError("study_samples_invalid")
    samples: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_identity_months: set[tuple[str, str]] = set()
    schema_versions: set[int] = set()
    expected_groups: set[str] = set()
    for raw in rows:
        if not isinstance(raw, Mapping):
            raise PlatformValidationError("study_sample_invalid")
        version = raw.get("curated_schema_version")
        if not _exact_integer(version):
            raise PlatformValidationError("study_sample_fields_invalid")
        expected_fields = _SAMPLE_V1_FIELDS if version == 1 else _SAMPLE_V2_FIELDS if version == 2 else None
        if expected_fields is None or set(raw) != expected_fields:
            raise PlatformValidationError("study_sample_fields_invalid")
        sample_id = raw.get("sample_id")
        repo = raw.get("repo")
        run_id = raw.get("source_run_id")
        period = raw.get("period")
        if not isinstance(sample_id, str) or _SAFE_TOKEN.fullmatch(sample_id) is None:
            raise PlatformValidationError("study_sample_id_invalid")
        if sample_id in seen_ids:
            raise PlatformValidationError("duplicate_sample_id")
        seen_ids.add(sample_id)
        if not isinstance(run_id, str) or _SAFE_TOKEN.fullmatch(run_id) is None:
            raise PlatformValidationError("study_run_id_invalid")
        month_start, month_end = _period_range(period)
        if month_start < start or month_end > end:
            raise PlatformValidationError("sample_outside_study_window")
        if version == 1:
            if not isinstance(repo, str) or _V1_REPO.fullmatch(repo) is None:
                raise PlatformValidationError("legacy_repository_invalid")
            identity = None
            storage_name = repo.replace("/", "__", 1)
        else:
            try:
                identity = validate_repository_identity(raw.get("repository_identity"))
            except (TypeError, ValueError) as exc:
                raise PlatformValidationError("repository_identity_invalid") from exc
            if repo != identity["path"]:
                raise PlatformValidationError("repository_identity_mismatch")
            storage_name = identity["repository_id"]
        group_key = repository_group_key(
            curated_schema_version=version,
            repo=repo,
            repository_identity=identity,
        )
        if group_key not in groups:
            raise PlatformValidationError("study_split_group_missing")
        partition = groups[group_key]
        if partition == "development" and month_start >= cutoff_start:
            raise PlatformValidationError("development_after_temporal_cutoff")
        if partition == "validation" and month_start < cutoff_start:
            raise PlatformValidationError("validation_before_temporal_cutoff")
        identity_month = (group_key, period)
        if identity_month in seen_identity_months:
            raise PlatformValidationError("duplicate_repository_month")
        seen_identity_months.add(identity_month)
        schema_versions.add(version)
        expected_groups.add(group_key)
        samples.append(
            {
                "sample_id": sample_id,
                "repo": repo,
                "source_run_id": run_id,
                "period": period,
                "curated_schema_version": version,
                "repository_identity": identity,
                "repository_dir": storage_name,
                "group_key": group_key,
                "partition": partition,
            }
        )
    if schema_versions == {1, 2}:
        raise PlatformValidationError("mixed_v1_v2_requires_identity_mapping")
    if expected_groups != set(groups):
        raise PlatformValidationError("study_split_group_mismatch")
    if reference_version is None and value.get("reference_version") is not None:
        raise PlatformValidationError("reference_version_invalid")
    return {
        "study_id": study_id,
        "protocol_version": PROTOCOL_VERSION,
        "reference_version": reference_version,
        "window": {"start": start, "end_exclusive": end},
        "temporal_cutoff": cutoff,
        "samples": samples,
        "synthetic_fixture": synthetic,
    }


def _read_selected_sample(
    curated_root: Path,
    sample: Mapping[str, Any],
    *,
    include_candidate: bool = False,
) -> dict[str, Any]:
    from project_health.application.curated_import import (
        _MODEL_FIELDS,
        _contained_without_reparse,
        _parse_object,
        _read_source_file,
        _validate_health_document,
        _validate_metrics_run,
    )

    run_dir = curated_root / sample["repository_dir"] / sample["source_run_id"]
    if not _contained_without_reparse(run_dir, curated_root) or not run_dir.is_dir():
        raise PlatformValidationError("curated_run_missing_or_unsafe")
    expected_files = ("summary.json", "metrics.jsonl", *_MODEL_FILES.values())
    if include_candidate:
        expected_files += (_CANDIDATE_FILE,)
    for name in expected_files:
        path = run_dir / name
        if not _contained_without_reparse(path, curated_root):
            raise PlatformValidationError("curated_file_path_unsafe")

    summary_bytes, _ = _read_source_file(run_dir / "summary.json")
    metric_bytes, _ = _read_source_file(run_dir / "metrics.jsonl")
    summary, metric_rows = _validate_metrics_run(
        summary_bytes,
        metric_bytes,
        expected_repo=sample["repo"],
        expected_run_id=sample["source_run_id"],
        expected_repository_dir=sample["repository_dir"],
    )
    if summary.get("schema_version") != sample["curated_schema_version"]:
        raise PlatformValidationError("curated_schema_mismatch")
    if sample["curated_schema_version"] == 2:
        try:
            identity = validate_repository_identity(summary.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise PlatformValidationError("repository_identity_invalid") from exc
        if identity != sample["repository_identity"]:
            raise PlatformValidationError("repository_identity_mismatch")

    metric_by_period = {row["period"]: row for row in metric_rows}
    metric_row = metric_by_period.get(sample["period"])
    source = summary.get("source")
    source_status = coverage_summary_status(summary, metric_rows)
    period_source_status = _source_period_status(source, sample["period"])
    if period_source_status == "outside":
        raise PlatformValidationError("sample_outside_source_window")
    if period_source_status == "partial":
        source_status = "partial"

    model_documents: dict[str, dict[str, Any] | None] = {}
    sample_material = [summary_bytes, metric_bytes]
    for model_name, filename in _MODEL_FILES.items():
        path = run_dir / filename
        if not os.path.lexists(path):
            if model_name == "baseline-v1":
                raise PlatformValidationError("baseline_health_missing")
            model_documents[model_name] = None
            continue
        health_bytes, _ = _read_source_file(path)
        sample_material.append(health_bytes)
        health = _parse_object(health_bytes, filename)
        _validate_health_document(health, summary, metric_rows, model_name)
        model = health.get("model")
        full_parameters = isinstance(model, Mapping) and set(model) == _MODEL_FIELDS
        parameter_signature = None
        if isinstance(model, Mapping):
            try:
                config = HealthModelConfig.from_mapping(
                    model_name,
                    model,
                    allow_legacy_active_cap=True,
                )
            except HealthError as exc:
                raise PlatformValidationError("historical_model_parameters_invalid") from exc
            if full_parameters:
                canonical = json.dumps(
                    config.as_output(),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                    allow_nan=False,
                )
                parameter_signature = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        periods = {item["period"]: item for item in health.get("periods", [])}
        period = periods.get(sample["period"])
        components = period.get("components") if isinstance(period, Mapping) else None
        available_components = tuple(
            name
            for name in _COMPONENTS
            if isinstance(components, Mapping) and components.get(name) is not None
        )
        model_documents[model_name] = {
            "level": period.get("level") if isinstance(period, Mapping) else None,
            "parameter_signature": parameter_signature,
            "parameter_status": "complete" if parameter_signature else "unknown",
            "components": available_components,
            "period_present": period is not None,
        }

    return {
        **sample,
        "source_status": source_status,
        "period_source_status": period_source_status,
        "metric_row_present": metric_row is not None,
        "metric_row_zero": metric_row is not None and _metric_row_is_zero(metric_row),
        "metric_row_has_null": metric_row is not None
        and any(
            metric_row[name] is None
            for name in (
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
                "pr_merge_rate",
                "issue_closed_median_days",
                "pr_merged_median_days",
            )
        ),
        "models": model_documents,
        **(
            {
                **_read_candidate_sample(
                    run_dir, curated_root, summary, metric_rows, sample, sample_material
                ),
                "_summary": summary,
                "_metric_rows": metric_rows,
            }
            if include_candidate
            else {}
        ),
    }


def _read_candidate_sample(
    run_dir: Path,
    curated_root: Path,
    summary: Mapping[str, Any],
    metric_rows: Sequence[Mapping[str, Any]],
    sample: Mapping[str, Any],
    sample_material: list[bytes],
) -> dict[str, Any]:
    from project_health.application.curated_import import (
        _contained_without_reparse,
        _parse_object,
        _read_source_file,
        _validate_health_document,
    )

    path = run_dir / _CANDIDATE_FILE
    if not _contained_without_reparse(path, curated_root):
        raise PlatformValidationError("curated_file_path_unsafe")
    if not os.path.lexists(path):
        return {
            "candidate_document": None,
            "candidate_period": None,
            "source_evidence_sha256": hashlib.sha256(b"\0".join(sample_material)).hexdigest(),
        }
    health_bytes, _ = _read_source_file(path)
    sample_material.append(health_bytes)
    health = _parse_object(health_bytes, _CANDIDATE_FILE)
    try:
        _validate_health_document(health, summary, list(metric_rows), "candidate-v1")
    except Exception as exc:
        raise PlatformValidationError("candidate_health_invalid") from exc
    period = next(
        (item for item in health.get("periods", []) if item.get("period") == sample["period"]),
        None,
    )
    return {
        "candidate_document": health,
        "candidate_period": period,
        "source_evidence_sha256": hashlib.sha256(b"\0".join(sample_material)).hexdigest(),
    }


def _read_references(path: Path | None, study: Mapping[str, Any], *, payload: bytes | None = None) -> dict[str, Any]:
    if path is None:
        return {
            "available": False,
            "records": [],
            "reference_rows": [],
            "row_counts": Counter(),
            "explicit_pending": set(),
        }
    reference_path = Path(path)
    if reference_path.name != "references.csv":
        raise PlatformValidationError("reference_filename_invalid")
    if study["reference_version"] != REFERENCE_VERSION:
        raise PlatformValidationError("reference_version_missing")
    body = _read_plain_file(reference_path, 16 * 1024 * 1024) if payload is None else payload
    if not isinstance(body, bytes) or len(body) > 16 * 1024 * 1024:
        raise PlatformValidationError("reference_bundle_invalid")
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PlatformValidationError("reference_encoding_invalid") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != REFERENCE_FIELDS:
        raise PlatformValidationError("reference_header_invalid")
    sample_by_id = {sample["sample_id"]: sample for sample in study["samples"]}
    seen: set[tuple[str, str]] = set()
    records: list[dict[str, Any]] = []
    reference_rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    explicit_pending: set[str] = set()
    provided_samples: set[str] = set()
    rows_read = 0
    for row in reader:
        rows_read += 1
        if rows_read > _MAX_REFERENCE_ROWS:
            raise PlatformValidationError("reference_row_limit_exceeded")
        if None in row or any(value is None for value in row.values()):
            raise PlatformValidationError("reference_row_invalid")
        values = {field: row[field].strip() for field in REFERENCE_FIELDS}
        if any(row[field] != values[field] for field in REFERENCE_FIELDS):
            raise PlatformValidationError("reference_whitespace_invalid")
        sample_id = values["sample_id"]
        if sample_id not in sample_by_id:
            raise PlatformValidationError("reference_sample_unknown")
        state = values["reference_status"]
        if state == "pending":
            if any(values[field] for field in REFERENCE_FIELDS[2:]):
                raise PlatformValidationError("pending_reference_has_values")
            if sample_id in explicit_pending:
                raise PlatformValidationError("duplicate_pending_reference")
            explicit_pending.add(sample_id)
            reference_rows.append({"sample_id": sample_id, "status": "pending"})
            counts["pending_rows"] += 1
            continue
        if state != "provided":
            raise PlatformValidationError("reference_status_invalid")
        origin = values["reference_origin"]
        allowed_origins = {"synthetic_fixture"} if study["synthetic_fixture"] else {
            "independent_human",
            "ai_generated",
        }
        if origin not in allowed_origins or origin not in _REFERENCE_ORIGINS:
            raise PlatformValidationError("reference_origin_invalid")
        level = values["expert_level"]
        if level not in HEALTH_LEVELS:
            raise PlatformValidationError("reference_level_invalid")
        confidence = _parse_confidence(values["confidence"])
        annotator = values["annotator_token"]
        if _ANNOTATOR_TOKEN.fullmatch(annotator) is None:
            raise PlatformValidationError("annotator_token_invalid")
        key = (sample_id, annotator)
        if key in seen:
            raise PlatformValidationError("duplicate_reference_annotator")
        seen.add(key)
        provided_samples.add(sample_id)
        reference_rows.append(
            {
                "sample_id": sample_id,
                "status": "provided",
                "origin": origin,
                "expert_level": level,
                "annotator": annotator,
            }
        )
        counts[f"{origin}_rows"] += 1
        if origin == "independent_human" or origin == "synthetic_fixture":
            sample = sample_by_id[sample_id]
            records.append(
                {
                    "repo": sample_id,
                    "period": sample["period"],
                    "expert_level": level,
                    "confidence": confidence,
                    "reason": "",
                    "annotator": annotator,
                    "origin": origin,
                }
            )
    if explicit_pending & provided_samples:
        raise PlatformValidationError("pending_and_provided_reference_conflict")
    return {
        "available": True,
        "records": records,
        "reference_rows": reference_rows,
        "row_counts": counts,
        "explicit_pending": explicit_pending,
    }


def _build_report(
    study: Mapping[str, Any],
    samples: Sequence[Mapping[str, Any]],
    references: Mapping[str, Any],
    *,
    generated_at: datetime | None,
) -> dict[str, Any]:
    selected = tuple(samples)
    validation_samples = tuple(sample for sample in selected if sample["partition"] == "validation")
    development_samples = tuple(sample for sample in selected if sample["partition"] == "development")
    expected_keys = [(sample["sample_id"], sample["period"]) for sample in selected]
    consensus, _reference_stats = build_consensus(references["records"], expected_keys)
    consensus_by_id = {item["repo"]: item for item in consensus}
    validation_consensus = {
        sample["sample_id"]: consensus_by_id[sample["sample_id"]]
        for sample in validation_samples
    }
    source_counts = Counter(sample["source_status"] for sample in selected)
    validation_usable_references = sum(
        item["consensus_level"] in EVALUATION_LEVELS
        for item in validation_consensus.values()
    )
    model_results, paired_results, inventory, comparison_counts = _build_model_results(
        validation_samples,
        validation_consensus,
    )

    limitation_codes = list(_RESEARCH_PRECONDITIONS_PENDING)
    limitation_codes.extend(
        (
            "reference_origin_is_self_declared",
            "confidence_is_recorded_but_not_weighted",
            "cluster_bootstrap_not_implemented",
        )
    )
    if study["synthetic_fixture"]:
        limitation_codes.append("synthetic_fixture_only")
    if source_counts["partial"] or source_counts["unknown"]:
        limitation_codes.append("source_coverage_excludes_samples")
    if any(
        sample["period_source_status"] in {"partial", "unknown"}
        for sample in selected
    ):
        limitation_codes.append("sample_period_window_not_confirmed_full")
    if any(not sample["metric_row_present"] for sample in selected):
        limitation_codes.append("missing_metric_rows_excluded")
    if references["row_counts"]["ai_generated_rows"]:
        limitation_codes.append("ai_annotations_excluded_from_reference")
    if references["row_counts"]["pending_rows"]:
        limitation_codes.append("pending_reference_rows_present")
    if any(
        item["annotation_count"] > 0 and item["consensus_level"] == "unknown"
        for item in validation_consensus.values()
    ):
        limitation_codes.append("unknown_or_tied_references_excluded")
    if inventory["calibrated-v1"]["missing_health_document_count"]:
        limitation_codes.append("calibrated_health_document_missing")
    if comparison_counts["component_mismatch_count"]:
        limitation_codes.append("component_sets_are_not_pooled")
    if any(item["parameter_signature_count"] > 1 or item["unknown_parameter_document_count"] for item in inventory.values()):
        limitation_codes.append("historical_parameter_signatures_are_not_pooled")
    if not references["available"]:
        limitation_codes.append("reference_bundle_missing")
    elif validation_usable_references == 0:
        limitation_codes.append("no_usable_validation_reference")
    if not validation_samples:
        limitation_codes.append("no_validation_samples")
    if not any(group["sample_count"] for groups in model_results.values() for group in groups):
        limitation_codes.append("no_scored_model_predictions")
    limitation_codes = sorted(set(limitation_codes))

    any_scored_model = any(
        group["sample_count"] > 0
        for groups in model_results.values()
        for group in groups
    )
    synthetic_minimum_met = (
        len({sample["group_key"] for sample in validation_samples})
        >= _SYNTHETIC_MIN_VALIDATION_GROUPS
        and any(group["paired_sample_count"] >= _SYNTHETIC_MIN_PAIRED_SAMPLES for group in paired_results)
    )
    status = (
        "draft"
        if references["available"]
        and validation_usable_references > 0
        and any_scored_model
        and (not study["synthetic_fixture"] or synthetic_minimum_met)
        else "insufficient"
    )
    if study["synthetic_fixture"] and not synthetic_minimum_met:
        limitation_codes.append("synthetic_workflow_minimum_not_met")

    if generated_at is not None and not isinstance(generated_at, datetime):
        raise PlatformValidationError("generated_at_invalid")
    generated = generated_at or datetime.now(timezone.utc)
    if generated.tzinfo is None or generated.utcoffset() != timezone.utc.utcoffset(generated):
        raise PlatformValidationError("generated_at_invalid")
    generated_text = generated.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )
    reference_counts = {
        "expected_sample_count": len(selected),
        "validation_sample_count": len(validation_samples),
        "provided_independent_human_annotation_count": references["row_counts"]["independent_human_rows"],
        "provided_ai_annotation_count": references["row_counts"]["ai_generated_rows"],
        "provided_synthetic_annotation_count": references["row_counts"]["synthetic_fixture_rows"],
        "explicit_pending_row_count": references["row_counts"]["pending_rows"],
        "pending_validation_sample_count": sum(
            item["annotation_count"] == 0 for item in validation_consensus.values()
        ),
        "explicit_unknown_validation_sample_count": sum(
            item["annotation_count"] > 0
            and item["consensus_level"] == "unknown"
            and not item["unresolved_tie"]
            for item in validation_consensus.values()
        ),
        "tied_validation_sample_count": sum(
            item["unresolved_tie"] for item in validation_consensus.values()
        ),
        "conflicting_validation_sample_count": sum(
            item["conflict"] for item in validation_consensus.values()
        ),
        "usable_validation_consensus_count": validation_usable_references,
    }
    quality = _sample_counts(selected, validation_samples, development_samples)
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "kind": REPORT_KIND,
        "study_id": study["study_id"],
        "protocol_version": study["protocol_version"],
        "reference_version": study["reference_version"],
        "generated_at": generated_text,
        "synthetic_fixture": study["synthetic_fixture"],
        "status": status,
        "decision": "not_assessed",
        "calibration_status": "unvalidated",
        "preconditions_status": "research_preconditions_pending",
        "sample_counts": quality,
        "references": reference_counts,
        "models": inventory,
        "model_results": model_results,
        "paired_comparisons": paired_results,
        "confidence_intervals": {
            "status": "unavailable",
            "value": None,
            "reason_code": "cluster_bootstrap_not_implemented",
        },
        "limitations": limitation_codes,
    }


def _build_model_results(
    samples: Sequence[Mapping[str, Any]],
    consensus: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], dict[str, dict[str, Any]], Counter[str]]:
    grouped: dict[str, dict[tuple[str, tuple[str, ...]], list[dict[str, Any]]]] = {
        name: defaultdict(list) for name in _MODEL_NAMES
    }
    paired: dict[tuple[str, str, tuple[str, ...]], list[dict[str, Any]]] = defaultdict(list)
    inventory_counts: dict[str, dict[str, Any]] = {
        name: {
            "health_document_count": 0,
            "missing_health_document_count": 0,
            "complete_parameter_document_count": 0,
            "unknown_parameter_document_count": 0,
            "parameter_signatures": set(),
            "component_signatures": set(),
            "validation_reference_sample_count": 0,
            "source_complete_sample_count": 0,
            "metric_row_missing_sample_count": 0,
            "unscored_prediction_count": 0,
        }
        for name in _MODEL_NAMES
    }
    comparison_counts: Counter[str] = Counter()

    for sample in samples:
        reference = consensus[sample["sample_id"]]
        reference_label = reference["consensus_level"]
        has_usable_reference = reference_label in EVALUATION_LEVELS
        eligible = (
            sample["source_status"] == "full"
            and sample["period_source_status"] == "full"
            and sample["metric_row_present"]
            and has_usable_reference
        )
        records: dict[str, Mapping[str, Any] | None] = sample["models"]
        if has_usable_reference:
            for name in _MODEL_NAMES:
                inventory_counts[name]["validation_reference_sample_count"] += 1
                if sample["source_status"] == "full" and sample["period_source_status"] == "full":
                    inventory_counts[name]["source_complete_sample_count"] += 1
                if not sample["metric_row_present"]:
                    inventory_counts[name]["metric_row_missing_sample_count"] += 1

        for name, document in records.items():
            inventory = inventory_counts[name]
            if document is None:
                inventory["missing_health_document_count"] += 1
                if eligible:
                    inventory["unscored_prediction_count"] += 1
                continue
            inventory["health_document_count"] += 1
            signature = document["parameter_signature"]
            components = tuple(document["components"])
            inventory["component_signatures"].add(components)
            if signature is None:
                inventory["unknown_parameter_document_count"] += 1
                if eligible:
                    inventory["unscored_prediction_count"] += 1
                continue
            inventory["complete_parameter_document_count"] += 1
            inventory["parameter_signatures"].add(signature)
            if not eligible:
                continue
            level = document["level"]
            grouped[name][(signature, components)].append(
                {
                    "consensus_level": reference_label,
                    "baseline_level": level if name == "baseline-v1" else None,
                    "calibrated_level": level if name == "calibrated-v1" else None,
                }
            )
            if level not in EVALUATION_LEVELS:
                inventory["unscored_prediction_count"] += 1

        base = records.get("baseline-v1")
        calibrated = records.get("calibrated-v1")
        if not eligible or not isinstance(base, Mapping) or not isinstance(calibrated, Mapping):
            continue
        if base["parameter_signature"] is None or calibrated["parameter_signature"] is None:
            continue
        if tuple(base["components"]) != tuple(calibrated["components"]):
            comparison_counts["component_mismatch_count"] += 1
            continue
        if base["level"] not in EVALUATION_LEVELS or calibrated["level"] not in EVALUATION_LEVELS:
            comparison_counts["unscored_pair_count"] += 1
            continue
        pair_key = (
            base["parameter_signature"],
            calibrated["parameter_signature"],
            tuple(base["components"]),
        )
        paired[pair_key].append(
            {
                "consensus_level": reference_label,
                "baseline_level": base["level"],
                "calibrated_level": calibrated["level"],
            }
        )

    results: dict[str, list[dict[str, Any]]] = {}
    for name in _MODEL_NAMES:
        result_groups = []
        for (signature, components), rows in sorted(
            grouped[name].items(), key=lambda item: (item[0][0], item[0][1])
        ):
            scores = _classification_metrics(rows, name)
            result_groups.append(
                {
                    "parameter_signature": signature,
                    "parameter_status": "complete",
                    "component_availability": list(components),
                    "reference_sample_count": scores["human_label_count"],
                    "sample_count": scores["sample_count"],
                    "unscored_prediction_count": scores["unscored_prediction_count"],
                    "accuracy": scores["accuracy"],
                    "macro_f1": scores["macro_f1"],
                    "per_class": scores["per_class"],
                    "confusion_matrix": scores["confusion_matrix"],
                    "confidence_interval": None,
                    "uncertainty_status": "unavailable",
                    "uncertainty_reason": "cluster_bootstrap_not_implemented",
                }
            )
        results[name] = result_groups

    comparisons = []
    for (base_sig, calibrated_sig, components), rows in sorted(
        paired.items(), key=lambda item: (item[0][0], item[0][1], item[0][2])
    ):
        base_scores = _classification_metrics(rows, "baseline-v1")
        calibrated_scores = _classification_metrics(rows, "calibrated-v1")
        delta = _compare_annotation_models(
            rows,
            {"baseline-v1": base_scores, "calibrated-v1": calibrated_scores},
        )
        pair_signature = hashlib.sha256(
            (base_sig + "\n" + calibrated_sig + "\n" + ",".join(components)).encode("ascii")
        ).hexdigest()
        comparisons.append(
            {
                "comparison_signature": pair_signature,
                "baseline_parameter_signature": base_sig,
                "calibrated_parameter_signature": calibrated_sig,
                "component_availability": list(components),
                "paired_sample_count": len(rows),
                "baseline_accuracy": base_scores["accuracy"],
                "calibrated_accuracy": calibrated_scores["accuracy"],
                "accuracy_delta": delta["accuracy_delta"],
                "baseline_macro_f1": base_scores["macro_f1"],
                "calibrated_macro_f1": calibrated_scores["macro_f1"],
                "macro_f1_delta": delta["macro_f1_delta"],
                "prediction_change_count": delta["prediction_change_count"],
                "baseline_better_count": delta["baseline_better_count"],
                "calibrated_better_count": delta["calibrated_better_count"],
                "tie_count": delta["tie_count"],
                "confidence_interval": None,
                "uncertainty_status": "unavailable",
                "uncertainty_reason": "cluster_bootstrap_not_implemented",
            }
        )

    inventory = {}
    for name, counts in inventory_counts.items():
        inventory[name] = {
            "health_document_count": counts["health_document_count"],
            "missing_health_document_count": counts["missing_health_document_count"],
            "complete_parameter_document_count": counts["complete_parameter_document_count"],
            "unknown_parameter_document_count": counts["unknown_parameter_document_count"],
            "parameter_signature_count": len(counts["parameter_signatures"]),
            "component_signature_count": len(counts["component_signatures"]),
            "validation_reference_sample_count": counts["validation_reference_sample_count"],
            "source_complete_sample_count": counts["source_complete_sample_count"],
            "metric_row_missing_sample_count": counts["metric_row_missing_sample_count"],
            "unscored_prediction_count": counts["unscored_prediction_count"],
        }
    return results, comparisons, inventory, comparison_counts


def _sample_counts(
    samples: Sequence[Mapping[str, Any]],
    validation_samples: Sequence[Mapping[str, Any]],
    development_samples: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    source_counts = Counter(sample["source_status"] for sample in samples)
    validation_source_counts = Counter(sample["source_status"] for sample in validation_samples)
    period_window_counts = Counter(sample["period_source_status"] for sample in samples)
    schema_counts = Counter(str(sample["curated_schema_version"]) for sample in samples)
    platform_counts: Counter[str] = Counter()
    for sample in samples:
        identity = sample.get("repository_identity")
        platform_counts[identity["platform"] if identity is not None else "legacy_v1"] += 1
    return {
        "expected_sample_count": len(samples),
        "repository_group_count": len({sample["group_key"] for sample in samples}),
        "v1_sample_count": schema_counts["1"],
        "v2_sample_count": schema_counts["2"],
        "platform_sample_counts": {
            key: platform_counts[key]
            for key in ("github", "gitee", "gitlab", "legacy_v1")
        },
        "development_sample_count": len(development_samples),
        "validation_sample_count": len(validation_samples),
        "validation_repository_group_count": len(
            {sample["group_key"] for sample in validation_samples}
        ),
        "period_count": len({sample["period"] for sample in samples}),
        "source_coverage_counts": {
            "full": source_counts["full"],
            "partial": source_counts["partial"],
            "unknown": source_counts["unknown"],
        },
        "validation_source_coverage_counts": {
            "full": validation_source_counts["full"],
            "partial": validation_source_counts["partial"],
            "unknown": validation_source_counts["unknown"],
        },
        "sample_period_window_counts": {
            key: period_window_counts[key] for key in ("full", "partial", "unknown")
        },
        "metric_row_present_count": sum(sample["metric_row_present"] for sample in samples),
        "metric_row_missing_count": sum(not sample["metric_row_present"] for sample in samples),
        "metric_row_with_null_values_count": sum(
            sample["metric_row_present"] and sample["metric_row_has_null"]
            for sample in samples
        ),
        "complete_source_zero_metric_row_count": sum(
            sample["source_status"] == "full" and sample["metric_row_zero"]
            for sample in samples
        ),
    }


def _source_period_status(source: Any, period: str) -> str:
    if source is None:
        return "unknown"
    if not isinstance(source, Mapping):
        raise PlatformValidationError("source_metadata_invalid")
    requested = source.get("requested_window")
    if not isinstance(requested, Mapping):
        raise PlatformValidationError("source_window_invalid")
    start = _parse_utc(requested.get("start"), "source_window_start")
    end = _parse_utc(requested.get("end_exclusive"), "source_window_end")
    month_start, month_end = _period_range(period)
    if end <= month_start or start >= month_end:
        return "outside"
    if start > month_start or end < month_end:
        return "partial"
    return "full"


def _metric_row_is_zero(row: Mapping[str, Any]) -> bool:
    values = [
        row[name]
        for name in (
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
            "pr_merge_rate",
            "issue_closed_median_days",
            "pr_merged_median_days",
        )
    ]
    return all(value == 0 for value in values)


def _read_plain_file(path: Path, maximum: int) -> bytes:
    from project_health.application.curated_import import _read_source_file

    try:
        info = path.lstat()
    except OSError as exc:
        raise PlatformValidationError("input_file_unavailable") from exc
    if not stat.S_ISREG(info.st_mode) or int(getattr(info, "st_nlink", 1)) != 1:
        raise PlatformValidationError("input_file_unsafe")
    data, _ = _read_source_file(path)
    if len(data) > maximum:
        raise PlatformValidationError("input_file_too_large")
    return data


def _parse_json_object(data: bytes, label: str) -> dict[str, Any]:
    from project_health.application.curated_import import _parse_object

    try:
        return _parse_object(data, label)
    except (ValueError, UnicodeDecodeError) as exc:
        raise PlatformValidationError(f"{label}_invalid") from exc


def _parse_confidence(value: str) -> float:
    if not value or value != value.strip():
        raise PlatformValidationError("reference_confidence_invalid")
    try:
        number = float(value)
    except ValueError as exc:
        raise PlatformValidationError("reference_confidence_invalid") from exc
    if not math.isfinite(number) or not 0 <= number <= 1:
        raise PlatformValidationError("reference_confidence_invalid")
    return number


def _parse_utc(value: Any, location: str) -> datetime:
    if not isinstance(value, str) or not value or value != value.strip():
        raise PlatformValidationError(f"{location}_invalid")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PlatformValidationError(f"{location}_invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise PlatformValidationError(f"{location}_invalid")
    return parsed.astimezone(timezone.utc)


def _parse_period(value: Any) -> tuple[int, int]:
    if not isinstance(value, str):
        raise PlatformValidationError("period_invalid")
    match = _PERIOD.fullmatch(value)
    if match is None:
        raise PlatformValidationError("period_invalid")
    year, month = int(match.group(1)), int(match.group(2))
    if year < 1 or year >= 9999:
        raise PlatformValidationError("period_invalid")
    return year, month


def _period_range(value: Any) -> tuple[datetime, datetime]:
    year, month = _parse_period(value)
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    return start, end


def _is_month_boundary(value: datetime) -> bool:
    return value.day == 1 and value.hour == value.minute == value.second == value.microsecond == 0


def _exact_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


__all__ = [
    "ASSIGNMENT_VERSION",
    "MODEL_QUALITY_PROTOCOL_VERSION",
    "PROTOCOL_VERSION",
    "REFERENCE_FIELDS",
    "REFERENCE_VERSION",
    "REPORT_KIND",
    "REPORT_SCHEMA_VERSION",
    "SPLIT_VERSION",
    "STUDY_KIND",
    "STUDY_SCHEMA_VERSION",
    "PlatformValidationError",
    "evaluate_platform_validation",
    "evaluate_study",
    "repository_group_key",
    "write_platform_validation_report",
]
