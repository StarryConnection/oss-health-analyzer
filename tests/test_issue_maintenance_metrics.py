from datetime import datetime, timezone
import hashlib
import json
import pytest
from project_health.analytics.issue_maintenance import build_issue_maintenance, validate_issue_maintenance, issue_maintenance_source
from project_health.ingestion.issue_history import validate_issue_history


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def history():
    value = {'schema_version': 1, 'basis': 'github_visible_issue_lifecycle_v1', 'status': 'complete', 'repo': 'x/y', 'source_run_id': 'run', 'repository_id': '12', 'observed_at': '2024-04-15T00:00:00Z', 'reason': None, 'pages': {'issues': 1, 'events': 1}, 'issues': [
        {'id': 1, 'number': 1, 'created_at': '2023-12-01T00:00:00Z', 'state': 'closed', 'closed_at': '2024-02-01T00:00:00Z'},
        {'id': 2, 'number': 2, 'created_at': '2024-01-05T00:00:00Z', 'state': 'open', 'closed_at': None},
        {'id': 3, 'number': 3, 'created_at': '2024-02-20T00:00:00Z', 'state': 'open', 'closed_at': None}], 'events': [
        {'id': 1, 'issue_id': 1, 'type': 'closed', 'at': '2024-02-01T00:00:00Z'},
        {'id': 2, 'issue_id': 2, 'type': 'closed', 'at': '2024-01-10T00:00:00Z'},
        {'id': 3, 'issue_id': 2, 'type': 'reopened', 'at': '2024-01-12T00:00:00Z'},
        {'id': 4, 'issue_id': 2, 'type': 'closed', 'at': '2024-01-18T00:00:00Z'},
        {'id': 5, 'issue_id': 2, 'type': 'reopened', 'at': '2024-01-21T00:00:00Z'}]}
    value['content_sha256'] = digest(value)
    return validate_issue_history(value, repo='x/y', run_id='run', repository_id='12')


def row(month):
    return {'period': f'2024-{month:02}', 'period_start': f'2024-{month:02}-01T00:00:00Z', 'period_end': f'2024-{month+1:02}-01T00:00:00Z'}


def summary(rows, hist, start='2024-01-01T00:00:00Z', end='2024-05-01T00:00:00Z'):
    ts = lambda x: datetime.fromisoformat(x.replace('Z', '+00:00'))
    value = {'schema_version': 1, 'generated_at': '2024-05-01T00:00:00Z', 'period_count': len(rows), 'period_start': rows[0]['period_start'] if rows else None, 'period_end': rows[-1]['period_end'] if rows else None, 'source': {'requested_window': {'start': start, 'end_exclusive': end}, 'resources': {'issues': {'collection': {'status': 'success'}}}}}
    value['issue_maintenance'] = build_issue_maintenance(rows, hist, window_start=ts(start), window_end=ts(end))
    return value


def test_replay_closes_reopen_preexisting_and_capture_boundary():
    rows = [row(i) for i in range(1, 5)]
    value = summary(rows, history())
    periods = validate_issue_maintenance(value, rows)
    assert [(x['issue_repository_closed_count'], x['issue_backlog_at_month_end'], x['reason']) for x in periods.values()] == [(1, 2, None), (1, 2, None), (0, 2, None), (None, None, 'month_after_capture')]
    assert issue_maintenance_source(value, periods, ['2024-02'])['periods'] == [periods['2024-02']]
    value['issue_maintenance']['periods'][0]['issue_repository_closed_count'] = 0
    with pytest.raises(ValueError):
        validate_issue_maintenance(value, rows)


def test_partial_and_unavailable_and_empty():
    rows = [row(1), row(2)]
    value = summary(rows, history(), start='2024-01-10T00:00:00Z', end='2024-03-01T00:00:00Z')
    assert validate_issue_maintenance(value, rows)['2024-01']['reason'] == 'window_partial'
    original = history()
    unavailable = {k: original[k] for k in ('schema_version', 'basis', 'repo', 'source_run_id', 'repository_id', 'observed_at')}
    unavailable.update(status='unavailable', reason='capture_failed')
    unavailable['content_sha256'] = digest(unavailable)
    value = summary(rows, unavailable)
    assert all(item['reason'] == 'capture_failed' and item['issue_backlog_at_month_end'] is None for item in validate_issue_maintenance(value, rows).values())
    assert validate_issue_maintenance(summary([], unavailable), []) == {}
    assert validate_issue_maintenance({}) is None


def test_processed_metrics_expand_empty_months_and_preserve_legacy(tmp_path):
    from test_metrics import make_processed_run, add_complete_source_evidence
    from project_health.analytics.metrics import calculate_metrics
    run, _ = make_processed_run(tmp_path, window=('2024-01-01T00:00:00Z', '2024-05-01T00:00:00Z'))
    add_complete_source_evidence(run)
    path = run / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    hist = history()
    hist.update(repo='example/project', source_run_id='run-001')
    hist['content_sha256'] = digest({k: v for k, v in hist.items() if k != 'content_sha256'})
    manifest.update(issue_history=hist, issue_history_repository_id='12')
    path.write_text(json.dumps(manifest), encoding='utf-8')
    output = calculate_metrics(run, tmp_path / 'curated')
    result = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
    rows = [json.loads(line) for line in (output / 'metrics.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [item['period'] for item in rows] == ['2024-01', '2024-02', '2024-03']
    assert result['period_start'] == rows[0]['period_start']
    assert result['period_end'] == rows[-1]['period_end']
    assert validate_issue_maintenance(result, rows)['2024-03']['issue_repository_closed_count'] == 0


def test_raw_identity_and_collection_boundaries():
    from project_health.ingestion.resource_reuse import build_request_descriptor, build_resource_reuse_contract
    from project_health.platforms import repository_identity
    from project_health.processing.normalizer import validate_raw_issue_history, ProcessingError
    identity = repository_identity('github', 'https://github.com', '12', 'x/y', 'public')
    descriptor = build_request_descriptor(platform='github', instance_url='https://github.com', repository_identity=identity, since='2024-01-01', until='2024-04-30', branch=None, api_url='https://api.github.com', per_page=100, max_pages=10, format_version=1)
    manifest = {'issue_history': history(), 'resource_reuse': build_resource_reuse_contract(descriptor, {}), 'api_url': 'https://api.github.com', 'since': '2024-01-01', 'until': '2024-04-30', 'started_at': '2024-04-14T00:00:00Z', 'completed_at': '2024-04-16T00:00:00Z', 'resources': {'issues': {'status': 'success'}}}
    args = dict(repo='x/y', source_run_id='run', window_start=datetime(2024, 1, 1, tzinfo=timezone.utc), window_end=datetime(2024, 5, 1, tzinfo=timezone.utc), collected_at=manifest['completed_at'], schema_version=1)
    assert validate_raw_issue_history(manifest, **args)[1] == '12'
    manifest['completed_at'] = '2024-04-14T12:00:00Z'
    with pytest.raises(ProcessingError):
        validate_raw_issue_history(manifest, **args)
