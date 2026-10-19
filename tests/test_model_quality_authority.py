"""M1 authority/identity and manifest-snapshot review regressions.

All records are synthetic; receipt lifecycle helpers explicitly simulate authority.
The real scope checks below are tested without those lifecycle mocks.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json

import pytest

from project_health.analytics import model_quality as quality
from project_health.platforms import repository_identity
from scripts.evaluate_model_quality import study_design
from test_model_quality_protocol import _study_value
from test_model_quality_review import _reveal_fixture


def scoped_study(tmp_path, *, platform="github"):
    registry = {repo: repository_identity("github", "https://github.com", number, repo, "public")
                for repo, number in (("dev/project", 101), ("holdout/project", 202))}
    identities = registry if platform == "github" else {
        repo: repository_identity("gitee", "https://gitee.com", number, repo, "public")
        for repo, number in (("dev/project", 101), ("holdout/project", 202))}
    value = _study_value(development_identity=identities["dev/project"],
                         validation_identity=identities["holdout/project"], phase="development",
                         selection=None, synthetic=False)
    design = study_design(datetime(2024, 2, 1, tzinfo=timezone.utc))
    design["development"]["repositories"] = ["dev/project"]
    design["validation"]["repositories"] = ["holdout/project"]
    design["identity_registry"] = registry
    design["legacy_run_bindings"] = {}
    design["design_signature"] = quality._canonical_sha256(design)
    path = tmp_path / "scope.json"
    path.write_text(json.dumps(design), encoding="utf-8")
    value["research"]["scope_design_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return quality._validate_model_quality_study(value), path


def test_no_m1_authority_cannot_select_even_preregistered_candidate():
    study = {"selection": {"kind": "candidate-v1"}, "synthetic_fixture": False}
    selected, details = quality._development_selection(study, [], {}, {})
    assert selected is None
    assert details["reasons"] == ["m1_identity_scope_unverified"]


def test_same_path_on_other_platform_cannot_enter_github_scope(tmp_path):
    study, path = scoped_study(tmp_path, platform="gitee")
    with pytest.raises(quality.PlatformValidationError, match="identity_outside_authorized_scope"):
        quality._check_study_scope(study, path)


def test_embedded_full_github_identity_is_verified_against_m1_registry(tmp_path):
    study, path = scoped_study(tmp_path)
    study["_authorized_scope"] = quality._check_study_scope(study, path)
    assert quality._quality_scope_verified(study, study["samples"]) is True
    changed = deepcopy(study)
    changed["samples"][0]["repository_identity"] = repository_identity(
        "github", "https://github.com", 999, "dev/project", "public")
    assert quality._quality_scope_verified(changed, changed["samples"]) is False


def test_legacy_github_path_alone_is_not_identity_proof(tmp_path):
    study, path = scoped_study(tmp_path)
    study["_authorized_scope"] = quality._check_study_scope(study, path)
    sample = {"curated_schema_version": 1, "repo": "dev/project", "source_run_id": "synthetic-legacy",
              "source_evidence_sha256": "a" * 64}
    assert quality._quality_scope_verified(study, [sample]) is False
    key = quality._canonical_sha256({"repo": sample["repo"], "source_run_id": sample["source_run_id"]})
    study["_authorized_scope"]["legacy_run_bindings"][key] = {
        "repository_identity": study["_authorized_scope"]["identity_registry"]["dev/project"],
        "source_evidence_sha256": sample["source_evidence_sha256"]}
    assert quality._quality_scope_verified(study, [sample]) is True
    sample["source_evidence_sha256"] = "b" * 64
    assert quality._quality_scope_verified(study, [sample]) is False


def test_missing_verified_scope_blocks_reveal_even_with_other_unit_gates_met(tmp_path, monkeypatch):
    module, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(module, "_quality_scope_verified", lambda *args: False)
    result = module.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                           output_file=tmp_path / "result.json")
    assert result["reveal_consumed"] is False
    assert "m1_identity_scope_unverified" in result["validation_preflight"]["reasons"]
    assert not (tmp_path / ".study-0123456789abcdef.validation-reveal.json").exists()


def test_single_human_still_cannot_consume_reveal_with_simulated_scope(tmp_path, monkeypatch):
    module, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    lines = refs.read_text(encoding="utf-8").splitlines()
    refs.write_text("\n".join(lines[:2]) + "\n", encoding="utf-8")
    result = module.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                           output_file=tmp_path / "result.json")
    assert result["references"]["usable_consensus_count"] == 0
    assert result["reveal_consumed"] is False
    assert "independent_reference_audit_incomplete" in result["validation_preflight"]["reasons"]


def test_development_manifest_hash_uses_the_same_snapshot_as_parsed_design(tmp_path, monkeypatch):
    module, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    second = tmp_path / "second-study"
    second.mkdir()
    value = json.loads(study.read_text(encoding="utf-8"))
    value["research"]["phase"] = "development"
    path = second / "study-manifest.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    report = second / "report.json"
    report.write_bytes((tmp_path / "development.json").read_bytes())
    def replace_after_parse(*args):
        path.write_text("synthetic changed manifest after parse", encoding="utf-8")
        return {"test_authority": True}
    monkeypatch.setattr(module, "_check_study_scope", replace_after_parse)
    receipt = module.create_development_freeze_receipt(path, report)
    stored = json.loads(receipt.read_text(encoding="utf-8"))
    assert stored["development_manifest_sha256"] == expected
