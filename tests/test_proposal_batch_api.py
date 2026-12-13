import hashlib
import json
import os

from fastapi import FastAPI
from fastapi.testclient import TestClient

from project_health.api.context import ProjectRootMiddleware
from project_health.api.control import ControlRuntime, create_control_router
from project_health.application import AnalysisPaths, JobStore
from test_control_api import FakeRunner, SESSION_TOKEN, BASE_URL, ORIGIN
from test_curated_backup import _make_v1_run, _make_v2_run
from test_proposal_curated import add_source, selections


def setup_client(root):
    store = JobStore(root / 'data' / 'runtime' / 'jobs')
    runner = FakeRunner(store, AnalysisPaths(curated_root=root / 'data' / 'curated'))
    runtime = ControlRuntime(runner=runner, session_token=SESSION_TOKEN,
                             allowed_hosts=frozenset({'127.0.0.1:8765'}),
                             allowed_origins=frozenset({ORIGIN}), workspace_root=root)
    parent = create_control_router(runtime)
    app = FastAPI()
    app.add_middleware(ProjectRootMiddleware, project_root=root)
    app.include_router(parent)
    workspace_id = 'workspace-' + hashlib.sha256(('v1\n' + os.path.normcase(str(root.resolve())) + '\nfiles').encode()).hexdigest()
    return TestClient(app, base_url=BASE_URL), runtime, workspace_id


def request_body(workspace_id):
    return {'workspace_id': workspace_id, 'batch_id': 'synthetic', 'period': '2025-01',
            'allow_imputed': False, 'dimensions': selections(),
            'projects': [{'project_id': 'a', 'schema_version': 1, 'owner': 'example', 'repo': 'a', 'run_id': 'run-001'},
                         {'project_id': 'b', 'schema_version': 1, 'owner': 'example', 'repo': 'b', 'run_id': 'run-001'}]}


def headers():
    return {'X-Project-Health-Session': SESSION_TOKEN, 'Origin': ORIGIN}


