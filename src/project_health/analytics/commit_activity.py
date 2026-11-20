"""Coverage-aware monthly commit intervals and author retention."""
from __future__ import annotations

import calendar
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from project_health.platforms import DEFAULT_URLS
from .active_development_days import derive_reasons
from .contributor_structure import _classify_author

COMMIT_ACTIVITY_METRICS = frozenset({'commit_mean_interval_days', 'commit_author_retention_rate'})
_FIELDS = {
    'schema_version', 'repo', 'source_run_id', 'repository_identity', 'commit_time_basis',
    'processed_commits_sha256', 'input_consistent', 'periods', 'content_sha256',
}
_INTERVAL = {'reason', 'sample_count', 'cross_month_count', 'mean_days'}
_AUTHOR_COUNTS = ('previous_count', 'current_count', 'retained_count', 'joined_count', 'inactive_count')
_AUTHORS = {'reason', 'previous_period', *_AUTHOR_COUNTS, 'retention_rate'}
_SECONDS_PER_DAY = 86400


def _digest(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _previous(period):
    year, month = map(int, period.split('-'))
    if year == 1 and month == 1:
        return None
    if month == 1:
        return f'{year - 1:04d}-12'
    return f'{year:04d}-{month - 1:02d}'


def _timestamp(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('timestamp needs timezone')
    return parsed.astimezone(timezone.utc)


@dataclass
class _Month:
    first: datetime
    last: datetime
    count: int = 0
    authors: set[str] = field(default_factory=set)
    identity_complete: bool = True


class CommitActivity:
    """Accumulate monthly extrema and matched author sets from normalized commits."""

    def __init__(self, repository_identity, window_start, window_end):
        self.platform = repository_identity['platform'] if repository_identity else 'github'
        self.instance_url = repository_identity['instance_url'] if repository_identity else DEFAULT_URLS['github']
        self.start, self.end = window_start, window_end
        self.months: dict[str, _Month] = {}
        self.ids: set[str] = set()
        self.consistent = True

    def observe(self, record):
        try:
            stamp = _timestamp(record['event_time'])
            record_id = record['record_id']
            if not isinstance(record_id, str) or not record_id.strip() or record_id in self.ids:
                raise ValueError('invalid or repeated commit ID')
            if self.start is None or self.end is None or not self.start <= stamp < self.end:
                raise ValueError('commit outside the source window')
            self.ids.add(record_id)
            period = f'{stamp.year:04d}-{stamp.month:02d}'
            bucket = self.months.get(period)
            if bucket is None:
                bucket = self.months[period] = _Month(stamp, stamp)
            bucket.count += 1
            bucket.first = min(bucket.first, stamp)
            bucket.last = max(bucket.last, stamp)
            key, classification = _classify_author(record['raw'], self.platform, self.instance_url)
            if classification == 'non_bot' and key is not None:
                bucket.authors.add(key)
            elif classification != 'bot':
                bucket.identity_complete = False
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            self.consistent = False

    def build(self, summary, rows, processed_commits_sha256):
        basis, reasons = derive_reasons(summary, rows)
        output = []
        previous_last = None
        previous_bucket = None
        previous_reason = None
        previous_row_period = None
        consistent = self.consistent and all(
            row['commit_count'] is None or row['commit_count'] == (
                self.months[row['period']].count if row['period'] in self.months else 0
            ) for row in rows
        )
        for row in rows:
            period, count = row['period'], row['commit_count']
            bucket = self.months.get(period)
            reason = reasons[period] if consistent else 'invalid_commit_records'
            interval = {'reason': reason, 'sample_count': None, 'cross_month_count': None, 'mean_days': None}
            authors = dict.fromkeys(_AUTHORS)
            authors.update(reason=reason, previous_period=_previous(period))
            if reason is None:
                cross_month = int(count > 0 and previous_last is not None)
                samples = max(count - 1, 0) + cross_month
                interval.update(sample_count=samples, cross_month_count=cross_month)
                if samples:
                    # The sum of adjacent time differences is last minus first.
                    first = previous_last if cross_month else bucket.first
                    interval['mean_days'] = (bucket.last - first).total_seconds() / _SECONDS_PER_DAY / samples
                else:
                    interval['reason'] = 'no_adjacent_commits'
                if previous_row_period is None or previous_row_period != authors['previous_period'] or previous_reason is not None:
                    authors['reason'] = 'previous_month_unavailable'
                elif (bucket and not bucket.identity_complete) or (previous_bucket and not previous_bucket.identity_complete):
                    authors['reason'] = 'author_identity_incomplete'
                else:
                    prior = previous_bucket.authors if previous_bucket else set()
                    current = bucket.authors if bucket else set()
                    retained = len(prior & current)
                    authors.update(
                        previous_count=len(prior), current_count=len(current), retained_count=retained,
                        joined_count=len(current) - retained, inactive_count=len(prior) - retained,
                        retention_rate=retained / len(prior) if prior else None,
                        reason=None if prior else 'no_previous_authors',
                    )
            output.append({'period': period, 'commit_count': count, 'interval': interval, 'authors': authors})
            if bucket:
                previous_last = bucket.last
            previous_bucket, previous_reason, previous_row_period = bucket, reasons[period], period
        value = {
            'schema_version': 1, 'repo': summary['repo'], 'source_run_id': summary['source_run_id'],
            'repository_identity': summary.get('repository_identity'), 'commit_time_basis': basis,
            'processed_commits_sha256': processed_commits_sha256, 'input_consistent': consistent, 'periods': output,
        }
        value['content_sha256'] = _digest(value)
        return value


def validate_commit_activity(summary, rows=None):
    """Check the aggregate against its curated summary and optional source metric rows."""
    if 'commit_activity' not in summary:
        return None
    value = summary['commit_activity']
    if (not isinstance(value, dict) or set(value) != _FIELDS
            or type(value['schema_version']) is not int or value['schema_version'] != 1
            or type(value['input_consistent']) is not bool):
        raise ValueError('invalid commit activity fields')
    for field in ('content_sha256', 'processed_commits_sha256'):
        if not isinstance(value[field], str) or not re.fullmatch(r'[0-9a-f]{64}', value[field]):
            raise ValueError('invalid commit activity digest')
    if _digest({k: v for k, v in value.items() if k != 'content_sha256'}) != value['content_sha256']:
        raise ValueError('commit activity digest mismatch')
    for key in ('repo', 'source_run_id', 'repository_identity'):
        if json.dumps(value[key], sort_keys=True) != json.dumps(summary.get(key), sort_keys=True):
            raise ValueError('commit activity scope mismatch')
    periods = value['periods']
    if not isinstance(periods, list):
        raise ValueError('invalid periods')
    if rows is None:
        rows = [{'period': p['period'], 'commit_count': p['commit_count']} for p in periods]
    if len(rows) != len(periods) or len(rows) != summary['period_count']:
        raise ValueError('period count mismatch')
    basis, reasons = derive_reasons(summary, rows)
    if value['commit_time_basis'] != basis:
        raise ValueError('basis mismatch')
    result = {}
    prior = None
    total = 0
    observed_before = False
    for item, row in zip(periods, rows):
        if not isinstance(item, dict) or set(item) != {'period', 'commit_count', 'interval', 'authors'} or item['period'] != row['period']:
            raise ValueError('invalid period')
        period, count = item['period'], item['commit_count']
        if (not isinstance(period, str) or not re.fullmatch(r'(?!0000)[0-9]{4}-(0[1-9]|1[0-2])', period)
                or (prior and _previous(period) != prior)):
            raise ValueError('invalid month sequence')
        if count != row['commit_count'] or (count is not None and (type(count) is not int or count < 0)):
            raise ValueError('invalid commit count')
        if count is not None:
            total += count
        interval, authors = item['interval'], item['authors']
        if (not isinstance(interval, dict) or set(interval) != _INTERVAL or not isinstance(authors, dict)
                or set(authors) != _AUTHORS or authors['previous_period'] != _previous(period)):
            raise ValueError('invalid activity structure')
        reason = 'invalid_commit_records' if not value['input_consistent'] else reasons[period]
        if reason:
            if (interval['reason'] != reason or authors['reason'] != reason
                    or any(interval[k] is not None for k in _INTERVAL - {'reason'})
                    or any(authors[k] is not None for k in _AUTHORS - {'reason', 'previous_period'})):
                raise ValueError('unavailable activity must be unknown')
        else:
            n, cross, mean = interval['sample_count'], interval['cross_month_count'], interval['mean_days']
            if (type(n) is not int or type(cross) is not int or cross not in (0, 1)
                    or n != max(count - 1, 0) + cross or (count == 0 and cross)):
                raise ValueError('invalid interval sample counts')
            if count and observed_before is not None and cross != int(observed_before):
                raise ValueError('invalid cross-month interval count')
            if n == 0:
                if mean is not None or interval['reason'] != 'no_adjacent_commits':
                    raise ValueError('invalid empty interval')
            elif interval['reason'] is not None or type(mean) not in (float, int) or not math.isfinite(mean) or mean < 0:
                raise ValueError('invalid mean interval')
            if n:
                window = summary['source']['requested_window']
                if cross:
                    bound = (_timestamp(window['end_exclusive']) - _timestamp(window['start'])).total_seconds() / _SECONDS_PER_DAY
                else:
                    bound = calendar.monthrange(*map(int, period.split('-')))[1]
                if mean > bound / n:
                    raise ValueError('mean interval exceeds source window')
            author_reason = authors['reason']
            prior_complete = prior is not None and prior == authors['previous_period'] and reasons[prior] is None
            if author_reason in ('previous_month_unavailable', 'author_identity_incomplete'):
                if any(authors[k] is not None for k in _AUTHORS - {'reason', 'previous_period'}):
                    raise ValueError('invalid unknown authors')
                if prior_complete != (author_reason == 'author_identity_incomplete'):
                    raise ValueError('author reason does not match previous month coverage')
            elif author_reason in (None, 'no_previous_authors'):
                if not prior_complete:
                    raise ValueError('previous month unavailable')
                previous_count, current_count, retained, joined, inactive = counts = [authors[k] for k in _AUTHOR_COUNTS]
                if (any(type(count) is not int or count < 0 for count in counts)
                        or retained + inactive != previous_count or retained + joined != current_count
                        or current_count > count or previous_count > result[prior]['commit_count']):
                    raise ValueError('invalid author counts')
                prior_observation = result[prior]['authors']['current_count']
                if prior_observation is not None and prior_observation != previous_count:
                    raise ValueError('inconsistent author count across months')
                rate = authors['retention_rate']
                if previous_count == 0:
                    if author_reason != 'no_previous_authors' or rate is not None:
                        raise ValueError('invalid empty author denominator')
                elif author_reason is not None or type(rate) not in (int, float) or rate != retained / previous_count:
                    raise ValueError('invalid retention rate')
            else:
                raise ValueError('invalid author reason')
        result[period] = item
        prior = period
        if count is None:
            if not observed_before:
                observed_before = None
        elif count:
            observed_before = True
    if periods:
        if summary['period_start'][:7] != periods[0]['period'] or _previous(summary['period_end'][:7]) != periods[-1]['period']:
            raise ValueError('period bounds mismatch')
    if all(p['commit_count'] is not None for p in periods) and summary['totals']['commit_count'] != total:
        raise ValueError('commit total mismatch')
    if any(p['commit_count'] is None for p in periods) and summary['totals']['commit_count'] is not None:
        raise ValueError('unknown commit total mismatch')
    return result


def commit_activity_source(summary, activity, periods):
    if activity is None:
        return None
    source = summary['commit_activity']
    return {'commit_time_basis': source['commit_time_basis'],
            'processed_commits_sha256': source['processed_commits_sha256'],
            'periods': [activity[period] for period in periods]}
