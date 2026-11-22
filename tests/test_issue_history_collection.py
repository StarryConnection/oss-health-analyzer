import copy

import pytest

from project_health.ingestion.issue_history import capture_issue_history, validate_issue_history, _digest


class Client:
    def __init__(self, issues, events):
        self.rows = [issues, events]
        self.calls = []

    def stream_pages(self, path, *, params, max_pages, pagination_alias):
        self.calls.append((path, params, max_pages))
        yield {'records': self.rows[len(self.calls)-1], 'next_url': None}


def collect(issues, events, **kwargs):
    client = Client(issues, events)
    value = capture_issue_history(client, repo='owner/repo', run_id='run',
        repository_detail={'id': 10, 'full_name': 'owner/repo'}, supported=True, **kwargs)
    return value, client


def issue(state='closed', closed_at='2020-01-03T00:00:00Z'):
    return {'id': 1, 'number': 1, 'created_at': '2020-01-01T00:00:00Z',
            'updated_at': '2020-01-03T00:00:00Z', 'state': state, 'closed_at': closed_at,
            'body': 'secret'}


def event(eid=3, kind='closed', at='2020-01-03T00:00:00Z'):
    return {'id': eid, 'event': kind, 'created_at': at, 'issue': {'id': 1}, 'actor': {'login': 'secret'}}


def test_capture_and_independent_validation():
    result, client = collect([issue()], [event()])
    assert result['status'] == 'complete'
    assert len(client.calls) == 2
    assert client.calls[0][1]['state'] == 'all'
    assert 'secret' not in str(result)
    assert validate_issue_history(result, repo='owner/repo', run_id='run', repository_id='10') == result
    altered = copy.deepcopy(result)
    altered['events'][0]['type'] = 'reopened'
    altered['content_sha256'] = _digest({k: v for k, v in altered.items() if k != 'content_sha256'})
    try:
        validate_issue_history(altered, repo='owner/repo', run_id='run')
    except ValueError:
        pass
    else:
        raise AssertionError('invalid lifecycle accepted')


def test_unverifiable_and_limit():
    result, _ = collect([issue()], [])
    assert result['reason'] == 'history_unverifiable'
    result, _ = collect([issue()], [event(), event(4, 'reopened')])
    assert result['reason'] == 'history_unverifiable'
    result, client = collect([], [], capture_limit=True)
    assert result['reason'] == 'capture_limit' and not client.calls


@pytest.mark.parametrize(('recorded_close', 'event_time', 'expected_status'), [
    ('2020-01-03T00:00:00Z', '2020-01-03T00:00:00Z', 'complete'),
    ('2020-01-03T00:00:00Z', '2020-01-03T00:00:01Z', 'complete'),
    ('2020-01-03T00:00:01Z', '2020-01-03T00:00:00Z', 'unavailable'),
    ('2020-01-03T00:00:00Z', '2020-01-03T00:00:02Z', 'unavailable'),
    ('2020-01-31T23:59:59Z', '2020-02-01T00:00:00Z', 'unavailable'),
    ('2020-01-30T23:59:59Z', '2020-01-31T00:00:00Z', 'unavailable'),
])
def test_reconcile_close_time_only_within_scoring_boundaries(recorded_close, event_time, expected_status):
    result, _ = collect([issue(closed_at=recorded_close)], [event(at=event_time)])
    assert result['status'] == expected_status
    if expected_status == 'complete':
        assert result['issues'][0]['closed_at'] == recorded_close
        assert result['events'][0]['at'] == event_time
    else:
        assert result['reason'] == 'history_unverifiable'


def test_numeric_pagination_alias_is_bound_to_repository():
    from project_health.ingestion.github_client import GitHubClient, GitHubApiError

    for numeric_id, succeeds in [('10', True), ('11', False)]:
        client = GitHubClient(max_retries=0)
        urls = []
        def request(url, *, opener=None):
            urls.append(url)
            if len(urls) == 1:
                return [], {'Link': f'<https://api.github.com/repositories/{numeric_id}/issues?state=all&per_page=100&page=2>; rel="next"'}
            return [], {}
        client._request_json = request
        pages = client.stream_pages('/repos/owner/repo/issues', params={'state': 'all', 'per_page': 100},
                                    pagination_alias='/repositories/10/issues')
        if succeeds:
            assert len(list(pages)) == 2
        else:
            with pytest.raises(GitHubApiError):
                list(pages)


def test_issue_capture_comment_pagination_alias_uses_actual_stream():
    from datetime import datetime, timezone
    from urllib.parse import urlsplit, urlunsplit
    from project_health.ingestion.github_client import GitHubClient

    for alias_id, expected_status in [(10, 'complete'), (11, 'unavailable')]:
        client = GitHubClient(max_retries=0)
        urls = []
        row = {**issue(), 'user': {'id': 100}, 'comments': 2}
        comments = [
            {'id': 31, 'created_at': '2020-01-02T00:00:00Z',
             'issue_url': 'https://api.github.com/repos/owner/repo/issues/1',
             'user': {'id': 101, 'type': 'User'}},
            {'id': 32, 'created_at': '2020-01-02T01:00:00Z',
             'issue_url': 'https://api.github.com/repositories/10/issues/1',
             'user': {'id': 100, 'type': 'User'}},
        ]

        def request(url, *, opener=None):
            urls.append(url)
            parsed = urlsplit(url)
            if parsed.path == '/repos/owner/repo/issues':
                return [row], {}
            if parsed.path == '/repos/owner/repo/issues/events':
                return [event()], {}
            if parsed.path == '/repos/owner/repo/issues/comments':
                next_url = urlunsplit((parsed.scheme, parsed.netloc,
                    f'/repositories/{alias_id}/issues/comments', parsed.query + '&page=2', ''))
                return [comments[0]], {'Link': f'<{next_url}>; rel="next"'}
            if parsed.path == '/repositories/10/issues/comments':
                return [comments[1]], {}
            pytest.fail(f'unexpected request: {url}')

        client._request_json = request
        result = capture_issue_history(client, repo='owner/repo', run_id='run',
            repository_detail={'id': 10, 'full_name': 'owner/repo'}, supported=True,
            window_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            window_end=datetime(2020, 2, 1, tzinfo=timezone.utc))
        assert result['status'] == 'complete'
        response = result['response_evidence']
        assert response['status'] == expected_status
        assert sum('/issues/comments' in url for url in urls) == (2 if alias_id == 10 else 1)
        assert not any('/repositories/11/' in url for url in urls)
        if alias_id == 10:
            assert response['pages'] == 2
            assert [item['id'] for item in response['comments']] == [31, 32]
            assert response['comments'][0]['kind'] == 'user'
            assert response['comments'][0]['author_id'] == 101
