from datetime import datetime, timezone
import copy
import pytest
from project_health.analytics.commit_activity import CommitActivity, validate_commit_activity, _digest
from test_active_development_days_validation import fixture


def test_intervals_retention_and_tampering():
    summary, _, *_ = fixture()
    summary.update(period_count=2, period_start='2024-02-01T00:00:00Z', period_end='2024-04-01T00:00:00Z', totals={'commit_count': 3})
    rows = [{'period': '2024-02', 'commit_count': 2}, {'period': '2024-03', 'commit_count': 1}]
    builder = CommitActivity(None, datetime(2024, 2, 1, tzinfo=timezone.utc), datetime(2024, 4, 1, tzinfo=timezone.utc))
    for ident, stamp, author in [('a', '2024-02-29T23:00:00Z', 1), ('b', '2024-03-01T00:00:00+01:00', 2), ('c', '2024-03-01T23:00:00Z', 1)]:
        builder.observe({'record_id': ident, 'event_time': stamp, 'raw': {'author': {'id': author, 'type': 'User'}}})
    summary['commit_activity'] = builder.build(summary, rows, 'a' * 64)
    result = validate_commit_activity(summary, rows)
    assert result['2024-02']['interval']['mean_days'] == 0
    assert result['2024-03']['interval']['mean_days'] == 1
    assert result['2024-03']['authors']['retention_rate'] == 0.5
    assert validate_commit_activity(summary) == result
    bad = copy.deepcopy(summary)
    bad['commit_activity']['periods'][1]['authors']['retained_count'] = True
    bad['commit_activity']['content_sha256'] = _digest({k: v for k, v in bad['commit_activity'].items() if k != 'content_sha256'})
    with pytest.raises(ValueError):
        validate_commit_activity(bad, rows)


def test_duplicate_records_make_all_unknown():
    summary, rows, *_ = fixture()
    summary.update(period_count=2, period_start='2024-02-01T00:00:00Z', period_end='2024-04-01T00:00:00Z', totals={'commit_count': 2})
    builder = CommitActivity(None, datetime(2024, 2, 1, tzinfo=timezone.utc), datetime(2024, 4, 1, tzinfo=timezone.utc))
    record = {'record_id': 'a', 'event_time': '2024-02-01T00:00:00Z', 'raw': {'author': {'id': 1, 'type': 'User'}}}
    builder.observe(record)
    builder.observe(record)
    summary['commit_activity'] = builder.build(summary, rows, 'a' * 64)
    assert not summary['commit_activity']['input_consistent']
    assert all(row['interval']['reason'] == 'invalid_commit_records' for row in validate_commit_activity(summary).values())


def test_null_extension_and_invalid_mean_are_rejected():
    summary, rows, *_ = fixture()
    summary.update(period_count=2, period_start='2024-02-01T00:00:00Z', period_end='2024-04-01T00:00:00Z', totals={'commit_count': 2})
    summary['commit_activity'] = None
    with pytest.raises(ValueError):
        validate_commit_activity(summary, rows)
    builder = CommitActivity(None, datetime(2024, 2, 1, tzinfo=timezone.utc), datetime(2024, 4, 1, tzinfo=timezone.utc))
    for ident in ('a', 'b'):
        builder.observe({'record_id': ident, 'event_time': '2024-02-01T00:00:00Z', 'raw': {'author': {'id': 1, 'type': 'User'}}})
    summary['commit_activity'] = builder.build(summary, rows, 'a' * 64)
    summary['commit_activity']['periods'][0]['interval']['mean_days'] = 30
    summary['commit_activity']['content_sha256'] = _digest({k: v for k, v in summary['commit_activity'].items() if k != 'content_sha256'})
    with pytest.raises(ValueError):
        validate_commit_activity(summary)


def test_first_supported_month_has_no_predecessor(monkeypatch):
    import project_health.analytics.commit_activity as module
    monkeypatch.setattr(module, 'derive_reasons', lambda summary, rows: ('basis', {r['period']: None for r in rows}))
    summary = {'repo': 'x/y', 'source_run_id': 'run', 'period_count': 1, 'period_start': '0001-01-01', 'period_end': '0001-02-01', 'totals': {'commit_count': 0}}
    rows = [{'period': '0001-01', 'commit_count': 0}]
    builder = CommitActivity(None, datetime(1, 1, 1, tzinfo=timezone.utc), datetime(1, 2, 1, tzinfo=timezone.utc))
    summary['commit_activity'] = builder.build(summary, rows, 'a' * 64)
    assert validate_commit_activity(summary)['0001-01']['authors']['reason'] == 'previous_month_unavailable'


def test_v2_partial_commit_count_unknown():
    from test_health_candidate import _v2_source
    from project_health.platforms import repository_identity
    identity = repository_identity('github', 'https://github.com', 123, 'x/y', 'public')
    source = _v2_source('2024-02-01T00:00:00Z', '2024-03-01T00:00:00Z')
    source['resources']['commits']['collection'].update(status='incomplete', end_reached=False, reason='synthetic partial collection')
    summary = {'schema_version': 2, 'repo': 'x/y', 'source_run_id': 'run', 'repository_identity': identity, 'source': source, 'period_count': 1, 'period_start': '2024-02-01T00:00:00Z', 'period_end': '2024-03-01T00:00:00Z', 'totals': {'commit_count': None}}
    rows = [{'period': '2024-02', 'commit_count': None}]
    builder = CommitActivity(identity, datetime(2024, 2, 1, tzinfo=timezone.utc), datetime(2024, 3, 1, tzinfo=timezone.utc))
    builder.observe({'record_id': 'a', 'event_time': '2024-02-01T00:00:00Z', 'raw': {'author': {'id': 1, 'type': 'User'}}})
    summary['commit_activity'] = builder.build(summary, rows, 'a' * 64)
    result = validate_commit_activity(summary)
    assert result['2024-02']['interval']['reason'] in ('coverage_incomplete', 'commit_time_basis_unknown')
    assert result['2024-02']['commit_count'] is None
