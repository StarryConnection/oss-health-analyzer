"""Synthetic task, crash recovery, and page-resume integration."""
import json
import os
import subprocess
import sys

import pytest

from project_health.application.analysis import AnalysisPaths, preflight_analysis
from project_health.application.jobs import JobStateError, JobStore, SerialJobRunner, resolve_page_resume_runs
from project_health.application import github_page_batch
from project_health.ingestion.github_client import GitHubApiError
from test_control_api import control_context, analysis_payload, write_headers
from test_public_commit_resume_v4 import commit
from test_page_resumed_v2_producer import V2Client as Client


def setup_runner(root):
    ids = iter(('job-first', 'job-retry', 'job-third'))
    store = JobStore(root / 'data/runtime/jobs', workspace_root=root, id_factory=lambda: next(ids))
    paths = AnalysisPaths(raw_root=root / 'data/raw', processed_root=root / 'data/processed',
                          curated_root=root / 'data/curated', reports_root=root / 'data/reports/batch_pipeline')
    runner = SerialJobRunner(store, paths=paths)
    return store, runner, paths


def page_plan():
    return preflight_analysis(['owner/repo'], '2024-01-01', '2024-01-31', per_page=2, page_resume_v2=True)


def test_job_crash_then_explicit_resume_from_recorded_batch(tmp_path, monkeypatch):
    store, runner, paths = setup_runner(tmp_path)
    class CrashClient(Client):
        def _request_json(self, url, *, opener=None):
            if not self.pages:
                raise SystemExit('simulated crash')
            return super()._request_json(url, opener=opener)
    clients = iter([CrashClient([([commit(1)], True)]),
                    Client([([commit(2)], False)])])
    def client(**kwargs):
        assert kwargs == {'base_url': 'https://api.github.com', 'token': None}
        return next(clients)
    monkeypatch.setattr(github_page_batch, 'GitHubClient', client)
    monkeypatch.setenv('GITHUB_TOKEN', 'never-use-this-token')
    runner.credential_provider = lambda _: pytest.fail('anonymous mode must not read credentials')
    first = store.create(page_plan())
    with pytest.raises(SystemExit):
        runner.run_next()
    active = store.get(first.job_id)
    batch = json.loads((paths.raw_root / 'batches' / active.collection_batch_id / 'manifest.json').read_text(encoding='utf-8'))
    assert active.status == 'running' and batch['items'][0]['status'] == 'running'
    assert active.collection_runs == {'owner/repo': batch['items'][0]['run_id']}
    assert (paths.raw_root / batch['items'][0]['run_directory'] / 'commits.pages.index.json').is_file()
    assert store.recover_running()[0].status == 'interrupted'
    retried = store.retry(first.job_id, resume_commit_pages=True)
    assert retried.plan.resume_source_job_id == first.job_id
    done = runner.run_next()
    assert done.status == 'partial_failure', done.error
    assert done.result['items'][0]['status'] == 'partial_failure'
    identity = done.result['items'][0]['repository_identity']
    summary_path = paths.curated_root / identity['repository_id'] / done.result['items'][0]['source_run_id'] / 'summary.json'
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    assert summary['totals']['commit_count'] is None
    assert summary['source']['resources']['commits']['collection']['status'] == 'incomplete'
    assert store.get(first.job_id).status == 'interrupted'


def test_process_exit_then_recovery_from_disk(tmp_path, monkeypatch):
    store, runner, paths = setup_runner(tmp_path)
    first = store.create(page_plan())
    script = '''
import os, sys
from pathlib import Path
from project_health.application.analysis import AnalysisPaths
from project_health.application.jobs import JobStore, SerialJobRunner
from project_health.application import github_page_batch
from test_public_commit_resume_v4 import commit
from test_page_resumed_v2_producer import V2Client as Client
root = Path(sys.argv[1])
class TerminatingClient(Client):
    def _request_json(self, url, *, opener=None):
        if not self.pages:
            os._exit(73)
        return super()._request_json(url, opener=opener)
github_page_batch.GitHubClient = lambda **kwargs: TerminatingClient([([commit(1)], True)])
paths = AnalysisPaths(raw_root=root/'data/raw', processed_root=root/'data/processed',
                      curated_root=root/'data/curated', reports_root=root/'data/reports/batch_pipeline')
SerialJobRunner(JobStore(root/'data/runtime/jobs', workspace_root=root), paths=paths).run_next()
'''
    env = dict(os.environ)
    env.pop('GITHUB_TOKEN', None)
    process = subprocess.run([sys.executable, '-c', script, str(tmp_path)], cwd=tmp_path,
                             env=env, capture_output=True, timeout=30)
    assert process.returncode == 73, process.stderr.decode(errors='replace')
    pending = store.get(first.job_id)
    assert pending.status == 'running' and pending.collection_batch_id and pending.collection_runs
    assert store.recover_running()[0].status == 'interrupted'
    next_client = Client([([commit(2)], False)])
    monkeypatch.setattr(github_page_batch, 'GitHubClient', lambda **_: next_client)
    retry = store.retry(first.job_id, resume_commit_pages=True)
    done = runner.run_next()
    assert done.job_id == retry.job_id and done.status == 'partial_failure', done.error
    assert len(next_client.calls) == 1 and 'page=2' in next_client.calls[0]


