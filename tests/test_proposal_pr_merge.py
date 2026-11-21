import copy
import pytest
from project_health.analytics.pr_merge_history import build_pr_merge_summary, validate_pr_merge_summary, pr_merge_source, _digest
from project_health.ingestion.github_pr_merge_history import PR_MERGE_BASIS


def test_merge_month_evidence_and_integrity():
    history = {'schema_version': 1, 'basis': PR_MERGE_BASIS, 'repo': 'a/b', 'source_run_id': 'run', 'repository_id': '12', 'observed_at': '2024-05-01T00:00:00Z', 'window': {'start': '2024-01-01T00:00:00Z', 'end_exclusive': '2024-04-01T00:00:00Z'}, 'periods': [
        {'period': '2024-01', 'status': 'observed', 'reason': None, 'count': 2, 'items': [{'number': 1, 'created_at': '2023-12-30T00:00:00Z', 'merged_at': '2024-01-01T00:00:00Z'}, {'number': 2, 'created_at': '2024-01-04T00:00:00Z', 'merged_at': '2024-01-05T00:00:00Z'}]},
        {'period': '2024-02', 'status': 'observed', 'reason': None, 'count': 0, 'items': []},
        {'period': '2024-03', 'status': 'unavailable', 'reason': 'search_incomplete', 'count': None, 'items': []}], 'content_sha256': 'a' * 64}
    rows = [{'period': '2024-01', 'period_start': '2024-01-01T00:00:00Z', 'period_end': '2024-02-01T00:00:00Z'}, {'period': '2024-02', 'period_start': '2024-02-01T00:00:00Z', 'period_end': '2024-03-01T00:00:00Z'}]
    summary = {'schema_version': 1, 'repo': 'a/b', 'source_run_id': 'run', 'generated_at': '2024-05-02T00:00:00Z', 'source': {'requested_window': history['window']}, 'pr_merge_history': build_pr_merge_summary(history)}
    values = validate_pr_merge_summary(summary, rows)
    assert values['2024-01']['pr_repository_merge_mean_days'] == 1.5
    assert values['2024-02']['pr_repository_merged_count'] == 0
    assert values['2024-02']['pr_repository_merge_mean_days'] is None
    assert values['2024-03']['duration_total_seconds'] is None
    assert pr_merge_source(summary, values, ['2024-01'])['periods'] == [values['2024-01']]
    assert validate_pr_merge_summary({}, []) is None
    for mutate in ('mean', 'repo', 'window', 'missing_row'):
        altered = copy.deepcopy(summary)
        ev = altered['pr_merge_history']
        if mutate == 'mean': ev['periods'][0]['pr_repository_merge_mean_days'] = 4
        if mutate == 'repo': ev['repo'] = 'other/repo'
        if mutate == 'window': ev['window']['end_exclusive'] = '2024-05-01T00:00:00Z'
        ev['content_sha256'] = _digest({k: v for k, v in ev.items() if k != 'content_sha256'})
        with pytest.raises(ValueError):
            validate_pr_merge_summary(altered, rows[1:] if mutate == 'missing_row' else rows)
