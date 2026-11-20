import json

import pytest

from project_health.application import github_page_batch as adapter
from project_health.application.analysis import AnalysisCancelled, preflight_analysis
from project_health.ingestion.collector import RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from test_public_commit_resume_v4 import commit
from test_page_resumed_v2_producer import V2Client as Client


def plan(*repos):
    return preflight_analysis(list(repos or ("owner/repo",)), "2024-01-01", "2024-01-31")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_interrupted_page_collection_can_resume(tmp_path, monkeypatch):
    clients = iter([Client([([commit(1)], True), GitHubApiError("offline")]),
                    Client([([commit(2)], False)])])
    monkeypatch.setattr(adapter, "GitHubClient", lambda **kwargs: next(clients))
    first = adapter.collect_github_page_batch(plan(), tmp_path)
    failed = read(first / "manifest.json")["items"][0]
    assert failed["status"] == "failed"
    first_run = tmp_path / failed["run_directory"]
    second = adapter.collect_github_page_batch(plan(), tmp_path, resume_source_runs={"owner/repo": first_run})
    batch = read(second / "manifest.json")
    assert batch["status"] == batch["items"][0]["status"] == "partial_failure"
    run = tmp_path / batch["items"][0]["run_directory"]
    source = read(run / "manifest.json")
    assert source["resource_provenance"]["resources"]["commits"]["source"] == "page_resumed"
    rows = [json.loads(line) for line in (run / "commits.jsonl").read_text().splitlines()]
    assert [row["sha"] for row in rows] == [commit(1)["sha"], commit(2)["sha"]]


def test_running_manifest_precedes_network_and_failure_is_redacted(tmp_path, monkeypatch):
    seen = []
    class FailingCollector:
        def __init__(self, client):
            assert client.base_url == "https://api.github.com" and client.token is None
        def collect(self, request, **kwargs):
            run = tmp_path / "owner__repo" / "run-1"
            run.mkdir(parents=True)
            kwargs["run_created"](run)
            batch = read(tmp_path / "batches" / seen[0] / "manifest.json")
            assert batch["status"] == "running"
            assert batch["items"][0]["run_directory"] == "owner__repo/run-1"
            raise RuntimeError("secret /arbitrary/private/path")
    monkeypatch.setattr(adapter, "RepositoryCollector", FailingCollector)
    output = adapter.collect_github_page_batch(plan(), tmp_path, batch_created=seen.append)
    item = read(output / "manifest.json")["items"][0]
    assert item["status"] == "failed" and item["run_id"] == "run-1"
    assert "secret" not in json.dumps(item) and "/arbitrary" not in json.dumps(item)


def test_cancel_keeps_running_run_and_stops_batch(tmp_path, monkeypatch):
    cancelled = False
    class CancelCollector:
        def __init__(self, client): pass
        def collect(self, request, **kwargs):
            nonlocal cancelled
            run = tmp_path / "owner__repo" / "run-1"
            run.mkdir(parents=True)
            kwargs["run_created"](run)
            cancelled = True
            raise RuntimeError("cancelled")
    monkeypatch.setattr(adapter, "RepositoryCollector", CancelCollector)
    ids = []
    with pytest.raises(AnalysisCancelled):
        adapter.collect_github_page_batch(plan(), tmp_path, cancel_check=lambda: cancelled, batch_created=ids.append)
    batch = read(tmp_path / "batches" / ids[0] / "manifest.json")
    assert batch["status"] == "running" and batch["items"][0]["run_id"] == "run-1"


def test_callback_failure_prevents_collection(tmp_path, monkeypatch):
    class NoNetwork:
        def __init__(self, client): pass
        def collect(self, *args, **kwargs):
            pytest.fail("collection must not start")
    monkeypatch.setattr(adapter, "RepositoryCollector", NoNetwork)
    with pytest.raises(RuntimeError):
        adapter.collect_github_page_batch(plan(), tmp_path, batch_created=lambda _: (_ for _ in ()).throw(RuntimeError()))


def test_run_registration_failure_prevents_remote_requests(tmp_path, monkeypatch):
    class NeverCalled(Client):
        def get_json(self, path):
            pytest.fail('remote access must not precede run registration')
    monkeypatch.setattr(adapter, 'GitHubClient', lambda **_: NeverCalled([]))
    def reject(repo, run_id):
        raise RuntimeError('cannot persist run identity')
    with pytest.raises(RuntimeError, match='cannot persist'):
        adapter.collect_github_page_batch(plan(), tmp_path, run_registered=reject)


def test_missing_checkpoint_fails_only_that_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(adapter, 'GitHubClient', lambda **_: Client([([commit(1)], False)]))
    batch = adapter.collect_github_page_batch(plan('other/repo', 'owner/repo'), tmp_path,
                                              resume_source_runs={'other/repo': None})
    items = read(batch / 'manifest.json')['items']
    assert items[0]['status'] == 'failed' and '没有可续传' in items[0]['error']
    assert items[1]['status'] == 'partial_failure'
