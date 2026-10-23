"""Synthetic model arithmetic/validation regressions, never calibration evidence."""
from __future__ import annotations

from copy import deepcopy
import json
import math
import random

import pytest

from project_health.analytics import health
from project_health.analytics.candidate_health import (
    CandidateHealthError, build_candidate_result, explain_candidate_health,
    select_candidate_periods, validate_candidate_document,
)
from test_health_scoring import metric_row, make_run
from test_health_candidate import _row, _summary, _v1_source, CandidateConfig, DEFAULT_SCORING

BASE = {
    'component_weights': {'activity': 0.4, 'collaboration': 0.35, 'responsiveness': 0.25},
    'activity_caps': {'commit_count': 10, 'issue_opened_count': 10, 'pr_opened_count': 10, 'release_count': 1},
    'active_contributor_cap': 5, 'duration_cap_days': 30,
    'level_thresholds': {'healthy': 80, 'stable': 60, 'warning': 40}, 'trend_threshold': 5,
}


def config_file(tmp_path, name, value):
    path = tmp_path / 'synthetic-models.json'
    path.write_text(json.dumps({'schema_version': 1, 'models': {name: value}}), encoding='utf-8')
    return path


@pytest.mark.parametrize('model', ['baseline-v1', 'calibrated-v1'])
def test_only_zero_weight_components_available_is_unknown_not_division_by_zero(tmp_path, model):
    config = deepcopy(BASE)
    config['component_weights'] = {'activity': 0, 'collaboration': 0, 'responsiveness': 1}
    row = metric_row('2026-01', '2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z', commit_count=1)
    run = make_run(tmp_path, [row])
    saved = health.calculate_health(run, model_name=model, config_file=config_file(tmp_path, model, config))
    result = json.loads(saved.read_text(encoding='utf-8'))
    assert result['periods'][0]['score'] is None
    assert result['periods'][0]['level'] == result['overall_level'] == 'unknown'
    assert result['scored_period_count'] == 0
    assert result['periods'][0]['components']['activity'] is not None


@pytest.mark.parametrize('small', [5e-324, 1e-323, 1e-320, 1e-310])
def test_subnormal_available_weight_is_renormalized_without_underflow(small):
    config = deepcopy(BASE)
    config['component_weights'] = {'activity': small, 'collaboration': 1.0, 'responsiveness': 0.0}
    validated = health.HealthModelConfig.from_mapping('baseline-v1', config)
    score = health._weighted_score({'activity': 0.01, 'collaboration': None, 'responsiveness': None}, validated)
    assert score == 0.01


def test_multiple_subnormal_weights_do_not_make_score_zero_or_nan():
    config = deepcopy(BASE)
    config['component_weights'] = {'activity': 5e-324, 'collaboration': 1e-323, 'responsiveness': 1.0}
    validated = health.HealthModelConfig.from_mapping('baseline-v1', config)
    assert health._weighted_score({'activity': 0.03, 'collaboration': 0.06, 'responsiveness': None}, validated) == 0.05


@pytest.mark.parametrize('value,cap,expected', [
    (10**400, 10, 100.0), (10**400, 10**400, 100.0), (1, 10**400, 0.0),
    (10**399, 10**400, 10.0), (0, 10**400, 0.0), (1e200, 10**400, 0.0),
])
def test_count_saturation_and_giant_reference_safe_ratio(value, cap, expected):
    result = health._capped_score(value, cap)
    assert result == expected and math.isfinite(result) and 0 <= result <= 100


@pytest.mark.parametrize('model', ['baseline-v1', 'calibrated-v1'])
def test_public_scoring_accepts_large_integer_counts_with_bounded_scores(tmp_path, model):
    row = metric_row('2026-01', '2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z',
                     commit_count=10**400, issue_opened_count=10**400, pr_opened_count=10**400,
                     release_count=10**400, active_contributor_count=10**400)
    run = make_run(tmp_path, [row])
    output = health.calculate_health(run, model_name=model, config_file=config_file(tmp_path, model, BASE))
    doc = json.loads(output.read_text(encoding='utf-8'))
    assert doc['periods'][0]['components']['activity'] == doc['periods'][0]['components']['collaboration'] == 100
    assert doc['latest_score'] == 100 and doc['overall_level'] == 'healthy'


def test_normal_model_arithmetic_remains_exactly_legacy():
    rng = random.Random(20261024)
    config = health.HealthModelConfig.from_mapping('baseline-v1', BASE)
    for _ in range(1000):
        value, cap = rng.randrange(0, 100000), rng.randrange(1, 100001)
        assert health._capped_score(value, cap) == round(min(float(value) / cap, 1.0) * 100, 2)
        components = {key: (None if rng.randrange(3) == 0 else round(rng.random() * 100, 2)) for key in BASE['component_weights']}
        available = [(v, config.component_weights[k]) for k,v in components.items() if v is not None]
        legacy = round(sum(v*w for v,w in available) / sum(w for _,w in available), 2) if available else None
        assert health._weighted_score(components, config) == legacy


