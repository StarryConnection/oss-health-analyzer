"""Synthetic AI votes only: source isolation, fixed aggregation and comparable n."""
from __future__ import annotations

from copy import deepcopy
import hashlib
from pathlib import Path

import pytest

from project_health.analytics import ai_reference as ai
from project_health.analytics.model_quality import _quality_consensus
from project_health.analytics.platform_validation import _read_references, REFERENCE_VERSION, PlatformValidationError
from scripts.run_ai_reference_evaluation import _csv_bytes, _parse_vote, _run_records


def cards(count=24):
    result = []
    for i in range(count):
        key = 's-' + hashlib.sha256(str(i).encode()).hexdigest()[:24]
        result.append({'sample_id': key, 'months': [
            {'relative_month': offset, 'coverage_status': 'full', 'metric_status': 'present',
             'metrics': {field: 1 if field in ai._COUNT_FIELDS else None for field in ai.METRICS}}
            for offset in (-3, -2, -1, 0)]})
    return {'schema_version': 1, 'notes': deepcopy(ai.NOTES), 'cards': result}


def vote(key, level='stable', confidence=0.7):
    return {'sample_id': key, 'level': level, 'confidence': confidence,
            'evidence': [{'field': 'm0.commit_count', 'value': 1}, {'field': 'm-1.pr_merge_rate', 'value': None}],
            'reason': '维护活动延续但缺少更强的推进证据。'}


def documents(material, levels=None):
    return {judge: {'schema_version': 1, 'votes': [vote(c['sample_id'], (levels or ['stable'] * 3)[i]) for c in material['cards']]}
            for i, judge in enumerate(ai.JUDGES)}


@pytest.mark.parametrize('levels,kind,level', [
    (['healthy'] * 3, 'unanimous_known', 'healthy'),
    (['stable', 'stable', 'warning'], 'majority_known', 'stable'),
    (['risk', 'unknown', 'risk'], 'majority_known', 'risk'),
    (['healthy', 'stable', 'warning'], 'unknown', 'unknown'),
    (['unknown'] * 3, 'unknown', 'unknown'),
    (['healthy', 'unknown', 'unknown'], 'unknown', 'unknown'),
])
def test_fixed_majority(levels, kind, level):
    c = cards(1)
    result = ai.aggregate_votes(c, documents(c, levels))
    assert result['consensus'][0]['kind'] == kind
    assert result['consensus'][0]['level'] == level
    assert result['human_reference_count'] == 0
    assert result['counts']['valid_judgments'] == 3
    assert result['consensus'][0]['all_three_unknown'] == (levels == ['unknown'] * 3)


def test_confidence_not_weighted():
    c = cards(1); d = documents(c, ['stable', 'stable', 'risk'])
    d['ai-a']['votes'][0]['confidence'] = 0
    d['ai-b']['votes'][0]['confidence'] = 0
    d['ai-c']['votes'][0]['confidence'] = 1
    assert ai.aggregate_votes(c, d)['consensus'][0]['level'] == 'stable'


def test_failed_missing_invalid_slots_preserved_and_partial_majority():
    c = cards(2); d = documents(c)
    d['ai-c'] = None
    d['ai-b']['votes'].pop()
    d['ai-a']['votes'][1]['evidence'][0]['value'] = 999
    a = ai.aggregate_votes(c, d)
    assert a['counts']['planned_judgments'] == 6
    assert a['counts']['valid_judgments'] == 2
    assert a['counts']['failed_judgments'] == 2
    assert a['counts']['missing_judgments'] == 1
    assert a['counts']['invalid_judgments'] == 1
    assert [r['kind'] for r in a['consensus']] == ['majority_known', 'unknown']


@pytest.mark.parametrize('field,value', [
    ('level', 'excellent'), ('level', []), ('confidence', True), ('confidence', -1),
    ('confidence', 2), ('confidence', 10**400), ('confidence', float('nan')),
    ('confidence', float('inf')), ('reason', ''), ('reason', '活跃人数有99位'),
    ('reason', 'candidate评分不错'), ('evidence', []),
    ('evidence', [{'field': 'm0.commit_count', 'value': True}]),
    ('evidence', [{'field': 'm0.commit_count', 'value': 0}]),
    ('evidence', [{'field': 'm-1.pr_merge_rate', 'value': 0}]),
    ('evidence', [{'field': 'm1.commit_count', 'value': 1}]),
    ('evidence', [{'field': 'other.sample.commit_count', 'value': 1}]),
    ('evidence', [{'field': 'm0.commit_count', 'value': 1}] * 2),
])
def test_illegal_vote_does_not_become_known_label(field, value):
    c = cards(1); d = documents(c, ['stable', 'risk', 'unknown'])
    d['ai-a']['votes'][0][field] = value
    a = ai.aggregate_votes(c, d)
    assert a['counts']['invalid_judgments'] == 1
    assert a['consensus'][0]['level'] == 'unknown'


