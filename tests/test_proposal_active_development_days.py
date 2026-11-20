"""Active development days flow from new metrics into both proposal APIs."""
import json
import os

import pytest

from project_health.analytics.metrics import calculate_metrics
from test_metrics import add_complete_source_evidence, make_processed_run, record
from test_proposal_batch_api import headers, request_body, setup_client
from test_proposal_curated_trend import client_for, request


def make_run(root):
    records = [record('commit', '1', '2026-02-02T01:00:00+02:00', sha='1'),
               record('commit', '2', '2026-02-01T23:30:00Z', sha='2'),
               record('commit', '3', '2026-02-02T00:00:00Z', sha='3')]
    source, _ = make_processed_run(root, {'commits': records},
                                  window=('2026-02-01T00:00:00Z', '2026-03-01T00:00:00Z'))
    add_complete_source_evidence(source)
    return calculate_metrics(source, root / 'data/curated')


def test_batch_and_trend_use_utc_days_and_record_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = make_run(tmp_path)
    client, _, workspace = setup_client(tmp_path)
    batch = request_body(workspace)
    batch['projects'] = [{'project_id': 'a', 'schema_version': 1, 'owner': 'example',
                          'repo': 'project', 'run_id': 'run-001'}]
    batch['period'] = '2026-02'
    batch['dimensions']['DA']['metric'] = 'active_development_days'
    response = client.post('/api/v1/control/proposal/batch', json=batch, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()['result']
    assert result['projects']['a']['dimensions']['DA']['normalization']['original'] == 2
    assert result['sources']['a']['activity_days_provenance'] == 'producer_recorded_unverified'
    assert len(result['sources']['a']['activity_days_sha256']) == 64

    trend_client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend.update(project=batch['projects'][0], start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    trend['dimensions']['DA'][0]['metric'] = 'active_development_days'
    response = trend_client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers())
    assert response.status_code == 200, response.text
    value = response.json()['result']
    assert value['months'][0]['metrics']['DA'][0]['normalization']['original'] == 2
    assert value['source']['activity_days_provenance'] == 'producer_recorded_unverified'

    sidecar = run / 'activity-days.json'
    data = json.loads(sidecar.read_bytes())
    data['periods'][0]['active_days'] = 3
    data['summary_sha256'] = '0' * 64
    sidecar.write_text(json.dumps(data), encoding='utf-8')
    assert client.post('/api/v1/control/proposal/batch', json=batch, headers=headers()).status_code == 400
    assert trend_client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers()).status_code == 400


