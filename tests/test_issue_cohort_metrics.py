from copy import deepcopy
import pytest
from test_issue_maintenance_metrics import history, row, summary, digest
from project_health.analytics.issue_maintenance import validate_issue_maintenance, issue_maintenance_source


def example():
    hist = history()
    hist['response_evidence'] = {'status': 'complete', 'reason': None, 'since': '2024-01-01T00:00:00Z', 'pages': 1,
        'issues': [{'issue_id': 1, 'author_id': 11, 'expected_count': 0}, {'issue_id': 2, 'author_id': 12, 'expected_count': 3}, {'issue_id': 3, 'author_id': 13, 'expected_count': 0}],
        'comments': [
            {'id': 1, 'issue_id': 2, 'at': '2024-01-07T00:00:00Z', 'author_id': 99, 'kind': 'user'},
            {'id': 2, 'issue_id': 2, 'at': '2024-01-05T00:00:00Z', 'author_id': 12, 'kind': 'user'},
            {'id': 3, 'issue_id': 2, 'at': '2024-01-05T00:00:00Z', 'author_id': 98, 'kind': 'user'}]}
    rows = [row(1), row(2), row(3)]
    return hist, rows


def test_mature_zero_response_and_closed_then_reopened():
    hist, rows = example()
    value = summary(rows, hist)
    result = validate_issue_maintenance(value, rows)
    jan = result['2024-01']
    assert jan['issue_cohort_close_rate'] == 1
    assert jan['issue_first_response_mean_days'] == 0
    assert jan['cohort']['responded'] == 1
    feb = result['2024-02']
    assert feb['issue_cohort_close_rate'] == 0 and feb['cohort']['unanswered'] == 1
    march = result['2024-03']
    assert march['cohort']['opened'] == 0 and march['cohort']['response_reason'] == 'no_responses'
    assert march['issue_cohort_close_rate'] is None
    assert issue_maintenance_source(value, result, ['2024-01'])['cohort_basis']['observation_days'] == 30


def test_ambiguity_counts_and_unavailable_independence():
    hist, rows = example()
    hist['response_evidence']['comments'][2].update(at='2024-01-06T00:00:00Z', kind='unknown', author_id=None)
    result = validate_issue_maintenance(summary(rows, hist), rows)['2024-01']
    assert result['cohort']['unknown'] == 1 and result['cohort']['response_reason'] == 'unknown_samples'
    assert result['issue_first_response_mean_days'] is None and result['issue_cohort_close_rate'] == 1
    hist['response_evidence'] = {'status': 'unavailable', 'reason': 'capture_limit'}
    result = validate_issue_maintenance(summary(rows, hist), rows)['2024-01']
    assert result['cohort']['unknown'] == 1 and result['cohort']['response_reason'] == 'capture_limit'
    assert result['issue_cohort_close_rate'] == 1


def test_pending_and_end_boundary():
    hist, rows = example()
    hist['observed_at'] = '2024-02-02T00:00:00Z'
    result = validate_issue_maintenance(summary(rows, hist), rows)['2024-01']
    assert result['cohort']['pending'] == 1 and result['cohort']['reason'] == 'follow_up_pending'
    hist['observed_at'] = '2024-04-15T00:00:00Z'
    hist['events'] = [dict(hist['events'][1], at='2024-02-04T00:00:00Z')]
    hist['response_evidence']['comments'][2]['at'] = '2024-02-04T00:00:00Z'
    hist['response_evidence']['comments'][0]['at'] = '2024-02-04T00:00:00Z'
    result = validate_issue_maintenance(summary(rows, hist), rows)['2024-01']
    assert result['issue_cohort_close_rate'] == 0 and result['cohort']['unanswered'] == 1


def test_mismatch_and_tampering():
    hist, rows = example()
    hist['response_evidence']['issues'][1]['expected_count'] = 4
    value = summary(rows, hist)
    assert validate_issue_maintenance(value, rows)['2024-01']['cohort']['unknown'] == 1
    altered = deepcopy(value)
    altered['issue_maintenance']['periods'][0]['cohort']['unknown'] = 0
    with pytest.raises(ValueError):
        validate_issue_maintenance(altered, rows)
    evidence = altered['issue_maintenance']
    evidence['content_sha256'] = digest({k: v for k, v in evidence.items() if k != 'content_sha256'})
    with pytest.raises(ValueError):
        validate_issue_maintenance(altered, rows)


def test_legacy_unchanged():
    hist, rows = example()
    hist.pop('response_evidence')
    value = summary(rows, hist)
    assert 'cohort_basis' not in value['issue_maintenance']
    assert 'cohort' not in validate_issue_maintenance(value, rows)['2024-01']
