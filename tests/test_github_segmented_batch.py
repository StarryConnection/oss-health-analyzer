import json
from dataclasses import replace
from pathlib import Path

import pytest

from project_health.application import github_segmented_batch as batch
from project_health.application.analysis import AnalysisCancelled, preflight_analysis
from project_health.ingestion.github_segmented_run import SegmentedPlan
from project_health.pipeline import run_batch_pipeline
from test_github_segmented_collector import ANCHOR, END, IDENTITY, MIDDLE, START, FakeClient


def frozen():
    return SegmentedPlan(IDENTITY, START, END, ANCHOR, (MIDDLE, END), b'')


class PlanWithSegment:
    def __init__(self, plan, identifier):
        self.plan = plan
        self.segmented_plan_id = identifier

    def __getattr__(self, name):
        return getattr(self.plan, name)


def analysis():
    return PlanWithSegment(preflight_analysis('owner/repo', '2025-01-01', '2025-02-28'),
                           batch.segmented_plan_id(frozen()))


def test_save_roundtrip_content_binding_and_tampering(tmp_path):
    plan = frozen()
    ident = batch.save_segmented_plan(tmp_path, plan)
    assert len(ident) == 64 and batch.segmented_plan_id(plan) == ident
    assert batch.save_segmented_plan(tmp_path, plan) == ident
    request = analysis().to_batch_config().request_for('owner/repo', tmp_path)
    assert batch.load_saved_segmented_plan(tmp_path, ident, request) == plan
    assert batch.segmented_plan_id(replace(plan, anchor='d' * 40)) != ident
    assert batch.segmented_plan_id(replace(plan, segment_ends=(END,))) != ident
    changed = replace(plan, reference_bytes=('b' * 40 + '\t2025-01-15T00:00:00Z\n').encode())
    assert batch.segmented_plan_id(changed) != ident
    with pytest.raises(ValueError, match='unable to load segmented plan'):
        batch.load_saved_segmented_plan(tmp_path, '../secret', request)
    with pytest.raises(ValueError):
        batch.load_saved_segmented_plan(tmp_path, ident, preflight_analysis('owner/repo', '2025-01-02', '2025-02-28').to_batch_config().request_for('owner/repo', tmp_path))
    (tmp_path / 'segmented-plans' / ident / 'reference.tsv').write_bytes(b'secret')
    with pytest.raises(ValueError, match='unable to load segmented plan'):
        batch.load_saved_segmented_plan(tmp_path, ident, request)
    with pytest.raises(ValueError, match='unable to save segmented plan'):
        batch.save_segmented_plan(tmp_path, plan)


def test_symlinked_plan_file_rejected(tmp_path):
    plan = frozen()
    ident = batch.save_segmented_plan(tmp_path, plan)
    directory = tmp_path / 'segmented-plans' / ident
    original = directory / 'reference.tsv'
    outside = tmp_path / 'outside'
    outside.write_bytes(b'')
    original.unlink()
    try:
        original.symlink_to(outside)
    except OSError:
        pytest.skip('creating symlinks requires OS permission')
    with pytest.raises(ValueError, match='unable to load segmented plan'):
        batch.load_saved_segmented_plan(tmp_path, ident, analysis().to_batch_config().request_for('owner/repo', tmp_path))


def test_real_segmented_batch_and_pipeline_offline(tmp_path, monkeypatch):
    client = FakeClient(lambda url: ([], {}))
    monkeypatch.setattr(batch, 'GitHubClient', lambda **kw: client)
    root = tmp_path / 'raw'
    out = batch.collect_github_segmented_batch(analysis(), frozen(), root)
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    item = manifest['items'][0]
    assert manifest['status'] == item['status'] == 'partial_failure'
    assert item['repository_identity'] == IDENTITY
    source = json.loads((root / item['run_directory'] / 'manifest.json').read_text(encoding='utf-8'))
    assert source['resources']['commits']['status'] == 'complete'
    assert source['resources']['issues']['status'] == 'unavailable'
    report = run_batch_pipeline(out / 'manifest.json', raw_root=root, processed_root=tmp_path/'processed',
                                curated_root=tmp_path/'curated', report_file=tmp_path/'report.json')
    result = json.loads(report.read_text(encoding='utf-8'))
    assert result['items'][0]['status'] == 'partial_failure', result
    assert len(client.urls) == 2


def test_failure_is_redacted_and_retry_recollects(tmp_path, monkeypatch):
    clients = iter([FakeClient(lambda url: (_ for _ in ()).throw(RuntimeError('secret /private/path'))),
                    FakeClient(lambda url: ([], {}))])
    monkeypatch.setattr(batch, 'GitHubClient', lambda **kw: next(clients))
    failed = batch.collect_github_segmented_batch(analysis(), frozen(), tmp_path)
    data = json.loads((failed/'manifest.json').read_text(encoding='utf-8'))
    assert data['status'] == data['items'][0]['status'] == 'failed'
    assert 'secret' not in json.dumps(data) and '/private' not in json.dumps(data)
    assert 'run_id' not in data['items'][0]
    second = batch.collect_github_segmented_batch(analysis(), frozen(), tmp_path)
    assert json.loads((second/'manifest.json').read_text(encoding='utf-8'))['status'] == 'partial_failure'


def test_cancel_during_segment_raises_analysis_cancelled(tmp_path, monkeypatch):
    client = FakeClient(lambda url: ([], {}))
    monkeypatch.setattr(batch, 'GitHubClient', lambda **kw: client)
    with pytest.raises(AnalysisCancelled):
        batch.collect_github_segmented_batch(analysis(), frozen(), tmp_path, cancel_check=lambda: bool(client.urls))
    manifests = list((tmp_path/'batches').glob('*/manifest.json'))
    assert len(manifests) == 1
    assert json.loads(manifests[0].read_text(encoding='utf-8'))['status'] == 'running'
    assert not list(tmp_path.glob('github-*/*/manifest.json'))


def test_hardlinked_reference_rejected(tmp_path):
    import os
    plan = frozen()
    ident = batch.save_segmented_plan(tmp_path, plan)
    reference = tmp_path / 'segmented-plans' / ident / 'reference.tsv'
    link = tmp_path / 'linked.tsv'
    try:
        os.link(reference, link)
    except OSError:
        pytest.skip('creating hard links requires OS permission')
    request = analysis().to_batch_config().request_for('owner/repo', tmp_path)
    with pytest.raises(ValueError, match='unable to load segmented plan'):
        batch.load_saved_segmented_plan(tmp_path, ident, request)


def test_wrong_plan_id_rejected(tmp_path, monkeypatch):
    plan = frozen()
    monkeypatch.setattr(batch, 'GitHubClient', lambda **_: pytest.fail('network must not start'))
    wrong = analysis()
    wrong.segmented_plan_id = '0' * 64
    with pytest.raises(ValueError, match='differs'):
        batch.collect_github_segmented_batch(wrong, plan, tmp_path)


def test_multiple_link_metadata_is_rejected():
    from types import SimpleNamespace
    import stat
    info = SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=2)
    with pytest.raises(ValueError, match='unsafe'):
        batch._file_identity(info)
