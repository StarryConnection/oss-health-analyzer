"""Real host config/selection/explanation integration for candidate-v1."""
from copy import deepcopy
import json

import pytest

from project_health.analytics.health import (
    HealthModelConfig, _build_result, load_model_config, select_health_periods,
)
from project_health.analytics.health_explanation import explain_health
from project_health.analytics.candidate_health import validate_candidate_document
from test_health_candidate import _row, _summary, _v1_source
from test_metrics import make_processed_run, add_complete_source_evidence, record


def test_real_config_dispatch_filter_and_explanation_preserve_frozen_evidence():
    rows = [_row(f'2026-{month:02d}', commit_count=month * 10) for month in range(1, 5)]
    summary = _summary(rows, source=_v1_source())
    config = load_model_config('candidate-v1')
    document = _build_result(summary, rows, config)
    validate_candidate_document(document, summary, rows)
    selected = select_health_periods(document, '2026-04', '2026-04')
    assert selected['period_count'] == 1
    assert selected['periods'] == [document['periods'][3]]
    assert selected['candidate'] == document['candidate']
    # Full frozen metric context is supplied even when displaying one month.
    explanation = explain_health(rows, selected)
    assert explanation['model_id'] == 'candidate-v1'
    assert explanation['configuration_source'] == 'embedded'
    assert explanation['provisional'] is True
    assert explanation['periods'][0]['available'] is True
    assert explanation['periods'][0]['score'] == selected['periods'][0]['score']
    assert selected['periods'][0]['evidence']['history_basis']['periods'] == ['2026-01', '2026-02', '2026-03']
    assert document['period_count'] == 4


def test_historical_parameters_do_not_follow_later_config_mutation():
    rows = [_row('2026-01')]
    summary = _summary(rows, source=_v1_source())
    document = _build_result(summary, rows, load_model_config('candidate-v1'))
    changed = deepcopy(document['model'])
    changed['candidate_scoring']['minimum_weight'] = 1.0
    strict_config = HealthModelConfig.from_mapping('candidate-v1', changed)
    assert _build_result(summary, rows, strict_config)['periods'][0]['score'] is None
    assert select_health_periods(document)['periods'][0]['score'] == 75.0
    assert explain_health(rows, document)['periods'][0]['available'] is True


def test_invalid_filter_does_not_rebuild_candidate_months():
    rows = [_row('2026-01')]
    document = _build_result(_summary(rows, source=_v1_source()), rows, load_model_config('candidate-v1'))
    with pytest.raises(ValueError):
        select_health_periods(document, '2026-02', '2026-01')
    empty = select_health_periods(document, '2027-01', '2027-01')
    assert empty['periods'] == []
    assert empty['overall_score'] is None
    assert empty['candidate'] == document['candidate']


def test_production_metric_duration_stays_in_completion_month_not_creation_month(tmp_path):
    from project_health.analytics.metrics import calculate_metrics
    from project_health.analytics.health import calculate_health
    payloads = {
        'commits': [], 'contributors': [], 'releases': [],
        'issues': [record('issue', f'i-{i}', '2026-01-20T00:00:00Z', actor_login=f'a{i}',
                          closed_at='2026-02-02T00:00:00Z', number=i) for i in range(1, 4)],
        'pull_requests': [record('pull_request', f'p-{i}', '2026-01-20T00:00:00Z', actor_login=f'a{i}',
                                 closed_at='2026-02-03T00:00:00Z', merged_at='2026-02-03T00:00:00Z',
                                 number=i) for i in range(1, 4)],
    }
    processed, before = make_processed_run(tmp_path, payloads,
                                           window=('2026-01-01T00:00:00Z', '2026-03-01T00:00:00Z'))
    add_complete_source_evidence(processed)
    curated = calculate_metrics(processed, tmp_path / 'curated')
    rows = [json.loads(line) for line in (curated / 'metrics.jsonl').read_text(encoding='utf-8').splitlines()]
    assert rows[0]['issue_closed_duration_sample_count'] == rows[0]['pr_merged_duration_sample_count'] == 0
    assert rows[1]['issue_closed_duration_sample_count'] == rows[1]['pr_merged_duration_sample_count'] == 3
    assert rows[1]['issue_closed_median_days'] == 13
    assert rows[1]['pr_merged_median_days'] == 14
    document = json.loads(calculate_health(curated, model_name='candidate-v1').read_text(encoding='utf-8'))
    assert document['periods'][0]['components']['responsiveness'] is None
    assert document['periods'][1]['components']['responsiveness'] == 55.0
    assert document['periods'][1]['level'] != 'healthy'
    assert all((processed / name).read_bytes() == content for name, content in before.items())
