import json
import os
import subprocess
from pathlib import Path
import pytest
from project_health.analytics.metrics import calculate_metrics
from project_health.storage import monthly_partitions
from project_health.processing.normalizer import RESOURCE_FILES
from project_health.storage.monthly_partitions import PartitionError, create_monthly_projection, read_contributor_snapshot, read_month


def rows(path, values):
    path.write_text(''.join(json.dumps(v) + '\n' for v in values), encoding='utf-8')
    manifest_path = path.parent / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        for resource, name in RESOURCE_FILES.items():
            if name == path.name:
                manifest['resources'][resource] = {'status': 'success', 'written': len(values)}
                manifest_path.write_text(json.dumps(manifest), encoding='utf-8')


def source_run(root):
    root.mkdir()
    (root / 'manifest.json').write_text(json.dumps({'status': 'success', 'resources': {}}), encoding='utf-8')
    for name in RESOURCE_FILES.values():
        rows(root / name, [])
    return root


def test_utc_partition_and_snapshot(tmp_path):
    source = source_run(tmp_path / 'source')
    commit = {
        'resource': 'commit', 'event_time': '2026-03-01T00:30:00+08:00',
        'raw': {'message': '第一行\u2028第二行\u0085第三行'},
    }
    snapshot = {'resource': 'contributor', 'event_time': None, 'collected_at': '2026-03-01T00:00:00Z'}
    rows(source / 'commits.jsonl', [commit])
    rows(source / 'contributors.jsonl', [snapshot])
    output = create_monthly_projection(source, tmp_path / 'projection', kind='processed')
    assert read_month(output, '2026-02', 'commits') == [commit]
    assert read_month(output, '2026-03', 'commits') == []
    assert read_contributor_snapshot(output) == [snapshot]
    index = json.loads((output / 'projection.json').read_text(encoding='utf-8'))['files']
    assert index['months/2026-02/commits.jsonl']['rows'] == 1
    assert index['snapshots/contributors.jsonl']['rows'] == 1
    with pytest.raises(PartitionError):
        read_month(output, '../2026-02', 'commits')


def test_failure_keeps_staging_preserves_source_and_allows_retry(tmp_path):
    source = source_run(tmp_path / 'source')
    rows(source / 'issues.jsonl', [{'resource': 'issue', 'event_time': None}])
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    output = tmp_path / 'output'
    with pytest.raises(PartitionError):
        create_monthly_projection(source, output, kind='processed')
    assert not output.exists()
    staging = list(tmp_path.glob('.monthly-projection-*'))
    assert len(staging) == 1 and not (staging[0] / 'projection.json').exists()
    assert before == {p.name: p.read_bytes() for p in source.iterdir()}
    with pytest.raises(PartitionError):
        create_monthly_projection(source, source / 'nested', kind='processed')
    rows(source / 'issues.jsonl', [])
    create_monthly_projection(source, output, kind='processed')
    (output / 'keep').write_text('safe')
    with pytest.raises(PartitionError):
        create_monthly_projection(source, output, kind='processed')
    assert (output / 'keep').read_text() == 'safe'


