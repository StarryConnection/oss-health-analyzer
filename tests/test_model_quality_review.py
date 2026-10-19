"""Synthetic boundary regressions from parent integration review."""
import csv
import hashlib
import json

import pytest

from project_health.analytics.model_quality import (
    _quality_pair_comparisons, _quality_group_has_minimum, _development_selection,
)
from project_health.analytics.research_health import research_variants


def test_pairing_keeps_distinct_embedded_parameters_in_separate_strata():
    samples, consensus = [], {}
    for index in range(60):
        sample_id = f"sample-{index}"
        label = ("healthy", "stable", "warning", "risk")[index % 4]
        common = {"level": label, "component_availability": ("activity", "collaboration"),
                  "subitem_availability": ("commit_count", "active_contributor_count")}
        samples.append({"sample_id": sample_id, "family_key": f"family-{index % 6}",
                        "_quality_eligible": True,
                        "_quality_predictions": {
                            "candidate-v1": {**common, "parameter_signature": ("a" if index < 30 else "b") * 64},
                            "prototype": {**common, "parameter_signature": "c" * 64}}})
        consensus[sample_id] = {"consensus_level": label}
    pairs = _quality_pair_comparisons(samples, consensus, "candidate-v1", "prototype", preflight_only=True)
    assert len(pairs) == 2
    assert {group["left_parameter_signature"] for group in pairs} == {"a" * 64, "b" * 64}
    assert all(group["paired_sample_count"] == 30 for group in pairs)
    assert not any(_quality_group_has_minimum(group) for group in pairs)


def test_development_compares_different_variants_on_one_frozen_reference_stratum():
    # Synthetic unit exercise of the selection branch, not human research.
    samples, consensus = [], {}
    for index in range(60):
        sample_id, group = f"sample-{index}", f"group-{index % 6}"
        label = ("healthy", "stable", "warning", "risk")[index % 4]
        common = {"level": label, "component_availability": ("activity", "collaboration"),
                  "subitem_availability": ("commit_count", "active_contributor_count")}
        predictions = {"candidate-v1": {**common, "parameter_signature": "a" * 64}}
        for variant in research_variants():
            key = variant["variant_id"]
            predictions[key] = {**common, "parameter_signature": hashlib.sha256(key.encode()).hexdigest()}
        samples.append({"sample_id": sample_id, "group_key": group, "family_key": group,
                        "_quality_eligible": True, "_quality_predictions": predictions})
        consensus[sample_id] = {"consensus_level": label}
    study = {"selection": None, "synthetic_fixture": False, "_m1_identity_scope_verified": True,
             "family_groups": {f"group-{i}": f"group-{i}" for i in range(6)},
             "group_audit": {f"group-{i}": {"identity_status": "verified", "tuning_exposure": "known_exposed"} for i in range(6)}}
    selection, details = _development_selection(study, samples, consensus,
        {"annotator_independence": "manifest_attested", "independent_annotator_count": 2})
    assert selection == {"kind": "research-prototype", "variant_id": "research-w1-r1p0"}
    assert details["selection_basis_signature"]


def test_development_cannot_bypass_automatic_reference_gate_by_preregistering_a_prototype():
    from project_health.analytics.model_quality import _validate_model_quality_study, PlatformValidationError
    from test_model_quality_protocol import _identity, _study_value
    value = _study_value(development_identity=_identity("dev/project", 101),
                         validation_identity=_identity("holdout/project", 202), phase="development",
                         selection={"kind": "research-prototype", "variant_id": "research-w1-r1p0"})
    with pytest.raises(PlatformValidationError, match="development_selection_must_be_preregistered_candidate_or_empty"):
        _validate_model_quality_study(value)
    value["research"]["phase"] = "validation"
    assert _validate_model_quality_study(value)["selection"]["kind"] == "research-prototype"


