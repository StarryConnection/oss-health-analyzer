from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from project_health.application.analysis import (AnalysisCancelled, AnalysisItemResult, AnalysisPaths,
                                                 AnalysisResult, preflight_analysis)
from project_health.application.jobs import (JobStateError, JobStore, JobStoreError, SerialJobRunner,
                                               preview_retry_resource_reuse)
from project_health.api.control import ControlRuntime, _job_response
from project_health.api import data_access

PLAN_ID = "a" * 64


def make_plan(**kwargs):
    return preflight_analysis(["owner/repo"], "2025-01-01", "2025-01-31",
                              segmented_plan_id=PLAN_ID, **kwargs)


def make_runner(tmp_path):
    store = JobStore(tmp_path / "data/runtime/jobs", workspace_root=tmp_path)
    paths = AnalysisPaths(raw_root=tmp_path / "data/raw", processed_root=tmp_path / "data/processed",
                          curated_root=tmp_path / "data/curated", reports_root=tmp_path / "data/reports")
    return store, SerialJobRunner(store, paths=paths)


def test_round_trip_and_legacy_payload(tmp_path):
    store, _ = make_runner(tmp_path)
    original = store.create(make_plan())
    assert store.get(original.job_id).plan == original.plan
    assert original.to_dict()["request"]["segmented_plan_id"] == PLAN_ID
    legacy = store.create(preflight_analysis(["owner/repo"], "2025-01-01", "2025-01-31"))
    assert "segmented_plan_id" not in legacy.to_dict()["request"]
    assert store.get(legacy.job_id).plan.segmented_plan_id is None