def test_old_run_without_days_remains_missing_and_is_marked(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = make_run(tmp_path)
    (run / 'activity-days.json').unlink()
    client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend.update(project={'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'project',
                          'run_id': 'run-001'}, start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    trend['dimensions']['DA'][0]['metric'] = 'active_development_days'
    response = client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers())
    assert response.status_code == 200, response.text
    result = response.json()['result']
    normalization = result['months'][0]['metrics']['DA'][0]['normalization']
    assert normalization['original'] is None and normalization['quality'] == 'missing_filled_zero'
    assert result['source']['activity_days_sha256'] is None
    assert result['source']['activity_days_provenance'] == 'unavailable'


def test_all_curated_metrics_fit_one_fixed_trend_dimension(tmp_path, monkeypatch):
    from project_health.analytics.proposal_curated import _METRICS
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    make_run(tmp_path)
    client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend.update(project={'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'project',
                          'run_id': 'run-001'}, start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    template = trend['dimensions']['DA'][0]
    trend['dimensions']['DA'] = [{**template, 'metric': name} for name in _METRICS]
    assert len(trend['dimensions']['DA']) == len(_METRICS)
    response = client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers())
    assert response.status_code == 200, response.text
    assert len(response.json()['result']['months'][0]['metrics']['DA']) == len(_METRICS)


def test_active_day_extension_change_during_trend_read_is_rejected(tmp_path, monkeypatch):
    import project_health.analytics.proposal_curated_trend as module
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = make_run(tmp_path)
    client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend.update(project={'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'project',
                          'run_id': 'run-001'}, start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    trend['dimensions']['DA'][0]['metric'] = 'active_development_days'
    read = module._read_source_file
    calls = 0

    def modify_after_snapshot(path):
        nonlocal calls
        data = read(path)
        calls += 1
        if calls == 3:
            sidecar = run / 'activity-days.json'
            sidecar.write_bytes(sidecar.read_bytes() + b' ')
        return data

    monkeypatch.setattr(module, '_read_source_file', modify_after_snapshot)
    assert client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers()).status_code == 400


def test_active_day_comparison_rejects_mixed_commit_time_basis(tmp_path, monkeypatch):
    from test_curated_backup import _make_v1_run, _make_v2_run
    from test_proposal_curated import add_source
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    add_source(_make_v1_run(tmp_path, repo='example/a'))
    other, identity = _make_v2_run(tmp_path, platform='gitee', instance_url='https://gitee.com',
                                   remote_id=42, repo='other/b')
    summary_path = other / 'summary.json'
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    summary['source']['commit_time_basis'] = 'committed_at'
    summary['source']['resources']['commits']['collection']['time_field'] = 'commit.committer.date'
    summary_path.write_text(json.dumps(summary), encoding='utf-8')
    client, _, workspace = setup_client(tmp_path)
    batch = request_body(workspace)
    batch['projects'][1] = {'project_id': 'b', 'schema_version': 2, 'repository_id': identity['repository_id'],
                            'run_id': other.name}
    batch['dimensions']['DA']['metric'] = 'active_development_days'
    assert client.post('/api/v1/control/proposal/batch', json=batch, headers=headers()).status_code == 400


def test_saved_trend_detects_later_active_day_sidecar_change(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = make_run(tmp_path)
    client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend.update(project={'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'project',
                          'run_id': 'run-001'}, start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    trend['dimensions']['DA'][0]['metric'] = 'active_development_days'
    base = '/api/v1/control/proposal/fixed-trend/snapshots'
    saved = client.post(base + '/single', json=trend, headers=headers())
    assert saved.status_code == 200, saved.text
    snapshot = saved.json()
    assert snapshot['verification'] == 'verified'
    sidecar = run / 'activity-days.json'
    sidecar.write_bytes(sidecar.read_bytes() + b' ')
    response = client.get(base + '/' + snapshot['snapshot_id'], params={'workspace_id': workspace}, headers=headers())
    assert response.status_code == 200, response.text
    assert response.json()['verification'] == 'source_changed_or_unavailable'
    assert response.json()['response'] == snapshot['response']


def test_hard_linked_active_day_extension_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = make_run(tmp_path)
    try:
        os.link(run / 'activity-days.json', tmp_path / 'extra-hardlink')
    except OSError:
        pytest.skip('hard link creation unavailable')
    client, _, workspace = client_for(tmp_path)
    trend = request(workspace)
    trend.update(project={'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'project',
                          'run_id': 'run-001'}, start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    trend['dimensions']['DA'][0]['metric'] = 'active_development_days'
    assert client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers()).status_code == 400


def test_known_active_days_survives_archive_restore_and_scoring(tmp_path, monkeypatch):
    from project_health.analytics.health import calculate_health
    from project_health.application.curated_backup import build_curated_backup
    from test_curated_restore import _service_with_temp

    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    source = tmp_path / 'source'
    run = make_run(source)
    calculate_health(run)
    selection = {'schema_version': 1, 'repo': 'example/project', 'source_run_id': 'run-001'}
    archive = build_curated_backup(source, [selection])
    target = tmp_path / 'target'
    service = _service_with_temp(monkeypatch, tmp_path, target)
    try:
        preview = service.preview(archive.archive)
        assert preview['can_restore']
        assert service.commit(preview['preview_id'])['status'] == 'imported'
    finally:
        service.close()
    restored = target / 'data/curated/example__project/run-001'
    assert (restored / 'activity-days.json').read_bytes() == (run / 'activity-days.json').read_bytes()
    client, _, workspace = client_for(target)
    trend = request(workspace)
    trend.update(project={'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'project',
                          'run_id': 'run-001'}, start_period='2026-02', end_period='2026-02', baseline_end='2026-01')
    trend['dimensions']['DA'][0]['metric'] = 'active_development_days'
    response = client.post('/api/v1/control/proposal/fixed-trend', json=trend, headers=headers())
    assert response.status_code == 200, response.text
    assert response.json()['result']['months'][0]['metrics']['DA'][0]['normalization']['original'] == 2