def _reveal_fixture(tmp_path, monkeypatch):
    """Synthetic simulation of receipt success/failure, NOT a research minimum.

    Temporarily reduce sample-count gates to exercise the non-synthetic branch;
    all repository events and declared 'human' rows below are test-generated.
    """
    from project_health.analytics import model_quality as quality
    monkeypatch.setattr(quality, "_latest_complete_period", lambda: "2024-01")
    # Scope authorization is deliberately simulated for this receipt-only unit
    # fixture; separate integrity tests exercise the real identity/scope gates.
    monkeypatch.setattr(quality, "_check_study_scope", lambda *args: {"test_authority": True})
    monkeypatch.setattr(quality, "_quality_scope_verified", lambda *args: True)
    from project_health.analytics.candidate_health import build_candidate_result
    from project_health.analytics.platform_validation import REFERENCE_FIELDS
    from test_model_quality_protocol import _candidate_config, _identity, _study_value
    from test_platform_validation import _create_curated_run
    for name in ("_QUALITY_MIN_GROUPS", "_QUALITY_MIN_PAIRS"):
        monkeypatch.setattr(quality, name, 1)
    monkeypatch.setattr(quality, "_QUALITY_MIN_PER_CLASS", 0)
    run, summary = _create_curated_run(tmp_path / "fixture", repo="holdout/project", remote_id=202,
                                       run_id="synthetic-validation-run", commit_count=4)
    rows = [json.loads(line) for line in (run / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    candidate = build_candidate_result(summary, rows, _candidate_config())
    (run / "health-candidate-v1.json").write_text(json.dumps(candidate), encoding="utf-8")
    study = _study_value(development_identity=_identity("dev/project", 101),
                         validation_identity=summary["repository_identity"], phase="development",
                         selection={"kind": "candidate-v1"}, synthetic=False)
    study["research"]["annotator_audit"]["a-0000000000000002"] = "independent"
    path = tmp_path / "study-manifest.json"
    path.write_text(json.dumps(study), encoding="utf-8")
    checked = quality._validate_model_quality_study(study)
    report = {"protocol_version": quality.MODEL_QUALITY_PROTOCOL_VERSION,
              "phase": "development", "study_id": study["study_id"],
              "study_design_sha256": checked["design_sha256"],
              "development_selection": {"kind": "candidate-v1"},
              "m1_identity_scope_verified": True,
              "source_evidence_sha256": "b" * 64, "reference_bundle_sha256": None,
              "evaluator_sha256": quality._model_quality_evaluator_sha256(),
              "prototype_grid_sha256": quality._research_grid_sha256()}
    report_path = tmp_path / "development.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    freeze = quality.create_development_freeze_receipt(path, report_path)
    study["research"]["phase"] = "validation"
    path.write_text(json.dumps(study), encoding="utf-8")
    references = tmp_path / "references.csv"
    with references.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(REFERENCE_FIELDS)
        for index in (1, 2):
            writer.writerow(("validation-sample", "provided", "independent_human", "healthy", "1", f"a-{index:016d}"))
    return quality, path, run.parent.parent, references, freeze


def test_successful_reveal_is_consumed_even_if_caller_changes_output_path(tmp_path, monkeypatch):
    quality, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    result = quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                             output_file=tmp_path / "result.json")
    assert result["reveal_consumed"] is True
    assert result["calibration_status"] == "unvalidated"  # no accuracy claim from this fixture
    raw_freeze_sha = hashlib.sha256(freeze.read_bytes()).hexdigest()
    reveal = json.loads((tmp_path / ".study-0123456789abcdef.validation-reveal.json").read_text(encoding="utf-8"))
    assert reveal["development_freeze_sha256"] == raw_freeze_sha
    assert result["selection_details"]["development_freeze_sha256"] == raw_freeze_sha
    with pytest.raises(quality.PlatformValidationError, match="validation_reveal_already_consumed"):
        quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                        output_file=tmp_path / "different-result.json")


def test_post_reveal_failure_does_not_erase_consumption_receipt(tmp_path, monkeypatch):
    quality, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    def fail_after_reveal(*args, **kwargs):
        raise ValueError("synthetic downstream report failure")
    monkeypatch.setattr(quality, "_build_model_quality_report", fail_after_reveal)
    with pytest.raises(quality.PlatformValidationError, match="study_or_curated_input_invalid"):
        quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                        output_file=tmp_path / "result.json")
    receipt = tmp_path / ".study-0123456789abcdef.validation-reveal.json"
    assert receipt.is_file()
    assert json.loads(receipt.read_text(encoding="utf-8"))["selection"] == {"kind": "candidate-v1"}
    with pytest.raises(quality.PlatformValidationError, match="validation_reveal_already_consumed"):
        quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                        output_file=tmp_path / "retry-result.json")
