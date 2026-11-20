"""Offline job recovery through each non-commit page checkpoint."""
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from project_health.analytics.coverage import build_coverage
from project_health.application import github_page_batch
from project_health.ingestion.github_client import GitHubClient
from project_health.ingestion.github_page_checkpoint import GitHubPageCheckpointV4
from test_page_resume_jobs import page_plan, setup_runner
from test_public_commit_resume_v4 import commit


RESOURCES = ('commits', 'issues', 'pull_requests', 'contributors', 'releases')
ENDPOINTS = {'commits': 'commits', 'issues': 'issues', 'pull_requests': 'pulls',
             'contributors': 'contributors', 'releases': 'releases'}


class OfflineClient(GitHubClient):
    def __init__(self, interrupted_resource=None):
        super().__init__(token=None)
        self.interrupted_resource = interrupted_resource
        self.calls = []

    def get_json(self, path):
        return {'id': 42, 'full_name': 'owner/repo', 'private': False}

    def _request_json(self, url, *, opener=None):
        parsed = urlsplit(url)
        resource = next(name for name, endpoint in ENDPOINTS.items() if parsed.path.endswith('/' + endpoint))
        page = int(parse_qs(parsed.query).get('page', ['1'])[0])
        self.calls.append((resource, page))
        if resource == self.interrupted_resource and page == 2:
            raise SystemExit('simulated process interruption')
        number = page
        if resource == 'commits':
            record = commit(number)
        else:
            record = {'id': number, 'created_at': '2024-01-02T00:00:00Z',
                      'published_at': '2024-01-02T00:00:00Z', 'login': f'user{number}'}
        headers = {'Link': f'<{url}&page=2>; rel="next"'} if resource == self.interrupted_resource and page == 1 else {}
        return [record], headers


def snapshot(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}


@pytest.mark.parametrize('resource', RESOURCES[1:])
def test_job_retry_resumes_each_resource_without_refetching_completed_pages(tmp_path, monkeypatch, resource):
    store, runner, paths = setup_runner(tmp_path)
    first_client, retry_client = OfflineClient(resource), OfflineClient()
    clients = iter((first_client, retry_client))
    monkeypatch.setattr(github_page_batch, 'GitHubClient', lambda **_: next(clients))
    first = store.create(page_plan())
    with pytest.raises(SystemExit):
        runner.run_next()
    pending = store.get(first.job_id)
    source = paths.raw_root / 'owner__repo' / pending.collection_runs['owner/repo']
    before = snapshot(source)
    old_indices = {name: json.loads((source / f'{name}.pages.index.json').read_text(encoding='utf-8'))
                   for name in RESOURCES[:RESOURCES.index(resource) + 1]}
    assert store.recover_running()[0].status == 'interrupted'
    retry = store.retry(first.job_id, resume_commit_pages=True)
    done = runner.run_next()
    assert done.job_id == retry.job_id and done.status == 'partial_failure', done.error
    assert snapshot(source) == before
    target = paths.raw_root / 'owner__repo' / done.result['items'][0]['source_run_id']
    for name, old in old_indices.items():
        new = json.loads((target / f'{name}.pages.index.json').read_text(encoding='utf-8'))
        old_page, new_page = old['state']['pages'][0], new['state']['pages'][0]
        assert {k: v for k, v in new_page.items() if k != 'name'} == {k: v for k, v in old_page.items() if k != 'name'}
        assert (target / new_page['name']).read_bytes() == (source / old_page['name']).read_bytes()
    assert retry_client.calls == [(resource, 2)] + [(name, 1) for name in RESOURCES[RESOURCES.index(resource) + 1:]]
    manifest = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['schema_version'] == 2 and manifest['status'] == 'partial_failure'
    assert manifest['resource_provenance']['schema_version'] == 2
    for name in RESOURCES:
        assert manifest['resource_provenance']['resources'][name]['source'] == 'page_resumed'
        assert manifest['resources'][name]['reason'] == 'pagination_drift_unknown'
    identity = done.result['items'][0]['repository_identity']
    curated = paths.curated_root / identity['repository_id'] / target.name
    summary = json.loads((curated / 'summary.json').read_text(encoding='utf-8'))
    rows = [json.loads(line) for line in (curated / 'metrics.jsonl').read_text(encoding='utf-8').splitlines()]
    coverage = build_coverage(summary, rows)
    assert all(period['status'] in {'unknown', 'partial'} for period in coverage['periods'])
    assert rows and all(row['commit_count'] is None for row in rows)


