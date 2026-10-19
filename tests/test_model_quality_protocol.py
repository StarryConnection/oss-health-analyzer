"""Synthetic protocol, freeze, and once-only reveal tests."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from project_health.analytics.candidate_health import build_candidate_result
from project_health.analytics.health import HealthModelConfig
from project_health.analytics.model_quality import (
    MODEL_QUALITY_PROTOCOL_VERSION,
    _cluster_bootstrap,
    _model_quality_evaluator_sha256,
    _research_grid_sha256,
    _validate_model_quality_study,
    create_development_freeze_receipt,
    evaluate_model_quality,
)
from project_health.analytics.platform_validation import (
    REFERENCE_FIELDS,
    REFERENCE_VERSION,
    STUDY_KIND,
    PlatformValidationError,
    evaluate_study,
    repository_group_key,
)
from project_health.platforms import repository_identity
from test_platform_validation import _create_curated_run


STUDY_ID = "study-0123456789abcdef"


def _identity(repo: str, remote_id: int) -> dict:
    return repository_identity("gitee", "https://gitee.com", remote_id, repo, "public")


def _study_value(
    *,
    development_identity: dict,
    validation_identity: dict,
    phase: str,
    selection: dict | None,
    synthetic: bool = True,
) -> dict:
    samples = [
        {
            "sample_id": "development-sample",
            "repo": development_identity["path"],
            "source_run_id": "not-read-development-run",
            "period": "2023-01",
            "curated_schema_version": 2,
            "repository_identity": development_identity,
        },
        {
            "sample_id": "validation-sample",
            "repo": validation_identity["path"],
            "source_run_id": "synthetic-validation-run",
            "period": "2024-01",
            "curated_schema_version": 2,
            "repository_identity": validation_identity,
        },
    ]
    groups = {
        repository_group_key(
            curated_schema_version=2,
            repo=sample["repo"],
            repository_identity=sample["repository_identity"],
        ): "development" if sample["sample_id"] == "development-sample" else "validation"
        for sample in samples
    }
    families = {
        key: hashlib.sha256(("family-" + key).encode()).hexdigest()
        for key in groups
    }
    audit = {
        key: {
            "identity_status": "verified",
            "tuning_exposure": "known_exposed" if partition == "development" else "audited_unexposed",
        }
        for key, partition in groups.items()
    }
    return {
        "schema_version": 2,
        "kind": STUDY_KIND,
        "study_id": STUDY_ID,
        "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
        "reference_version": REFERENCE_VERSION,
        "window": {
            "start": "2021-11-01T00:00:00Z",
            "end_exclusive": "2024-02-01T00:00:00Z",
        },
        "split": {
            "split_version": 1,
            "assignment_version": "explicit-group-temporal-v1",
            "temporal_cutoff": "2023-02",
            "groups": groups,
        },
        "samples": samples,
        "synthetic_fixture": synthetic,
        "research": {
            "phase": phase,
            "selection": selection,
            "latest_complete_period": "2024-01",
            "scope_design_sha256": None,
            "family_groups": families,
            "group_audit": audit,
            "annotator_audit": {"a-0000000000000001": "independent"},
        },
    }


def _candidate_config() -> HealthModelConfig:
    return HealthModelConfig.from_mapping(
        "candidate-v1",
        {
            "component_weights": {"activity": 0.4, "collaboration": 0.35, "responsiveness": 0.25},
            "activity_caps": {"commit_count": 10, "issue_opened_count": 10, "pr_opened_count": 10, "release_count": 1},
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


def test_legacy_dispatch_keeps_v2_report_and_does_not_call_new_handler(tmp_path: Path) -> None:
    manifest = tmp_path / "study-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "kind": STUDY_KIND,
                "study_id": STUDY_ID,
                "protocol_version": "platform-validation-v1",
                "reference_version": None,
                "window": {
                    "start": "2024-01-01T00:00:00Z",
                    "end_exclusive": "2024-02-01T00:00:00Z",
                },
                "split": {
                    "split_version": 1,
                    "assignment_version": "explicit-group-temporal-v1",
                    "temporal_cutoff": "2024-01",
                    "groups": {},
                },
                "samples": [],
                "synthetic_fixture": True,
            }
        ),
        encoding="utf-8",
    )
    curated_root = tmp_path / "curated"
    curated_root.mkdir()

    report = evaluate_study(
        manifest,
        curated_root,
        model_quality_handler=lambda *_args, **_kwargs: pytest.fail("new protocol handler called"),
    )

    assert report["schema_version"] == 2
    assert report["protocol_version"] == "platform-validation-v1"
    assert report["decision"] == "not_assessed"


def test_model_quality_study_freezes_family_separation_and_rejects_cross_split_family() -> None:
    development = _identity("dev/project", 101)
    validation = _identity("holdout/project", 202)
    value = _study_value(
        development_identity=development,
        validation_identity=validation,
        phase="development",
        selection=None,
    )
    checked = _validate_model_quality_study(value)
    assert checked["phase"] == "development"
    assert checked["selection"] is None
    assert checked["design_sha256"]

    group_ids = list(value["research"]["family_groups"])
    value["research"]["family_groups"][group_ids[1]] = value["research"]["family_groups"][group_ids[0]]
    with pytest.raises(PlatformValidationError, match="repository_family_crosses_split"):
        _validate_model_quality_study(value)


def test_repository_cluster_bootstrap_is_fixed_and_reports_effective_draws() -> None:
    rows = [
        {
            "actual": label,
            "left": label,
            "right": label,
            "family_key": f"family-{family}",
        }
        for family in range(6)
        for label in ("healthy", "stable", "warning", "risk")
    ]
    first = _cluster_bootstrap(rows)
    second = _cluster_bootstrap(rows)
    assert first == second
    assert first["status"] == "available"
    assert first["seed"] == 20261019
    assert first["replicate_count"] == 2000
    assert first["effective_resample_count"] >= 1900
    assert first["macro_f1_delta"] == {"lower": 0.0, "upper": 0.0}
    assert first["ordinal_mae_delta"] == {"lower": 0.0, "upper": 0.0}

    without_risk = [row for row in rows if row["actual"] != "risk"]
    unavailable = _cluster_bootstrap(without_risk)
    assert unavailable["status"] == "unavailable"
    assert unavailable["reason_code"] == "required_reference_class_missing"


def test_development_freeze_receipt_is_create_only_and_bound_to_report(tmp_path: Path) -> None:
    development = _identity("dev/project", 101)
    validation = _identity("holdout/project", 202)
    study_path = tmp_path / "study-manifest.json"
    value = _study_value(
        development_identity=development,
        validation_identity=validation,
        phase="development",
        selection={"kind": "candidate-v1"},
    )
    study_path.write_text(json.dumps(value), encoding="utf-8")
    checked = _validate_model_quality_study(value)
    report_path = tmp_path / "development-report.json"
    report_path.write_text(
        json.dumps(
            {
                "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
                "phase": "development",
                "study_id": STUDY_ID,
                "study_design_sha256": checked["design_sha256"],
                "development_selection": {"kind": "candidate-v1"},
                "source_evidence_sha256": "a" * 64,
                "reference_bundle_sha256": None,
                "evaluator_sha256": _model_quality_evaluator_sha256(),
                "prototype_grid_sha256": _research_grid_sha256(),
            }
        ),
        encoding="utf-8",
    )

    receipt = create_development_freeze_receipt(study_path, report_path)
    stored = json.loads(receipt.read_text(encoding="utf-8"))
    assert stored["selection"] == {"kind": "candidate-v1"}
    assert stored["study_design_sha256"] == checked["design_sha256"]
    with pytest.raises(PlatformValidationError, match="output_already_exists"):
        create_development_freeze_receipt(study_path, report_path)


@pytest.mark.parametrize("synthetic", [True, False])
def test_validation_without_real_minimum_never_consumes_reveal(
    tmp_path: Path,
    synthetic: bool,
    monkeypatch,
) -> None:
    monkeypatch.setattr("project_health.analytics.model_quality._latest_complete_period", lambda: "2024-01")
    curated_run, summary = _create_curated_run(
        tmp_path / "fixture-run", repo="holdout/project", remote_id=202,
        run_id="synthetic-validation-run", commit_count=4,
    )
    rows = [
        json.loads(line)
        for line in (curated_run / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    candidate = build_candidate_result(summary, rows, _candidate_config())
    (curated_run / "health-candidate-v1.json").write_text(
        json.dumps(candidate), encoding="utf-8"
    )
    curated_root = tmp_path / "curated-root"
    target = curated_root / summary["repository_identity"]["repository_id"] / summary["source_run_id"]
    target.parent.mkdir(parents=True)
    shutil.copytree(curated_run, target)

    development_identity = _identity("dev/project", 101)
    validation_identity = summary["repository_identity"]
    development_path = tmp_path / "study-manifest.json"
    development_value = _study_value(
        development_identity=development_identity,
        validation_identity=validation_identity,
        phase="development",
        selection={"kind": "candidate-v1"},
        synthetic=synthetic,
    )
    development_path.write_text(json.dumps(development_value), encoding="utf-8")
    checked = _validate_model_quality_study(development_value)
    development_report = tmp_path / "development-report.json"
    development_report.write_text(
        json.dumps(
            {
                "protocol_version": MODEL_QUALITY_PROTOCOL_VERSION,
                "phase": "development",
                "study_id": STUDY_ID,
                "study_design_sha256": checked["design_sha256"],
                "development_selection": {"kind": "candidate-v1"},
                "source_evidence_sha256": "b" * 64,
                "reference_bundle_sha256": None,
                "evaluator_sha256": _model_quality_evaluator_sha256(),
                "prototype_grid_sha256": _research_grid_sha256(),
            }
        ),
        encoding="utf-8",
    )
    if not synthetic:
        with pytest.raises(PlatformValidationError, match="m1_scope_required_for_freeze"):
            create_development_freeze_receipt(development_path, development_report)
        assert not (tmp_path / f".{STUDY_ID}.development-freeze.json").exists()
        return  # Real studies cannot reach validation through an unbound toy scope.
    freeze = create_development_freeze_receipt(development_path, development_report)

    validation_path = tmp_path / "study-manifest.json"
    validation_value = _study_value(
        development_identity=development_identity,
        validation_identity=validation_identity,
        phase="validation",
        selection={"kind": "candidate-v1"},
        synthetic=synthetic,
    )
    validation_path.write_text(json.dumps(validation_value), encoding="utf-8")
    references_path = tmp_path / "references.csv"
    with references_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(REFERENCE_FIELDS)
        origin = "synthetic_fixture" if synthetic else "independent_human"
        writer.writerow(("validation-sample", "provided", origin, "healthy", "1.0", "a-0000000000000001"))

    report = evaluate_study(
        validation_path,
        curated_root,
        references_path,
        model_quality_handler=evaluate_model_quality,
        development_freeze=freeze,
        output_file=tmp_path / "report.json",
    )

    assert report["schema_version"] == 3
    assert report["protocol_version"] == MODEL_QUALITY_PROTOCOL_VERSION
    assert report["status"] == ("synthetic_only" if synthetic else "insufficient")
    assert report["decision"] == "not_assessed"
    assert report["calibration_status"] == "unvalidated"
    assert report["reveal_consumed"] is False
    assert report["sample_counts"]["candidate_document_present_count"] == 1
    assert "research-w1-r0p5" not in report["research_prototypes"]
    assert not (tmp_path / f".{STUDY_ID}.validation-reveal.json").exists()