@pytest.mark.parametrize('field', ['duration_cap_days', 'trend_threshold', 'component_weights', 'level_thresholds'])
@pytest.mark.parametrize('value', [10**400, float('inf'), float('nan')])
def test_unrepresentable_or_nonfinite_configuration_raises_health_error(field, value):
    config = deepcopy(BASE)
    if field == 'component_weights': config[field]['activity'] = value
    elif field == 'level_thresholds': config[field]['healthy'] = value
    else: config[field] = value
    with pytest.raises(health.HealthError): health.HealthModelConfig.from_mapping('baseline-v1', config)


@pytest.mark.parametrize('field,samples', [('issue_closed_median_days', 'issue_closed_duration_sample_count'),
                                       ('pr_merged_median_days', 'pr_merged_duration_sample_count')])
@pytest.mark.parametrize('value', [10**400, float('inf'), float('nan')])
def test_bad_duration_is_health_error_not_raw_overflow(tmp_path, field, samples, value):
    row = metric_row('2026-01', '2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z', **{field:value,samples:1})
    run = make_run(tmp_path, [row])
    with pytest.raises(health.HealthError): health.calculate_health(run)
    assert not (run/'health.json').exists()


@pytest.mark.parametrize('merged,closed', [(10**400,1), (10**400,10), (3,2)])
def test_invalid_candidate_PR_counts_rejected_before_unsafe_ratio(merged, closed):
    row = _row('2026-01')
    row.update(pr_closed_count=closed, pr_merged_count=merged, pr_merge_rate=1.0)
    summary = _summary([row], source=_v1_source())
    with pytest.raises(CandidateHealthError, match='merge rate is inconsistent'):
        build_candidate_result(summary, [row], CandidateConfig(DEFAULT_SCORING))


@pytest.mark.parametrize('closed,merged', [(10**400,5*10**399), (10**400,0),
                                         (10**400,10**400), (3,1), (7,2), (100003,12345)],
                         ids=['big-half', 'big-zero', 'big-all', 'third', 'two-sevenths', 'rounded'])
def test_candidate_builder_output_self_validates_selects_and_explains_big_PR_counts(closed, merged):
    samples = min(merged, 3)
    row = _row('2026-01', pr_closed_count=closed, pr_merged_count=merged,
               pr_merged_duration_sample_count=samples, pr_merged_median_days=3.0 if samples else None)
    summary = _summary([row], source=_v1_source())
    config = CandidateConfig(DEFAULT_SCORING)
    doc = build_candidate_result(summary, [row], config)
    validate_candidate_document(doc, summary, [row])
    filtered = select_candidate_periods(doc, '2026-01', '2026-01')
    assert filtered['periods'] == doc['periods']
    explained = explain_candidate_health([row], doc)
    assert explained['periods'][0]['score'] == doc['periods'][0]['score']
    assert doc['model'] == build_candidate_result(summary, [row], config)['model']
    assert 0 <= doc['latest_score'] <= 100


@pytest.mark.parametrize('closed,merged', [(10**400, 5*10**399), (10**400, 10**400)],
                         ids=['huge-half', 'huge-all'])
def test_large_PR_candidate_file_API_and_explanation_round_trip(tmp_path, monkeypatch, closed, merged):
    from test_candidate_api import _write_v1_candidate_run, _PUBLIC_CLIENT, _assert_signature_material
    row = _row('2026-01', pr_closed_count=closed, pr_merged_count=merged,
               pr_merged_duration_sample_count=3, pr_merged_median_days=3.0)
    root = tmp_path / 'curated'
    run = _write_v1_candidate_run(root, rows=[row])
    original = (run / 'health-candidate-v1.json').read_bytes()
    monkeypatch.setenv('CURATED_DATA_ROOT', str(root))
    monkeypatch.setenv('API_DATA_BACKEND', 'files')
    for endpoint in ('health', 'health-explanation'):
        response = _PUBLIC_CLIENT.get('/api/v1/projects/example/project/runs/run-candidate/' + endpoint,
                                      params={'model':'candidate-v1'})
        assert response.status_code == 200, response.text
        payload = response.json()
        assert math.isfinite(payload['periods'][0]['score'])
        if endpoint == 'health': _assert_signature_material(payload)
        else: assert payload['periods'][0]['available'] is True
    assert (run / 'health-candidate-v1.json').read_bytes() == original


def test_unrepresentable_config_CLI_returns_controlled_error_without_output(tmp_path, capsys):
    from project_health.analytics.health_cli import main
    row = metric_row('2026-01', '2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z')
    run = make_run(tmp_path, [row])
    config = deepcopy(BASE); config['duration_cap_days'] = 10**400
    result = main(['--input-dir', str(run), '--model-config', str(config_file(tmp_path, 'baseline-v1', config))])
    assert result == 1  # This existing CLI uses 1 for controlled scoring errors.
    captured = capsys.readouterr()
    assert 'duration_cap_days' in captured.err and 'Traceback' not in captured.err
    assert not (run / 'health.json').exists()


def test_regular_count_curve_monotonic_and_bounded():
    for cap in (1, 5, 10, 10**400):
        values=(0,1,2,10,100,10**50,10**200,10**400)
        scores=[health._capped_score(v,cap) for v in values]
        assert scores == sorted(scores)
        assert all(math.isfinite(s) and 0 <= s <= 100 for s in scores)
