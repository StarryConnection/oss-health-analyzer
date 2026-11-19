import json

import pytest

from project_health import pipeline
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from test_ingestion import FakeClient
from test_page_resumed_v2_pipeline import _real_resumed_run
from test_platform_ingestion import FakeClient as PlatformClient, _config
from project_health.ingestion import platform_collector
from project_health.ingestion.platform_collector import collect_platform_repository


def make_raw(root, kind, monkeypatch):
    if kind == 'v1':
        request = CollectionRequest.from_strings(repo='octocat/Hello-World', since='2026-01-01', until='2026-02-28', output_dir=root)
        return RepositoryCollector(FakeClient({'commits': [], 'issues': [], 'pulls': [], 'contributors': [], 'releases': []})).collect(request)
    if kind == 'page':
        return _real_resumed_run(root)
    monkeypatch.setattr(PlatformClient, 'payloads', {})
    monkeypatch.setattr(PlatformClient, 'page_payloads', {})
    monkeypatch.setattr(PlatformClient, 'details', {})
    monkeypatch.setattr(PlatformClient, 'failures', set())
    monkeypatch.setattr(PlatformClient, 'page_counts', {})
    monkeypatch.setattr(PlatformClient, 'requests', [])
    monkeypatch.setattr(platform_collector, 'PlatformRestClient', PlatformClient)
    config = _config(root, since='2026-01-01', until='2026-02-28')
    details = {'id': 27, 'visibility': 'public', 'default_branch': 'main', 'issues_enabled': True}
    if kind == 'gitee':
        PlatformClient.details['repos/acme/demo'] = dict(details, full_name='acme/demo', pull_requests_enabled=True)
        instance_url = 'https://gitee.com'
    else:
        PlatformClient.details['projects/acme%2Fdemo'] = dict(details, path_with_namespace='acme/demo', merge_requests_enabled=True)
        instance_url = 'https://gitlab.com'
    return collect_platform_repository(config, platform=kind, instance_url=instance_url, repo='acme/demo', token='synthetic')


def run_case(tmp_path, raw, *, output_tag='one', mysql_config=None):
    source = json.loads((raw / 'manifest.json').read_text(encoding='utf-8'))
    identity = source.get('repository_identity')
    item = {'repo': source['repo'], 'status': source['status'], 'run_id': raw.name,
            'run_directory': f'{raw.parent.name}/{raw.name}'}
    batch = {'schema_version': 2 if identity else 1, 'batch_id': 'batch-1', 'status': source['status'], 'items': [item]}
    if identity:
        item['repository_identity'] = identity
        batch.update(platform=identity['platform'], instance_url=identity['instance_url'])
    batch_file = tmp_path / f'batch-{output_tag}.json'
    batch_file.write_text(json.dumps(batch), encoding='utf-8')
    report = pipeline.run_batch_pipeline(batch_file, tmp_path / 'raw', tmp_path / f'processed-{output_tag}',
                                         tmp_path / f'curated-{output_tag}', tmp_path / f'report-{output_tag}.json',
                                         projection_root=tmp_path / 'projections', mysql_monthly_config=mysql_config)
    return json.loads(report.read_text(encoding='utf-8'))['items'][0]


@pytest.mark.parametrize('kind', ['v1', 'gitee', 'gitlab', 'page'])
def test_real_synthetic_pipeline_projects_all_layers(tmp_path, monkeypatch, kind):
    raw = make_raw(tmp_path / 'raw', kind, monkeypatch)
    item = run_case(tmp_path, raw)
    assert item['status'] == ('partial_failure' if kind == 'page' else 'success'), item['errors']
    assert all(item['stages'][name + '_projection'] == 'success' for name in ('raw', 'processed', 'metrics')), item['errors']
    projections = list((tmp_path / 'projections' / 'batch-1').glob('*/*/projection.json'))
    assert {p.parent.name for p in projections} == {'raw', 'processed', 'metrics'}
    assert len({p.parent.parent for p in projections}) == 1
    raw_index = next(p for p in projections if p.parent.name == 'raw')
    assert json.loads((raw_index.parent / 'manifest.json').read_text(encoding='utf-8'))['repo'] == item['repo']