@pytest.mark.parametrize("bad_id", [None, "", "A" * 64, "g" * 64, "a" * 63, 42, ["a" * 64]])
def test_corrupt_job_id_is_rejected(tmp_path, bad_id):
    store, _ = make_runner(tmp_path)
    original = store.create(make_plan())
    path = store.root / (original.job_id + ".json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["request"]["segmented_plan_id"] = bad_id
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(JobStoreError):
        store.get(original.job_id)


@pytest.mark.parametrize("change", [
    {"page_resume_v2": True}, {"issue_history": True}, {"pr_merge_history": True},
    {"reuse_source_job_id": "job-source"}, {"per_page": 50},
])
def test_invalid_mode_in_persisted_request_is_rejected(tmp_path, change):
    store, _ = make_runner(tmp_path)
    original = store.create(make_plan())
    path = store.root / (original.job_id + ".json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["request"].update(change)
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(JobStoreError):
        store.get(original.job_id)


@pytest.mark.parametrize("terminal", ["cancelled", "interrupted", "failed"])
def test_retry_preserves_frozen_plan_and_original(tmp_path, terminal):
    store, _ = make_runner(tmp_path)
    original = store.create(make_plan())
    if terminal == "cancelled":
        store.request_cancel(original.job_id)
    else:
        store.claim_next()
        if terminal == "interrupted":
            store.recover_running()
        else:
            store.fail(original.job_id, error_type="Error", message="synthetic failure")
    before = (store.root / (original.job_id + ".json")).read_bytes()
    for options in ({"reuse_complete_resources": True}, {"resume_commit_pages": True}):
        with pytest.raises(JobStateError):
            store.retry(original.job_id, **options)
    with pytest.raises(JobStateError):
        preview_retry_resource_reuse(store, original.job_id, tmp_path / "data/raw")
    retry = store.retry(original.job_id)
    assert retry.job_id != original.job_id and retry.retry_of == original.job_id
    assert retry.plan == original.plan and retry.status == "queued"
    assert before == (store.root / (original.job_id + ".json")).read_bytes()


def test_execution_loads_before_running_and_never_requests_credentials(tmp_path, monkeypatch):
    from project_health.application import github_segmented_batch, jobs
    store, runner = make_runner(tmp_path)
    original = store.create(make_plan())
    loaded = object()
    seen = []

    def load(root, plan_id, request):
        seen.append((root, plan_id, request))
        return loaded

    def run(plan, **kwargs):
        assert kwargs["segmented_plan"] is loaded
        assert "batch_created" not in kwargs and "run_registered" not in kwargs
        assert "token" not in kwargs
        return AnalysisResult("batch", "batch", "success", "success", 1, 1, 0, ())

    monkeypatch.setattr(github_segmented_batch, "load_saved_segmented_plan", load)
    monkeypatch.setattr(jobs, "run_analysis", run)
    runner.credential_provider = lambda _: pytest.fail("credential provider must not be called")
    runner._execute_analysis(original, lambda: False, lambda _: None)
    assert len(seen) == 1 and seen[0][0] == store.root.parent and seen[0][1] == PLAN_ID
    assert seen[0][2] == original.plan.to_batch_config().request_for("owner/repo", runner.paths.raw_root)


def test_failed_plan_load_never_reaches_analysis(tmp_path, monkeypatch):
    from project_health.application import github_segmented_batch, jobs
    store, runner = make_runner(tmp_path)
    original = store.create(make_plan())
    def unavailable(*args):
        raise ValueError("plan missing or modified")
    monkeypatch.setattr(github_segmented_batch, "load_saved_segmented_plan", unavailable)
    monkeypatch.setattr(jobs, "run_analysis", lambda *a, **kw: pytest.fail("network path reached"))
    runner.credential_provider = lambda _: pytest.fail("credential provider must not be called")
    result = runner.run_next()
    assert result.job_id == original.job_id and result.status == "failed"


def test_control_retry_anonymous_and_files_only(tmp_path, monkeypatch):
    store, runner = make_runner(tmp_path)
    original = store.create(make_plan())
    store.request_cancel(original.job_id)
    runtime = ControlRuntime(runner=runner, session_token="test-token-0123456789abcdef0123456789abcdef",
                             allowed_hosts=frozenset({"127.0.0.1:8765"}),
                             allowed_origins=frozenset({"http://127.0.0.1:8765"}), workspace_root=tmp_path)
    monkeypatch.setattr(runner, "start", lambda: None)
    monkeypatch.setattr(runtime, "credential_for_plan", lambda _: pytest.fail("credential checked"))
    monkeypatch.setattr(data_access, "get_backend", lambda: "mysql")
    with pytest.raises(HTTPException) as exc:
        runtime.retry_job(original.job_id)
    assert exc.value.status_code == 409
    monkeypatch.setattr(data_access, "get_backend", lambda: "files")
    retry = runtime.retry_job(original.job_id)
    response = _job_response(retry)
    assert response.retry_of == original.job_id
    assert response.request["segmented_plan_id"] == PLAN_ID


@pytest.mark.parametrize("damage", ["missing", "plan", "reference"])
def test_real_saved_plan_loss_or_tamper_fails_before_analysis(tmp_path, monkeypatch, damage):
    from project_health.application import github_segmented_batch, jobs
    from project_health.ingestion.github_segmented_run import SegmentedPlan
    from project_health.platforms import repository_identity

    store, runner = make_runner(tmp_path)
    frozen = SegmentedPlan(repository_identity("github", "https://github.com", "42", "owner/repo", "public"),
                           "2025-01-01T00:00:00Z", "2025-02-01T00:00:00Z", "b" * 40,
                           ("2025-02-01T00:00:00Z",), b"")
    plan_id = github_segmented_batch.save_segmented_plan(store.root.parent, frozen)
    plan = preflight_analysis(["owner/repo"], "2025-01-01", "2025-01-31", segmented_plan_id=plan_id)
    original = store.create(plan)
    plan_dir = store.root.parent / "segmented-plans" / plan_id
    if damage == "missing":
        (plan_dir / "plan.json").unlink()
    elif damage == "plan":
        (plan_dir / "plan.json").write_bytes(b"{}")
    else:
        (plan_dir / "reference.tsv").write_bytes(b"modified")
    monkeypatch.setattr(jobs, "run_analysis", lambda *a, **kw: pytest.fail("network path reached"))
    runner.credential_provider = lambda _: pytest.fail("credential provider must not be called")
    result = runner.run_next()
    assert result.job_id == original.job_id and result.status == "failed"


def test_running_cancellation_and_partial_failure_retry(tmp_path):
    store, runner = make_runner(tmp_path)
    first = store.create(make_plan())
    def cancelled(record, cancel_check, stage_callback):
        store.request_cancel(record.job_id)
        assert cancel_check()
        raise AnalysisCancelled("cancelled")
    runner.executor = cancelled
    stopped = runner.run_next()
    assert stopped.status == "cancelled" and stopped.job_id == first.job_id
    retry = store.retry(first.job_id)
    store.claim_next()
    item = AnalysisItemResult("owner/repo", "run-1", "partial_failure", (), ())
    partial = AnalysisResult("batch-1", "batch-1", "partial_failure", "partial_failure", 1, 0, 1, (item,))
    store.complete(retry.job_id, partial)
    again = store.retry(retry.job_id)
    assert again.retry_of == retry.job_id and again.plan.segmented_plan_id == PLAN_ID
    assert again.plan.repositories == ("owner/repo",)