def test_guarded_batch_with_workspace_identity_preserves_sources(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    a = _make_v1_run(tmp_path, repo='example/a')
    b = _make_v1_run(tmp_path, repo='example/b')
    add_source(a)
    add_source(b)
    before = {p: p.read_bytes() for run in (a, b) for p in run.iterdir() if p.is_file()}
    client, _, workspace_id = setup_client(tmp_path)
    body = request_body(workspace_id)
    response = client.post('/api/v1/control/proposal/batch', json=body, headers=headers())
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['experimental'] is True and payload['workspace_id'] == workspace_id
    assert payload['result']['sources']['a']['period_coverage']['status'] == 'full'
    assert payload['result']['projects']['a']['score'] is None
    assert before == {p: p.read_bytes() for p in before}
    assert str(tmp_path) not in response.text
    assert client.post('/api/v1/control/proposal/batch', json=body).status_code in (401, 403)
    assert client.post('/api/v1/control/proposal/batch', json=body, headers={'X-Project-Health-Session': SESSION_TOKEN}).status_code == 403
    body['workspace_id'] = 'workspace-' + 'a' * 64
    assert client.post('/api/v1/control/proposal/batch', json=body, headers=headers()).status_code == 409


def test_rejects_path_unknown_fields_and_missing_policy_without_echo(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    client, runtime, workspace_id = setup_client(tmp_path)
    body = request_body(workspace_id)
    del body['allow_imputed']
    response = client.post('/api/v1/control/proposal/batch', json=body, headers=headers())
    assert response.status_code == 400
    body = request_body(workspace_id)
    body['projects'][0]['repo'] = '../SECRET_PATH'
    response = client.post('/api/v1/control/proposal/batch', json=body, headers=headers())
    assert response.status_code == 400 and 'SECRET_PATH' not in response.text
    body['projects'][0]['path'] = 'SECRET_PATH'
    response = client.post('/api/v1/control/proposal/batch', json=body, headers=headers())
    assert response.status_code == 400 and 'SECRET_PATH' not in response.text
    runtime._stopping = True
    assert client.post('/api/v1/control/proposal/batch', json=request_body(workspace_id), headers=headers()).status_code == 409


def test_schema2_and_schema1_slug_collision_protection(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    a = _make_v1_run(tmp_path, repo='a__b/c')
    add_source(a)
    run, identity = _make_v2_run(tmp_path, platform='gitee', instance_url='https://gitee.com', remote_id=123)
    client, _, workspace_id = setup_client(tmp_path)
    body = request_body(workspace_id)
    body['projects'] = [{'project_id': 'a', 'schema_version': 1, 'owner': 'a__b', 'repo': 'c', 'run_id': 'run-001'},
                        {'project_id': 'b', 'schema_version': 2, 'repository_id': identity['repository_id'], 'run_id': run.name}]
    response = client.post('/api/v1/control/proposal/batch', json=body, headers=headers())
    assert response.status_code == 200, response.text
    body['projects'][0].update(owner='a', repo='b__c')
    assert client.post('/api/v1/control/proposal/batch', json=body, headers=headers()).status_code == 400


def test_backend_size_and_bound_root_are_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    client, runtime, workspace_id = setup_client(tmp_path)
    body = request_body(workspace_id)
    response = client.post('/api/v1/control/proposal/batch', content=b' ' * (512 * 1024 + 1), headers=headers())
    assert response.status_code == 413
    monkeypatch.setenv('API_DATA_BACKEND', 'mysql')
    assert client.post('/api/v1/control/proposal/batch', json=body, headers=headers()).status_code == 501
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    runtime.workspace_root = tmp_path / 'other'
    assert client.post('/api/v1/control/proposal/batch', json=body, headers=headers()).status_code == 503


def test_rejects_unknown_and_duplicate_fields_without_leaking_body(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    client, _, _ = setup_client(tmp_path)
    response = client.post('/api/v1/control/proposal/batch', content=b'{"secret":"TOKEN_VALUE","secret":2}', headers=headers())
    assert response.status_code == 400
    assert 'TOKEN_VALUE' not in response.text


def test_batch_snapshots_are_monthly_and_repeatable(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    for repo in ('example/a', 'example/b'):
        add_source(_make_v1_run(tmp_path, repo=repo))
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace)
    route = '/api/v1/control/proposal/batch'
    snapshots = route + '/snapshots'
    month = snapshots + '/2025-01'
    params = {'workspace_id': workspace}
    reports = tmp_path / 'data/reports/proposal_batches'
    evaluation = client.post(route, json=body, headers=headers()).json()
    assert not reports.exists()
    save_request = {'evaluation': body, 'evaluation_sha256': evaluation['evaluation_sha256']}
    assert client.post(snapshots, json=save_request).status_code in (401, 403)
    response = client.post(snapshots, json=save_request, headers=headers())
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved['status'] == 'saved' and saved['verification'] == 'verified'
    assert saved['request'] == body
    assert saved['response']['result'] == evaluation['result']
    snapshot_id = saved['snapshot_id']
    snapshot = reports / '2025-01' / (snapshot_id + '.json')
    before = snapshot.read_bytes()
    saved_again = client.post(snapshots, json=save_request, headers=headers()).json()
    assert saved_again == {**saved, 'status': 'unchanged'}
    assert snapshot.read_bytes() == before

    second = {**body, 'batch_id': 'another batch'}
    second_evaluation = client.post(route, json=second, headers=headers()).json()
    second_save = {'evaluation': second, 'evaluation_sha256': second_evaluation['evaluation_sha256']}
    assert client.post(snapshots, json=second_save, headers=headers()).json()['snapshot_id'] != snapshot_id
    listing = client.get(month, params=params, headers=headers()).json()
    assert {(item['period'], item['batch_id']) for item in listing['items']} == {
        ('2025-01', 'synthetic'), ('2025-01', 'another batch'),
    }
    assert client.get(snapshots + '/2025-02', params=params, headers=headers()).json()['items'] == []
    assert client.get(snapshots + '/2025-02/' + snapshot_id, params=params, headers=headers()).status_code == 404
    assert client.get(snapshots + '/2025-13', params=params, headers=headers()).status_code == 404
    assert client.get(month, params=params).status_code in (401, 403)
    assert client.get(month, params={'workspace_id': 'workspace-' + 'f' * 64}, headers=headers()).status_code == 409
    loaded = client.get(month + '/' + snapshot_id, params=params, headers=headers()).json()
    assert loaded == {key: value for key, value in saved.items() if key != 'status'}


def test_batch_save_rechecks_sources_and_read_preserves_frozen_result(tmp_path, monkeypatch):
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    a = _make_v1_run(tmp_path, repo='example/a')
    add_source(a)
    add_source(_make_v1_run(tmp_path, repo='example/b'))
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace)
    route = '/api/v1/control/proposal/batch'
    snapshots = route + '/snapshots'
    summary = a / 'summary.json'
    clean = summary.read_bytes()
    evaluated = client.post(route, json=body, headers=headers()).json()
    save_request = {'evaluation': body, 'evaluation_sha256': evaluated['evaluation_sha256']}
    summary.write_bytes(clean + b' ')
    assert client.post(snapshots, json=save_request, headers=headers()).status_code == 409
    summary.unlink()
    assert client.post(snapshots, json=save_request, headers=headers()).status_code == 409
    assert not (tmp_path / 'data/reports/proposal_batches').exists()
    summary.write_bytes(clean)
    saved = client.post(snapshots, json=save_request, headers=headers()).json()
    snapshot_id = saved['snapshot_id']
    snapshot = tmp_path / 'data/reports/proposal_batches/2025-01' / (snapshot_id + '.json')
    load_path = snapshots + '/2025-01/' + snapshot_id
    params = {'workspace_id': workspace}
    initial = snapshot.read_bytes()
    summary.write_bytes(clean + b' ')
    data = client.get(load_path, params=params, headers=headers()).json()
    assert data['verification'] == 'source_changed_or_unavailable'
    assert data['response'] == saved['response'] and snapshot.read_bytes() == initial

    summary.write_bytes(clean)
    invalid = json.loads(initial)
    invalid['response']['result']['projects']['a']['score'] = 90
    snapshot.write_text(json.dumps(invalid), encoding='utf-8')
    changed = snapshot.read_bytes()
    assert client.get(load_path, params=params, headers=headers()).status_code == 404
    assert client.post(snapshots, json=save_request, headers=headers()).status_code == 409
    assert snapshot.read_bytes() == changed


def test_batch_saved_during_external_source_change_is_marked_unverified(tmp_path, monkeypatch):
    from project_health.application import proposal_trend_snapshots as storage

    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    a = _make_v1_run(tmp_path, repo='example/a')
    add_source(a)
    add_source(_make_v1_run(tmp_path, repo='example/b'))
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace)
    route = '/api/v1/control/proposal/batch'
    evaluated = client.post(route, json=body, headers=headers()).json()
    original = storage.save_batch_snapshot

    def save_then_change(*args):
        saved = original(*args)
        summary = a / 'summary.json'
        summary.write_bytes(summary.read_bytes() + b' ')
        return saved

    monkeypatch.setattr(storage, 'save_batch_snapshot', save_then_change)
    response = client.post(route + '/snapshots', json={
        'evaluation': body, 'evaluation_sha256': evaluated['evaluation_sha256'],
    }, headers=headers())
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved['verification'] == 'source_changed_or_unavailable'
    assert saved['response']['result'] == evaluated['result']


def test_batch_database_failure_keeps_local_save_and_retry(tmp_path, monkeypatch):
    from project_health.storage import mysql_proposal_batches as database
    from project_health.storage.mysql_store import MySQLStoreError

    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    for repo in ('example/a', 'example/b'):
        add_source(_make_v1_run(tmp_path, repo=repo))
    client, _, workspace = setup_client(tmp_path)
    config = tmp_path / 'data/runtime/monthly-mysql.env'
    config.write_text(
        'MYSQL_HOST=127.0.0.1\nMYSQL_PORT=3307\nMYSQL_DATABASE=lab\n'
        'MYSQL_USER=writer\nMYSQL_PASSWORD=synthetic-writer\n',
        encoding='utf-8',
    )
    attempts = []

    def save(doc, *, settings):
        assert settings['MYSQL_PASSWORD'] == 'synthetic-writer'
        attempts.append(doc)
        if len(attempts) == 1:
            raise MySQLStoreError('connection unavailable')
        return doc, 'saved'

    def unexpected_read(*args, **kwargs):
        raise AssertionError('queries require explicitly configured reader settings')

    monkeypatch.setattr(database, 'save_snapshot', save)
    monkeypatch.setattr(database, 'get_snapshot', unexpected_read)
    monkeypatch.setattr(database, 'list_snapshots', unexpected_read)
    route = '/api/v1/control/proposal/batch'
    body = request_body(workspace)
    evaluated = client.post(route, json=body, headers=headers()).json()
    request = {'evaluation': body, 'evaluation_sha256': evaluated['evaluation_sha256']}
    month = route + '/snapshots/2025-01'
    params = {'workspace_id': workspace}

    first = client.post(route + '/snapshots', json=request, headers=headers()).json()
    assert first['status'] == 'saved'
    assert first['mysql_status'] == 'unavailable'
    listing = client.get(month, params=params, headers=headers()).json()
    assert listing['mysql_status'] == 'reader_unconfigured'
    assert listing['items'][0]['snapshot_id'] == first['snapshot_id']
    reopened = client.get(month + '/' + first['snapshot_id'], params=params, headers=headers()).json()
    assert reopened['response'] == first['response']
    assert reopened['mysql_status'] == 'reader_unconfigured'

    second = client.post(route + '/snapshots', json=request, headers=headers()).json()
    assert second['status'] == 'unchanged'
    assert second['mysql_status'] == 'saved'
    assert attempts[0] == attempts[1]


def test_unversioned_batch_snapshot_is_replayed_without_rewriting(tmp_path, monkeypatch):
    from project_health.api import proposal_batch
    from project_health.application import proposal_trend_snapshots

    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    for repo in ('example/a', 'example/b'):
        add_source(_make_v1_run(tmp_path, repo=repo))
    client, _, workspace = setup_client(tmp_path)
    body = request_body(workspace)
    model = proposal_batch.ProposalBatchRequest.model_validate(body)
    previous = proposal_batch._evaluate_in_workspace(model, tmp_path, legacy_imputation=True)
    saved, _ = proposal_trend_snapshots.save_batch_snapshot(tmp_path, body, previous)
    route = '/api/v1/control/proposal/batch/snapshots/2025-01/' + saved['snapshot_id']
    response = client.get(route, params={'workspace_id': workspace}, headers=headers())
    assert response.status_code == 200
    assert response.json()['verification'] == 'verified'
    assert response.json()['response'] == previous
    assert 'imputation_policy' not in previous['result']