def test_metrics_period_validation(tmp_path, monkeypatch):
    processed = source_run(tmp_path / 'run-001')
    manifest_path = processed / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest.update({'repo': 'example/project', 'source_run_id': 'run-001', 'schema_version': 1})
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    record = {'schema_version': 1, 'resource': 'commit', 'repo': 'example/project', 'source_run_id': 'run-001', 'record_id': 'a', 'event_time': '2026-01-02T00:00:00Z', 'collected_at': '2026-02-01T00:00:00Z', 'actor_login': None, 'raw': {}, 'sha': 'a'}
    rows(processed / 'commits.jsonl', [record])
    source = calculate_metrics(processed, tmp_path / 'curated')
    metric = json.loads((source / 'metrics.jsonl').read_text(encoding='utf-8'))
    output = create_monthly_projection(source, tmp_path / 'metrics', kind='metrics')
    assert read_month(output, '2026-01', 'metrics') == [metric]
    original_records = monthly_partitions._records
    def mutate_before_read(path, digest, **kwargs):
        changed = dict(metric, commit_count=metric['commit_count'] + 1)
        rows(path, [changed])
        yield from original_records(path, digest, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(monthly_partitions, '_records', mutate_before_read)
        with pytest.raises(PartitionError, match='source file changed'):
            create_monthly_projection(source, tmp_path / 'changed-metrics', kind='metrics')
    assert not (tmp_path / 'changed-metrics' / 'projection.json').exists()
    metric_path = source / 'metrics.jsonl'
    rows(metric_path, [metric])
    metric_path.write_bytes(metric_path.read_bytes() + b'\n')
    with pytest.raises(PartitionError, match='blank metric row'):
        create_monthly_projection(source, tmp_path / 'blank-metrics', kind='metrics')
    assert not (tmp_path / 'blank-metrics' / 'projection.json').exists()
    rows(source / 'metrics.jsonl', [metric])
    for field, value in [('period_start', '2026-01-02T00:00:00Z'), ('period_end', '2026-03-01T00:00:00Z')]:
        bad = dict(metric, **{field: value})
        rows(source / 'metrics.jsonl', [bad])
        bad_output = tmp_path / ('bad-' + field)
        with pytest.raises(PartitionError, match='invalid projected metric row'):
            create_monthly_projection(source, bad_output, kind='metrics')
        assert not bad_output.exists()
    rows(source / 'metrics.jsonl', [metric])
    (source / 'summary.json').write_text('{}', encoding='utf-8')
    with pytest.raises(PartitionError, match='invalid curated'):
        create_monthly_projection(source, tmp_path / 'bad-summary', kind='metrics')


def test_reparse_ancestors_and_partition_read_are_rejected(tmp_path):
    if os.name != 'nt':
        pytest.skip('Windows junction test')
    source = source_run(tmp_path / 'source')
    target = tmp_path / 'target'
    target.mkdir()
    link = tmp_path / 'junction'
    result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True)
    if result.returncode:
        pytest.skip('Windows junction creation unavailable')
    with pytest.raises(PartitionError, match='reparse'):
        create_monthly_projection(source, link / 'projection', kind='processed')
    with pytest.raises(PartitionError, match='reparse'):
        create_monthly_projection(link / 'source', tmp_path / 'out', kind='processed')
    output = create_monthly_projection(source, tmp_path / 'safe', kind='processed')
    result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(output / 'months'), str(target)], capture_output=True)
    if result.returncode:
        pytest.skip('Windows junction creation unavailable')
    with pytest.raises(PartitionError, match='reparse'):
        read_month(output, '2026-01', 'commits')
    assert list(target.iterdir()) == []


def test_partition_integrity_and_unregistered_file(tmp_path):
    source = source_run(tmp_path / 'source')
    record = {'resource': 'commit', 'event_time': '2026-01-01T00:00:00Z'}
    rows(source / 'commits.jsonl', [record])
    output = create_monthly_projection(source, tmp_path / 'projection', kind='processed')
    partition = output / 'months' / '2026-01' / 'commits.jsonl'
    original = partition.read_bytes()
    partition.write_bytes(original + b' ')  # Still valid JSONL, but altered.
    with pytest.raises(PartitionError, match='checksum'):
        read_month(output, '2026-01', 'commits')
    partition.write_bytes(original)
    index_path = output / 'projection.json'
    index = json.loads(index_path.read_text(encoding='utf-8'))
    index['files']['months/2026-01/commits.jsonl']['rows'] = 2
    index_path.write_text(json.dumps(index), encoding='utf-8')
    with pytest.raises(PartitionError, match='row count'):
        read_month(output, '2026-01', 'commits')
    index['files']['months/2026-01/commits.jsonl']['rows'] = 1
    index_path.write_text(json.dumps(index), encoding='utf-8')
    partition.unlink()
    with pytest.raises(PartitionError, match='missing'):
        read_month(output, '2026-01', 'commits')
    inserted = output / 'months' / '2026-01' / 'issues.jsonl'
    rows(inserted, [{'resource': 'issue'}])
    with pytest.raises(PartitionError, match='undeclared'):
        read_month(output, '2026-01', 'issues')
    assert read_month(output, '2026-02', 'issues') == []


