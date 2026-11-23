import hashlib
import json
import shutil

import pytest

from project_health.application.analysis import AnalysisPaths, preflight_analysis, run_analysis
from project_health.ingestion import batch
from project_health.storage.monthly_partitions import PartitionError
from project_health.storage.mysql_monthly_sources import prepare_bundle
from test_ingestion import FakeClient


@pytest.fixture
def runs(tmp_path, monkeypatch):
    paths = AnalysisPaths(raw_root=tmp_path / 'raw', processed_root=tmp_path / 'processed',
                          curated_root=tmp_path / 'curated', reports_root=tmp_path / 'report',
                          projection_root=tmp_path / 'monthly')
    stamp = '2026-01-05T00:00:00Z'
    client = FakeClient({'commits': [{'sha': 'a', 'commit': {'author': {'date': stamp}, 'committer': {'date': stamp}, 'message': 'x'}}],
                         'issues': [], 'pulls': [], 'contributors': [], 'releases': []})
    monkeypatch.setattr(batch, 'GitHubClient', lambda **_: client)
    result = run_analysis(preflight_analysis('octocat/Hello-World', '2026-01-01', '2026-02-28'), paths=paths, token='synthetic')
    assert result.status == 'success'
    run_id = result.items[0].source_run_id
    return tuple(root / 'octocat__Hello-World' / run_id for root in (paths.raw_root, paths.processed_root, paths.curated_root))


def stage(tmp_path, name='bundle'):
    result = tmp_path / name
    result.mkdir()
    return result


def test_verified_bundle_and_activity(runs, tmp_path):
    output = stage(tmp_path)
    catalog = prepare_bundle(*runs, output)
    manifest = json.loads((runs[0] / 'manifest.json').read_bytes())
    key = ((manifest.get('api_url', '') + '\n' + manifest['repo'].casefold()).encode())
    assert catalog['repository_key'] == 'github-legacy-' + hashlib.sha256(key).hexdigest()
    assert catalog['source_run_id'] == runs[0].name
    assert catalog['repository_identity'] is None
    assert catalog['coverage']['periods']
    assert (output / 'metrics/activity-days.json').read_bytes() == (runs[2] / 'activity-days.json').read_bytes()
    actual = {p.relative_to(output).as_posix() for p in output.rglob('*') if p.is_file()}
    assert actual == set(catalog['files'])
    for name, entry in catalog['files'].items():
        data = (output / name).read_bytes()
        assert entry == {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def test_rejects_mismatched_run_and_nonempty_staging(runs, tmp_path):
    other = tmp_path / 'other'
    shutil.copytree(runs[2], other)
    with pytest.raises(PartitionError):
        prepare_bundle(runs[0], runs[1], other, stage(tmp_path))
    output = stage(tmp_path, 'occupied')
    (output / 'keep').write_text('keep')
    with pytest.raises(PartitionError):
        prepare_bundle(*runs, output)
    assert (output / 'keep').read_text() == 'keep'


def test_optional_activity_missing_or_invalid(runs, tmp_path):
    sidecar = runs[2] / 'activity-days.json'
    sidecar.unlink()
    catalog = prepare_bundle(*runs, stage(tmp_path, 'missing'))
    assert 'metrics/activity-days.json' not in catalog['files']
    sidecar.write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError):
        prepare_bundle(*runs, stage(tmp_path, 'invalid'))


def test_activity_binds_processed_commits(runs, tmp_path):
    sidecar = runs[2] / 'activity-days.json'
    value = json.loads(sidecar.read_bytes())
    value['processed_commits_sha256'] = '0' * 64
    value['content_sha256'] = hashlib.sha256(json.dumps({k: v for k, v in value.items() if k != 'content_sha256'}, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    sidecar.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(PartitionError, match='processed commits'):
        prepare_bundle(*runs, stage(tmp_path))


def test_v2_identity_and_cross_layer_mismatch(tmp_path):
    from test_page_resumed_v2_pipeline import _real_resumed_run
    from project_health.processing.normalizer import process_run
    from project_health.analytics.metrics import calculate_metrics
    raw = _real_resumed_run(tmp_path)
    processed = process_run(raw, tmp_path / 'processed')
    curated = calculate_metrics(processed, tmp_path / 'curated')
    summary = json.loads((curated / 'summary.json').read_bytes())
    catalog = prepare_bundle(raw, processed, curated, stage(tmp_path, 'v2'))
    assert catalog['repository_identity'] == summary['repository_identity']
    assert catalog['repository_key'] == summary['repository_identity']['repository_id']
    metadata = processed / 'manifest.json'
    value = json.loads(metadata.read_bytes())
    value['repo'] = 'other/project'
    metadata.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(PartitionError):
        prepare_bundle(raw, processed, curated, stage(tmp_path, 'mismatch'))


def test_rejects_partition_changed_after_validation(runs, tmp_path, monkeypatch):
    from project_health.storage import mysql_monthly_sources as sources
    original = sources._read_partition
    changed = False
    def tamper(projection, index, relative):
        nonlocal changed
        result = original(projection, index, relative)
        if not changed:
            (projection / relative).write_bytes(b'changed\n')
            changed = True
        return result
    monkeypatch.setattr(sources, '_read_partition', tamper)
    with pytest.raises(PartitionError, match='changed after validation'):
        prepare_bundle(*runs, stage(tmp_path))
    assert changed
