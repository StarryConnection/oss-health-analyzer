"""Authenticated historical-basis scoring using isolated synthetic workspaces."""
from copy import deepcopy
import re

import pytest

from project_health.analytics.proposal_history_basis import build_history_basis
from test_proposal_batch_api import headers
from test_proposal_curated_trend import client_for, request
from test_proposal_history_basis import _legacy_run, _history, _selection
from test_proposal_trend_transfer import restore, send

BASE = '/api/v1/control/proposal/fixed-trend'
SNAPSHOTS = BASE + '/snapshots'


def selection(name):
    return {'project_id': name, 'schema_version': 1, 'owner': 'example',
            'repo': name, 'run_id': 'run-001'}


def setup_history(root, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    runs = {name: _legacy_run(root, f'example/{name}', january=value)
            for name, value in (('history', 1), ('other', 5), ('a', 3), ('b', 4))}
    client, runtime, workspace = client_for(root)
    original = request(workspace)
    preview = {'workspace_id': workspace, 'baseline_id': 'synthetic-frozen', 'baseline_end': '2025-01',
               'runs': [{'project': selection(name), 'periods': ['2025-01']} for name in ('history', 'other')],
               'dimensions': {name: [{'metric': 'commit_count', 'reverse': False}]
                              for name in original['dimensions']}}
    return runs, client, runtime, workspace, preview


def prepared(client, workspace, preview):
    response = client.post(BASE + '/history-basis', json=preview, headers=headers())
    assert response.status_code == 200, response.text
    basis = response.json()['basis']
    body = request(workspace)
    body.update(start_period='2025-02', end_period='2025-02',
                baseline_id=basis['baseline_id'], baseline_end=basis['baseline_end'],
                baseline_source=basis['baseline_source'], dimensions=basis['dimensions'],
                baseline_history={'runs': preview['runs'], 'sha256': basis['historical_basis']['sha256']})
    return basis, body


def test_preview_auth_evidence_and_single_compare(tmp_path, monkeypatch):
    runs, client, _, workspace, preview = setup_history(tmp_path, monkeypatch)
    assert client.post(BASE + '/history-basis', json=preview).status_code in (401, 403)
    basis, body = prepared(client, workspace, preview)
    compact = basis['historical_basis']
    assert re.fullmatch(r'[0-9a-f]{64}', compact['sha256'])
    cli = build_history_basis(_history([_selection(runs[name], '2025-01') for name in ('history', 'other')]))
    assert basis['dimensions'] == cli['dimensions']
    assert compact['sha256'] == cli['sha256']
    assert compact['source_count'] == len(cli['sources']) == 2
    assert compact['sample_count'] == sum(len(source['periods']) for source in cli['sources'])
    assert compact['recorded_by_cutoff_count'] == sum(source['recorded_by_cutoff'] for source in cli['sources'])
    for field in ('commit_time_basis', 'release_time_basis', 'metric_evidence'):
        assert compact[field] == cli[field]
    single = client.post(BASE, json=body, headers=headers())
    assert single.status_code == 200, single.text
    assert single.json()['result']['historical_basis'] == compact
    compare = deepcopy(body)
    compare['projects'] = [compare.pop('project'), selection('b')]
    result = client.post(BASE + '/compare', json=compare, headers=headers())
    assert result.status_code == 200, result.text
    assert [item['result']['historical_basis'] for item in result.json()['projects']] == [compact, compact]
    manual = request(workspace)
    assert client.post(BASE, json=manual, headers=headers()).status_code == 200


def test_invalid_preview_and_changed_basis_are_rejected(tmp_path, monkeypatch):
    runs, client, runtime, workspace, preview = setup_history(tmp_path, monkeypatch)
    bad = deepcopy(preview)
    bad['workspace_id'] = 'workspace-' + 'a' * 64
    assert client.post(BASE + '/history-basis', json=bad, headers=headers()).status_code == 409
    for change in (lambda x: x['runs'][0]['periods'].append('2025-02'),
                   lambda x: x['runs'][0]['project'].update(repo='missing'),
                   lambda x: x['dimensions']['DA'][0].update(metric='not_a_metric')):
        bad = deepcopy(preview)
        change(bad)
        assert client.post(BASE + '/history-basis', json=bad, headers=headers()).status_code == 400
    _, body = prepared(client, workspace, preview)
    for change in (lambda x: x['baseline_history'].update(sha256='0' * 64),
                   lambda x: x['dimensions']['DA'][0].update(reference_max=999),
                   lambda x: x.update(baseline_id='changed')):
        bad = deepcopy(body)
        change(bad)
        response = client.post(BASE, json=bad, headers=headers())
        assert response.status_code == 409 and 'fixed historical basis changed' in response.text
    summary = runs['history'] / 'summary.json'
    original = summary.read_bytes()
    summary.write_bytes(original + b' ')
    changed = client.post(BASE, json=body, headers=headers())
    assert changed.status_code == 409 and 'fixed historical basis changed' in changed.text
    summary.write_bytes(original)
    runtime.workspace_root = tmp_path / 'elsewhere'
    assert client.post(BASE + '/history-basis', json=preview, headers=headers()).status_code == 503
    runtime.workspace_root = tmp_path
    (runs['history'] / 'summary.json').unlink()
    assert client.post(BASE, json=body, headers=headers()).status_code == 400


@pytest.mark.parametrize('compare', [False, True])
def test_history_snapshot_transfer_and_missing_source(tmp_path, monkeypatch, compare):
    source, target = tmp_path / 'source', tmp_path / 'target'
    target.mkdir()
    runs, src, _, src_id, preview = setup_history(source, monkeypatch)
    dst, _, dst_id = client_for(target)
    _, body = prepared(src, src_id, preview)
    if compare:
        body['projects'] = [body.pop('project'), selection('b')]
    saved_response = src.post(SNAPSHOTS + ('/compare' if compare else '/single'), json=body, headers=headers())
    assert saved_response.status_code == 200, saved_response.text
    saved = saved_response.json()
    assert saved['verification'] == 'verified'
    snapshot_id = saved['snapshot_id']
    loaded = src.get(SNAPSHOTS + '/' + snapshot_id, params={'workspace_id': src_id}, headers=headers())
    assert loaded.status_code == 200 and loaded.json()['response'] == saved['response']
    download = src.get(SNAPSHOTS + '/' + snapshot_id + '/file', params={'workspace_id': src_id}, headers=headers())
    assert download.status_code == 200
    # Restore scored runs first: history sources are independently required for import.
    restore(source, target, [runs['a']] + ([runs['b']] if compare else []))
    assert send(dst, dst_id, download.content).status_code == 409
    restore(source, target, [runs['history'], runs['other']])
    imported = send(dst, dst_id, download.content)
    assert imported.status_code == 200, imported.text
    assert imported.json()['verification'] == 'verified'
    opened = dst.get(SNAPSHOTS + '/' + snapshot_id, params={'workspace_id': dst_id}, headers=headers())
    assert opened.status_code == 200 and opened.json()['verification'] == 'verified'
    historical = target / runs['history'].relative_to(source) / 'summary.json'
    historical.write_bytes(historical.read_bytes() + b' ')
    changed = dst.get(SNAPSHOTS + '/' + snapshot_id, params={'workspace_id': dst_id}, headers=headers())
    assert changed.status_code == 200 and changed.json()['verification'] == 'source_changed_or_unavailable'
    assert changed.json()['response'] == imported.json()['response']
    historical.unlink()
    missing = dst.get(SNAPSHOTS + '/' + snapshot_id, params={'workspace_id': dst_id}, headers=headers())
    assert missing.status_code == 200 and missing.json()['verification'] == 'source_changed_or_unavailable'
