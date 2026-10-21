"""End-to-end CLI dispatch on empty synthetic studies, no credentials/network."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from project_health.analytics.model_quality import _canonical_sha256
from scripts.evaluate_model_quality import study_design


@pytest.mark.parametrize("protocol,version,status", [
    ("platform-validation-v1", 2, "insufficient"),
    ("model-quality-v1", 3, "synthetic_only"),
])
def test_empty_synthetic_cli_keeps_protocol_and_new_only_output(tmp_path, protocol, version, status):
    root = Path(__file__).resolve().parents[1]
    curated = tmp_path / "curated"
    curated.mkdir()
    value = {"schema_version": 2, "kind": "platform-health-validation-study",
             "study_id": "study-0123456789abcdef", "protocol_version": protocol,
             "reference_version": None if version == 2 else "reference-bundle-v1",
             "window": {"start": "2024-07-01T00:00:00Z", "end_exclusive": "2026-10-01T00:00:00Z"},
             "split": {"split_version": 1, "assignment_version": "explicit-group-temporal-v1",
                       "temporal_cutoff": "2025-10", "groups": {}},
             "samples": [], "synthetic_fixture": True}
    design_args = []
    if version == 3:
        design = study_design(datetime(2026, 10, 19, tzinfo=timezone.utc))
        design["design_signature"] = _canonical_sha256(design)
        design_path = tmp_path / "design-freeze.json"
        design_path.write_text(json.dumps(design), encoding="utf-8")
        value["research"] = {"phase": "development", "selection": None,
            "latest_complete_period": "2026-09",
            "scope_design_sha256": hashlib.sha256(design_path.read_bytes()).hexdigest(),
            "family_groups": {}, "group_audit": {}, "annotator_audit": {}}
        design_args = ["--study-design", str(design_path)]
    study_path = tmp_path / "study-manifest.json"
    study_path.write_text(json.dumps(value), encoding="utf-8")
    output = tmp_path / "report.json"
    env = {key: val for key, val in os.environ.items() if not any(
        word in key.upper() for word in ("TOKEN", "PASSWORD", "SECRET", "API_KEY", "MYSQL", "HIVE"))}
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
    env["PYTHONUTF8"] = "1"
    command = [sys.executable, "-m", "project_health.analytics.platform_validation_cli",
               "--study-manifest", str(study_path), "--curated-root", str(curated),
               "--output-file", str(output), *design_args]
    process = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=30)
    assert process.returncode == 0, process.stderr
    stored = output.read_bytes()
    document = json.loads(stored)
    assert document["schema_version"] == version
    assert document["protocol_version"] == protocol
    assert document["status"] == status
    assert document["decision"] == "not_assessed"
    assert document["calibration_status"] == "unvalidated"
    assert list(curated.iterdir()) == []
    assert not list(tmp_path.glob(".*.validation-reveal.json"))
    assert not list(tmp_path.glob(".*.development-freeze.json"))
    repeat = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True,
                             text=True, encoding="utf-8", timeout=30)
    assert repeat.returncode == 2
    assert output.read_bytes() == stored


@pytest.mark.parametrize("protocol,code", [(None, "study_fields_invalid"), ("unknown-v99", "protocol_version_unsupported")])
def test_dispatch_rejects_missing_or_unknown_protocol_before_either_handler(tmp_path, monkeypatch, protocol, code):
    from project_health.analytics import platform_validation as validation
    value = {"schema_version": 99, "unknown": True}
    if protocol is not None:
        value["protocol_version"] = protocol
    study = tmp_path / "study-manifest.json"
    study.write_text(json.dumps(value), encoding="utf-8")
    def forbidden(*args, **kwargs):
        pytest.fail("invalid manifest reached an evaluator")
    monkeypatch.setattr(validation, "evaluate_platform_validation", forbidden)
    with pytest.raises(validation.PlatformValidationError) as raised:
        validation.evaluate_study(study, tmp_path, model_quality_handler=forbidden)
    assert raised.value.code == code
