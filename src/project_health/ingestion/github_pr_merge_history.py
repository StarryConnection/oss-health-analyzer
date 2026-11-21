"""Conservative, two-pass GitHub public PR merge search evidence."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from urllib.request import build_opener

from .github_client import GitHubApiError, _NoPageRedirectHandler

PR_MERGE_BASIS = 'github_public_pr_merge_search_utc_v1'
PR_MERGE_FAILURES = frozenset({'window_partial', 'month_after_capture', 'capture_failed', 'search_incomplete', 'capture_limit', 'index_changed'})
_FIELDS = {'schema_version', 'basis', 'repo', 'source_run_id', 'repository_id', 'observed_at', 'window', 'periods', 'content_sha256'}


def _stamp(t):
    return t.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def _parse(s):
    if not isinstance(s, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', s):
        raise ValueError('invalid UTC timestamp')
    try:
        return datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError('invalid UTC timestamp') from exc


def _bounds(start, end):
    if any(not isinstance(v, datetime) or v.tzinfo is None or v.utcoffset() is None or v.microsecond for v in (start, end)) or start >= end:
        raise ValueError('invalid window')
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def _months(start, end):
    cur = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while cur < end:
        nxt = cur.replace(year=cur.year + (cur.month == 12), month=cur.month % 12 + 1)
        yield cur, nxt
        cur = nxt


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def _id(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(r'[1-9][0-9]*', str(value)):
        raise ValueError('invalid repository id')
    return str(value)


def validate_pr_merge_history(value, *, repo, run_id, repository_id, window_start, window_end):
    start, end = _bounds(window_start, window_end)
    rid = _id(repository_id)
    if not isinstance(value, dict) or set(value) != _FIELDS or type(value['schema_version']) is not int or value['schema_version'] != 1 or value['basis'] != PR_MERGE_BASIS or value['repo'] != repo or value['source_run_id'] != run_id or value['repository_id'] != rid:
        raise ValueError('invalid history identity')
    observed = _parse(value['observed_at'])
    if value['window'] != {'start': _stamp(start), 'end_exclusive': _stamp(end)}:
        raise ValueError('window mismatch')
    months = list(_months(start, end))
    periods = value['periods']
    if len(months) > 24 or not isinstance(periods, list) or len(periods) != len(months):
        raise ValueError('invalid periods')
    seen_numbers = set()
    for row, (begin, finish) in zip(periods, months, strict=True):
        if not isinstance(row, dict) or set(row) != {'period', 'status', 'reason', 'count', 'items'} or row['period'] != begin.strftime('%Y-%m'):
            raise ValueError('invalid period')
        if row['status'] == 'unavailable':
            if not isinstance(row['reason'], str) or row['reason'] not in PR_MERGE_FAILURES or row['count'] is not None or row['items'] != []:
                raise ValueError('invalid unavailable period')
            continue
        if row['status'] != 'observed' or row['reason'] is not None or type(row['count']) is not int or not isinstance(row['items'], list) or row['count'] != len(row['items']) or row['count'] > 1000 or begin < start or finish > end or finish > observed:
            raise ValueError('invalid observed period')
        previous = 0
        for item in row['items']:
            if (not isinstance(item, dict) or set(item) != {'number', 'created_at', 'merged_at'}
                    or type(item['number']) is not int or item['number'] <= previous or item['number'] in seen_numbers):
                raise ValueError('invalid item')
            created, merged = _parse(item['created_at']), _parse(item['merged_at'])
            if created > merged or not begin <= merged < finish or merged > observed:
                raise ValueError('invalid item time')
            previous = item['number']
            seen_numbers.add(previous)
    if value['content_sha256'] != _digest({k: v for k, v in value.items() if k != 'content_sha256'}):
        raise ValueError('invalid digest')
    return dict(value)


class _Failure(Exception):
    def __init__(self, reason):
        self.reason = reason


def _links(headers, initial, page, pages):
    get_all = getattr(headers, 'get_all', None)
    values = get_all('Link') if callable(get_all) else None
    raw = ','.join(values) if values is not None else headers.get('Link')
    if not raw:
        if page < pages:
            raise _Failure('search_incomplete')
        return
    relations = {}
    for part in raw.split(','):
        match = re.fullmatch(r'\s*<([^<>\s]+)>\s*;\s*rel="(first|prev|next|last)"\s*', part)
        if not match or match[2] in relations:
            raise _Failure('search_incomplete')
        url, rel = match.groups()
        p, original = urlsplit(url), urlsplit(initial)
        query, base = parse_qs(p.query, keep_blank_values=True), parse_qs(original.query, keep_blank_values=True)
        num = query.pop('page', ['1'])
        base.pop('page', None)
        if (p.scheme, p.netloc, p.path, p.fragment) != (original.scheme, original.netloc, original.path, '') or query != base or len(num) != 1 or not num[0].isdigit():
            raise _Failure('search_incomplete')
        relations[rel] = int(num[0])
    expected = {'first': 1, 'prev': page - 1, 'next': page + 1, 'last': pages}
    if any(n != expected[r] or n < 1 or n > pages for r, n in relations.items()) or (page < pages) != ('next' in relations):
        raise _Failure('search_incomplete')


def _scan(client, repo, begin, finish, max_pages, cancel_requested):
    last_day = (finish - timedelta(days=1)).strftime('%Y-%m-%d')
    params = {'q': f'repo:{repo} is:pr is:merged is:public merged:{begin:%Y-%m-%d}..{last_day}', 'sort': 'created', 'order': 'asc', 'per_page': 100}
    initial = client._build_url('/search/issues', params)
    items, total, page = [], None, 1
    opener = build_opener(_NoPageRedirectHandler())
    while True:
        if cancel_requested and cancel_requested():
            raise _Failure('capture_failed')
        url = client._build_url('/search/issues', {**params, 'page': page})
        try:
            payload, headers = client._request_json(url, opener=opener)
        except (GitHubApiError, OSError, ValueError):
            raise _Failure('capture_failed')
        if not isinstance(payload, dict) or type(payload.get('total_count')) is not int or payload['total_count'] < 0 or payload.get('incomplete_results') is not False or not isinstance(payload.get('items'), list):
            raise _Failure('search_incomplete')
        count = payload['total_count']
        if count > 1000 or (count + 99) // 100 > max_pages:
            raise _Failure('capture_limit')
        if total is not None and total != count:
            raise _Failure('index_changed')
        total = count
        pages = max(1, (total + 99) // 100)
        if len(payload['items']) != min(100, max(0, total - (page - 1) * 100)):
            raise _Failure('search_incomplete')
        _links(headers, initial, page, pages)
        for item in payload['items']:
            if not isinstance(item, dict) or type(item.get('number')) is not int or item['number'] <= 0 or not isinstance(item.get('repository_url'), str) or item['repository_url'].casefold() != f'https://api.github.com/repos/{repo}'.casefold() or not isinstance(item.get('pull_request'), dict) or not isinstance(item['pull_request'].get('url'), str) or item['pull_request']['url'].casefold() != f'https://api.github.com/repos/{repo}/pulls/{item["number"]}'.casefold():
                raise _Failure('search_incomplete')
            try:
                created, merged = _parse(item.get('created_at')), _parse(item['pull_request'].get('merged_at'))
            except ValueError:
                raise _Failure('search_incomplete')
            if created > merged or not begin <= merged < finish:
                raise _Failure('search_incomplete')
            items.append({'number': item['number'], 'created_at': _stamp(created), 'merged_at': _stamp(merged)})
        if page == pages:
            break
        page += 1
    items.sort(key=lambda item: item['number'])
    if len({item['number'] for item in items}) != len(items):
        raise _Failure('search_incomplete')
    return items


def capture_pr_merge_history(client, *, repo, run_id, repository_detail, window_start, window_end, max_pages=100, cancel_requested=None):
    start, end = _bounds(window_start, window_end)
    months = list(_months(start, end))
    try:
        rid = _id(repository_detail.get('id'))
    except (ValueError, AttributeError):
        return None
    if (getattr(client, 'base_url', '').rstrip('/') != 'https://api.github.com' or not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or repository_detail.get('private') is not False or str(repository_detail.get('full_name', '')).casefold() != repo.casefold() or len(months) > 24):
        return None
    if type(max_pages) is not int or max_pages <= 0:
        raise ValueError('invalid max_pages')
    client = copy.copy(client)
    client.max_retries = 0
    observed = datetime.now(timezone.utc).replace(microsecond=0)
    rows = []
    blocked = False
    for begin, finish in months:
        reason, items = None, []
        if begin < start or finish > end:
            reason = 'window_partial'
        elif finish > observed:
            reason = 'month_after_capture'
        elif blocked:
            reason = 'capture_failed'
        else:
            try:
                first = _scan(client, repo, begin, finish, max_pages, cancel_requested)
                second = _scan(client, repo, begin, finish, max_pages, cancel_requested)
                if first != second:
                    raise _Failure('index_changed')
                items = first
            except _Failure as exc:
                reason = exc.reason
                if reason == 'capture_failed':
                    blocked = True
        rows.append({'period': begin.strftime('%Y-%m'), 'status': 'unavailable' if reason else 'observed', 'reason': reason, 'count': None if reason else len(items), 'items': items})
    first_period_by_number = {}
    conflicting_periods = set()
    for row in rows:
        for item in row['items']:
            first = first_period_by_number.setdefault(item['number'], row['period'])
            if first != row['period']:
                conflicting_periods.update((first, row['period']))
    for row in rows:
        if row['period'] in conflicting_periods:
            row.update(status='unavailable', reason='index_changed', count=None, items=[])

    value = {'schema_version': 1, 'basis': PR_MERGE_BASIS, 'repo': repo, 'source_run_id': run_id, 'repository_id': rid, 'observed_at': _stamp(observed), 'window': {'start': _stamp(start), 'end_exclusive': _stamp(end)}, 'periods': rows}
    value['content_sha256'] = _digest(value)
    return validate_pr_merge_history(value, repo=repo, run_id=run_id, repository_id=rid, window_start=start, window_end=end)