def test_retry_requires_explicit_choice_and_original_registered_source(tmp_path, monkeypatch):
    store, runner, paths = setup_runner(tmp_path)
    monkeypatch.setattr(github_page_batch, 'GitHubClient', lambda **_: Client([([commit(1)], True), GitHubApiError('offline')]))
    first = store.create(page_plan())
    assert runner.run_next().status == 'failed'
    retry = store.retry(first.job_id, resume_commit_pages=True)
    sources = resolve_page_resume_runs(store, retry.plan, paths.raw_root)
    assert sources['owner/repo'].is_dir()
    batch_file = paths.raw_root / 'batches' / store.get(first.job_id).collection_batch_id / 'manifest.json'
    batch = json.loads(batch_file.read_text(encoding='utf-8'))
    batch['items'][0]['run_directory'] = '../another-run'
    batch_file.write_text(json.dumps(batch), encoding='utf-8')
    with pytest.raises(JobStateError, match='identity'):
        resolve_page_resume_runs(store, retry.plan, paths.raw_root)
    batch['items'][0]['run_id'] = 'another-run'
    batch['items'][0]['run_directory'] = 'owner__repo/another-run'
    batch_file.write_text(json.dumps(batch), encoding='utf-8')
    with pytest.raises(JobStateError, match='source job'):
        resolve_page_resume_runs(store, retry.plan, paths.raw_root)
    plain = store.retry(first.job_id)
    assert plain.plan.resume_source_job_id is None and plain.plan.page_resume_v2 is True


def test_multi_repository_resume_detects_missing_registered_run(tmp_path):
    store, _, paths = setup_runner(tmp_path)
    plan = preflight_analysis(['owner/repo', 'other/repo'], '2024-01-01', '2024-01-31',
                              per_page=2, page_resume_v2=True)
    first = store.create(plan)
    store.claim_next()
    store.set_collection_batch_id(first.job_id, 'batch-1')
    items = []
    for repo, run_id in [('owner/repo', 'run-1'), ('other/repo', 'run-2')]:
        store.register_collection_run(first.job_id, repo, run_id)
        directory = f"{repo.replace('/', '__')}/{run_id}"
        index = paths.raw_root / directory / 'commits.pages.index.json'
        index.parent.mkdir(parents=True)
        index.write_text('{}', encoding='utf-8')
        items.append({'repo': repo, 'status': 'failed', 'run_id': run_id, 'run_directory': directory})
    manifest = {'schema_version': 2, 'batch_id': 'batch-1', 'platform': 'github', 'instance_id': 'github-com',
                'instance_url': 'https://github.com', 'status': 'running',
                'request': {'repositories': list(plan.repositories), 'since': plan.since.isoformat(),
                            'until': plan.until.isoformat(), 'per_page': plan.per_page, 'max_pages': plan.max_pages},
                'items': items}
    batch_file = paths.raw_root / 'batches/batch-1/manifest.json'
    batch_file.parent.mkdir(parents=True)
    batch_file.write_text(json.dumps(manifest), encoding='utf-8')
    store.recover_running()
    retry = store.retry(first.job_id, resume_commit_pages=True)
    assert set(resolve_page_resume_runs(store, retry.plan, paths.raw_root)) == set(plan.repositories)
    missing_index = paths.raw_root / 'other__repo/run-2/commits.pages.index.json'
    missing_index.unlink()
    candidates = resolve_page_resume_runs(store, retry.plan, paths.raw_root)
    assert candidates['owner/repo'] is not None and candidates['other/repo'] is None
    manifest['items'].pop()
    batch_file.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(JobStateError, match='missing a registered run'):
        resolve_page_resume_runs(store, retry.plan, paths.raw_root)


def test_control_preflight_accepts_anonymous_page_mode_and_rejects_wrong_platform(control_context, monkeypatch):
    client, _, _, _ = control_context
    monkeypatch.delenv('GITHUB_TOKEN', raising=False)
    headers = write_headers()
    payload = analysis_payload(page_resume_v2=True)
    response = client.post('/api/v1/control/preflight', json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'ready' and response.json()['credential_configured'] is False
    assert response.json()['plan']['page_resume_v2'] is True
    response = client.post('/api/v1/control/jobs', json=payload, headers=headers)
    assert response.status_code == 201 and response.json()['request']['page_resume_v2'] is True
    response = client.post('/api/v1/control/preflight', json=analysis_payload(platform='gitee', page_resume_v2=True), headers=headers)
    assert response.status_code == 422
    for invalid in ('true', 1, None):
        response = client.post('/api/v1/control/preflight', json=analysis_payload(page_resume_v2=invalid), headers=headers)
        assert response.status_code == 422
