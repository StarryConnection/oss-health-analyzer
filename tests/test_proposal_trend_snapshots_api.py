"""Local fixed-basis trend snapshots use server-side evaluation and preserve history."""
import json
import os

import pytest

from test_curated_backup import _make_v1_run
from test_proposal_batch_api import headers
from test_proposal_curated import add_source
from test_proposal_curated_trend import client_for, request
from test_proposal_fixed_trend_api_compare import setup_comparison
from test_jobs import _create_junction


BASE = '/api/v1/control/proposal/fixed-trend/snapshots'


def test_single_snapshot_round_trip_and_source_change(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = _make_v1_run(tmp_path, repo='example/a')
    add_source(run)
    before = {p.name: p.read_bytes() for p in run.iterdir() if p.is_file()}
    client, _, workspace = client_for(tmp_path)
    body = request(workspace)
    response = client.post(BASE + '/single', json=body, headers=headers())
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved['request'] == body and saved['verification'] == 'verified'
    assert saved['response']['result']['source']['repo'] == 'example/a'
    snapshot_id = saved['snapshot_id']
    listing = client.get(BASE, params={'workspace_id': workspace}, headers=headers())
    assert listing.status_code == 200 and listing.json()['items'][0]['snapshot_id'] == snapshot_id
    loaded = client.get(BASE + '/' + snapshot_id, params={'workspace_id': workspace}, headers=headers())
    assert loaded.status_code == 200 and loaded.json()['verification'] == 'verified'
    assert loaded.json()['response'] == saved['response']
    assert {p.name: p.read_bytes() for p in run.iterdir() if p.is_file()} == before

    summary = run / 'summary.json'
    summary.write_bytes(summary.read_bytes() + b' ')
    changed = client.get(BASE + '/' + snapshot_id, params={'workspace_id': workspace}, headers=headers())
    assert changed.status_code == 200 and changed.json()['verification'] == 'source_changed_or_unavailable'
    assert changed.json()['response'] == saved['response']
    summary.unlink()
    missing = client.get(BASE + '/' + snapshot_id, params={'workspace_id': workspace}, headers=headers())
    assert missing.status_code == 200 and missing.json()['verification'] == 'source_changed_or_unavailable'
    assert missing.json()['response'] == saved['response']
    assert client.get(BASE, params={'workspace_id': workspace}).status_code in (401, 403)
    assert client.get(BASE + '/' + snapshot_id, params={'workspace_id': 'workspace-' + 'a' * 64}, headers=headers()).status_code == 409
    assert client.get(BASE + '/invalid', params={'workspace_id': workspace}, headers=headers()).status_code == 404


def test_compare_snapshot_and_tampering_rejected(tmp_path, monkeypatch):
    client, _, body = setup_comparison(tmp_path, monkeypatch)
    response = client.post(BASE + '/compare', json=body, headers=headers())
    assert response.status_code == 200, response.text
    saved = response.json()
    assert len(saved['response']['projects']) == 2
    snapshot_id = saved['snapshot_id']
    listing = client.get(BASE, params={'workspace_id': body['workspace_id']}, headers=headers()).json()
    assert listing['items'][0]['mode'] == 'compare'
    files = list((tmp_path / 'data/reports/proposal_fixed_trend').glob('*.json'))
    assert len(files) == 1
    record = json.loads(files[0].read_text(encoding='utf-8'))
    record['response']['projects'][0]['result']['months'][0]['score'] = 100
    files[0].write_text(json.dumps(record), encoding='utf-8')
    assert client.get(BASE + '/' + snapshot_id, params={'workspace_id': body['workspace_id']}, headers=headers()).status_code == 404


def test_change_during_save_is_not_reported_as_verified(tmp_path, monkeypatch):
    from project_health.application import proposal_trend_snapshots as storage
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    run = _make_v1_run(tmp_path, repo='example/a')
    add_source(run)
    client, _, workspace = client_for(tmp_path)
    original_save = storage.save_snapshot

    def save_then_change(*args):
        snapshot_id = original_save(*args)
        summary = run / 'summary.json'
        summary.write_bytes(summary.read_bytes() + b' ')
        return snapshot_id

    monkeypatch.setattr(storage, 'save_snapshot', save_then_change)
    response = client.post(BASE + '/single', json=request(workspace), headers=headers())
    assert response.status_code == 200, response.text
    assert response.json()['verification'] == 'source_changed_or_unavailable'


def test_snapshot_refuses_reports_junction_without_writing_outside(tmp_path, monkeypatch):
    if os.name != 'nt':
        pytest.skip('Windows junction test')
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    add_source(_make_v1_run(tmp_path, repo='example/a'))
    client, _, workspace = client_for(tmp_path)
    external = tmp_path / 'external'
    external.mkdir()
    sentinel = external / 'keep.txt'
    sentinel.write_text('keep', encoding='utf-8')
    link = tmp_path / 'data/reports'
    _create_junction(link, external)
    response = client.post(BASE + '/single', json=request(workspace), headers=headers())
    assert response.status_code == 503
    assert sentinel.read_text(encoding='utf-8') == 'keep'
    assert [p.name for p in external.iterdir()] == ['keep.txt']
