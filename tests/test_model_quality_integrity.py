"""Review regressions: scope, evaluator closure and byte-bound receipts.

All fixtures are synthetic. Receipt branch fixtures temporarily lower count
thresholds only within pytest; they never establish real research efficacy.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pytest

from project_health.analytics import model_quality as quality
from scripts.evaluate_model_quality import study_design
from test_model_quality_protocol import _identity, _study_value
from test_model_quality_review import _reveal_fixture


def scope_value():
    return _study_value(development_identity=_identity("dev/project", 101),
                        validation_identity=_identity("holdout/project", 202),
                        phase="development", selection=None, synthetic=False)


@pytest.mark.parametrize("change", ["expanded_window", "wrong_cutoff", "history_used_as_evaluation"])
def test_real_study_requires_approved_twelve_plus_twelve_month_geometry(change):
    value = scope_value()
    if change == "expanded_window":
        value["window"]["start"] = "2021-10-01T00:00:00Z"
    elif change == "wrong_cutoff":
        value["split"]["temporal_cutoff"] = "2023-03"
    else:
        value["samples"][0]["period"] = "2022-01"
    with pytest.raises(quality.PlatformValidationError, match="window_mismatch|outside_frozen_evaluation_months"):
        quality._validate_model_quality_study(value)


def test_new_unbound_development_study_cannot_silently_use_stale_endpoint(monkeypatch):
    checked = quality._validate_model_quality_study(scope_value())
    monkeypatch.setattr(quality, "_latest_complete_period", lambda: "2026-09")
    with pytest.raises(quality.PlatformValidationError, match="endpoint_not_latest"):
        quality._check_study_scope(checked, None)


def test_explicit_m1_design_keeps_endpoint_and_cohort_frozen_during_human_wait(tmp_path, monkeypatch):
    value = scope_value()
    design = study_design(datetime(2024, 2, 1, tzinfo=timezone.utc))
    design["development"]["repositories"] = ["dev/project"]
    design["validation"]["repositories"] = ["holdout/project"]
    design["design_signature"] = quality._canonical_sha256(design)
    path = tmp_path / "design-freeze.json"
    path.write_text(json.dumps(design, indent=2), encoding="utf-8")
    value["research"]["scope_design_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    checked = quality._validate_model_quality_study(value)
    monkeypatch.setattr(quality, "_latest_complete_period", lambda: "2026-09")
    quality._check_study_scope(checked, path)  # pinned old design, not a moving clock
    with pytest.raises(quality.PlatformValidationError, match="study_design_required"):
        quality._check_study_scope(checked, None)
    changed = deepcopy(checked)
    changed["samples"][0]["repo"] = "unapproved/project"
    with pytest.raises(quality.PlatformValidationError, match="not_in_frozen_study_cohort"):
        quality._check_study_scope(changed, path)


@pytest.mark.parametrize("relative", ["analytics/annotations.py", "api/platform_curated.py"])
def test_changed_semantic_dependency_rejects_old_freeze_without_touching_source(tmp_path, monkeypatch, relative):
    quality, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    annotations = Path(quality.__file__).parents[1] / relative
    original_read = Path.read_bytes
    def changed_read(path):
        body = original_read(path)
        return body + b"\n# synthetic semantic change\n" if path == annotations else body
    monkeypatch.setattr(Path, "read_bytes", changed_read)
    with pytest.raises(quality.PlatformValidationError, match="development_freeze_mismatch"):
        quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                        output_file=tmp_path / "result.json")
    assert not (tmp_path / ".study-0123456789abcdef.validation-reveal.json").exists()


def test_reference_hash_is_from_the_same_bytes_as_parsed_votes(tmp_path, monkeypatch):
    quality, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    expected = hashlib.sha256(refs.read_bytes()).hexdigest()
    read_references = quality._read_references
    def replace_after_parse(*args, **kwargs):
        result = read_references(*args, **kwargs)
        refs.write_text("synthetic changed file after snapshot", encoding="utf-8")
        return result
    monkeypatch.setattr(quality, "_read_references", replace_after_parse)
    result = quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                            output_file=tmp_path / "result.json")
    assert result["reference_bundle_sha256"] == expected
    reveal = json.loads((tmp_path / ".study-0123456789abcdef.validation-reveal.json").read_text(encoding="utf-8"))
    assert reveal["reference_bundle_sha256"] == expected


def test_freeze_hash_is_from_the_same_bytes_as_the_parsed_selection(tmp_path, monkeypatch):
    quality, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    expected = hashlib.sha256(freeze.read_bytes()).hexdigest()
    read_freeze = quality._read_development_freeze
    def replace_after_parse(*args, **kwargs):
        result = read_freeze(*args, **kwargs)
        freeze.write_text("synthetic changed freeze after snapshot", encoding="utf-8")
        return result
    monkeypatch.setattr(quality, "_read_development_freeze", replace_after_parse)
    result = quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                            output_file=tmp_path / "result.json")
    assert result["selection_details"]["development_freeze_sha256"] == expected
    reveal = json.loads((tmp_path / ".study-0123456789abcdef.validation-reveal.json").read_text(encoding="utf-8"))
    assert reveal["development_freeze_sha256"] == expected


def test_report_cannot_replace_reveal_receipt_or_consume_it_by_path_alias(tmp_path, monkeypatch):
    quality, study, curated, refs, freeze = _reveal_fixture(tmp_path, monkeypatch)
    receipt = tmp_path / ".study-0123456789abcdef.validation-reveal.json"
    (tmp_path / "sub").mkdir()
    with pytest.raises(quality.PlatformValidationError, match="report_receipt_path_conflict"):
        quality.evaluate_model_quality(study, curated, refs, development_freeze=freeze,
                                        output_file=tmp_path / "sub" / ".." / receipt.name)
    assert not receipt.exists()
