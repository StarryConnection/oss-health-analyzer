"""Synthetic job, protected API and CLI behavior for explicit resource reuse."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

from project_health.application.analysis import AnalysisItemResult, AnalysisPaths, AnalysisResult, preflight_analysis
from project_health.application.jobs import (
    JobStateError, JobStore, JobStoreError, SerialJobRunner,
    preview_retry_resource_reuse, resolve_retry_source_runs,
)
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion import batch as batch_module
from test_control_api import control_context, read_headers, write_headers


class SyntheticClient:
    base_url = "https://api.github.com"
    token = "synthetic-only-token"

    def __init__(self):
        self.calls = []
        self.metadata_calls = []

    def get_json(self, path):
        self.metadata_calls.append(path)
        return {"id": 1296269, "full_name": "octocat/Hello-World", "private": False}

    def paginate(self, path, *, params, max_pages, on_page=None, stop_after_page=None):
        self.calls.append(path)
        if on_page:
            on_page(1)
        yield from []


def original_job(store, run_id=None):
    plan = preflight_analysis(["octocat/Hello-World"], "2026-01-01", "2026-01-31", per_page=20, max_pages=4)
    record = store.create(plan)
    store.claim_next()
    result = AnalysisResult(
        batch_id="synthetic-batch", report_id="synthetic-batch", status="partial_failure",
        collection_status="partial_failure", repository_count=1, success_count=0, failure_count=1,
        items=(AnalysisItemResult(repo=plan.repositories[0], source_run_id=run_id,
                                  status="partial_failure", stages=(("collection", "partial_failure"),), errors=()),),
    )
    return store.complete(record.job_id, result)


def raw_run(raw_root):
    request = CollectionRequest.from_strings(repo="octocat/Hello-World", since="2026-01-01", until="2026-01-31",
                                             output_dir=raw_root, per_page=20, max_pages=4)
    return RepositoryCollector(SyntheticClient()).collect(request)


def hashes(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.iterdir() if p.is_file()}


def test_retry_defaults_fresh_and_explicit_choice_survives_reload(tmp_path):
    store = JobStore(tmp_path / "jobs")
    original = original_job(store)
    before = store.get(original.job_id).to_dict()
    fresh = store.retry(original.job_id)
    chosen = store.retry(original.job_id, reuse_complete_resources=True)
    assert fresh.plan.reuse_source_job_id is None
    assert "reuse_source_job_id" not in fresh.plan.to_dict()
    assert store.get(chosen.job_id).plan.reuse_source_job_id == original.job_id
    assert chosen.job_id != original.job_id
    assert store.get(original.job_id).to_dict() == before
    assert resolve_retry_source_runs(store, chosen.plan, tmp_path / "raw") == {}
    with pytest.raises(JobStateError):
        store.retry(original.job_id, reuse_complete_resources="yes")
    with pytest.raises(JobStateError):
        store.create(chosen.plan)


def test_persisted_reuse_source_cannot_be_rebound(tmp_path):
    store = JobStore(tmp_path / "jobs")
    original = original_job(store)
    chosen = store.retry(original.job_id, reuse_complete_resources=True)
    path = store.root / f"{chosen.job_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["request"]["reuse_source_job_id"] = "job-other"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(JobStoreError, match="reuse source"):
        store.get(chosen.job_id)


def test_sources_are_bound_to_request_and_raw_root(tmp_path):
    store = JobStore(tmp_path / "jobs")
    original = original_job(store, "safe-run")
    chosen = store.retry(original.job_id, reuse_complete_resources=True)
    expected = tmp_path / "raw" / "octocat__Hello-World" / "safe-run"
    assert resolve_retry_source_runs(store, chosen.plan, tmp_path / "raw") == {"octocat/Hello-World": expected}
    with pytest.raises(JobStateError, match="request has changed"):
        resolve_retry_source_runs(store, replace(chosen.plan, max_pages=3), tmp_path / "raw")
    with pytest.raises(JobStateError, match="repositories"):
        resolve_retry_source_runs(store, replace(chosen.plan, repositories=("other/project",)), tmp_path / "raw")


def test_readonly_candidate_preview_preserves_source_and_never_checks_network(tmp_path):
    raw = raw_run(tmp_path / "raw")
    store = JobStore(tmp_path / "jobs")
    original = original_job(store, raw.name)
    before = hashes(raw)
    preview = preview_retry_resource_reuse(store, original.job_id, tmp_path / "raw")
    assert preview["network_checked"] is False
    assert preview["current_access"] == "pending"
    assert preview["candidate_count"] == 5
    assert all(row["source_snapshot_at"] for row in preview["items"][0]["resources"])
    assert hashes(raw) == before
    assert "synthetic-only-token" not in json.dumps(preview)
    assert str(tmp_path) not in json.dumps(preview)
    (raw / "commits.jsonl").write_text('{"bad": true}\n', encoding="utf-8")
    altered = preview_retry_resource_reuse(store, original.job_id, tmp_path / "raw")
    assert altered["candidate_count"] == 4
    assert altered["items"][0]["resources"][0]["candidate"] is False


def test_task_executor_reuses_empty_complete_resources_in_new_run(tmp_path, monkeypatch):
    paths = AnalysisPaths(*(tmp_path / "data" / name for name in ("raw", "processed", "curated", "reports")))
    raw = raw_run(paths.raw_root)
    before = hashes(raw)
    store = JobStore(tmp_path / "data" / "runtime" / "jobs")
    original = original_job(store, raw.name)
    retry = store.retry(original.job_id, reuse_complete_resources=True)
    current = SyntheticClient()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-only-token")
    monkeypatch.setattr(batch_module, "GitHubClient", lambda **kwargs: current)
    completed = SerialJobRunner(store, paths=paths).run_next()
    assert completed.job_id == retry.job_id
    assert completed.status == "success"
    assert len(current.metadata_calls) == 1  # Current access is actually rechecked.
    assert current.calls == []
    item = completed.result["items"][0]
    assert item["source_run_id"] != raw.name
    target = paths.raw_root / raw.parent.name / item["source_run_id"]
    provenance = json.loads((target / "manifest.json").read_text())["resource_provenance"]
    assert all(row["source"] == "reused" and row["source_run_id"] == raw.name for row in provenance["resources"].values())
    assert hashes(raw) == before
    assert store.get(original.job_id).status == "partial_failure"


def test_reuse_job_cancellation_reaches_the_collector_and_preserves_source(tmp_path, monkeypatch):
    paths = AnalysisPaths(raw_root=tmp_path / "raw", processed_root=tmp_path / "processed",
                          curated_root=tmp_path / "curated", reports_root=tmp_path / "reports")
    raw = raw_run(paths.raw_root)
    before = hashes(raw)
    store = JobStore(tmp_path / "jobs")
    original = original_job(store, raw.name)
    retry = store.retry(original.job_id, reuse_complete_resources=True)

    class CancellingClient(SyntheticClient):
        def get_json(self, path):
            metadata = super().get_json(path)
            store.request_cancel(retry.job_id)
            return metadata

    client = CancellingClient()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-only-token")
    monkeypatch.setattr(batch_module, "GitHubClient", lambda *args, **kwargs: client)
    runner = SerialJobRunner(store=store, paths=paths)
    result = runner.run_next()
    assert result.status == "cancelled"
    assert len(client.metadata_calls) == 1
    assert client.calls == []
    assert hashes(raw) == before
    assert not paths.curated_root.exists()
    assert store.get(original.job_id).status == "partial_failure"


def test_protected_retry_choice_and_preview_are_strict(control_context, monkeypatch):
    client, runtime, runner, store = control_context
    original = original_job(store)
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-only-token")
    runner.retry = lambda job_id, **kw: store.retry(job_id, **kw)
    url = f"/api/v1/control/jobs/{original.job_id}"
    assert client.get(url + "/resource-reuse").status_code == 401
    preview = client.get(url + "/resource-reuse", headers=read_headers())
    assert preview.status_code == 200 and preview.json()["candidate_count"] == 0
    for body in ({"reuse_complete_resources": "yes"}, {"reuse_complete_resources": 1}, {"source_path": "C:/secret"}):
        assert client.post(url + "/retry", headers=write_headers(), json=body).status_code == 422
    assert client.post(url + "/retry", json={"reuse_complete_resources": True}).status_code == 403
    assert client.post(url + "/retry", headers=read_headers(), json={"reuse_complete_resources": True}).status_code == 403
    chosen = client.post(url + "/retry", headers=write_headers(), json={"reuse_complete_resources": True})
    assert chosen.status_code == 201
    assert chosen.json()["request"]["reuse_source_job_id"] == original.job_id
    assert store.get(original.job_id).status == "partial_failure"


def test_cli_retry_explicit_flag_and_help(tmp_path, monkeypatch, capsys):
    from project_health import cli
    monkeypatch.chdir(tmp_path)
    store = JobStore()
    original = original_job(store)
    assert cli.main(["retry", original.job_id, "--reuse-complete-resources", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["request"]["reuse_source_job_id"] == original.job_id
    assert cli.main(["retry", original.job_id, "--json"]) == 0
    assert "reuse_source_job_id" not in json.loads(capsys.readouterr().out)["request"]
