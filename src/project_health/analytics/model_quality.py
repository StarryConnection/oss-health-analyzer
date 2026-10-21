"""Strict model-quality-v1 research evaluation over existing curated evidence."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Any

from project_health.analytics.health import HealthError
from .platform_validation import (
    MODEL_QUALITY_PROTOCOL_VERSION,
    PROTOCOL_VERSION,
    REFERENCE_VERSION,
    _ANNOTATOR_TOKEN,
    _MAX_STUDY_BYTES,
    _STUDY_FIELDS,
    PlatformValidationError,
    _parse_json_object,
    _parse_utc,
    _read_plain_file,
    _read_references,
    _read_selected_sample,
    _validate_study,
    write_platform_validation_report,
)

MODEL_QUALITY_REPORT_SCHEMA_VERSION = 3
MODEL_QUALITY_REPORT_KIND = "platform-health-model-quality-report"
_DIGEST = re.compile(r"^[a-f0-9]{64}$")

_MODEL_QUALITY_FIELDS = _STUDY_FIELDS | {"research"}
_RESEARCH_FIELDS = frozenset(
    {"phase", "selection", "family_groups", "group_audit", "annotator_audit",
     "latest_complete_period", "scope_design_sha256"}
)
_SELECTION_FIELDS_CANDIDATE = frozenset({"kind"})
_SELECTION_FIELDS_RESEARCH = frozenset({"kind", "variant_id"})
_RESEARCH_PHASES = frozenset({"development", "validation"})
_GROUP_EXPOSURE_STATES = frozenset({"audited_unexposed", "known_exposed", "unknown"})
_ANNOTATOR_AUDIT_STATES = frozenset({"independent", "non_independent", "unknown"})
_QUALITY_LEVEL_INDEX = {"risk": 0, "warning": 1, "stable": 2, "healthy": 3}
_QUALITY_LEVELS = ("healthy", "stable", "warning", "risk")
_QUALITY_MIN_GROUPS = 6
_QUALITY_MIN_PAIRS = 60
_QUALITY_MIN_PER_CLASS = 10
_BOOTSTRAP_REPLICATES = 2000
_BOOTSTRAP_SEED = 20261019


def evaluate_model_quality(
    study_manifest: Path,
    curated_root: Path,
    references: Path | None = None,
    *,
    development_freeze: Path | None = None,
    output_file: Path | None = None,
    study_design: Path | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate the fixed candidate-v1/research grid under model-quality-v1."""

    study_path = Path(study_manifest)
    if study_path.name != "study-manifest.json":
        raise PlatformValidationError("study_filename_invalid")
    try:
        study_bytes = _read_plain_file(study_path, _MAX_STUDY_BYTES)
        raw_study = _parse_json_object(study_bytes, "study")
        study = _validate_model_quality_study(raw_study)
        study["_authorized_scope"] = _check_study_scope(study, study_design)
        evaluator_sha256 = _model_quality_evaluator_sha256()
        grid_sha256 = _research_grid_sha256()
        development_receipt = None
        development_freeze_sha256 = None
        if study["phase"] == "validation":
            if development_freeze is None:
                raise PlatformValidationError("development_freeze_required")
            development_receipt, development_freeze_sha256 = _read_development_freeze(
                Path(development_freeze), study, evaluator_sha256, grid_sha256
            )
            if output_file is None:
                raise PlatformValidationError("validation_output_path_required")
            target = Path(output_file)
            if target.suffix.casefold() != ".json" or not target.parent.is_dir():
                raise PlatformValidationError("output_path_invalid")
            if os.path.lexists(target):
                raise PlatformValidationError("output_already_exists")
            receipt_path = study_path.parent / f".{study['study_id']}.validation-reveal.json"
            if target.resolve() == receipt_path.resolve():
                raise PlatformValidationError("report_receipt_path_conflict")
            if os.path.lexists(receipt_path):
                raise PlatformValidationError("validation_reveal_already_consumed")
        elif development_freeze is not None:
            raise PlatformValidationError("development_freeze_not_allowed_for_development")
        curated_path = Path(curated_root)
        from project_health.application.curated_import import _is_link_or_junction

        if not curated_path.is_dir() or _is_link_or_junction(curated_path):
            raise PlatformValidationError("curated_root_invalid")
        phase_samples = [
            sample for sample in study["samples"] if sample["partition"] == study["phase"]
        ]
        samples = [
            _read_selected_sample(curated_path, sample, include_candidate=True)
            for sample in phase_samples
        ]
        if references is not None and Path(references).name != "references.csv":
            raise PlatformValidationError("reference_filename_invalid")
        study["_m1_identity_scope_verified"] = _quality_scope_verified(study, samples)
        reference_bytes = None if references is None else _read_plain_file(Path(references), 16 * 1024 * 1024)
        reference_data = _read_references(references, study, payload=reference_bytes)
        reference_sha256 = None if reference_bytes is None else _hash_bytes(reference_bytes)
        consensus, reference_counts, reference_audit = _quality_consensus(
            reference_data, study, phase_samples
        )
        _attach_quality_predictions(samples)
        source_evidence_sha256 = _source_evidence_fingerprint(samples)
        if study["phase"] == "validation":
            synthetic = study["synthetic_fixture"]
            gate = _quality_evaluation_gate(
                study, samples, consensus, reference_audit, study["selection"]
            )
            if synthetic or not gate["eligible"]:
                return _build_model_quality_report(
                    study,
                    samples,
                    consensus,
                    reference_counts,
                    reference_audit,
                    source_evidence_sha256,
                    reference_sha256,
                    evaluator_sha256,
                    grid_sha256,
                    generated_at=generated_at,
                    validation_gate=gate,
                    reveal_consumed=False,
                    development_receipt=development_receipt,
                    development_freeze_sha256=development_freeze_sha256,
                    suppress_validation_metrics=not synthetic,
                )
            reveal_receipt = {
                "schema_version": 1,
                "kind": "model-quality-validation-reveal-receipt",
                "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
                "study_id": study["study_id"],
                "study_design_sha256": study["design_sha256"],
                "validation_manifest_sha256": _hash_bytes(study_bytes),
                "development_freeze_sha256": development_freeze_sha256,
                "reference_bundle_sha256": reference_sha256,
                "source_evidence_sha256": source_evidence_sha256,
                "evaluator_sha256": evaluator_sha256,
                "prototype_grid_sha256": grid_sha256,
                "selection": study["selection"],
                "selection_sha256": _canonical_sha256(study["selection"]),
                "output_path": str(target.resolve()),
                "preflight": gate["counts"],
                "created_at": _quality_timestamp(generated_at),
            }
            write_platform_validation_report(reveal_receipt, receipt_path)
            return _build_model_quality_report(
                study,
                samples,
                consensus,
                reference_counts,
                reference_audit,
                source_evidence_sha256,
                reference_sha256,
                evaluator_sha256,
                grid_sha256,
                generated_at=generated_at,
                validation_gate=gate,
                reveal_consumed=True,
                development_receipt=development_receipt,
                development_freeze_sha256=development_freeze_sha256,
            )

        return _build_model_quality_report(
            study,
            samples,
            consensus,
            reference_counts,
            reference_audit,
            source_evidence_sha256,
            reference_sha256,
            evaluator_sha256,
            grid_sha256,
            generated_at=generated_at,
            validation_gate=None,
            reveal_consumed=False,
            development_receipt=None,
        )
    except PlatformValidationError:
        raise
    except HealthError as exc:
        raise PlatformValidationError("historical_model_parameters_invalid") from exc
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, OverflowError, csv.Error) as exc:
        raise PlatformValidationError("study_or_curated_input_invalid") from exc


