"""Candidate CLI diagnostics do not overwrite inputs or imply calibration."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from project_health.analytics.calibration import evaluate_candidate_model, evaluate_models
from project_health.analytics.health import HealthError, calculate_health, load_model_config
from test_health_scoring import make_run, metric_row


def frozen_run(tmp_path):
    row = metric_row('2026-01', '2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z',
                     commit_count=100, issue_opened_count=10, pr_opened_count=10,
                     active_contributor_count=5, release_count=1)
    run = make_run(tmp_path, [row])
    calculate_health(run)
    calculate_health(run, model_name='calibrated-v1')
    return run


def hashes(run):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir() if p.is_file()}


def test_candidate_report_distinguishes_observation_from_eligibility(tmp_path):
    run = frozen_run(tmp_path)
    before = hashes(run)
    target = tmp_path / 'reports' / 'candidate.json'
    evaluate_candidate_model(run, target)
    result = json.loads(target.read_text(encoding='utf-8'))
    assert hashes(run) == before
    assert result['schema_version'] == 2
    assert result['status'] == 'insufficient'
    assert result['scored_period_count'] == 0  # v1 without source stays unknown.
    assert result['candidate_periods'][0]['score'] is None
    assert result['decision'] == 'not_assessed'
    assert result['calibration_status'] == 'unvalidated'
    assert result['accuracy'] is result['macro_f1'] is result['confidence_interval'] is None
    assert result['model']['name'] == 'candidate-v1'
    assert result['count_diagnostics']['commit_count']['old_saturation_count'] == 1
    assert len(result['historical_models']) == 2
    expected = hashlib.sha256(json.dumps(result['model'], sort_keys=True, ensure_ascii=False,
                                        separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    assert result['parameter_signature'] == expected
    assert all(v['purpose'].endswith('not_parameter_selection') for v in result['sensitivity'])


def test_candidate_evaluation_cannot_write_into_input_or_replace_report(tmp_path):
    run = frozen_run(tmp_path)
    before = hashes(run)
    with pytest.raises(HealthError, match='outside'):
        evaluate_candidate_model(run, run / 'new.json')
    target = tmp_path / 'existing.json'
    target.write_text('keep', encoding='utf-8')
    with pytest.raises(HealthError, match='already exists'):
        evaluate_candidate_model(run, target)
    assert target.read_text(encoding='utf-8') == 'keep'
    assert hashes(run) == before


def test_original_model_evaluation_retains_default_report(tmp_path):
    run = frozen_run(tmp_path)
    target = tmp_path / 'original.json'
    evaluate_models(run, target)
    result = json.loads(target.read_text(encoding='utf-8'))
    assert result['schema_version'] == 1
    assert [model['name'] for model in result['models']] == ['baseline-v1', 'calibrated-v1']
    assert 'candidate_periods' not in result
    assert load_model_config().candidate_scoring is None
    assert 'candidate_scoring' not in load_model_config('calibrated-v1').as_output()


def test_candidate_cli_is_explicit_and_independently_writes_report(tmp_path):
    run = frozen_run(tmp_path)
    output = tmp_path / 'cli.json'
    env = dict(os.environ)
    repo = Path(__file__).resolve().parents[1]
    env['PYTHONPATH'] = str(repo / 'src')
    env['PYTHONUTF8'] = '1'
    process = subprocess.run([sys.executable, '-m', 'project_health.analytics.calibration_cli',
                              '--input-dir', str(run), '--output-file', str(output), '--candidate'],
                             cwd=tmp_path, env=env, capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert process.returncode == 0, process.stderr
    assert json.loads(output.read_text(encoding='utf-8'))['kind'] == 'candidate-health-descriptive-evaluation'


def test_candidate_config_is_explicit_and_not_accepted_for_old_model(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    values = json.loads((repo / 'config/health_models.json').read_text(encoding='utf-8'))
    values['models']['baseline-v1']['candidate_scoring'] = values['models']['candidate-v1']['candidate_scoring']
    path = tmp_path / 'models.json'
    path.write_text(json.dumps(values), encoding='utf-8')
    with pytest.raises(HealthError, match='only supported'):
        load_model_config('baseline-v1', path)
    del values['models']['candidate-v1']['candidate_scoring']
    path.write_text(json.dumps(values), encoding='utf-8')
    with pytest.raises(HealthError, match='candidate_scoring is invalid'):
        load_model_config('candidate-v1', path)