def test_existing_projection_is_preserved_and_scoring_continues(tmp_path, monkeypatch):
    raw = make_raw(tmp_path / 'raw', 'v1', monkeypatch)
    first = run_case(tmp_path, raw)
    assert first['status'] == 'success'
    target = next((tmp_path / 'projections').glob('*/*/raw/projection.json'))
    before = target.read_bytes()
    item = run_case(tmp_path, raw, output_tag='two')
    assert item['status'] == 'partial_failure'
    assert all(item['stages'][k + '_projection'] == 'failed' for k in ('raw', 'processed', 'metrics'))
    assert item['models']['baseline-v1'] and item['models']['calibrated-v1']
    assert target.read_bytes() == before

def test_projection_error_is_sanitized_and_keeps_models(tmp_path, monkeypatch):
    raw = make_raw(tmp_path / 'raw', 'v1', monkeypatch)
    def fail(*args, **kwargs):
        raise ValueError('token=secret-value')
    monkeypatch.setattr(pipeline, 'create_raw_monthly_projection', fail)
    item = run_case(tmp_path, raw)
    assert item['status'] == 'partial_failure'
    assert item['stages']['raw_projection'] == 'failed'
    assert item['stages']['processed_projection'] == item['stages']['metrics_projection'] == 'success'
    assert item['models']['baseline-v1'] and item['models']['calibrated-v1']
    assert 'secret-value' not in json.dumps(item)


def test_mismatched_raw_identity_does_not_publish_mislabeled_layer(tmp_path, monkeypatch):
    raw = make_raw(tmp_path / 'raw', 'v1', monkeypatch)
    original = pipeline.process_run
    def alter_after_processing(*args, **kwargs):
        out = original(*args, **kwargs)
        path = raw / 'manifest.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['repo'] = 'other/project'
        path.write_text(json.dumps(data), encoding='utf-8')
        return out
    monkeypatch.setattr(pipeline, 'process_run', alter_after_processing)
    item = run_case(tmp_path, raw)
    assert item['status'] == 'partial_failure'
    assert item['stages']['raw_projection'] == 'failed'
    assert item['stages']['processed_projection'] == item['stages']['metrics_projection'] == 'success'
    assert item['models']['baseline-v1'] and item['models']['calibrated-v1']
    assert not list((tmp_path / 'projections').glob('*/*/raw'))


def test_processing_failure_does_not_discard_available_raw_layer(tmp_path, monkeypatch):
    raw = make_raw(tmp_path / 'raw', 'v1', monkeypatch)

    def fail(*args, **kwargs):
        raise ValueError('synthetic processing failure')

    monkeypatch.setattr(pipeline, 'process_run', fail)
    item = run_case(tmp_path, raw)
    assert item['status'] == 'failed'
    assert item['stages']['raw_projection'] == 'success'
    assert item['stages']['processed_projection'] == item['stages']['metrics_projection'] == 'skipped'


def test_database_failure_keeps_local_files_and_uses_workspace_settings(tmp_path, monkeypatch):
    from project_health.storage import mysql_monthly

    raw = make_raw(tmp_path / 'raw', 'v1', monkeypatch)
    config = tmp_path / 'monthly-mysql.env'
    config.write_text(
        'MYSQL_HOST=127.0.0.1\nMYSQL_PORT=3307\nMYSQL_DATABASE=lab\n'
        'MYSQL_USER=writer\nMYSQL_PASSWORD=synthetic-selected-workspace\n',
        encoding='utf-8',
    )
    calls = []

    def fail(raw_run, processed_run, curated_run, *, settings, staging_parent):
        calls.append((raw_run, processed_run, curated_run, settings, staging_parent))
        raise OSError('private connection error')

    monkeypatch.setattr(mysql_monthly, 'import_run', fail)
    item = run_case(tmp_path, raw, mysql_config=config)
    assert len(calls) == 1
    assert calls[0][3]['MYSQL_PASSWORD'] == 'synthetic-selected-workspace'
    assert calls[0][4] == tmp_path
    assert item['status'] == 'partial_failure' and item['stages']['mysql_monthly'] == 'failed'
    assert item['stages']['metrics_projection'] == 'success'
    assert item['models']['baseline-v1'] and item['models']['calibrated-v1']
    assert 'private connection error' not in json.dumps(item)