def test_many_rows_reuse_handle_and_close_on_error(tmp_path, monkeypatch):
    source = source_run(tmp_path / 'source')
    record = {'resource': 'commit', 'event_time': '2026-01-02T00:00:00Z'}
    rows(source / 'commits.jsonl', [record] * 5000)
    opened = []
    original_open = Path.open

    def track_open(path, *args, **kwargs):
        handle = original_open(path, *args, **kwargs)
        if args and args[0] == 'x' and path.suffix == '.jsonl':
            opened.append(handle)
        return handle

    monkeypatch.setattr(Path, 'open', track_open)
    output = create_monthly_projection(source, tmp_path / 'complete', kind='processed')
    assert len(opened) == 1 and opened[0].closed
    assert len(read_month(output, '2026-01', 'commits')) == 5000
    rows(source / 'commits.jsonl', [record] * 20 + [{'resource': 'commit', 'event_time': None}])
    with pytest.raises(PartitionError):
        create_monthly_projection(source, tmp_path / 'incomplete', kind='processed')
    assert len(opened) == 2 and all(handle.closed for handle in opened)
    assert not (tmp_path / 'incomplete' / 'projection.json').exists()


def test_processed_manifest_counts_and_status(tmp_path):
    source = source_run(tmp_path / 'source')
    record = {'resource': 'commit', 'event_time': '2026-01-02T00:00:00Z'}
    rows(source / 'commits.jsonl', [record])
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['resources']['commits']['written'] = 2
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(PartitionError, match='count mismatch'):
        create_monthly_projection(source, tmp_path / 'truncated', kind='processed')
    assert not (tmp_path / 'truncated' / 'projection.json').exists()
    manifest['resources']['commits']['status'] = 'failed'
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(PartitionError, match='invalid processed resource'):
        create_monthly_projection(source, tmp_path / 'failed', kind='processed')


def test_many_months_bound_handles_and_reopen(tmp_path, monkeypatch):
    source = source_run(tmp_path / 'source')
    records = [{'resource': 'commit', 'event_time': f'{year}-{month:02d}-01T00:00:00Z'} for year in range(2020, 2024) for month in range(1, 13)]
    rows(source / 'commits.jsonl', records + records[:1])
    opened = []
    original_open = Path.open
    def track_open(path, *args, **kwargs):
        if args and args[0] in ('x', 'a') and path.suffix == '.jsonl':
            assert sum(not handle.closed for handle in opened) < 32
            handle = original_open(path, *args, **kwargs)
            opened.append(handle)
            return handle
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', track_open)
    output = create_monthly_projection(source, tmp_path / 'projection', kind='processed')
    assert len(read_month(output, '2020-01', 'commits')) == 2
    assert all(handle.closed for handle in opened)


def test_processed_change_during_projection_is_rejected(tmp_path, monkeypatch):
    source = source_run(tmp_path / 'source')
    record = {'resource': 'commit', 'event_time': '2026-01-02T00:00:00Z'}
    rows(source / 'commits.jsonl', [record])
    original_records = monthly_partitions._records
    def mutate_before_read(path, digest, **kwargs):
        if path.name == 'commits.jsonl':
            rows(path, [dict(record, extra='changed')])
        yield from original_records(path, digest, **kwargs)
    monkeypatch.setattr(monthly_partitions, '_records', mutate_before_read)
    output = tmp_path / 'incomplete'
    with pytest.raises(PartitionError, match='source file changed'):
        create_monthly_projection(source, output, kind='processed')
    assert not output.exists()


