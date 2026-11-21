"""Monthly, repository-wide GitHub pull request merge evidence."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import hashlib
import json
import math
import re
from typing import Any

from project_health.ingestion.github_pr_merge_history import PR_MERGE_BASIS, PR_MERGE_FAILURES, _months
from .issue_maintenance import _canonical, _time

PR_MERGE_METRICS = frozenset({'pr_repository_merged_count', 'pr_repository_merge_mean_days'})
_FIELDS = {'schema_version', 'basis', 'repo', 'source_run_id', 'repository_id', 'observed_at', 'window', 'history_sha256', 'periods', 'content_sha256'}
_PERIOD_FIELDS = {'period', 'status', 'reason', *PR_MERGE_METRICS, 'duration_total_seconds'}


def _digest(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def build_pr_merge_summary(history: Mapping[str, Any]) -> dict[str, Any]:
    periods = []
    for item in history['periods']:
        count = item['count']
        total = sum((_canonical(pr['merged_at']) - _canonical(pr['created_at'])).total_seconds() for pr in item['items']) if count is not None else None
        periods.append({'period': item['period'], 'status': item['status'], 'reason': item['reason'],
                        'pr_repository_merged_count': count, 'duration_total_seconds': total,
                        'pr_repository_merge_mean_days': total / count / 86400 if count else None})
    evidence = {key: history[key] for key in ('schema_version', 'basis', 'repo', 'source_run_id', 'repository_id', 'observed_at', 'window')}
    evidence.update(history_sha256=history['content_sha256'], periods=periods)
    return {**evidence, 'content_sha256': _digest(evidence)}


def validate_pr_merge_summary(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]] | None = None) -> dict[str, dict[str, Any]] | None:
    try:
        return _validate(summary, rows)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError('invalid PR merge evidence') from exc


def _validate(summary, rows):
    if 'pr_merge_history' not in summary:
        return None
    ev = summary['pr_merge_history']
    if not isinstance(ev, Mapping) or set(ev) != _FIELDS or type(ev['schema_version']) is not int or ev['schema_version'] != 1 or ev['basis'] != PR_MERGE_BASIS:
        raise ValueError('invalid PR merge evidence')
    for key in ('history_sha256', 'content_sha256'):
        if not isinstance(ev[key], str) or not re.fullmatch(r'[0-9a-f]{64}', ev[key]):
            raise ValueError('invalid PR merge digest')
    if ev['content_sha256'] != _digest({k: v for k, v in ev.items() if k != 'content_sha256'}):
        raise ValueError('PR merge digest mismatch')
    if type(summary.get('schema_version')) is not int or summary['schema_version'] != 1:
        raise ValueError('unsupported PR merge source')
    if ev['repo'] != summary.get('repo') or ev['source_run_id'] != summary.get('source_run_id'):
        raise ValueError('PR merge source mismatch')
    if not isinstance(ev['repository_id'], str) or not re.fullmatch(r'[1-9][0-9]*', ev['repository_id']):
        raise ValueError('invalid PR merge repository ID')
    identity = summary.get('repository_identity')
    if identity is not None and (identity.get('platform') != 'github' or str(identity.get('remote_id')) != ev['repository_id']):
        raise ValueError('PR merge repository identity mismatch')
    observed = _canonical(ev['observed_at'])
    if observed > _time(summary['generated_at']):
        raise ValueError('PR merge capture after generation')
    window = ev['window']
    source_window = summary['source']['requested_window']
    if not isinstance(window, Mapping) or set(window) != {'start', 'end_exclusive'}:
        raise ValueError('invalid PR merge window')
    start_window, end_window = _canonical(window['start']), _canonical(window['end_exclusive'])
    if start_window >= end_window or start_window != _time(source_window['start']) or end_window != _time(source_window['end_exclusive']):
        raise ValueError('PR merge window mismatch')
    periods = ev['periods']
    months = list(_months(start_window, end_window))
    if not isinstance(periods, list) or len(months) > 24 or len(periods) != len(months):
        raise ValueError('invalid PR merge periods')
    by_period = {row['period']: row for row in rows} if rows is not None else None
    if rows is not None and len(by_period) != len(rows):
        raise ValueError('duplicate metric periods')
    result = {}
    for item, (start, end) in zip(periods, months):
        period = start.strftime('%Y-%m')
        if not isinstance(item, Mapping) or set(item) != _PERIOD_FIELDS or item['period'] != period:
            raise ValueError('invalid PR merge period')
        if by_period is not None and item['status'] == 'observed':
            row = by_period.get(period)
            if row is None or _time(row.get('period_start')) != start or _time(row.get('period_end')) != end:
                raise ValueError('PR merge period does not match metrics')
        status, reason = item['status'], item['reason']
        count, mean, total = item['pr_repository_merged_count'], item['pr_repository_merge_mean_days'], item['duration_total_seconds']
        if status == 'observed':
            if reason is not None or start < start_window or end > end_window or end > observed or type(count) is not int or not 0 <= count <= 1000:
                raise ValueError('invalid observed PR merge period')
            if isinstance(total, bool) or not isinstance(total, (int, float)) or not math.isfinite(total) or total < 0:
                raise ValueError('invalid PR merge duration')
            if (not count and (total != 0 or mean is not None)) or (count and (isinstance(mean, bool) or not isinstance(mean, (int, float)) or not math.isfinite(mean) or mean != total / count / 86400)):
                raise ValueError('invalid PR merge mean')
        elif status == 'unavailable':
            if reason not in PR_MERGE_FAILURES or any(value is not None for value in (count, mean, total)):
                raise ValueError('invalid unavailable PR merge period')
        else:
            raise ValueError('invalid PR merge status')
        result[period] = dict(item)
    return result


def pr_merge_source(summary: Mapping[str, Any], validated_periods: Mapping[str, dict[str, Any]] | None, periods: Iterable[str]) -> dict[str, Any] | None:
    if validated_periods is None:
        return None
    ev = summary['pr_merge_history']
    return {**{key: ev[key] for key in ('basis', 'repository_id', 'observed_at', 'history_sha256')},
            'periods': [validated_periods[period] for period in periods]}