@pytest.mark.parametrize('change', ['duplicate', 'unknown_id', 'extra_field'])
def test_bad_document_identity_is_not_silently_deduplicated(change):
    c = cards(2); d = documents(c)
    if change == 'duplicate': d['ai-a']['votes'][1] = deepcopy(d['ai-a']['votes'][0])
    elif change == 'unknown_id': d['ai-a']['votes'][0]['sample_id'] = 'unlisted'
    else: d['ai-a']['votes'][0]['origin'] = 'independent_human'
    a = ai.aggregate_votes(c, d)
    assert a['counts']['invalid_judgments'] == (1 if change == 'extra_field' else 2)


def test_zero_null_missing_card_not_interchanged():
    c = cards(1)
    c['cards'][0]['months'][3]['metrics']['commit_count'] = 0
    ai.validate_cards(c)
    v = vote(c['cards'][0]['sample_id']); v['evidence'][0]['value'] = 0
    assert ai.audit_judge({'schema_version': 1, 'votes': [v]}, ai.validate_cards(c))[v['sample_id']]['status'] == 'valid'
    c['cards'][0]['months'][3]['metric_status'] = 'missing'
    with pytest.raises(ai.AIReferenceError, match='missing_row_has_values'): ai.validate_cards(c)


def test_seventy_two_AI_rows_are_zero_humans_even_if_tokens_falsely_marked_independent():
    c = cards(); a = ai.aggregate_votes(c, documents(c))
    mapping = {x['sample_id']: 'original-' + str(i) for i, x in enumerate(c['cards'])}
    rows = ai.reference_rows(a, mapping)
    assert len(rows) == 72 and {r['reference_origin'] for r in rows} == {'ai_generated'}
    study = {'reference_version': REFERENCE_VERSION, 'synthetic_fixture': False,
             'samples': [{'sample_id': key, 'period': '2025-01'} for key in mapping.values()],
             'annotator_audit': {token: 'independent' for token in ai.TOKENS.values()}}
    read = _read_references(Path('references.csv'), study, payload=_csv_bytes(rows, ai.REFERENCE_FIELDS))
    _, counts, audit = _quality_consensus(read, study, study['samples'])
    assert counts['provided_ai_annotation_count'] == 72
    assert counts['provided_independent_human_annotation_count'] == counts['usable_consensus_count'] == 0
    assert audit['reference_origin_audit'] == 'ai_excluded'
    duplicate = rows + [rows[0]]
    with pytest.raises(PlatformValidationError, match='duplicate_reference_annotator'):
        _read_references(Path('references.csv'), study, payload=_csv_bytes(duplicate, ai.REFERENCE_FIELDS))
    pending = rows + [dict(zip(ai.REFERENCE_FIELDS, (rows[0]['sample_id'], 'pending', '', '', '', '')))]
    with pytest.raises(PlatformValidationError, match='pending_and_provided_reference_conflict'):
        _read_references(Path('references.csv'), study, payload=_csv_bytes(pending, ai.REFERENCE_FIELDS))


def test_no_legal_vote_pending_only_not_unknown_provided():
    c = cards(1); a = ai.aggregate_votes(c, {j: None for j in ai.JUDGES})
    rows = ai.reference_rows(a, {c['cards'][0]['sample_id']: 'original'})
    assert rows[0]['reference_status'] == 'pending'
    assert all(rows[0][k] == '' for k in ai.REFERENCE_FIELDS[2:])


def predicted_samples(material, levels):
    return [{'sample_id': c['sample_id'], 'eligible': True, 'predictions': {
        name: {'level': level, 'parameter_signature': name + '-sig', 'component_availability': ['activity'],
               'subitem_availability': None, 'abstention_reason': None} for name in ai.MODELS}}
        for c, level in zip(material['cards'], levels)]


def test_metrics_four_classes_and_paired_same_rows():
    c = cards(4); d = documents(c)
    for judge in ai.JUDGES:
        for v, level in zip(d[judge]['votes'], ai.LEVELS): v['level'] = level
    a = ai.aggregate_votes(c, d); samples = predicted_samples(c, ai.LEVELS)
    result = ai.compare_models(samples, a)
    for m in result['models'].values():
        assert m['scorable_count'] == 4
        assert m['strata'][0]['ai_reference_agreement'] == m['strata'][0]['macro_f1'] == 1
        assert m['strata'][0]['ordinal_mae'] == 0
    assert len(result['paired_comparisons']) == 3
    assert all(pair['strata'][0]['left']['sample_count'] == 4 for pair in result['paired_comparisons'])
    assert result['human_reference_count'] == 0


