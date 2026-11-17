"""Candidate generation is an optional new-run stage, never a history rewrite."""
import hashlib
import json
from pathlib import Path

import pytest

from project_health import pipeline
from project_health.analytics.candidate_health import validate_candidate_document
from test_resource_provenance_pipeline import _make_raw_run


def raw_batch(tmp_path):
    raw_dir, manifest = _make_raw_run(tmp_path / 'raw', reused=(), include_provenance=False)
    identity = manifest['repository_identity']
    batch = tmp_path / 'raw/batches/batch-candidate/manifest.json'
    batch.parent.mkdir(parents=True)
    batch.write_text(json.dumps({
        'schema_version': 2, 'batch_id': 'batch-candidate', 'status': 'success',
        'platform': identity['platform'], 'instance_url': identity['instance_url'],
        'items': [{'repo': identity['path'], 'repository_identity': identity,
                   'status': 'success', 'run_id': raw_dir.name,
                   'run_directory': f'{raw_dir.parent.name}/{raw_dir.name}'}],
    }), encoding='utf-8')
    return raw_dir, batch


def run_pipeline(tmp_path, batch, config=None, report='report.json'):
    result = pipeline.run_batch_pipeline(batch, raw_root=tmp_path / 'raw',
                                         processed_root=tmp_path / 'processed',
                                         curated_root=tmp_path / 'curated',
                                         report_file=tmp_path / report, model_config=config)
    return json.loads(result.read_text(encoding='utf-8'))


def test_real_raw_processing_metrics_and_all_model_artifacts_are_generated(tmp_path):
    raw, batch = raw_batch(tmp_path)
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.iterdir()}
    report = run_pipeline(tmp_path, batch)
    item = report['items'][0]
    assert item['stages']['candidate-v1'] == 'success', item['errors']
    assert item['models']['candidate-v1']['provisional'] is True
    assert item['models']['candidate-v1']['calibration_status'] == 'unvalidated'
    directory = tmp_path / 'curated' / raw.parent.name / raw.name
    document = json.loads((directory / 'health-candidate-v1.json').read_text(encoding='utf-8'))
    summary = json.loads((directory / 'summary.json').read_text(encoding='utf-8'))
    rows = [json.loads(line) for line in (directory / 'metrics.jsonl').read_text(encoding='utf-8').splitlines()]
    validate_candidate_document(document, summary, rows)
    assert (directory / 'health.json').is_file()
    assert (directory / 'health-calibrated.json').is_file()
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.iterdir()} == before
    # The legacy report ranking is still the original two models, not a mixed candidate league.
    assert [m['name'] for m in report['comparison']['models']] == ['baseline-v1', 'calibrated-v1']
    assert document['candidate']['calibration_status'] == 'unvalidated'


@pytest.mark.parametrize('mismatch', ['identity', 'status'])
def test_batch_rejects_source_claim_mismatch_before_writing(tmp_path, mismatch):
    raw, batch = raw_batch(tmp_path)
    document = json.loads(batch.read_text(encoding='utf-8'))
    item = document['items'][0]
    if mismatch == 'identity':
        item['repository_identity']['visibility'] = 'private'
    else:
        item['status'] = 'partial_failure'
    batch.write_text(json.dumps(document), encoding='utf-8')

    report = run_pipeline(tmp_path, batch)
    assert report['items'][0]['status'] == 'failed'
    assert report['items'][0]['stages']['processing'] == 'failed'
    assert not (tmp_path / 'processed' / raw.parent.name / raw.name).exists()
    assert not (tmp_path / 'curated' / raw.parent.name / raw.name).exists()


def test_optional_candidate_failure_preserves_both_historical_model_results(tmp_path, monkeypatch):
    raw, batch = raw_batch(tmp_path)
    real = pipeline.calculate_health

    def fail_candidate(source, output_file, model_name, config_file=None):
        if model_name == 'candidate-v1':
            raise RuntimeError('candidate calculation failed')
        return real(source, output_file, model_name, config_file)

    monkeypatch.setattr(pipeline, 'calculate_health', fail_candidate)
    report = run_pipeline(tmp_path, batch)
    item = report['items'][0]
    assert item['status'] == 'success'
    assert item['stages']['candidate-v1'] == 'failed'
    assert item['errors'][-1]['stage'] == 'candidate-v1'
    assert set(item['models']) == {'baseline-v1', 'calibrated-v1'}
    directory = tmp_path / 'curated' / raw.parent.name / raw.name
    assert (directory / 'health.json').is_file() and (directory / 'health-calibrated.json').is_file()
    assert not (directory / 'health-candidate-v1.json').exists()


@pytest.mark.parametrize('invalid_candidate', [False, True])
def test_old_configuration_skips_candidate_and_invalid_candidate_is_separate_failure(tmp_path, invalid_candidate):
    raw, batch = raw_batch(tmp_path)
    repo = Path(__file__).resolve().parents[1]
    config = json.loads((repo / 'config/health_models.json').read_text(encoding='utf-8'))
    if invalid_candidate:
        config['models']['candidate-v1']['candidate_scoring']['curve'] = 'unknown'
    else:
        del config['models']['candidate-v1']
    path = tmp_path / 'models.json'
    path.write_text(json.dumps(config), encoding='utf-8')
    report = run_pipeline(tmp_path, batch, path)
    item = report['items'][0]
    assert item['status'] == 'success'
    assert item['stages']['candidate-v1'] == ('failed' if invalid_candidate else 'skipped')
    assert item['errors'][-1]['stage'] == 'candidate-v1'
    if not invalid_candidate:
        assert item['errors'][-1]['type'] == 'OptionalModelNotConfigured'
    directory = tmp_path / 'curated' / raw.parent.name / raw.name
    assert (directory / 'health.json').exists() and (directory / 'health-calibrated.json').exists()
    assert not (directory / 'health-candidate-v1.json').exists()


def test_replaying_old_run_cannot_overwrite_existing_candidate_or_models(tmp_path):
    raw, batch = raw_batch(tmp_path)
    run_pipeline(tmp_path, batch)
    directory = tmp_path / 'curated' / raw.parent.name / raw.name
    before = {p.name: p.read_bytes() for p in directory.iterdir() if p.is_file()}
    report = run_pipeline(tmp_path, batch, report='retry.json')
    assert report['items'][0]['status'] == 'failed'
    assert report['items'][0]['stages']['candidate-v1'] == 'skipped'
    assert {p.name: p.read_bytes() for p in directory.iterdir() if p.is_file()} == before
