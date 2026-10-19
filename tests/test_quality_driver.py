"""Driver output boundaries must be checked before reading or copying inputs."""
import pytest

from scripts.evaluate_model_quality import baseline


def test_output_outside_acceptance_is_refused_before_input_read(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside"
    with pytest.raises(ValueError, match="non-linked"):
        baseline(repo, outside)
    assert not outside.exists()


def test_acceptance_root_itself_is_not_a_run_directory(tmp_path):
    repo = tmp_path / "repo"
    root = repo / "build" / "acceptance"
    root.mkdir(parents=True)
    with pytest.raises(ValueError, match="non-linked"):
        baseline(repo, root)
    assert list(root.iterdir()) == []


def test_parent_link_cannot_be_hidden_by_resolve(tmp_path):
    repo = tmp_path / "repo"
    root = repo / "build" / "acceptance"
    root.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "alias"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not permit creating a test symlink")
    with pytest.raises(ValueError, match="non-linked"):
        baseline(repo, link / "run")
    assert list(outside.iterdir()) == []


def test_identity_scope_enriches_m1_without_overwriting_it(tmp_path):
    from datetime import datetime, timezone
    import hashlib
    import json
    from scripts.evaluate_model_quality import (
        DEVELOPMENT, VALIDATION, freeze_identity_scope, study_design,
    )
    repo = tmp_path / "repo"
    evidence = repo / "build/acceptance/synthetic-study"
    research = evidence / "research"
    research.mkdir(parents=True)
    design = study_design(datetime(2026, 10, 19, tzinfo=timezone.utc))
    signature = hashlib.sha256(json.dumps(design, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    design["design_signature"] = signature
    original = research / "design-freeze.json"
    original.write_text(json.dumps(design), encoding="utf-8")
    before = original.read_bytes()
    metadata = [{"repo": name, "remote_id": str(index), "status": "verified_public", "fork": False}
                for index, name in enumerate(DEVELOPMENT + VALIDATION, 1)]
    (research / "public-identities.json").write_text(json.dumps(metadata), encoding="utf-8")
    target = freeze_identity_scope(repo, evidence)
    frozen = json.loads(target.read_text(encoding="utf-8"))
    assert original.read_bytes() == before
    assert frozen["parent_design_sha256"] == hashlib.sha256(before).hexdigest()
    assert len(frozen["identity_registry"]) == 12
    assert all(i["platform"] == "github" and i["visibility"] == "public" for i in frozen["identity_registry"].values())
    assert frozen["legacy_run_bindings"] == {}
    with pytest.raises(ValueError):
        freeze_identity_scope(repo, evidence)
