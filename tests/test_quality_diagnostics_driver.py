"""No-network development-only diagnostics driver contract tests."""
from datetime import datetime, timezone

import pytest

from scripts.evaluate_model_quality import study_design
from scripts.run_model_quality_diagnostics import development_manifest
from project_health.analytics.model_quality import _validate_model_quality_study


def samples():
    return {"samples": [{"sample_id": "sample-one", "repo": "pallets/flask", "split": "development",
                         "source_run_id": "synthetic-run", "period": "2024-10", "curated_schema_version": 1},
                        {"sample_id": "sample-two", "repo": "fastapi/fastapi", "split": "development",
                         "source_run_id": "synthetic-run", "period": "2024-10", "curated_schema_version": 1}]}


def test_pending_study_never_invents_independent_families_or_annotators():
    design = study_design(datetime(2026, 10, 19, tzinfo=timezone.utc))
    value = development_manifest(design, samples(), "a" * 64)
    checked = _validate_model_quality_study(value)
    assert checked["phase"] == "development"
    assert checked["selection"] is None
    assert checked["annotator_audit"] == {}
    assert len(set(checked["family_groups"].values())) == 1
    assert all(v["tuning_exposure"] == "known_exposed" for v in checked["group_audit"].values())


def test_development_diagnostics_cannot_inspect_a_holdout_sample():
    index = samples()
    index["samples"][0]["split"] = "validation"
    with pytest.raises(ValueError, match="validation cohort"):
        development_manifest(study_design(datetime(2026, 10, 19, tzinfo=timezone.utc)), index, "a" * 64)


def test_unknown_repository_cannot_be_promoted_into_development():
    index = samples()
    index["samples"][0]["repo"] = "unapproved/project"
    with pytest.raises(ValueError, match="frozen development"):
        development_manifest(study_design(datetime(2026, 10, 19, tzinfo=timezone.utc)), index, "a" * 64)