def test_strict_processed_binding_and_publication_race(tmp_path, monkeypatch):
    source = source_run(tmp_path / 'source')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest.update(schema_version=1, repo='example/project', source_run_id='run-001')
    manifest_path.write_text(json.dumps(manifest))
    record = {'schema_version': 1, 'resource': 'commit', 'repo': 'example/project', 'source_run_id': 'run-001', 'event_time': '2026-01-01T00:00:00Z'}
    rows(source / 'commits.jsonl', [record])
    kwargs = dict(kind='processed', expected_repo='example/project', expected_run_id='run-001')
    for field, value in [('repo', 'other/project'), ('source_run_id', 'other'), ('schema_version', 2)]:
        rows(source / 'commits.jsonl', [dict(record, **{field: value})])
        with pytest.raises(PartitionError, match='row (identity|schema)'):
            create_monthly_projection(source, tmp_path / 'output', **kwargs)
        assert not (tmp_path / 'output').exists()
    rows(source / 'commits.jsonl', [record])
    with pytest.raises(PartitionError, match='source identity'):
        create_monthly_projection(source, tmp_path / 'output', **dict(kwargs, expected_repo='other/project'))
    original = monthly_partitions._publish_directory_without_replace
    def race(staging, destination):
        destination.mkdir()
        (destination / 'keep').write_text('existing')
        original(staging, destination)
    monkeypatch.setattr(monthly_partitions, '_publish_directory_without_replace', race)
    with pytest.raises(PartitionError, match='already exists'):
        create_monthly_projection(source, tmp_path / 'output', **kwargs)
    assert (tmp_path / 'output' / 'keep').read_text() == 'existing'
    assert any((stage / 'projection.json').exists() for stage in tmp_path.glob('.monthly-projection-*'))


def test_v2_processed_identity_binding(tmp_path):
    from project_health.platforms import repository_identity
    identity = repository_identity('gitlab', 'https://gitlab.com', '123', 'example/project', 'public')
    source = source_run(tmp_path / 'source')
    manifest_path = source / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest.update(schema_version=2, repo=identity['path'], source_run_id='run-001', repository_identity=identity)
    manifest_path.write_text(json.dumps(manifest))
    record = {'schema_version': 2, 'resource': 'commit', 'repo': identity['path'], 'source_run_id': 'run-001', 'event_time': '2026-01-01T00:00:00Z'}
    rows(source / 'commits.jsonl', [record])
    kwargs = dict(kind='processed', expected_repo=identity['path'], expected_run_id='run-001', expected_repository_identity=identity)
    other = repository_identity('gitlab', 'https://gitlab.com', '124', 'example/project', 'public')
    with pytest.raises(PartitionError, match='identity'):
        create_monthly_projection(source, tmp_path / 'out', **dict(kwargs, expected_repository_identity=other))
    out = create_monthly_projection(source, tmp_path / 'out', **kwargs)
    assert read_month(out, '2026-01', 'commits') == [record]


def test_page_resumed_v2_processed_and_metrics_projections(tmp_path):
    from test_page_resumed_v2_pipeline import _real_resumed_run
    from project_health.processing.normalizer import process_run
    raw = _real_resumed_run(tmp_path)
    processed = process_run(raw, tmp_path / 'processed')
    curated_run = calculate_metrics(processed, tmp_path / 'curated')
    metadata = json.loads((processed / 'manifest.json').read_text(encoding='utf-8'))
    kwargs = dict(expected_repo=metadata['repo'], expected_run_id=metadata['source_run_id'], expected_repository_identity=metadata['repository_identity'])
    proc_out = create_monthly_projection(processed, tmp_path / 'processed-view', kind='processed', **kwargs)
    metric_out = create_monthly_projection(curated_run, tmp_path / 'metrics-view', kind='metrics', **kwargs)
    summary = json.loads((curated_run / 'summary.json').read_text(encoding='utf-8'))
    assert summary['source']['resources']['commits']['collection']['status'] == 'incomplete'
    assert read_month(proc_out, '2024-01', 'commits')
    assert read_month(metric_out, '2024-01', 'metrics')[0]['commit_count'] is None
    with pytest.raises(PartitionError, match='source identity'):
        create_monthly_projection(curated_run, tmp_path / 'wrong-run', kind='metrics', **dict(kwargs, expected_run_id='wrong'))
    other = dict(kwargs['expected_repository_identity'], repository_id='wrong')
    with pytest.raises(PartitionError, match='identity'):
        create_monthly_projection(curated_run, tmp_path / 'wrong-identity', kind='metrics', **dict(kwargs, expected_repository_identity=other))
