import json
import base64
import os
import subprocess
import sys
from pathlib import Path

from project_health.analytics.metrics import calculate_metrics
from project_health.processing.normalizer import RESOURCE_FILES


def run_cli(cwd, *args):
    env = dict(os.environ)
    env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1] / 'src')
    return subprocess.run([sys.executable, '-m', 'project_health.storage.monthly_partitions_cli', *map(str, args)], cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8')


def make_source(tmp_path):
    source = tmp_path / 'run-001'
    source.mkdir()
    commit = {'schema_version': 1, 'resource': 'commit', 'repo': 'example/project', 'source_run_id': 'run-001', 'record_id': 'a', 'event_time': '2026-01-01T00:30:00+08:00', 'collected_at': '2026-02-01T00:00:00Z', 'actor_login': None, 'raw': {}, 'sha': 'a'}
    contributor = {'schema_version': 1, 'resource': 'contributor', 'repo': 'example/project', 'source_run_id': 'run-001', 'record_id': 'b', 'event_time': None, 'collected_at': '2026-02-01T00:00:00Z', 'actor_login': None, 'raw': {}, 'contributions': 2}
    payloads = {'commits': [commit], 'contributors': [contributor]}
    resources = {}
    for resource, filename in RESOURCE_FILES.items():
        values = payloads.get(resource, [])
        (source / filename).write_text(''.join(json.dumps(row) + '\n' for row in values), encoding='utf-8')
        resources[resource] = {'status': 'success', 'written': len(values)}
    (source / 'manifest.json').write_text(json.dumps({'schema_version': 1, 'status': 'success', 'repo': 'example/project', 'source_run_id': 'run-001', 'resources': resources}), encoding='utf-8')
    return source, commit, contributor


def test_processed_creation_read_and_repeat(tmp_path):
    source, commit, contributor = make_source(tmp_path)
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    target = tmp_path / 'projection'
    result = run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', target)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['status'] == 'success'
    index = json.loads((target / 'projection.json').read_text(encoding='utf-8'))
    assert 'manifest.json' in index['source_sha256']
    result = run_cli(tmp_path, 'read-month', '--projection', target, '--month', '2025-12', '--resource', 'commits')
    assert result.returncode == 0 and json.loads(result.stdout)['records'] == [commit]
    result = run_cli(tmp_path, 'read-snapshot', '--projection', target)
    assert result.returncode == 0 and json.loads(result.stdout)['records'] == [contributor]
    result = run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', target)
    assert result.returncode == 1 and 'already exists' in result.stderr
    assert before == {p.name: p.read_bytes() for p in source.iterdir()}


def test_raw_cli_preserves_unknown_source_bytes(tmp_path):
    source = tmp_path / 'raw-source'
    source.mkdir()
    original = b'{"created_at":"2026-01-02T00:00:00Z"}\r\n\n'
    manifest = b'{"resources":{"issues":{"written":1}}}\n'
    (source / 'manifest.json').write_bytes(manifest)
    (source / 'issues.jsonl').write_bytes(original)
    target = tmp_path / 'raw-projection'
    created = run_cli(tmp_path, 'create', '--kind', 'raw', '--source', source, '--destination', target)
    assert created.returncode == 0, created.stderr
    lines = run_cli(tmp_path, 'read-raw', '--projection', target, '--resource', 'issues', '--group', 'unassigned')
    assert lines.returncode == 0, lines.stderr
    result = json.loads(lines.stdout)
    assert result['coverage'] == 'unknown'
    assert b''.join(base64.b64decode(row['base64']) for row in result['records']) == original
    for resource, expected in [('issues', original), ('manifest', manifest)]:
        result = run_cli(tmp_path, 'reconstruct-raw', '--projection', target, '--resource', resource)
        assert result.returncode == 0, result.stderr
        assert base64.b64decode(json.loads(result.stdout)['bytes_base64']) == expected
    failed = run_cli(tmp_path, 'read-raw', '--projection', target, '--resource', 'issues', '--month', '../2026-01')
    assert failed.returncode == 1 and json.loads(failed.stderr)['status'] == 'failed'


def test_metrics_read_and_corruption(tmp_path):
    source, _, _ = make_source(tmp_path)
    metrics = calculate_metrics(source, tmp_path / 'curated')
    target = tmp_path / 'projection'
    assert run_cli(tmp_path, 'create', '--kind', 'metrics', '--source', metrics, '--destination', target).returncode == 0
    result = run_cli(tmp_path, 'read-month', '--projection', target, '--month', '2025-12', '--resource', 'metrics')
    assert result.returncode == 0 and json.loads(result.stdout)['records'][0]['period'] == '2025-12'
    path = target / 'months' / '2025-12' / 'metrics.jsonl'
    path.write_bytes(path.read_bytes() + b' ')
    result = run_cli(tmp_path, 'read-month', '--projection', target, '--month', '2025-12', '--resource', 'metrics')
    assert result.returncode == 1 and 'checksum' in result.stderr
    assert run_cli(tmp_path, 'read-snapshot', '--projection', target).returncode == 1


def test_invalid_inputs_and_incomplete_target(tmp_path):
    source, _, _ = make_source(tmp_path)
    bad = source / 'issues.jsonl'
    bad.write_text('{broken\n', encoding='utf-8')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['resources']['issues']['written'] = 1
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    target = tmp_path / 'incomplete'
    result = run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', target)
    assert result.returncode == 1 and target.is_dir() and not (target / 'projection.json').exists()
    result = run_cli(tmp_path, 'read-month', '--projection', target, '--month', '2026-01', '--resource', 'issues')
    assert result.returncode == 1 and 'projection.json' in result.stderr
    assert run_cli(tmp_path, 'create', '--kind', 'unknown', '--source', source, '--destination', tmp_path / 'unsupported').returncode == 2
    assert run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', source / 'nested').returncode == 1
    assert not (source / 'nested').exists()
    assert run_cli(tmp_path, 'read-month', '--projection', target, '--month', '../2026-01', '--resource', 'issues').returncode == 1


def test_rejects_incomplete_or_malformed_indexes(tmp_path):
    source, _, _ = make_source(tmp_path)
    target = tmp_path / 'projection'
    assert run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', target).returncode == 0
    index_path = target / 'projection.json'
    valid = json.loads(index_path.read_text(encoding='utf-8'))
    variants = [
        {'kind': 'processed', 'files': {}},
        dict(valid, version=True),
        dict(valid, version=2),
        dict(valid, source_metadata={}),
        dict(valid, source_sha256={}),
        dict(valid, source_sha256={name: 'z' * 64 for name in valid['source_sha256']}),
        dict(valid, files={'months/2025-12/commits.jsonl': {'rows': True, 'sha256': '0' * 64}}),
        dict(valid, files={'../outside': {'rows': 1, 'sha256': '0' * 64}}),
    ]
    for index in variants:
        index_path.write_text(json.dumps(index), encoding='utf-8')
        for args in [('read-month', '--month', '2025-11', '--resource', 'commits'), ('read-snapshot',)]:
            result = run_cli(tmp_path, args[0], '--projection', target, *args[1:])
            assert result.returncode == 1
            assert json.loads(result.stderr)['status'] == 'failed'
    index_path.write_text(json.dumps(valid), encoding='utf-8')
    assert run_cli(tmp_path, 'read-snapshot', '--projection', target).returncode == 0


def test_deep_json_returns_json_error_without_traceback(tmp_path):
    source, _, _ = make_source(tmp_path)
    (source / 'issues.jsonl').write_text('{"resource":"issue","event_time":"2026-01-01T00:00:00Z","nested":' + '[' * 10000 + '0' + ']' * 10000 + '}\n', encoding='utf-8')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['resources']['issues']['written'] = 1
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    target = tmp_path / 'projection'
    result = run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', target)
    assert result.returncode == 1 and json.loads(result.stderr)['status'] == 'failed'
    assert 'Traceback' not in result.stderr
    assert target.is_dir() and not (target / 'projection.json').exists()
    (target / 'projection.json').write_text('[' * 10000 + '0' + ']' * 10000, encoding='utf-8')
    result = run_cli(tmp_path, 'read-snapshot', '--projection', target)
    assert result.returncode == 1 and json.loads(result.stderr)['status'] == 'failed'
    assert 'Traceback' not in result.stderr



def test_index_counts_match_source_and_empty_runs(tmp_path):
    source, _, _ = make_source(tmp_path)
    target = tmp_path / 'processed'
    assert run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', target).returncode == 0
    index_path = target / 'projection.json'
    index = json.loads(index_path.read_text(encoding='utf-8'))
    for relative in index['files']:
        (target / relative).unlink()
    index['files'] = {}
    index_path.write_text(json.dumps(index), encoding='utf-8')
    for command in [('read-snapshot',), ('read-month', '--month', '2027-01', '--resource', 'issues')]:
        result = run_cli(tmp_path, command[0], '--projection', target, *command[1:])
        assert result.returncode == 1 and 'row count' in result.stderr
    curated = calculate_metrics(source, tmp_path / 'curated')
    metrics_target = tmp_path / 'metrics'
    assert run_cli(tmp_path, 'create', '--kind', 'metrics', '--source', curated, '--destination', metrics_target).returncode == 0
    index_path = metrics_target / 'projection.json'
    index = json.loads(index_path.read_text(encoding='utf-8'))
    for relative in index['files']:
        (metrics_target / relative).unlink()
    index['files'] = {}
    index_path.write_text(json.dumps(index), encoding='utf-8')
    result = run_cli(tmp_path, 'read-month', '--projection', metrics_target, '--month', '2027-01', '--resource', 'metrics')
    assert result.returncode == 1 and 'row count' in result.stderr
    for filename in RESOURCE_FILES.values():
        (source / filename).write_text('', encoding='utf-8')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for stats in manifest['resources'].values():
        stats['written'] = 0
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    empty = tmp_path / 'empty'
    assert run_cli(tmp_path, 'create', '--kind', 'processed', '--source', source, '--destination', empty).returncode == 0
    result = run_cli(tmp_path, 'read-month', '--projection', empty, '--month', '2027-01', '--resource', 'issues')
    assert result.returncode == 0 and json.loads(result.stdout)['records'] == []


def test_huge_numeric_summary_returns_json_error(tmp_path):
    source, _, _ = make_source(tmp_path)
    curated = calculate_metrics(source, tmp_path / 'curated')
    summary_path = curated / 'summary.json'
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    summary['totals']['pr_merge_rate'] = 10 ** 400
    summary_path.write_text(json.dumps(summary), encoding='utf-8')
    result = run_cli(tmp_path, 'create', '--kind', 'metrics', '--source', curated, '--destination', tmp_path / 'bad')
    assert result.returncode == 1 and json.loads(result.stderr)['status'] == 'failed'
    assert 'Traceback' not in result.stderr
    assert not (tmp_path / 'bad' / 'projection.json').exists()
