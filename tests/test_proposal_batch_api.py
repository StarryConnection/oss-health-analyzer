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
