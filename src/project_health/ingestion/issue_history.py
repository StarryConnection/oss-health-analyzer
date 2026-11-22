"""Conservative, bounded GitHub issue lifecycle evidence."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit

from .github_client import GitHubApiError

ISSUE_HISTORY_BASIS = 'github_visible_issue_lifecycle_v1'
ISSUE_HISTORY_FAILURES = frozenset({'unsupported_repository', 'capture_failed', 'capture_limit', 'history_unverifiable'})
ISSUE_FOLLOW_UP_DAYS = 30
_LIMIT = 10_000
_PAGES = 100
MAX_ISSUE_HISTORY_MONTHS = 1200
_COMMON = {'schema_version', 'basis', 'status', 'repo', 'source_run_id', 'repository_id', 'observed_at', 'reason', 'content_sha256'}


def _timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', value):
        raise ValueError('invalid timestamp')
    return datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def _positive(value):
    return type(value) is int and value > 0


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')).hexdigest()


def _comment_since(window_start):
    return max(window_start, datetime.min.replace(tzinfo=timezone.utc) + timedelta(seconds=1)) - timedelta(seconds=1)


def validate_issue_history(value, *, repo: str, run_id: str, repository_id: str | None = None, window_start=None, window_end=None, per_page=None, max_pages=None) -> dict:
    if not isinstance(value, dict):
        raise ValueError('invalid issue history')
    status = value.get('status')
    fields = _COMMON | ({'pages', 'issues', 'events'} if status == 'complete' else set())
    if status == 'complete' and 'response_evidence' in value:
        fields.add('response_evidence')
    if set(value) != fields or type(value.get('schema_version')) is not int or value['schema_version'] != 1 or value.get('basis') != ISSUE_HISTORY_BASIS or not isinstance(status, str) or status not in {'complete', 'unavailable'}:
        raise ValueError('invalid issue history fields')
    rid = value['repository_id']
    if value['repo'] != repo or value['source_run_id'] != run_id or (rid is not None and (not isinstance(rid, str) or not re.fullmatch(r'[1-9][0-9]*', rid))) or (repository_id is not None and rid != repository_id):
        raise ValueError('invalid issue history identity')
    observed = _timestamp(value['observed_at'])
    if value['content_sha256'] != _digest({k: v for k, v in value.items() if k != 'content_sha256'}):
        raise ValueError('invalid issue history digest')
    if status == 'unavailable':
        if not isinstance(value['reason'], str) or value['reason'] not in ISSUE_HISTORY_FAILURES:
            raise ValueError('invalid issue history reason')
        return dict(value)
    if value['reason'] is not None or rid is None:
        raise ValueError('invalid completed issue history')
    pages, issues, events = value['pages'], value['issues'], value['events']
    if not isinstance(pages, dict) or set(pages) != {'issues', 'events'} or any(not _positive(n) or n > _PAGES for n in pages.values()) or not isinstance(issues, list) or not isinstance(events, list) or len(issues) > _LIMIT or len(events) > _LIMIT:
        raise ValueError('invalid issue history counts')
    by_id, numbers = {}, set()
    for issue in issues:
        if not isinstance(issue, dict) or set(issue) != {'id', 'number', 'created_at', 'state', 'closed_at'} or not _positive(issue['id']) or not _positive(issue['number']) or issue['id'] in by_id or issue['number'] in numbers:
            raise ValueError('invalid issue')
        created = _timestamp(issue['created_at'])
        if created > observed or not isinstance(issue['state'], str) or issue['state'] not in {'open', 'closed'} or (issue['state'] == 'open' and issue['closed_at'] is not None):
            raise ValueError('invalid issue state')
        if issue['state'] == 'closed' and (issue['closed_at'] is None or not created <= _timestamp(issue['closed_at']) <= observed):
            raise ValueError('invalid close time')
        by_id[issue['id']] = issue
        numbers.add(issue['number'])
    histories, event_ids = {key: [] for key in by_id}, set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {'id', 'issue_id', 'type', 'at'} or not _positive(event['id']) or event['id'] in event_ids or not _positive(event['issue_id']) or event['issue_id'] not in by_id or not isinstance(event['type'], str) or event['type'] not in {'closed', 'reopened'}:
            raise ValueError('invalid issue event')
        at = _timestamp(event['at'])
        if not _timestamp(by_id[event['issue_id']]['created_at']) <= at <= observed:
            raise ValueError('invalid event time')
        event_ids.add(event['id'])
        histories[event['issue_id']].append(event)
    for key, issue in by_id.items():
        state, last_at, last_close = 'open', None, None
        for event in sorted(histories[key], key=lambda item: item['at']):
            if event['at'] == last_at or (event['type'] == 'closed' and state != 'open') or (event['type'] == 'reopened' and state != 'closed'):
                raise ValueError('unverifiable issue lifecycle')
            state = 'closed' if event['type'] == 'closed' else 'open'
            if state == 'closed':
                last_close = event['at']
            last_at = event['at']
        if state != issue['state']:
            raise ValueError('issue lifecycle mismatch')
        if state == 'closed' and last_close != issue['closed_at']:
            # GitHub can record the closure event one second after updating closed_at.
            # Accept the lag only when both timestamps yield the same scoring boundaries.
            event_time = _timestamp(last_close)
            recorded_close = _timestamp(issue['closed_at'])
            created = _timestamp(issue['created_at'])
            follow_up = timedelta(days=ISSUE_FOLLOW_UP_DAYS)
            if (event_time - recorded_close != timedelta(seconds=1)
                    or (event_time.year, event_time.month) != (recorded_close.year, recorded_close.month)
                    or (event_time - created < follow_up) != (recorded_close - created < follow_up)):
                raise ValueError('issue lifecycle mismatch')
    if 'response_evidence' in value:
        _validate_response(value['response_evidence'], by_id, observed, window_start, window_end, per_page, max_pages)
    return dict(value)


def _validate_response(response, by_id, observed, window_start, window_end, per_page, max_pages):
    if not isinstance(response, dict):
        raise ValueError('invalid response evidence')
    if response.get('status') == 'unavailable':
        if set(response) != {'status', 'reason'} or response['reason'] not in {'capture_failed', 'capture_limit', 'history_unverifiable'}:
            raise ValueError('invalid response failure')
        return
    if set(response) != {'status', 'reason', 'since', 'pages', 'issues', 'comments'} or response['status'] != 'complete' or response['reason'] is not None:
        raise ValueError('invalid response fields')
    since = _timestamp(response['since'])
    pages, issues, comments = response['pages'], response['issues'], response['comments']
    if not _positive(pages) or pages > _PAGES or (max_pages is not None and pages > max_pages) or not isinstance(issues, list) or not isinstance(comments, list) or len(issues) > _LIMIT or len(comments) > _LIMIT or (per_page is not None and len(comments) > pages * per_page):
        raise ValueError('invalid response counts')
    if window_start is not None and since != _comment_since(window_start):
        raise ValueError('response start does not match the cohort window')
    ids = set()
    for item in issues:
        if not isinstance(item, dict) or set(item) != {'issue_id', 'author_id', 'expected_count'} or not _positive(item['issue_id']) or item['issue_id'] not in by_id or item['issue_id'] in ids or (item['author_id'] is not None and not _positive(item['author_id'])) or (item['expected_count'] is not None and (type(item['expected_count']) is not int or item['expected_count'] < 0)):
            raise ValueError('invalid response issue')
        ids.add(item['issue_id'])
    if window_start is not None and window_end is not None:
        expected = {key for key, item in by_id.items() if window_start <= _timestamp(item['created_at']) < window_end}
        if ids != expected:
            raise ValueError('response cohort mismatch')
    seen = set()
    for item in comments:
        if not isinstance(item, dict) or set(item) != {'id', 'issue_id', 'at', 'author_id', 'kind'} or not _positive(item['id']) or item['id'] in seen or not _positive(item['issue_id']) or item['issue_id'] not in ids or (item['author_id'] is not None and not _positive(item['author_id'])) or item['kind'] not in {'user', 'excluded', 'unknown'} or (item['kind'] == 'user' and item['author_id'] is None):
            raise ValueError('invalid response comment')
        at = _timestamp(item['at'])
        if not _timestamp(by_id[item['issue_id']]['created_at']) <= at <= observed:
            raise ValueError('invalid response time')
        seen.add(item['id'])


def capture_issue_history(client, *, repo, run_id, repository_detail, supported, per_page=100,
                          max_pages=100, cancel_requested=None, capture_limit=False, window_start=None, window_end=None):
    observed = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    raw_id = repository_detail.get('id') if isinstance(repository_detail, dict) else None
    rid = str(raw_id) if (type(raw_id) is int and raw_id > 0) or (isinstance(raw_id, str) and re.fullmatch(r'[1-9][0-9]*', raw_id)) else None
    value = {'schema_version': 1, 'basis': ISSUE_HISTORY_BASIS, 'status': 'unavailable', 'repo': repo, 'source_run_id': run_id, 'repository_id': rid, 'observed_at': observed, 'reason': 'unsupported_repository'}
    def finish():
        value['content_sha256'] = _digest(value)
        return validate_issue_history(value, repo=repo, run_id=run_id)
    if not supported or rid is None:
        return finish()
    if capture_limit:
        value['reason'] = 'capture_limit'
        return finish()
    path = '/repos/' + '/'.join(quote(part, safe='') for part in repository_detail['full_name'].split('/')) + '/issues'
    counts = {}

    def read_rows(kind, suffix, params):
        pages = fetched = 0
        next_url = None
        for page in client.stream_pages(path + suffix, params={**params, 'per_page': per_page},
                                        max_pages=min(max_pages, _PAGES),
                                        pagination_alias=f'/repositories/{rid}/issues{suffix}'):
            if cancel_requested and cancel_requested():
                raise GitHubApiError('GitHub collection cancelled')
            pages += 1
            fetched += len(page['records'])
            if fetched > _LIMIT:
                raise OverflowError('capture limit')
            yield from page['records']
            next_url = page['next_url']
        if not pages or next_url is not None:
            raise ValueError('incomplete pages')
        counts[kind] = pages

    try:
        cutoff = _timestamp(observed)
        issues, all_issue_ids, opener_metadata, pr_numbers = [], set(), {}, set()
        for row in read_rows('issues', '', {'state': 'all', 'sort': 'created', 'direction': 'asc'}):
            if not _positive(row.get('id')) or row['id'] in all_issue_ids:
                raise ValueError('invalid or duplicate issue id')
            all_issue_ids.add(row['id'])
            if 'pull_request' in row:
                if _positive(row.get('number')):
                    pr_numbers.add(row['number'])
                continue
            if _timestamp(row.get('updated_at')) > cutoff:
                raise ValueError('issue changed during capture')
            issues.append({k: row.get(k) for k in ('id', 'number', 'created_at', 'state', 'closed_at')})
            user = row.get('user')
            author = user.get('id') if isinstance(user, dict) and _positive(user.get('id')) else None
            count = row.get('comments')
            opener_metadata[row['id']] = {'issue_id': row['id'], 'author_id': author,
                                          'expected_count': count if type(count) is int and count >= 0 else None}
        events = []
        all_event_ids = set()
        for row in read_rows('events', '/events', {}):
            if not _positive(row.get('id')) or row['id'] in all_event_ids:
                raise ValueError('invalid or duplicate event id')
            all_event_ids.add(row['id'])
            issue = row.get('issue')
            if not isinstance(issue, dict):
                raise ValueError('missing event issue')
            if 'pull_request' in issue:
                continue
            kind = row.get('event')
            if not isinstance(kind, str) or not kind or kind in {'transferred', 'converted', 'converted_to_discussion', 'converted_to_issue'}:
                raise ValueError('unsupported issue history')
            if kind in {'closed', 'reopened'}:
                events.append({'id': row['id'], 'issue_id': issue.get('id'), 'type': kind, 'at': row.get('created_at')})
        value.update(status='complete', reason=None, pages=dict(counts), issues=issues, events=events)
        # Validate lifecycle first so reply failures never invalidate closure evidence.
        finish()
        value.pop('content_sha256')
        response = _capture_response(read_rows, counts, opener_metadata, issues, pr_numbers, repository_detail['full_name'], rid,
                                     cutoff, window_start, window_end, cancel_requested, getattr(client, 'base_url', 'https://api.github.com'))
        try:
            _validate_response(response, {issue['id']: issue for issue in issues}, cutoff, window_start, window_end, per_page, max_pages)
        except (ValueError, TypeError, KeyError):
            response = {'status': 'unavailable', 'reason': 'history_unverifiable'}
        value['response_evidence'] = response
        return finish()
    except GitHubApiError as exc:
        if cancel_requested and cancel_requested():
            raise GitHubApiError('GitHub collection cancelled') from exc
        reason = 'capture_limit' if 'pagination limit' in str(exc) else 'capture_failed'
    except OverflowError:
        reason = 'capture_limit'
    except (ValueError, TypeError, KeyError):
        reason = 'history_unverifiable'
    except Exception:
        if cancel_requested and cancel_requested():
            raise GitHubApiError('GitHub collection cancelled')
        reason = 'capture_failed'
    value = {k: v for k, v in value.items() if k in _COMMON and k != 'content_sha256'}
    value.update(status='unavailable', reason=reason)
    return finish()


def _capture_response(read_rows, counts, opener_metadata, issues, pr_numbers, full_name, rid, cutoff, window_start, window_end, cancel_requested, base_url):
    try:
        if window_start is None or window_end is None:
            raise ValueError('missing window')
        since_text = _comment_since(window_start).isoformat(timespec='seconds').replace('+00:00', 'Z')
        cohort = [item for item in issues if window_start <= _timestamp(item['created_at']) < window_end]
        by_number = {item['number']: item for item in cohort}
        all_numbers = {item['number'] for item in issues} | pr_numbers
        metadata = [opener_metadata[item['id']] for item in cohort]
        comments, seen = [], set()
        base = urlsplit(base_url)
        base_path = base.path.rstrip('/')
        named = (base_path + '/repos/' + full_name + '/issues/').casefold()
        numeric = base_path + '/repositories/' + rid + '/issues/'
        for row in read_rows('comments', '/comments', {'sort': 'created', 'direction': 'asc', 'since': since_text}):
            if not isinstance(row, dict) or not _positive(row.get('id')) or row['id'] in seen:
                raise ValueError('invalid comment id')
            seen.add(row['id'])
            at = _timestamp(row.get('created_at'))
            url = row.get('issue_url')
            if not isinstance(url, str):
                raise ValueError('missing issue URL')
            parsed = urlsplit(url)
            path = parsed.path
            prefix = next((p for p in (named, numeric) if path.casefold().startswith(p)), None)
            number_text = path[len(prefix):] if prefix else ''
            if (parsed.scheme, parsed.netloc) != (base.scheme, base.netloc) or parsed.query or parsed.fragment or not number_text.isascii() or not number_text.isdecimal() or not _positive(int(number_text)):
                raise ValueError('invalid issue URL')
            number = int(number_text)
            if number not in all_numbers:
                raise ValueError('unmatched issue URL')
            if number not in by_number or at > cutoff:
                continue
            issue = by_number[number]
            if at < _timestamp(issue['created_at']):
                raise ValueError('comment before issue')
            user = row.get('user')
            author = user.get('id') if isinstance(user, dict) and _positive(user.get('id')) else None
            if row.get('performed_via_github_app') is not None or row.get('minimized') is True or row.get('is_minimized') is True or (isinstance(user, dict) and user.get('type') == 'Bot'):
                kind = 'excluded'
            elif isinstance(user, dict) and user.get('type') == 'User' and author is not None:
                kind = 'user'
            else:
                kind = 'unknown'
            comments.append({'id': row['id'], 'issue_id': issue['id'], 'at': row['created_at'], 'author_id': author, 'kind': kind})
        return {'status': 'complete', 'reason': None, 'since': since_text, 'pages': counts['comments'], 'issues': metadata, 'comments': comments}
    except GitHubApiError as exc:
        if cancel_requested and cancel_requested():
            raise
        reason = 'capture_limit' if 'pagination limit' in str(exc) else 'capture_failed'
    except OverflowError:
        reason = 'capture_limit'
    except (ValueError, TypeError, KeyError):
        reason = 'history_unverifiable'
    except Exception:
        if cancel_requested and cancel_requested():
            raise GitHubApiError('GitHub collection cancelled')
        reason = 'capture_failed'
    return {'status': 'unavailable', 'reason': reason}
