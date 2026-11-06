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
    commit = {'resource': 'commit', 'event_time': '2026-03-01T00:30:00+08:00', 'raw': {'x': 1}}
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


def test_failure_keeps_incomplete_target_preserves_source(tmp_path):
    source = source_run(tmp_path / 'source')
    rows(source / 'issues.jsonl', [{'resource': 'issue', 'event_time': None}])
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    output = tmp_path / 'output'
    with pytest.raises(PartitionError):
        create_monthly_projection(source, output, kind='processed')
    assert output.is_dir()
    assert not (output / 'projection.json').exists()
    with pytest.raises(PartitionError, match='projection.json'):
        read_month(output, '2026-01', 'issues')
    assert before == {p.name: p.read_bytes() for p in source.iterdir()}
    with pytest.raises(PartitionError):
        create_monthly_projection(source, source / 'nested', kind='processed')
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
    original_validate = monthly_partitions.curated._read_metrics
    def mutate_after_validation(path, summary):
        result = original_validate(path, summary)
        changed = dict(metric, commit_count=metric['commit_count'] + 1)
        rows(path, [changed])
        return result
    with monkeypatch.context() as patch:
        patch.setattr(monthly_partitions.curated, '_read_metrics', mutate_after_validation)
        with pytest.raises(PartitionError, match='source file changed'):
            create_monthly_projection(source, tmp_path / 'changed-metrics', kind='metrics')
    assert not (tmp_path / 'changed-metrics' / 'projection.json').exists()
    rows(source / 'metrics.jsonl', [metric])
    invalid = dict(metric, period_end='2026-03-01T00:00:00Z')
    rows(source / 'metrics.jsonl', [invalid])
    def validate_temporary_good_file(path, summary):
        rows(path, [metric])
        try:
            return original_validate(path, summary)
        finally:
            rows(path, [invalid])
    with monkeypatch.context() as patch:
        patch.setattr(monthly_partitions.curated, '_read_metrics', validate_temporary_good_file)
        with pytest.raises(PartitionError, match='invalid projected metric row'):
            create_monthly_projection(source, tmp_path / 'switched-metrics', kind='metrics')
    assert not (tmp_path / 'switched-metrics' / 'projection.json').exists()
    metric_path = source / 'metrics.jsonl'
    rows(metric_path, [metric])
    metric_path.write_bytes(metric_path.read_bytes() + b'\n')
    blank_bytes = metric_path.read_bytes()
    def validate_temporary_no_blank(path, summary):
        rows(path, [metric])
        try:
            return original_validate(path, summary)
        finally:
            path.write_bytes(blank_bytes)
    with monkeypatch.context() as patch:
        patch.setattr(monthly_partitions.curated, '_read_metrics', validate_temporary_no_blank)
        with pytest.raises(PartitionError, match='blank metric row'):
            create_monthly_projection(source, tmp_path / 'blank-metrics', kind='metrics')
    assert not (tmp_path / 'blank-metrics' / 'projection.json').exists()
    rows(source / 'metrics.jsonl', [metric])
    for field, value in [('period_start', '2026-01-02T00:00:00Z'), ('period_end', '2026-03-01T00:00:00Z')]:
        bad = dict(metric, **{field: value})
        rows(source / 'metrics.jsonl', [bad])
        with pytest.raises(PartitionError, match='invalid curated'):
            create_monthly_projection(source, tmp_path / ('bad-' + field), kind='metrics')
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
    assert output.is_dir() and not (output / 'projection.json').exists()