def _validate_model_quality_study(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _MODEL_QUALITY_FIELDS:
        raise PlatformValidationError("model_quality_study_fields_invalid")
    legacy_value = dict(value)
    research = legacy_value.pop("research")
    legacy_value["protocol_version"] = PROTOCOL_VERSION
    study = _validate_study(legacy_value)
    if value.get("reference_version") != REFERENCE_VERSION:
        raise PlatformValidationError("reference_version_missing")
    if not isinstance(research, Mapping) or set(research) != _RESEARCH_FIELDS:
        raise PlatformValidationError("model_quality_research_fields_invalid")
    phase = research.get("phase")
    if not isinstance(phase, str) or phase not in _RESEARCH_PHASES:
        raise PlatformValidationError("model_quality_phase_invalid")
    selection = _validate_quality_selection(research.get("selection"), phase)
    latest = research.get("latest_complete_period")
    if not isinstance(latest, str) or re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", latest) is None:
        raise PlatformValidationError("latest_complete_period_invalid")
    scope_digest = research.get("scope_design_sha256")
    if scope_digest is not None and (not isinstance(scope_digest, str) or _DIGEST.fullmatch(scope_digest) is None):
        raise PlatformValidationError("scope_design_sha256_invalid")
    if not study["synthetic_fixture"]:
        expected_window = {
            "start": _parse_utc(_offset_month(latest, -26) + "-01T00:00:00Z", "scope_start"),
            "end_exclusive": _parse_utc(_offset_month(latest, 1) + "-01T00:00:00Z", "scope_end"),
        }
        if study["window"] != expected_window or study["temporal_cutoff"] != _offset_month(latest, -11):
            raise PlatformValidationError("model_quality_window_mismatch")
        bounds = {"development": (_offset_month(latest, -23), _offset_month(latest, -12)),
                  "validation": (_offset_month(latest, -11), latest)}
        for sample in study["samples"]:
            lower, upper = bounds[sample["partition"]]
            if not lower <= sample["period"] <= upper:
                raise PlatformValidationError("sample_outside_frozen_evaluation_months")

    group_keys = {sample["group_key"] for sample in study["samples"]}
    family_groups = research.get("family_groups")
    group_audit = research.get("group_audit")
    if not isinstance(family_groups, Mapping) or set(family_groups) != group_keys:
        raise PlatformValidationError("research_family_groups_invalid")
    if any(
        not isinstance(key, str)
        or _DIGEST.fullmatch(key) is None
        or not isinstance(family, str)
        or _DIGEST.fullmatch(family) is None
        for key, family in family_groups.items()
    ):
        raise PlatformValidationError("research_family_groups_invalid")
    if not isinstance(group_audit, Mapping) or set(group_audit) != group_keys:
        raise PlatformValidationError("research_group_audit_invalid")
    partitions_by_family: dict[str, set[str]] = defaultdict(set)
    for sample in study["samples"]:
        family = family_groups[sample["group_key"]]
        partitions_by_family[family].add(sample["partition"])
    if any(len(partitions) != 1 for partitions in partitions_by_family.values()):
        raise PlatformValidationError("repository_family_crosses_split")
    normalized_group_audit = {}
    for group_key, audit in group_audit.items():
        if not isinstance(audit, Mapping) or set(audit) != {
            "identity_status", "tuning_exposure"
        }:
            raise PlatformValidationError("research_group_audit_invalid")
        identity_status = audit.get("identity_status")
        exposure = audit.get("tuning_exposure")
        if (
            not isinstance(identity_status, str)
            or identity_status not in {"verified", "unverified"}
            or not isinstance(exposure, str)
            or exposure not in _GROUP_EXPOSURE_STATES
        ):
            raise PlatformValidationError("research_group_audit_invalid")
        normalized_group_audit[group_key] = {
            "identity_status": identity_status,
            "tuning_exposure": exposure,
        }

    annotator_audit = research.get("annotator_audit")
    if not isinstance(annotator_audit, Mapping):
        raise PlatformValidationError("research_annotator_audit_invalid")
    normalized_annotators = {}
    for token, status in annotator_audit.items():
        if not isinstance(token, str) or _ANNOTATOR_TOKEN.fullmatch(token) is None:
            raise PlatformValidationError("research_annotator_audit_invalid")
        if not isinstance(status, str) or status not in _ANNOTATOR_AUDIT_STATES:
            raise PlatformValidationError("research_annotator_audit_invalid")
        normalized_annotators[token] = status

    for sample in study["samples"]:
        sample["family_key"] = family_groups[sample["group_key"]]
    design_value = json.loads(json.dumps(value, ensure_ascii=False))
    design_value["research"]["phase"] = "phase-independent"
    design_value["research"]["selection"] = None
    study.update(
        {
            "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
            "phase": phase,
            "selection": selection,
            "latest_complete_period": latest,
            "scope_design_sha256": scope_digest,
            "family_groups": dict(family_groups),
            "group_audit": normalized_group_audit,
            "annotator_audit": normalized_annotators,
            "design_sha256": _canonical_sha256(design_value),
        }
    )
    return study


def _offset_month(period: str, offset: int) -> str:
    year, month = map(int, period.split("-"))
    index = year * 12 + month - 1 + offset
    if not 12 <= index < 9999 * 12:
        raise PlatformValidationError("research_scope_outside_supported_calendar")
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _latest_complete_period() -> str:
    return _offset_month(datetime.now(timezone.utc).strftime("%Y-%m"), -1)


def _check_study_scope(study: Mapping[str, Any], path: Path | None) -> dict[str, Any] | None:
    """Bind to the M1 design when supplied, including delayed human-reference runs.

    Without a pre-frozen identity design only diagnostic development using the
    current last complete month can start. Formal selection/reveal also requires
    full GitHub identities or explicit byte-bound legacy run identities.
    """
    expected = study["scope_design_sha256"]
    if expected is None:
        if path is not None:
            raise PlatformValidationError("undeclared_study_design")
        if (not study["synthetic_fixture"] and study["phase"] == "development"
                and study["latest_complete_period"] != _latest_complete_period()):
            raise PlatformValidationError("study_endpoint_not_latest_complete_month")
        return None  # unbound studies are diagnostic-only, never formal selection/reveal
    if path is None:
        raise PlatformValidationError("study_design_required")
    body = _read_plain_file(Path(path), _MAX_STUDY_BYTES)
    if _hash_bytes(body) != expected:
        raise PlatformValidationError("study_design_hash_mismatch")
    design = _parse_json_object(body, "study_design")
    if design.get("protocol_version") != MODEL_QUALITY_PROTOCOL_VERSION or design.get("latest_complete_period") != study["latest_complete_period"]:
        raise PlatformValidationError("study_design_scope_mismatch")
    signed = dict(design)
    signature = signed.pop("design_signature", None)
    if signature != _canonical_sha256(signed):
        raise PlatformValidationError("study_design_signature_mismatch")
    for phase in ("development", "validation"):
        entry = design.get(phase)
        if not isinstance(entry, Mapping) or not isinstance(entry.get("repositories"), list):
            raise PlatformValidationError("study_design_cohort_invalid")
        repos = set(entry["repositories"])
        lower = _offset_month(study["latest_complete_period"], -23 if phase == "development" else -11)
        upper = _offset_month(study["latest_complete_period"], -12) if phase == "development" else study["latest_complete_period"]
        if (entry.get("start") != lower or entry.get("end") != upper
                or entry.get("history_start") != _offset_month(lower, -3)
                or len(repos) > 6):
            raise PlatformValidationError("study_design_cohort_invalid")
        if any(s["repo"] not in repos for s in study["samples"] if s["partition"] == phase):
            raise PlatformValidationError("sample_not_in_frozen_study_cohort")
    registry = design.get("identity_registry")
    if registry is None:
        return None  # the original path-only M1 scope remains usable for diagnostics
    from project_health.platforms import validate_repository_identity
    approved = set(design["development"]["repositories"]) | set(design["validation"]["repositories"])
    if not isinstance(registry, Mapping) or set(registry) != approved:
        raise PlatformValidationError("study_identity_registry_invalid")
    stable_ids = set()
    for repo, value in registry.items():
        identity = validate_repository_identity(value)
        if (identity["platform"] != "github" or identity["instance_url"] != "https://github.com"
                or identity["visibility"] != "public" or identity["path"] != repo
                or identity["repository_id"] in stable_ids):
            raise PlatformValidationError("study_identity_registry_invalid")
        stable_ids.add(identity["repository_id"])
    for sample in study["samples"]:
        if (sample["curated_schema_version"] == 2
                and sample["repository_identity"] != registry[sample["repo"]]):
            raise PlatformValidationError("repository_identity_outside_authorized_scope")
    bindings = design.get("legacy_run_bindings", {})
    if not isinstance(bindings, Mapping):
        raise PlatformValidationError("legacy_run_bindings_invalid")
    for key, item in bindings.items():
        if (not isinstance(key, str) or _DIGEST.fullmatch(key) is None or not isinstance(item, Mapping)
                or set(item) != {"repository_identity", "source_evidence_sha256"}
                or item["repository_identity"] not in registry.values()
                or not isinstance(item["source_evidence_sha256"], str)
                or _DIGEST.fullmatch(item["source_evidence_sha256"]) is None):
            raise PlatformValidationError("legacy_run_bindings_invalid")
    return design


def _quality_scope_verified(study: Mapping[str, Any], samples: Sequence[Mapping[str, Any]]) -> bool:
    scope = study.get("_authorized_scope")
    if not isinstance(scope, Mapping) or not samples:
        return False
    for sample in samples:
        identity = scope["identity_registry"][sample["repo"]]
        if sample["curated_schema_version"] == 2:
            if sample["repository_identity"] != identity:
                return False
        else:
            # v1 has no intrinsic remote ID. Formal use needs an explicit audited
            # binding of this exact aggregate snapshot to the approved GitHub ID.
            key = _canonical_sha256({"repo": sample["repo"], "source_run_id": sample["source_run_id"]})
            binding = scope.get("legacy_run_bindings", {}).get(key)
            if (not isinstance(binding, Mapping) or binding["repository_identity"] != identity
                    or binding["source_evidence_sha256"] != sample["source_evidence_sha256"]):
                return False
    return True


def _validate_quality_selection(value: Any, phase: str) -> dict[str, Any] | None:
    if value is None:
        if phase == "validation":
            raise PlatformValidationError("validation_selection_required")
        return None
    if not isinstance(value, Mapping):
        raise PlatformValidationError("model_quality_selection_invalid")
    kind = value.get("kind")
    if kind == "candidate-v1" and set(value) == _SELECTION_FIELDS_CANDIDATE:
        return {"kind": "candidate-v1"}
    if (
        kind == "research-prototype"
        and phase == "validation"
        and set(value) == _SELECTION_FIELDS_RESEARCH
        and isinstance(value.get("variant_id"), str)
    ):
        from project_health.analytics.research_health import research_variants

        known = {item["variant_id"] for item in research_variants()}
        if value["variant_id"] in known:
            return {"kind": kind, "variant_id": value["variant_id"]}
    if phase == "development":
        raise PlatformValidationError("development_selection_must_be_preregistered_candidate_or_empty")
    raise PlatformValidationError("model_quality_selection_invalid")


def create_development_freeze_receipt(
    study_manifest: Path,
    development_report: Path,
    *,
    generated_at: datetime | None = None,
    study_design: Path | None = None,
) -> Path:
    """Create the one allowed, create-only development freeze after its report exists."""

    study_path = Path(study_manifest)
    report_path = Path(development_report)
    if study_path.name != "study-manifest.json":
        raise PlatformValidationError("study_filename_invalid")
    study_bytes = _read_plain_file(study_path, _MAX_STUDY_BYTES)
    raw = _parse_json_object(study_bytes, "study")
    study = _validate_model_quality_study(raw)
    authorized_scope = _check_study_scope(study, study_design)
    if study["phase"] != "development":
        raise PlatformValidationError("development_freeze_phase_invalid")
    report_bytes = _read_plain_file(report_path, 16 * 1024 * 1024)
    report = _parse_json_object(report_bytes, "development_report")
    if (
        report.get("protocol_version") != MODEL_QUALITY_PROTOCOL_VERSION
        or report.get("phase") != "development"
        or report.get("study_id") != study["study_id"]
        or report.get("study_design_sha256") != study["design_sha256"]
    ):
        raise PlatformValidationError("development_report_mismatch")
    if (not study["synthetic_fixture"]
            and (authorized_scope is None or report.get("m1_identity_scope_verified") is not True)):
        raise PlatformValidationError("m1_scope_required_for_freeze")
    selection = report.get("development_selection")
    if selection is None:
        raise PlatformValidationError("development_selection_unavailable")
    if not isinstance(selection, Mapping):
        raise PlatformValidationError("development_selection_invalid")
    if study["selection"] is not None and selection != study["selection"]:
        raise PlatformValidationError("development_selection_mismatch")
    if selection.get("kind") == "research-prototype" and report.get("status") != "development_selection_ready":
        raise PlatformValidationError("development_selection_not_supported")
    receipt_path = study_path.parent / f".{study['study_id']}.development-freeze.json"
    receipt = {
        "schema_version": 1,
        "kind": "model-quality-development-freeze-receipt",
        "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
        "study_id": study["study_id"],
        "study_design_sha256": study["design_sha256"],
        "development_manifest_sha256": _hash_bytes(study_bytes),
        "development_report_sha256": _hash_bytes(report_bytes),
        "development_report_path": str(report_path.resolve()),
        "development_evidence_sha256": report.get("source_evidence_sha256"),
        "reference_bundle_sha256": report.get("reference_bundle_sha256"),
        "evaluator_sha256": report.get("evaluator_sha256"),
        "prototype_grid_sha256": report.get("prototype_grid_sha256"),
        "selection": selection,
        "selection_sha256": _canonical_sha256(selection),
        "created_at": _quality_timestamp(generated_at),
    }
    write_platform_validation_report(receipt, receipt_path)
    return receipt_path


def _read_development_freeze(
    path: Path,
    study: Mapping[str, Any],
    evaluator_sha256: str,
    grid_sha256: str,
) -> tuple[dict[str, Any], str]:
    receipt_bytes = _read_plain_file(path, 1024 * 1024)
    receipt = _parse_json_object(receipt_bytes, "development_freeze")
    expected_fields = {
        "schema_version", "kind", "protocol_version", "study_id",
        "study_design_sha256", "development_manifest_sha256",
        "development_report_sha256", "development_report_path",
        "development_evidence_sha256", "reference_bundle_sha256",
        "evaluator_sha256", "prototype_grid_sha256", "selection",
        "selection_sha256", "created_at",
    }
    if set(receipt) != expected_fields:
        raise PlatformValidationError("development_freeze_fields_invalid")
    selection = _validate_quality_selection(receipt["selection"], "validation")
    if (
        not isinstance(receipt.get("schema_version"), int)
        or isinstance(receipt.get("schema_version"), bool)
        or receipt.get("schema_version") != 1
        or receipt.get("kind") != "model-quality-development-freeze-receipt"
        or receipt.get("protocol_version") != MODEL_QUALITY_PROTOCOL_VERSION
        or receipt.get("study_id") != study["study_id"]
        or receipt.get("study_design_sha256") != study["design_sha256"]
        or selection != study["selection"]
        or receipt.get("selection_sha256") != _canonical_sha256(selection)
        or receipt.get("evaluator_sha256") != evaluator_sha256
        or receipt.get("prototype_grid_sha256") != grid_sha256
    ):
        raise PlatformValidationError("development_freeze_mismatch")
    for field in (
        "study_design_sha256", "development_manifest_sha256",
        "development_report_sha256", "development_evidence_sha256",
        "evaluator_sha256", "prototype_grid_sha256", "selection_sha256",
    ):
        if not isinstance(receipt.get(field), str) or _DIGEST.fullmatch(receipt[field]) is None:
            raise PlatformValidationError("development_freeze_integrity_invalid")
    if receipt["reference_bundle_sha256"] is not None and (
        not isinstance(receipt["reference_bundle_sha256"], str)
        or _DIGEST.fullmatch(receipt["reference_bundle_sha256"]) is None
    ):
        raise PlatformValidationError("development_freeze_integrity_invalid")
    _parse_utc(receipt.get("created_at"), "development_freeze_created_at")
    return receipt, _hash_bytes(receipt_bytes)


def _hash_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical_sha256(value: Any) -> str:
    try:
        payload = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise PlatformValidationError("canonical_input_invalid") from exc
    return _hash_bytes(payload)


def _quality_timestamp(value: datetime | None) -> str:
    if value is None:
        value = datetime.now(timezone.utc)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise PlatformValidationError("generated_at_invalid")
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _research_grid_sha256() -> str:
    from project_health.analytics.research_health import research_variant_grid_sha256

    return research_variant_grid_sha256()


# Explicit semantic dependency closure: consensus, source/time/identity checks,
# strict curated parsing, saved-model validation and research statistics all
# participate in a freeze. No config, data, credentials or unrelated files read.
_EVALUATOR_SOURCES = (
    "analytics/model_quality.py", "analytics/platform_validation.py",
    "analytics/platform_validation_cli.py", "analytics/candidate_health.py",
    "analytics/research_health.py", "analytics/annotations.py", "analytics/health.py",
    "analytics/coverage.py", "analytics/resource_provenance.py",
    "api/curated.py", "api/platform_curated.py", "application/curated_import.py", "platforms.py", "commit_time.py",
    "ingestion/resource_reuse.py", "ingestion/platform_window.py",
)


def _model_quality_evaluator_sha256() -> str:
    source_root = Path(__file__).parents[1]
    digest = hashlib.sha256()
    for relative in _EVALUATOR_SOURCES:
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update((source_root / relative).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _quality_consensus(
    references: Mapping[str, Any],
    study: Mapping[str, Any],
    samples: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, int], dict[str, Any]]:
    from project_health.analytics.annotations import build_consensus

    selected_ids = {sample["sample_id"] for sample in samples}
    human_rows = [
        row for row in references.get("reference_rows", [])
        if row.get("sample_id") in selected_ids and row.get("status") == "provided"
    ]
    reference_rows = [row for row in human_rows if row.get("origin") == "independent_human"]
    synthetic_rows = [row for row in human_rows if row.get("origin") == "synthetic_fixture"]
    ai_rows = [row for row in human_rows if row.get("origin") == "ai_generated"]
    audit = study["annotator_audit"]
    per_sample_tokens: dict[str, set[str]] = defaultdict(set)
    for row in reference_rows:
        if audit.get(row.get("annotator")) == "independent":
            per_sample_tokens[row["sample_id"]].add(row["annotator"])
    if study["synthetic_fixture"]:
        trusted = [
            item for item in references["records"]
            if item.get("origin") == "synthetic_fixture" and item.get("repo") in selected_ids
        ]
    else:
        adequate_ids = {
            sample_id for sample_id, tokens in per_sample_tokens.items() if len(tokens) >= 2
        }
        trusted = [
            item for item in references["records"]
            if item.get("origin") == "independent_human"
            and item.get("repo") in adequate_ids
            and audit.get(item.get("annotator")) == "independent"
        ]
    expected_keys = [(sample["sample_id"], sample["period"]) for sample in samples]
    consensus_items, _ = build_consensus(trusted, expected_keys)
    consensus = {item["repo"]: item for item in consensus_items}
    usable = sum(item["consensus_level"] in _QUALITY_LEVELS for item in consensus.values())
    counts = {
        "expected_sample_count": len(samples),
        "provided_independent_human_annotation_count": len(reference_rows),
        "provided_ai_annotation_count": len(ai_rows),
        "provided_synthetic_annotation_count": len(synthetic_rows),
        "explicit_pending_row_count": sum(
            row.get("sample_id") in selected_ids and row.get("status") == "pending"
            for row in references.get("reference_rows", [])
        ),
        "independent_annotator_count": len(
            {token for tokens in per_sample_tokens.values() for token in tokens}
        ),
        "samples_with_two_independent_annotators": sum(
            len(tokens) >= 2 for tokens in per_sample_tokens.values()
        ),
        "samples_without_two_independent_annotators": sum(
            len(per_sample_tokens.get(sample["sample_id"], set())) < 2
            for sample in samples
        ) if not study["synthetic_fixture"] else 0,
        "pending_or_unreviewed_sample_count": sum(
            item["annotation_count"] == 0 for item in consensus.values()
        ),
        "explicit_unknown_sample_count": sum(
            item["annotation_count"] > 0 and item["consensus_level"] == "unknown"
            and not item["unresolved_tie"] for item in consensus.values()
        ),
        "tied_sample_count": sum(item["unresolved_tie"] for item in consensus.values()),
        "conflicting_sample_count": sum(item["conflict"] for item in consensus.values()),
        "usable_consensus_count": usable,
    }
    audit_status = {
        "annotator_independence": "synthetic_fixture" if study["synthetic_fixture"] else "manifest_attested",
        "independent_annotator_count": counts["independent_annotator_count"],
        "eligible_sample_count": counts["samples_with_two_independent_annotators"],
        "reference_origin_audit": "ai_excluded",
    }
    return consensus, counts, audit_status


def _attach_quality_predictions(samples: Sequence[dict[str, Any]]) -> None:
    from project_health.analytics.research_health import (
        _candidate_prediction_records,
        research_variants,
        score_research_variants,
    )

    variant_definitions = {variant["variant_id"]: variant for variant in research_variants()}
    variant_ids = list(variant_definitions)
    run_predictions: dict[tuple[str, str, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    for sample in samples:
        predictions: dict[str, dict[str, Any] | None] = {
            "baseline-v1": None,
            "calibrated-v1": None,
            "candidate-v1": None,
        }
        for name in ("baseline-v1", "calibrated-v1"):
            document = sample["models"].get(name)
            if isinstance(document, Mapping):
                predictions[name] = {
                    "score": None,
                    "level": document["level"],
                    "component_availability": tuple(document["components"]),
                    "subitem_availability": None,
                    "parameter_signature": document["parameter_signature"],
                    "abstention_reason": "prediction_unavailable" if document["level"] == "unknown" else None,
                }
        candidate_document = sample.get("candidate_document")
        variant_rows: dict[str, dict[str, dict[str, Any]]] = {}
        if isinstance(candidate_document, Mapping):
            cache_key = (
                sample["group_key"],
                sample["source_run_id"],
                sample["source_evidence_sha256"],
            )
            cached = run_predictions.get(cache_key)
            if cached is None:
                candidate_records = _candidate_prediction_records(candidate_document)
                variant_rows = score_research_variants(
                    candidate_document, sample["_summary"], sample["_metric_rows"]
                )
                run_predictions[cache_key] = (candidate_records, variant_rows)
            else:
                candidate_records, variant_rows = cached
            candidate_prediction = candidate_records.get(sample["period"])
            candidate_signature = candidate_document.get("candidate", {}).get("parameter_signature")
            if candidate_prediction is not None:
                predictions["candidate-v1"] = {
                    **candidate_prediction,
                    "parameter_signature": candidate_signature,
                }
        for variant_id in variant_ids:
            predictions[variant_id] = (
                variant_rows.get(variant_id, {}).get(sample["period"])
                if variant_rows else None
            )
            if predictions[variant_id] is not None:
                variant = predictions[variant_id]
                variant["parameter_signature"] = _canonical_sha256(
                    {"version": "model-quality-research-v1",
                     "parameters": variant_definitions[variant_id],
                     "evidence_model": candidate_document["model"]}
                )
        sample["_quality_predictions"] = predictions
        sample["_quality_eligible"] = (
            sample["source_status"] == "full"
            and sample["period_source_status"] == "full"
            and sample["metric_row_present"]
        )


def _source_evidence_fingerprint(samples: Sequence[Mapping[str, Any]]) -> str:
    material = [
        {"sample_id": sample["sample_id"], "evidence_sha256": sample["source_evidence_sha256"]}
        for sample in sorted(samples, key=lambda item: item["sample_id"])
    ]
    return _canonical_sha256(material)


def _quality_group_audit(study: Mapping[str, Any], samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    groups = {sample["group_key"] for sample in samples}
    audit = [study["group_audit"][key] for key in groups]
    families = {study["family_groups"][key] for key in groups}
    return {
        "repository_group_count": len(groups),
        "repository_family_count": len(families),
        "identity_verified_group_count": sum(item["identity_status"] == "verified" for item in audit),
        "tuning_exposure_counts": {
            status: sum(item["tuning_exposure"] == status for item in audit)
            for status in sorted(_GROUP_EXPOSURE_STATES)
        },
        "audit_source": "manifest_attested_not_independently_verified",
    }


def _quality_evaluation_gate(
    study: Mapping[str, Any],
    samples: Sequence[Mapping[str, Any]],
    consensus: Mapping[str, Mapping[str, Any]],
    reference_audit: Mapping[str, Any],
    selection: Mapping[str, Any],
) -> dict[str, Any]:
    from project_health.analytics.research_health import research_variants

    group_audit = _quality_group_audit(study, samples)
    validation_groups = {sample["group_key"] for sample in samples}
    identity_ok = all(
        study["group_audit"][key]["identity_status"] == "verified"
        for key in validation_groups
    )
    exposure_ok = all(
        study["group_audit"][key]["tuning_exposure"] == "audited_unexposed"
        for key in validation_groups
    )
    reference_ok = (
        reference_audit["annotator_independence"] == "manifest_attested"
        and reference_audit["independent_annotator_count"] >= 2
    )
    comparison_model = (
        selection["variant_id"]
        if selection["kind"] == "research-prototype"
        else "candidate-v1"
    )
    comparison_groups = _quality_pair_comparisons(
        samples, consensus, "candidate-v1", comparison_model, preflight_only=True
    )
    qualifying = [
        group for group in comparison_groups
        if _quality_group_has_minimum(group)
    ]
    pair_count = max((group["paired_sample_count"] for group in comparison_groups), default=0)
    family_count = max((group["repository_family_count"] for group in comparison_groups), default=0)
    category_min = max(
        (min(group["reference_class_counts"].values()) for group in comparison_groups),
        default=0,
    )
    is_synthetic = study["synthetic_fixture"]
    reasons = []
    if is_synthetic:
        reasons.append("synthetic_fixture_cannot_validate")
    if study.get("_m1_identity_scope_verified") is not True:
        reasons.append("m1_identity_scope_unverified")
    if group_audit["repository_family_count"] < _QUALITY_MIN_GROUPS:
        reasons.append("validation_repository_family_minimum_not_met")
    if not identity_ok:
        reasons.append("repository_identity_audit_incomplete")
    if not exposure_ok:
        reasons.append("holdout_tuning_exposure_not_audited_unexposed")
    if not reference_ok:
        reasons.append("independent_reference_audit_incomplete")
    if not qualifying:
        reasons.append("paired_reference_minimum_not_met")
    elif len(qualifying) > 1:
        reasons.append("multiple_component_strata_cannot_be_ranked_together")
    counts = {
        "repository_group_count": group_audit["repository_group_count"],
        "repository_family_count": group_audit["repository_family_count"],
        "paired_sample_count": pair_count,
        "paired_repository_family_count": family_count,
        "minimum_reference_class_count": category_min,
    }
    return {
        "eligible": not reasons,
        "reasons": sorted(set(reasons)),
        "counts": counts,
        "identity_audit_ok": identity_ok,
        "exposure_audit_ok": exposure_ok,
        "reference_audit_ok": reference_ok,
        "qualifying_comparison_group_count": len(qualifying),
        "comparison_groups": comparison_groups,
    }


def _quality_group_has_minimum(group: Mapping[str, Any]) -> bool:
    counts = group.get("reference_class_counts", {})
    return (
        group.get("paired_sample_count", 0) >= _QUALITY_MIN_PAIRS
        and group.get("repository_family_count", 0) >= _QUALITY_MIN_GROUPS
        and all(counts.get(label, 0) >= _QUALITY_MIN_PER_CLASS for label in _QUALITY_LEVELS)
    )


def _quality_pair_comparisons(
    samples: Sequence[Mapping[str, Any]],
    consensus: Mapping[str, Mapping[str, Any]],
    left_name: str,
    right_name: str,
    *,
    include_bootstrap: bool = False,
    preflight_only: bool = False,
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, tuple[str, ...], tuple[str, ...]], list[dict[str, Any]]] = defaultdict(list)
    for sample in samples:
        reference = consensus.get(sample["sample_id"])
        if not isinstance(reference, Mapping) or reference.get("consensus_level") not in _QUALITY_LEVELS:
            continue
        if not sample.get("_quality_eligible"):
            continue
        predictions = sample.get("_quality_predictions", {})
        left = predictions.get(left_name)
        right = predictions.get(right_name)
        if not isinstance(left, Mapping) or not isinstance(right, Mapping):
            continue
        if left.get("parameter_signature") is None or right.get("parameter_signature") is None:
            continue
        if left.get("level") not in _QUALITY_LEVELS or right.get("level") not in _QUALITY_LEVELS:
            continue
        left_components = tuple(left.get("component_availability") or ())
        right_components = tuple(right.get("component_availability") or ())
        left_subitems = left.get("subitem_availability")
        right_subitems = right.get("subitem_availability")
        if left_components != right_components or left_subitems != right_subitems:
            continue
        key = (left["parameter_signature"], right["parameter_signature"],
               left_components, tuple(left_subitems or ()))
        grouped[key].append(
            {
                "actual": reference["consensus_level"],
                "left": left["level"],
                "right": right["level"],
                "family_key": sample["family_key"],
            }
        )
    result = []
    for (left_signature, right_signature, components, subitems), rows in sorted(grouped.items()):
        item: dict[str, Any] = {
            "comparison_signature": _canonical_sha256(
                {"left_parameters": left_signature, "right_parameters": right_signature,
                 "components": components, "subitems": subitems}
            ),
            # Development compares variants on the same frozen reference model
            # and evidence stratum, but each actual pair retains both signatures.
            "selection_basis_signature": _canonical_sha256(
                {"left_parameters": left_signature, "components": components, "subitems": subitems}
            ),
            "left_parameter_signature": left_signature,
            "right_parameter_signature": right_signature,
            "component_availability": list(components),
            "subitem_availability": list(subitems),
            "paired_sample_count": len(rows),
            "repository_family_count": len({row["family_key"] for row in rows}),
            "reference_class_counts": {
                label: sum(row["actual"] == label for row in rows)
                for label in _QUALITY_LEVELS
            },
        }
        if preflight_only:
            result.append(item)
            continue
        left_metrics = _quality_classification_metrics(rows, "left")
        right_metrics = _quality_classification_metrics(rows, "right")
        item.update(
            {
                "candidate_v1": left_metrics,
                "comparison_model": right_metrics,
                "macro_f1_delta": _metric_difference(
                    right_metrics["macro_f1"], left_metrics["macro_f1"]
                ),
                "ordinal_mae_delta": _metric_difference(
                    right_metrics["ordinal_mae"], left_metrics["ordinal_mae"]
                ),
            }
        )
        if include_bootstrap and _quality_group_has_minimum(item):
            item["confidence_interval"] = {
                "comparison_signature": item["comparison_signature"],
                **_cluster_bootstrap(rows),
            }
        elif include_bootstrap:
            item["confidence_interval"] = {
                "comparison_signature": item["comparison_signature"],
                "status": "unavailable",
                "reason_code": "comparison_group_below_formal_minimum",
                "effective_resample_count": 0,
                "replicate_count": _BOOTSTRAP_REPLICATES,
                "seed": _BOOTSTRAP_SEED,
                "confidence_level": 0.95,
            }
        else:
            item["confidence_interval"] = {
                "status": "unavailable",
                "reason_code": "development_selection_is_descriptive",
                "effective_resample_count": 0,
                "replicate_count": _BOOTSTRAP_REPLICATES,
                "seed": _BOOTSTRAP_SEED,
                "confidence_level": 0.95,
            }
        result.append(item)
    return result


def _quality_classification_metrics(
    rows: Sequence[Mapping[str, Any]],
    prediction_field: str,
) -> dict[str, Any]:
    matrix = [[0 for _ in _QUALITY_LEVELS] for _ in _QUALITY_LEVELS]
    actual_counts = Counter()
    predicted_counts = Counter()
    absolute_errors = []
    correct = 0
    for row in rows:
        actual = row.get("actual")
        predicted = row.get(prediction_field)
        if actual not in _QUALITY_LEVEL_INDEX or predicted not in _QUALITY_LEVEL_INDEX:
            continue
        actual_index = _QUALITY_LEVEL_INDEX[actual]
        predicted_index = _QUALITY_LEVEL_INDEX[predicted]
        matrix[_QUALITY_LEVELS.index(actual)][_QUALITY_LEVELS.index(predicted)] += 1
        actual_counts[actual] += 1
        predicted_counts[predicted] += 1
        absolute_errors.append(abs(actual_index - predicted_index))
        correct += actual == predicted
    per_class = {}
    f1_values = []
    for label in _QUALITY_LEVELS:
        true_positive = matrix[_QUALITY_LEVELS.index(label)][_QUALITY_LEVELS.index(label)]
        support = actual_counts[label]
        predicted_total = predicted_counts[label]
        precision = (
            true_positive / predicted_total
            if predicted_total
            else (0.0 if support else None)
        )
        recall = (
            true_positive / support
            if support
            else (0.0 if predicted_total else None)
        )
        denominator = support + predicted_total
        f1 = 2 * true_positive / denominator if denominator else None
        if f1 is not None:
            f1_values.append(f1)
        per_class[label] = {
            "support": support,
            "precision": _round_metric(precision),
            "recall": _round_metric(recall),
            "f1": _round_metric(f1),
        }
    fixed_macro_f1 = (
        _round_metric(math.fsum(f1_values) / len(_QUALITY_LEVELS))
        if len(f1_values) == len(_QUALITY_LEVELS)
        else None
    )
    count = len(absolute_errors)
    return {
        "sample_count": count,
        "accuracy": _round_metric(correct / count) if count else None,
        "macro_f1": fixed_macro_f1,
        "ordinal_mae": _round_metric(math.fsum(absolute_errors) / count) if count else None,
        "per_class": per_class,
        "confusion_matrix": {"labels": list(_QUALITY_LEVELS), "rows": matrix},
    }


def _cluster_bootstrap(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    import random

    families: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        families[str(row["family_key"])].append(row)
    base = {
        "replicate_count": _BOOTSTRAP_REPLICATES,
        "seed": _BOOTSTRAP_SEED,
        "confidence_level": 0.95,
        "effective_resample_count": 0,
    }
    if len(families) < _QUALITY_MIN_GROUPS:
        return {**base, "status": "unavailable", "reason_code": "cluster_count_below_minimum", "macro_f1_delta": None, "ordinal_mae_delta": None}
    if any(not any(row["actual"] == label for row in rows) for label in _QUALITY_LEVELS):
        return {**base, "status": "unavailable", "reason_code": "required_reference_class_missing", "macro_f1_delta": None, "ordinal_mae_delta": None}

    keys = sorted(families)
    rng = random.Random(_BOOTSTRAP_SEED)
    f1_deltas: list[float] = []
    mae_deltas: list[float] = []
    for _ in range(_BOOTSTRAP_REPLICATES):
        sampled_rows: list[Mapping[str, Any]] = []
        for _cluster_index in range(len(keys)):
            sampled_rows.extend(families[rng.choice(keys)])
        if any(not any(row["actual"] == label for row in sampled_rows) for label in _QUALITY_LEVELS):
            continue
        left = _quality_classification_metrics(sampled_rows, "left")
        right = _quality_classification_metrics(sampled_rows, "right")
        if left["macro_f1"] is None or right["macro_f1"] is None:
            continue
        f1_deltas.append(right["macro_f1"] - left["macro_f1"])
        mae_deltas.append(right["ordinal_mae"] - left["ordinal_mae"])
    valid = len(f1_deltas)
    if valid < math.ceil(_BOOTSTRAP_REPLICATES * 0.95):
        return {
            **base,
            "status": "unavailable",
            "reason_code": "effective_resamples_below_95_percent",
            "effective_resample_count": valid,
            "macro_f1_delta": None,
            "ordinal_mae_delta": None,
        }
    return {
        **base,
        "status": "available",
        "reason_code": None,
        "effective_resample_count": valid,
        "macro_f1_delta": {
            "lower": _percentile(f1_deltas, 0.025),
            "upper": _percentile(f1_deltas, 0.975),
        },
        "ordinal_mae_delta": {
            "lower": _percentile(mae_deltas, 0.025),
            "upper": _percentile(mae_deltas, 0.975),
        },
    }


def _percentile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return _round_metric(ordered[lower])
    weight = position - lower
    return _round_metric(ordered[lower] * (1.0 - weight) + ordered[upper] * weight)


def _round_metric(value: float | None) -> float | None:
    return None if value is None else round(float(value), 8)


def _metric_difference(left: float | None, right: float | None) -> float | None:
    return None if left is None or right is None else _round_metric(left - right)


def _summarize_quality_model(
    model_name: str,
    samples: Sequence[Mapping[str, Any]],
    consensus: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    grouped: dict[tuple[str | None, tuple[str, ...], tuple[str, ...]], list[dict[str, Any]]] = defaultdict(list)
    reference_count = 0
    scored_count = 0
    for sample in samples:
        reference = consensus.get(sample["sample_id"])
        if not isinstance(reference, Mapping) or reference.get("consensus_level") not in _QUALITY_LEVELS:
            continue
        reference_count += 1
        prediction = sample.get("_quality_predictions", {}).get(model_name)
        if isinstance(prediction, Mapping):
            parameter_signature = prediction.get("parameter_signature")
            components = tuple(prediction.get("component_availability") or ())
            subitems = tuple(prediction.get("subitem_availability") or ())
        else:
            parameter_signature = None
            components = ()
            subitems = ()
        scored = (
            sample.get("_quality_eligible") is True
            and isinstance(prediction, Mapping)
            and isinstance(parameter_signature, str)
            and _DIGEST.fullmatch(parameter_signature) is not None
            and prediction.get("level") in _QUALITY_LEVELS
        )
        grouped[(parameter_signature, components, subitems)].append(
            {
                "actual": reference["consensus_level"],
                "prediction": prediction.get("level") if scored else None,
                "scored": scored,
            }
        )
        if scored:
            scored_count += 1
    result_groups = []
    for (signature, components, subitems), rows in sorted(
        grouped.items(), key=lambda item: (item[0][0] or "", item[0][1], item[0][2])
    ):
        scored_rows = [row for row in rows if row["scored"]]
        metrics = _quality_classification_metrics(
            [{"actual": row["actual"], "prediction": row["prediction"]} for row in scored_rows],
            "prediction",
        )
        group_reference_count = len(rows)
        result_groups.append(
            {
                "parameter_signature": signature,
                "component_availability": list(components),
                "subitem_availability": list(subitems),
                "reference_sample_count": group_reference_count,
                "scored_sample_count": len(scored_rows),
                "abstention_count": group_reference_count - len(scored_rows),
                "all_reference_abstention_rate": _round_metric(
                    (group_reference_count - len(scored_rows)) / group_reference_count
                ) if group_reference_count else None,
                **metrics,
            }
        )
    return {
        "reference_sample_count": reference_count,
        "scored_sample_count": scored_count,
        "abstention_count": reference_count - scored_count,
        "all_reference_abstention_rate": _round_metric(
            (reference_count - scored_count) / reference_count
        ) if reference_count else None,
        "groups": result_groups,
    }


def _development_selection(
    study: Mapping[str, Any],
    samples: Sequence[Mapping[str, Any]],
    consensus: Mapping[str, Mapping[str, Any]],
    reference_audit: Mapping[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    from project_health.analytics.research_health import research_variants

    if not study["synthetic_fixture"] and study.get("_m1_identity_scope_verified") is not True:
        return None, {"status": "not_selected_insufficient_evidence", "reasons": ["m1_identity_scope_unverified"]}
    if study["selection"] is not None:
        return dict(study["selection"]), {"status": "pre_registered_candidate"}
    if study["synthetic_fixture"]:
        return None, {"status": "synthetic_fixture_cannot_select"}
    groups = _quality_group_audit(study, samples)
    identity_ok = groups["identity_verified_group_count"] == groups["repository_group_count"]
    reference_ok = (
        reference_audit["annotator_independence"] == "manifest_attested"
        and reference_audit["independent_annotator_count"] >= 2
    )
    variant_comparisons = {}
    eligible_signatures: set[str] | None = None
    for variant in research_variants():
        variant_id = variant["variant_id"]
        comparisons = _quality_pair_comparisons(
            samples, consensus, "candidate-v1", variant_id
        )
        eligible = {
            item["selection_basis_signature"]
            for item in comparisons
            if _quality_group_has_minimum(item)
        }
        eligible_signatures = eligible if eligible_signatures is None else eligible_signatures & eligible
        variant_comparisons[variant_id] = {
            item["selection_basis_signature"]: item for item in comparisons
        }
    exposure_status = [
        study["group_audit"][key]["tuning_exposure"]
        for key in {sample["group_key"] for sample in samples}
    ]
    reasons = []
    if groups["repository_family_count"] < _QUALITY_MIN_GROUPS:
        reasons.append("development_repository_family_minimum_not_met")
    if not identity_ok:
        reasons.append("repository_identity_audit_incomplete")
    if not reference_ok:
        reasons.append("independent_reference_audit_incomplete")
    if not eligible_signatures:
        reasons.append("development_paired_reference_minimum_not_met")
    if eligible_signatures and len(eligible_signatures) != 1:
        reasons.append("multiple_component_strata_cannot_be_ranked_together")
    if reasons:
        return None, {"status": "not_selected_insufficient_evidence", "reasons": reasons}

    signature = next(iter(eligible_signatures or ()))
    candidates = []
    for variant in research_variants():
        result = variant_comparisons[variant["variant_id"]].get(signature)
        if result is None or result["comparison_model"]["macro_f1"] is None:
            return None, {"status": "not_selected_insufficient_evidence", "reasons": ["four_category_macro_f1_unavailable"]}
        weights = variant["weights"]
        distance = math.fsum(
            abs(weights[name] - base)
            for name, base in (
                ("activity", 0.40),
                ("collaboration", 0.35),
                ("responsiveness", 0.25),
            )
        ) + abs(math.log2(variant["reference_multiplier"]))
        candidates.append(
            (
                -result["comparison_model"]["macro_f1"],
                result["comparison_model"]["ordinal_mae"],
                distance,
                variant["variant_id"],
            )
        )
    winner = min(candidates)
    return {
        "kind": "research-prototype",
        "variant_id": winner[3],
    }, {
        "status": "selected_by_development_rule",
        "selection_basis_signature": signature,
        "selection_gate": {
            "minimum_repository_families": _QUALITY_MIN_GROUPS,
            "minimum_paired_months": _QUALITY_MIN_PAIRS,
            "minimum_per_reference_class": _QUALITY_MIN_PER_CLASS,
            "identity_audit_verified_count": groups["identity_verified_group_count"],
            "tuning_exposure_statuses": sorted(set(exposure_status)),
        },
        "selection_order": ["four_class_macro_f1_descending", "ordinal_mae_ascending", "distance_to_candidate_v1_ascending", "variant_id"],
    }


def _build_model_quality_report(
    study: Mapping[str, Any],
    samples: Sequence[Mapping[str, Any]],
    consensus: Mapping[str, Mapping[str, Any]],
    reference_counts: Mapping[str, int],
    reference_audit: Mapping[str, Any],
    source_evidence_sha256: str,
    reference_bundle_sha256: str | None,
    evaluator_sha256: str,
    grid_sha256: str,
    *,
    generated_at: datetime | None,
    validation_gate: Mapping[str, Any] | None,
    reveal_consumed: bool,
    development_receipt: Mapping[str, Any] | None,
    suppress_validation_metrics: bool = False,
    development_freeze_sha256: str | None = None,
) -> dict[str, Any]:
    from project_health.analytics.research_health import research_variants

    phase = study["phase"]
    variants = [item["variant_id"] for item in research_variants()]
    fixed_results = {
        name: _summarize_quality_model(name, samples, consensus)
        for name in ("baseline-v1", "calibrated-v1", "candidate-v1")
    }
    if suppress_validation_metrics:
        fixed_results = {
            name: {
                "reference_sample_count": reference_counts["usable_consensus_count"],
                "scored_sample_count": 0,
                "abstention_count": reference_counts["usable_consensus_count"],
                "all_reference_abstention_rate": None,
                "groups": [],
            }
            for name in fixed_results
        }
        prototypes = {}
        paired = []
    else:
        if phase == "development":
            prototypes = {
                variant_id: _summarize_quality_model(variant_id, samples, consensus)
                for variant_id in variants
            }
            paired = {
                variant_id: _quality_pair_comparisons(
                    samples, consensus, "candidate-v1", variant_id
                )
                for variant_id in variants
            }
        elif study["selection"]["kind"] == "research-prototype":
            selected_variant = study["selection"]["variant_id"]
            prototypes = {
                selected_variant: _summarize_quality_model(selected_variant, samples, consensus)
            }
            paired = _quality_pair_comparisons(
                samples, consensus, "candidate-v1", selected_variant, include_bootstrap=reveal_consumed
            )
        else:
            prototypes = {}
            paired = _quality_pair_comparisons(
                samples, consensus, "candidate-v1", "candidate-v1", include_bootstrap=reveal_consumed
            )

    selection = None
    selection_details: dict[str, Any]
    if phase == "development":
        selection, selection_details = _development_selection(
            study, samples, consensus, reference_audit
        )
    else:
        selection = study["selection"]
        selection_details = {
            "status": "frozen_selection",
            "development_freeze_sha256": development_freeze_sha256,
        }

    source_counts = Counter(sample["source_status"] for sample in samples)
    period_counts = Counter(sample["period_source_status"] for sample in samples)
    sample_counts = {
        "expected_sample_count": len(samples),
        "repository_group_count": len({sample["group_key"] for sample in samples}),
        "repository_family_count": len({sample["family_key"] for sample in samples}),
        "source_coverage_counts": {
            status: source_counts[status] for status in ("full", "partial", "unknown")
        },
        "sample_period_window_counts": {
            status: period_counts[status] for status in ("full", "partial", "unknown")
        },
        "metric_row_present_count": sum(sample["metric_row_present"] for sample in samples),
        "metric_row_missing_count": sum(not sample["metric_row_present"] for sample in samples),
        "candidate_document_present_count": sum(
            isinstance(sample.get("candidate_document"), Mapping) for sample in samples
        ),
        "research_scoring_eligible_count": sum(sample.get("_quality_eligible") is True for sample in samples),
        "synthetic_fixture": study["synthetic_fixture"],
    }
    limitations = {
        "reference_independence_and_origin_are_manifest_attested_not_independently_verified",
        "repository_identity_family_and_tuning_exposure_audit_are_manifest_attested",
        "confidence_is_recorded_but_not_weighted",
        "baseline_v2_is_not_a_prediction_or_comparison_model_in_this_protocol",
        "source_and_period_coverage_gates_are_not_relaxed",
        "create_only_receipts_are_local_integrity_controls_not_signed_attestations",
        "receipt_lock_is_scoped_to_the_manifest_directory",
    }
    if study.get("_m1_identity_scope_verified") is not True:
        limitations.add("m1_identity_scope_unverified_diagnostic_only")
    if study["synthetic_fixture"]:
        limitations.add("synthetic_fixture_never_establishes_real_calibration")
    if reference_counts["provided_ai_annotation_count"]:
        limitations.add("ai_annotations_excluded_from_reference")
    if reference_counts["explicit_pending_row_count"]:
        limitations.add("pending_reference_rows_retained_separately")
    if reference_counts["explicit_unknown_sample_count"] or reference_counts["tied_sample_count"]:
        limitations.add("unknown_and_tied_consensus_excluded")
    if sample_counts["candidate_document_present_count"] < len(samples):
        limitations.add("candidate_v1_evidence_missing_for_some_samples")
    if phase == "development" and selection is None:
        limitations.add("development_reference_gate_insufficient_no_parameters_selected")
    if validation_gate is not None:
        limitations.update(validation_gate.get("reasons", []))

    if phase == "development":
        status = (
            "synthetic_only" if study["synthetic_fixture"]
            else "development_selection_ready" if selection and selection.get("kind") == "research-prototype"
            else "development_preregistered_candidate" if selection
            else "development_diagnostic" if reference_counts["usable_consensus_count"]
            else "insufficient"
        )
        decision = "not_assessed"
        calibration_status = "unvalidated"
    elif study["synthetic_fixture"]:
        status = "synthetic_only"
        decision = "not_assessed"
        calibration_status = "unvalidated"
    elif not reveal_consumed:
        status = "insufficient"
        decision = "not_assessed"
        calibration_status = "unvalidated"
    elif study["selection"]["kind"] != "research-prototype":
        status = "evaluated"
        decision = "not_assessed"
        calibration_status = "unvalidated"
    else:
        selected_variant = study["selection"]["variant_id"]
        selected_groups = [group for group in paired if _quality_group_has_minimum(group)]
        if len(selected_groups) != 1:
            status = "insufficient"
            decision = "not_assessed"
            calibration_status = "unvalidated"
        else:
            comparison = selected_groups[0]
            interval = comparison["confidence_interval"]
            if interval.get("status") != "available":
                status = "insufficient"
                decision = "not_assessed"
                calibration_status = "unvalidated"
            else:
                candidate_abstention = fixed_results["candidate-v1"]["all_reference_abstention_rate"]
                prototype_abstention = prototypes[selected_variant]["all_reference_abstention_rate"]
                improved = (
                    comparison["macro_f1_delta"] is not None
                    and comparison["macro_f1_delta"] >= 0.03
                    and comparison["ordinal_mae_delta"] is not None
                    and comparison["ordinal_mae_delta"] <= 0
                    and prototype_abstention is not None
                    and candidate_abstention is not None
                    and prototype_abstention <= candidate_abstention
                    and interval["macro_f1_delta"]["lower"] > 0
                )
                status = "evaluated"
                decision = "passed" if improved else "not_improved"
                calibration_status = "research_gate_met_not_productized" if improved else "unvalidated"

    generated = _quality_timestamp(generated_at)
    group_audit = _quality_group_audit(study, samples)
    intervals = [
        group.get("confidence_interval")
        for group in paired
        if group.get("confidence_interval", {}).get("status") == "available"
    ] if isinstance(paired, list) else []
    report = {
        "schema_version": MODEL_QUALITY_REPORT_SCHEMA_VERSION,
        "kind": MODEL_QUALITY_REPORT_KIND,
        "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
        "study_id": study["study_id"],
        "phase": phase,
        "generated_at": generated,
        "synthetic_fixture": study["synthetic_fixture"],
        "study_design_sha256": study["design_sha256"],
        "latest_complete_period": study["latest_complete_period"],
        "scope_design_sha256": study["scope_design_sha256"],
        "m1_identity_scope_verified": study.get("_m1_identity_scope_verified") is True,
        "status": status,
        "decision": decision,
        "calibration_status": calibration_status,
        "reveal_consumed": reveal_consumed,
        "development_selection": selection,
        "selection_details": selection_details,
        "sample_counts": sample_counts,
        "references": dict(reference_counts),
        "reference_audit": dict(reference_audit),
        "repository_audit": group_audit,
        "models": fixed_results,
        "research_variant_definitions": research_variants(),
        "research_prototypes": prototypes,
        "paired_comparisons": paired,
        "confidence_intervals": {
            "status": "available" if intervals else "unavailable",
            "comparisons": intervals,
            "reason_code": None if intervals else (
                "development_selection_is_descriptive" if phase == "development"
                else "cluster_bootstrap_unavailable_or_not_applicable"
            ),
            "replicate_count": _BOOTSTRAP_REPLICATES,
            "seed": _BOOTSTRAP_SEED,
            "confidence_level": 0.95,
            "minimum_effective_replicate_count": math.ceil(_BOOTSTRAP_REPLICATES * 0.95),
        },
        "validation_preflight": dict(validation_gate) if validation_gate is not None else None,
        "integrity": {
            "source_evidence_sha256": source_evidence_sha256,
            "reference_bundle_sha256": reference_bundle_sha256,
            "evaluator_sha256": evaluator_sha256,
            "prototype_grid_sha256": grid_sha256,
        },
        "source_evidence_sha256": source_evidence_sha256,
        "reference_bundle_sha256": reference_bundle_sha256,
        "evaluator_sha256": evaluator_sha256,
        "prototype_grid_sha256": grid_sha256,
        "limitations": sorted(limitations),
    }
    return report



__all__ = [
    "MODEL_QUALITY_PROTOCOL_VERSION",
    "MODEL_QUALITY_REPORT_KIND",
    "MODEL_QUALITY_REPORT_SCHEMA_VERSION",
    "create_development_freeze_receipt",
    "evaluate_model_quality",
]