def test_repeated_interruptions_across_resources_keep_earlier_pages(tmp_path, monkeypatch):
    store, runner, paths = setup_runner(tmp_path)
    clients = [OfflineClient('issues'), OfflineClient('pull_requests'), OfflineClient()]
    client_iter = iter(clients)
    monkeypatch.setattr(github_page_batch, 'GitHubClient', lambda **_: next(client_iter))
    first = store.create(page_plan())
    with pytest.raises(SystemExit):
        runner.run_next()
    store.recover_running()
    second = store.retry(first.job_id, resume_commit_pages=True)
    with pytest.raises(SystemExit):
        runner.run_next()
    second_run = paths.raw_root / 'owner__repo' / store.get(second.job_id).collection_runs['owner/repo']
    second_before = snapshot(second_run)
    store.recover_running()
    third = store.retry(second.job_id, resume_commit_pages=True)
    done = runner.run_next()
    assert done.job_id == third.job_id and done.status == 'partial_failure', done.result
    assert clients[1].calls == [('issues', 2), ('pull_requests', 1), ('pull_requests', 2)]
    assert clients[2].calls == [('pull_requests', 2), ('contributors', 1), ('releases', 1)]
    assert snapshot(second_run) == second_before
    target = paths.raw_root / 'owner__repo' / done.result['items'][0]['source_run_id']
    for resource in ('commits', 'issues', 'pull_requests'):
        old = json.loads((second_run / f'{resource}.pages.index.json').read_text(encoding='utf-8'))
        new = json.loads((target / f'{resource}.pages.index.json').read_text(encoding='utf-8'))
        for old_page, new_page in zip(old['state']['pages'], new['state']['pages']):
            assert {k: v for k, v in old_page.items() if k != 'name'} == {k: v for k, v in new_page.items() if k != 'name'}
            assert (second_run / old_page['name']).read_bytes() == (target / new_page['name']).read_bytes()


def test_interrupted_checkpoint_copy_cannot_be_resumed(tmp_path, monkeypatch):
    store, runner, paths = setup_runner(tmp_path)
    clients = iter((OfflineClient('issues'), OfflineClient(), OfflineClient()))
    monkeypatch.setattr(github_page_batch, 'GitHubClient', lambda **_: next(clients))
    first = store.create(page_plan())
    with pytest.raises(SystemExit):
        runner.run_next()
    store.recover_running()
    second = store.retry(first.job_id, resume_commit_pages=True)
    copy_to = GitHubPageCheckpointV4.copy_to
    def interrupt_copy(checkpoint, target):
        copy_to(checkpoint, target)
        raise SystemExit('interrupted during copy')
    monkeypatch.setattr(GitHubPageCheckpointV4, 'copy_to', interrupt_copy)
    with pytest.raises(SystemExit):
        runner.run_next()
    second_run = paths.raw_root / 'owner__repo' / store.get(second.job_id).collection_runs['owner/repo']
    assert (second_run / 'github-pages-copy-in-progress').is_file()
    before = snapshot(second_run)
    store.recover_running()
    monkeypatch.setattr(GitHubPageCheckpointV4, 'copy_to', copy_to)
    third = store.retry(second.job_id, resume_commit_pages=True)
    done = runner.run_next()
    assert done.job_id == third.job_id and done.status == 'failed'
    assert snapshot(second_run) == before
    batch = json.loads((paths.raw_root / 'batches' / done.collection_batch_id / 'manifest.json').read_text(encoding='utf-8'))
    failed_run = paths.raw_root / batch['items'][0]['run_directory']
    failure = json.loads((failed_run / 'manifest.json').read_text(encoding='utf-8'))
    assert failure['error']['type'] == 'PageCheckpointError'
    assert 'copy is incomplete' in failure['error']['message']
