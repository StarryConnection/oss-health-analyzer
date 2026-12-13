"""Transfer fixed-trend snapshots between isolated synthetic workspaces."""
from copy import deepcopy
from hashlib import sha256
import json
import shutil

import pytest

from project_health.application.curated_backup import build_curated_backup
from project_health.application.curated_restore import CuratedRestoreService
from test_curated_backup import _make_v1_run
from test_proposal_batch_api import headers
from test_proposal_curated import add_source
from test_proposal_curated_trend import client_for, request

BASE = '/api/v1/control/proposal/fixed-trend/snapshots'


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def setup_transfer(tmp_path, monkeypatch, compare=False):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    source, target = tmp_path / 'source', tmp_path / 'target'
    target.mkdir()
    names = ('a', 'b') if compare else ('a',)
    for name in names:
        add_source(_make_v1_run(source, repo=f'example/{name}'))
    runs = [source / 'data' / 'curated' / f'example__{name}' / 'run-001' for name in names]
    src, _, src_id = client_for(source)
    dst, _, dst_id = client_for(target)
    body = request(src_id)
    if compare:
        first = body.pop('project')
        body['projects'] = [first, {**first, 'project_id': 'b', 'repo': 'b'}]
    saved_response = src.post(BASE + ('/compare' if compare else '/single'), json=body, headers=headers())
    assert saved_response.status_code == 200, saved_response.text
    saved = saved_response.json()
    downloaded = src.get(BASE + '/' + saved['snapshot_id'] + '/file', params={'workspace_id': src_id}, headers=headers())
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.headers['content-type'].startswith('application/json')
    assert f"project-health-trend-{saved['snapshot_id']}.json" in downloaded.headers['content-disposition']
    assert 'verification' not in downloaded.json()
    return source, target, runs, src, dst, src_id, dst_id, saved, downloaded.content


def send(client, workspace, payload, auth=True):
    return client.post(BASE + '/import', params={'workspace_id': workspace}, content=payload,
                       headers={**(headers() if auth else {}), 'content-type': 'application/json'})


def restore(source, target, runs):
    selections = [{'repo': f'example/{run.parent.name.split("__", 1)[1]}', 'source_run_id': run.name} for run in runs]
    archive = build_curated_backup(source, selections).archive
    service = CuratedRestoreService(target)
    try:
        preview = service.preview(archive)
        assert preview['can_restore'], preview
        assert service.commit(preview['preview_id'])['status'] == 'imported'
    finally:
        service.close()