def test_missing_actual_class_macro_null_even_if_prediction_fills_class():
    c = cards(1); a = ai.aggregate_votes(c, documents(c, ['healthy'] * 3))
    r = ai.compare_models(predicted_samples(c, ['risk']), a)
    g = r['models']['candidate-v1']['strata'][0]
    assert g['macro_f1'] is None and g['ordinal_mae'] == 3 and g['ai_reference_agreement'] == 0


def test_parameter_component_subitem_strata_not_pooled():
    c = cards(2); a = ai.aggregate_votes(c, documents(c)); samples = predicted_samples(c, ['stable'] * 2)
    samples[1]['predictions']['baseline-v1']['parameter_signature'] = 'another-config'
    samples[0]['predictions']['candidate-v1']['subitem_availability'] = ['commits']
    samples[1]['predictions']['candidate-v1']['component_availability'] = ['activity', 'collaboration']
    r = ai.compare_models(samples, a)
    assert len(r['models']['baseline-v1']['strata']) == 2
    assert r['models']['baseline-v1']['pooled_ranking_allowed'] is False
    assert r['paired_comparisons'][1]['status'] == 'not_comparable'
    assert r['paired_comparisons'][1]['excluded_samples'] == {'component_or_subitem_mismatch': 2}


def test_abstention_and_ai_unknown_have_distinct_denominators():
    c = cards(2); d = documents(c)
    for j in ai.JUDGES: d[j]['votes'][1]['level'] = 'unknown'
    a = ai.aggregate_votes(c, d); samples = predicted_samples(c, ['stable'] * 2)
    samples[0]['predictions']['candidate-v1']['level'] = 'unknown'
    samples[0]['predictions']['baseline-v1'] = None
    samples[1]['eligible'] = False
    r = ai.compare_models(samples, a)
    assert r['models']['candidate-v1']['scorable_count'] == 0
    assert r['models']['calibrated-v1']['scorable_count'] == 1
    assert r['models']['calibrated-v1']['strata'][0]['sample_count'] == 1


def test_duplicate_prediction_sample_and_reference_ids_rejected():
    c = cards(2); a = ai.aggregate_votes(c, documents(c)); samples = predicted_samples(c, ['stable'] * 2)
    samples[1]['sample_id'] = samples[0]['sample_id']
    with pytest.raises(ai.AIReferenceError): ai.compare_models(samples, a)
    with pytest.raises(ai.AIReferenceError): ai.reference_rows(a, {x['sample_id']: 'same' for x in c['cards']})


def test_format_only_fence_removal_preserves_votes():
    c = cards(1); d = documents(c)['ai-a']; payload = ai.canonical_bytes(d)
    parsed, repaired = _parse_vote(b'```json\n' + payload + b'\n```')
    assert parsed == d and repaired == 'removed_single_json_fence_no_vote_changes'
    assert _parse_vote(b'not-json')[0] == {'invalid_raw_response': True}


@pytest.mark.parametrize('field,value', [('context', 'fork'), ('tools_used_count', 1), ('tools_used_count', False),
    ('requested_model', 'other/model:max'), ('input_task_sha256', 'other'), ('run_id', '')])
def test_run_record_isolation_and_model_binding(field, value):
    records = {j: {'run_id': j, 'context': 'fresh', 'tools_used_count': 0, 'requested_model': 'openai-codex/gpt-6-luna:max',
                   'input_task_sha256': 'sha', 'status': 'complete'} for j in ai.JUDGES}
    records['ai-a'][field] = value
    with pytest.raises(ai.AIReferenceError): _run_records(records, {'task_sha256': 'sha'})


def test_duplicate_run_ids_are_not_three_reviews():
    r = {j: {'run_id': 'same', 'context': 'fresh', 'tools_used_count': 0, 'requested_model': 'openai-codex/gpt-6-luna:max',
             'input_task_sha256': 'sha', 'status': 'complete', 'resolved_model': 'openai-codex/gpt-6-luna',
             'thinking': 'max', 'input_task_present_unchanged': True, 'disable_ambient_extensions': True,
             'user_message_count': 1, 'assistant_message_count': 1, 'turn_count': 1, 'exit_code': 0,
             'raw_sha256': 'a' * 64, 'runtime_sha256': 'b' * 64, 'actual_user_message_sha256': 'c' * 64} for j in ai.JUDGES}
    with pytest.raises(ai.AIReferenceError, match='reused'): _run_records(r, {'task_sha256': 'sha'})
