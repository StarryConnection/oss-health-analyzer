import json

import pytest
from project_health.analytics.coverage import RESOURCE_NAMES, build_coverage
from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.api.curated import CuratedDataError
from project_health.application.curated_backup import build_curated_backup
from project_health.application.curated_import import _validate_metrics_run
from project_health.processing.normalizer import process_run
from test_page_resumed_v2_pipeline import _real_resumed_run
from test_proposal_batch_api import headers
from test_proposal_curated_trend import client_for
from test_curated_restore import _service_with_temp


@pytest.fixture
def page_run(tmp_path):
    raw = _real_resumed_run(tmp_path)
    processed = process_run(raw, tmp_path / 'processed')
    run = calculate_metrics(processed, tmp_path / 'data' / 'curated')
    summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
    rows = [json.loads(line) for line in (run / 'metrics.jsonl').read_text(encoding='utf-8').splitlines()]
    return run, summary, rows


def test_coverage_and_artifact_validation_preserve_incomplete_source(page_run):
    run, summary, rows = page_run
    coverage = build_coverage(summary, rows)
    assert coverage['status'] in {'partial', 'unknown'}
    assert all(coverage['resources'][name]['status'] in {'partial', 'unknown'} for name in RESOURCE_NAMES)
    assert all(period['status'] in {'partial', 'unknown'} for period in coverage['periods'])
    validated, validated_rows = _validate_metrics_run(
        (run / 'summary.json').read_bytes(), (run / 'metrics.jsonl').read_bytes(),
        expected_repo='owner/repo', expected_run_id=run.name, expected_repository_dir=run.parent.name)
    assert validated['source'] == summary['source']
    assert validated_rows == rows
    assert rows and all(row['commit_count'] is None and row['active_contributor_count'] is None for row in rows)


def test_http_metrics_and_coverage_do_not_fill_nulls(page_run, monkeypatch):
    run, summary, rows = page_run
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    root = run.parents[3]
    client, _, _ = client_for(root)
    identity = summary['repository_identity']['repository_id']
    base = f'/api/v1/control/repositories/{identity}/runs/{run.name}'
    metrics = client.get(base + '/metrics', headers=headers())
    assert metrics.status_code == 200, metrics.text
    assert metrics.json()['items'] == rows
    coverage = client.get(base + '/coverage', headers=headers())
    assert coverage.status_code == 200, coverage.text
    assert coverage.json()['status'] in {'partial', 'unknown'}
    assert all(x['status'] in {'partial', 'unknown'} for x in coverage.json()['resources'].values())


def test_scoring_preserves_unknown_metrics(page_run):
    run, summary, rows = page_run
    result = calculate_health(run)
    document = json.loads(result.read_text(encoding='utf-8'))
    assert document['source'] == summary['source']
    assert all(period.get('score') is None for period in document['periods'])


def test_github_v2_without_valid_partial_page_provenance_is_rejected(page_run):
    run, summary, _ = page_run
    summary['source']['resource_provenance']['resources']['commits']['source'] = 'collected'
    with pytest.raises(CuratedDataError):
        _validate_metrics_run(
            json.dumps(summary).encode(), (run / 'metrics.jsonl').read_bytes(),
            expected_repo='owner/repo', expected_run_id=run.name, expected_repository_dir=run.parent.name)


@pytest.mark.parametrize('resource', ['commits', 'issues', 'pull_requests', 'contributors', 'releases'])
def test_github_v2_page_source_cannot_claim_resource_complete(page_run, resource):
    run, summary, _ = page_run
    summary['source']['resources'][resource]['collection'].update(status='complete', end_reached=True)
    with pytest.raises(CuratedDataError):
        _validate_metrics_run(
            json.dumps(summary).encode(), (run / 'metrics.jsonl').read_bytes(),
            expected_repo='owner/repo', expected_run_id=run.name, expected_repository_dir=run.parent.name)


def test_partial_github_v2_backup_restore_preserves_unknown(page_run, tmp_path, monkeypatch):
    run, summary, rows = page_run
    calculate_health(run)
    workspace = run.parents[3]
    selection = {'schema_version': 2, 'repo': summary['repo'], 'source_run_id': run.name,
                 'repository_identity': summary['repository_identity']}
    archive = build_curated_backup(workspace, [selection])
    target = tmp_path / 'target'
    service = _service_with_temp(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(archive.archive)
        assert preview['can_restore'] is True
        assert service.commit(preview['preview_id'])['status'] == 'imported'
    finally:
        service.close()
    restored = target / 'data' / 'curated' / summary['repository_identity']['repository_id'] / run.name
    assert (restored / 'summary.json').read_bytes() == (run / 'summary.json').read_bytes()
    assert (restored / 'metrics.jsonl').read_bytes() == (run / 'metrics.jsonl').read_bytes()
    restored_summary, restored_rows = _validate_metrics_run(
        (restored / 'summary.json').read_bytes(), (restored / 'metrics.jsonl').read_bytes(),
        expected_repo=summary['repo'], expected_run_id=run.name,
        expected_repository_dir=summary['repository_identity']['repository_id'])
    assert restored_summary['source'] == summary['source']
    assert restored_rows == rows
    assert build_coverage(restored_summary, restored_rows)['status'] in {'partial', 'unknown'}


def test_partial_github_v2_archive_can_be_requested_via_control(page_run, monkeypatch):
    run, summary, _ = page_run
    calculate_health(run)
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    client, runtime, _ = client_for(run.parents[3])
    selection = {'schema_version': 2, 'repo': summary['repo'], 'source_run_id': run.name,
                 'repository_identity': summary['repository_identity']}
    response = client.post('/api/v1/control/archives/backups', headers=headers(),
                           json={'selections': [selection]})
    assert response.status_code == 200, response.text
    assert runtime.take_archive_backup(response.json()['backup_id']).startswith(b'PK\x03\x04')
    assert client.post('/api/v1/control/archives/backups', json={'selections': [selection]}).status_code in (401, 403)