@pytest.mark.parametrize('compare', [False, True])
def test_transfer_after_real_zip_restore_preserves_everything(tmp_path, monkeypatch, compare):
    source, target, runs, src, dst, src_id, dst_id, saved, payload = setup_transfer(tmp_path, monkeypatch, compare)
    source_before = files(source)
    restore(source, target, runs)
    curated_before = files(target / 'data' / 'curated')
    for run in runs:
        target_run = target / run.relative_to(source)
        for name in ('summary.json', 'metrics.jsonl', 'health.json', 'health-calibrated.json'):
            assert (target_run / name).read_bytes() == (run / name).read_bytes()
    result = send(dst, dst_id, payload)
    assert result.status_code == 200, result.text
    imported = result.json()
    assert imported.pop('import_status') == 'imported'
    expected = deepcopy(saved)
    expected['request']['workspace_id'] = dst_id
    expected['response']['workspace_id'] = dst_id
    content = {k: v for k, v in expected.items() if k not in ('sha256', 'verification')}
    expected['sha256'] = sha256(json.dumps(content, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    assert imported == expected
    path = target / 'data/reports/proposal_fixed_trend' / (saved['snapshot_id'] + '.json')
    first_bytes = path.read_bytes()
    again = send(dst, dst_id, payload)
    assert again.status_code == 200 and again.json()['import_status'] == 'unchanged', again.text
    assert path.read_bytes() == first_bytes
    loaded = dst.get(BASE + '/' + saved['snapshot_id'], params={'workspace_id': dst_id}, headers=headers())
    assert loaded.status_code == 200 and loaded.json() == imported
    assert files(source) == source_before
    assert files(target / 'data' / 'curated') == curated_before


def test_missing_changed_sources_and_unverifiable_download(tmp_path, monkeypatch):
    source, target, runs, src, dst, src_id, dst_id, saved, payload = setup_transfer(tmp_path, monkeypatch, True)
    missing = send(dst, dst_id, payload)
    assert missing.status_code == 409 and 'snapshot source is missing or different' in missing.text
    shutil.copytree(runs[0], target / runs[0].relative_to(source))
    before = files(target)
    partial = send(dst, dst_id, payload)
    assert partial.status_code == 409 and 'snapshot source is missing or different' in partial.text
    assert files(target) == before
    shutil.copytree(runs[1], target / runs[1].relative_to(source))
    summary = target / runs[1].relative_to(source) / 'summary.json'
    summary.write_bytes(summary.read_bytes() + b' ')
    before = files(target)
    changed = send(dst, dst_id, payload)
    assert changed.status_code == 409 and 'snapshot source is missing or different' in changed.text
    assert files(target) == before
    (runs[0] / 'summary.json').unlink()
    download = src.get(BASE + '/' + saved['snapshot_id'] + '/file', params={'workspace_id': src_id}, headers=headers())
    assert download.status_code == 200 and download.content == payload


def test_invalid_tampered_guards_and_conflicting_id(tmp_path, monkeypatch):
    source, target, runs, src, dst, src_id, dst_id, saved, payload = setup_transfer(tmp_path, monkeypatch)
    shutil.copytree(runs[0], target / runs[0].relative_to(source))
    assert dst.get(BASE, params={'workspace_id': dst_id}, headers=headers()).status_code == 200
    before = files(target)
    for invalid in (b'not json', b'{}', payload.replace(b'"sha256":"', b'"sha256":"f', 1)):
        assert send(dst, dst_id, invalid).status_code == 400
        assert files(target) == before
    assert send(dst, dst_id, b' ' * (16 * 1024 * 1024 + 1)).status_code == 413
    assert send(dst, dst_id, payload, auth=False).status_code in (401, 403)
    assert send(dst, 'workspace-' + 'a' * 64, payload).status_code == 409
    doc = json.loads(payload)
    doc['response']['result']['months'][0]['score'] = 100
    content = {k: v for k, v in doc.items() if k != 'sha256'}
    doc['sha256'] = sha256(json.dumps(content, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    forged = json.dumps(doc, ensure_ascii=False).encode()
    mismatch = send(dst, dst_id, forged)
    assert mismatch.status_code == 409 and 'snapshot source is missing or different' in mismatch.text
    assert files(target) == before
    assert send(dst, dst_id, payload).status_code == 200
    snapshot = target / 'data/reports/proposal_fixed_trend' / (saved['snapshot_id'] + '.json')
    existing = json.loads(snapshot.read_bytes())
    existing['created_at'] = '2020-01-01T00:00:00+00:00'
    content = {k: v for k, v in existing.items() if k != 'sha256'}
    existing['sha256'] = sha256(json.dumps(content, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    snapshot.write_text(json.dumps(existing), encoding='utf-8')
    before = files(target)
    conflict = send(dst, dst_id, payload)
    assert conflict.status_code == 409 and 'snapshot ID already exists with different content' in conflict.text
    assert files(target) == before


@pytest.mark.parametrize('compare', [False, True])
def test_unversioned_trends_replay_and_transfer_without_new_policy(tmp_path, monkeypatch, compare):
    from project_health.api import proposal_fixed_trend as api
    from project_health.application import proposal_trend_snapshots as snapshots

    source, target, runs, _, dst, _, dst_id, saved, _ = setup_transfer(tmp_path, monkeypatch, compare)
    body = saved['request']
    model = api.FixedTrendCompareRequest if compare else api.FixedTrendRequest
    evaluate = api._evaluate_compare_in_workspace if compare else api._evaluate_in_workspace
    previous = evaluate(model.model_validate(body), source, legacy_imputation=True)
    old_id = snapshots.save_snapshot(source, body, previous)
    old = snapshots.load_snapshot(source, old_id)
    restore(source, target, runs)
    response = send(dst, dst_id, json.dumps(old).encode())
    assert response.status_code == 200, response.text
    loaded = dst.get(BASE + '/' + old_id, params={'workspace_id': dst_id}, headers=headers()).json()
    assert loaded['verification'] == 'verified'
    assert loaded['response'] == {**previous, 'workspace_id': dst_id}
