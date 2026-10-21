"""Offline fake-pipeline boundaries; no collection, credentials or efficacy claim."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from scripts import collect_model_quality_pilot as pilot
from test_model_quality_references import _design


def _evidence(tmp_path):
    repo = tmp_path / "repo"
    root = repo / "build/acceptance/evidence"
    design = _design(root)
    for name in ("design-freeze.json", "public-identities.json"):
        (root / "research" / name).write_bytes(b"{}")
    design.update(parent_design_sha256=pilot.digest(b"{}"), public_metadata_sha256=pilot.digest(b"{}"))
    design.pop("design_signature")
    design["design_signature"] = pilot._canonical_sha256(design)
    (root / "research/design-identity-freeze.json").write_text(json.dumps(design), encoding="utf-8")
    (root / "protection-before.json").write_text("[]", encoding="utf-8")
    return repo, root, design


def _link(link, target):
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        result = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        if result.returncode:
            pytest.skip("OS does not permit this isolated test junction")
    else:
        try: link.symlink_to(target, target_is_directory=True)
        except OSError: pytest.skip("OS does not permit this isolated directory link")


@pytest.mark.parametrize("relative", ["research", "outputs", "research/pilot", "research/pilot/raw", "research/pilot/processed", "research/pilot/curated"])
def test_linked_descendants_are_rejected_before_credentials_or_any_write(tmp_path, relative):
    repo, root, _ = _evidence(tmp_path)
    outside = tmp_path / "outside"; outside.mkdir(); (outside / "keep").write_bytes(b"preserve")
    link = root / relative
    if link.exists(): link.rename(link.with_name(link.name + ".original"))
    _link(link, outside)
    try:
        with pytest.raises(ValueError, match="unsafe"):
            pilot.collect_pilot(repo, root, token_loader=lambda *_: pytest.fail("credential loader reached"))
        assert [p.name for p in outside.iterdir()] == ["keep"]
        assert (outside / "keep").read_bytes() == b"preserve"
    finally:
        os.rmdir(link) if os.name == "nt" else link.unlink()


def test_output_parent_is_rechecked_after_credential_capability_check(tmp_path):
    repo, root, _ = _evidence(tmp_path)
    outside = tmp_path / "outside"; outside.mkdir()
    link = root / "outputs"
    def loader(_):
        _link(link, outside)
        return None
    try:
        with pytest.raises(ValueError, match="unsafe"):
            pilot.collect_pilot(repo, root, token_loader=loader)
        assert list(outside.iterdir()) == []
    finally:
        if link.exists(): os.rmdir(link) if os.name == "nt" else link.unlink()


def _fake_pipeline(monkeypatch, root, design, expire_at):
    now, calls, repositories = [0.0], [], []
    real_budget = pilot.Budget
    monkeypatch.setattr(pilot, "Budget", lambda seconds: real_budget(seconds, clock=lambda: now[0]))
    class Client:
        def get_json(self, path):
            repo = path.split("/repos/", 1)[1]; repositories.append(repo)
            identity = design["identity_registry"][repo]
            return {"id": identity["remote_id"], "full_name": repo, "private": False, "visibility": "public", "fork": False}
    class Collector:
        last_run_dir = None
        def __init__(self, client): pass
        def collect(self, request, **kwargs):
            run = request.output_dir / request.repo.replace("/", "__") / "synthetic-run"
            run.mkdir(parents=True)
            manifest = {"status": "success", "api_url": "https://api.github.com", "resources": {},
                        "resource_reuse": {"request": {"repository_identity": design["identity_registry"][request.repo]}}}
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.last_run_dir = run
            return run
    def stage(name):
        calls.append(name)
        if name == expire_at: now[0] = 901
    def process(run, output):
        stage("process"); path = output / run.parent.name / run.name; path.mkdir(parents=True); return path
    def metrics(run, output):
        stage("metrics"); path = output / run.parent.name / run.name; path.mkdir(parents=True); return path
    def health(path, *, model_name, **kwargs): stage(model_name)
    def selected(*args, **kwargs):
        stage("validate")
        return {"source_evidence_sha256": "a" * 64, "source_status": "full", "_metric_rows": [{}] * 15}
    monkeypatch.setattr(pilot, "RepositoryCollector", Collector)
    monkeypatch.setattr(pilot, "process_run", process)
    monkeypatch.setattr(pilot, "calculate_metrics", metrics)
    monkeypatch.setattr(pilot, "calculate_health", health)
    monkeypatch.setattr(pilot, "_read_selected_sample", selected)
    return lambda *_: Client(), calls, repositories


@pytest.mark.parametrize("phase", ["process", "metrics", "baseline-v1", "calibrated-v1", "candidate-v1", "validate"])
def test_postprocessing_expiry_fails_before_next_stage_or_success_binding(tmp_path, monkeypatch, phase):
    repo, root, design = _evidence(tmp_path)
    factory, calls, repositories = _fake_pipeline(monkeypatch, root, design, phase)
    report = pilot.collect_pilot(repo, root, token_loader=lambda *_: "synthetic-test-secret", client_factory=factory)
    stages = ["process", "metrics", "baseline-v1", "calibrated-v1", "candidate-v1", "validate"]
    assert calls == stages[:stages.index(phase) + 1]
    assert set(repositories) == {pilot.DEVELOPMENT[0]}
    assert report["status"] == "partial_failure" and report["budget_limited"] is True
    assert report["elapsed_seconds"] == 901
    assert len(report["items"]) == 1 and report["items"][0]["status"] == "failed"
    assert report["items"][0]["error_type"] == "PilotLimit"
    assert report["items"][0]["budget_limited"] is True
    assert "bound_scope" not in report
    assert not (root / "research/design-pilot-inputs-freeze.json").exists()
    assert "synthetic-test-secret" not in (root / "outputs/m3-pilot.json").read_text()


def test_fake_complete_pipeline_still_binds_only_two_successful_runs(tmp_path, monkeypatch):
    repo, root, design = _evidence(tmp_path)
    factory, calls, repositories = _fake_pipeline(monkeypatch, root, design, None)
    report = pilot.collect_pilot(repo, root, token_loader=lambda *_: "synthetic-test-secret", client_factory=factory)
    assert report["status"] == "success" and report["budget_limited"] is False
    assert len(report["items"]) == 2
    frozen = json.loads((root / "research/design-pilot-inputs-freeze.json").read_text())
    assert len(frozen["legacy_run_bindings"]) == 2
    assert set(repositories) == set(pilot.DEVELOPMENT[:2])
