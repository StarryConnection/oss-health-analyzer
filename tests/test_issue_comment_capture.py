from datetime import datetime, timezone
import copy
import pytest

from project_health.ingestion.issue_history import capture_issue_history, validate_issue_history, _digest

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
END = datetime(2024, 2, 1, tzinfo=timezone.utc)

class Client:
    base_url = 'https://api.github.com'
    def __init__(self):
        self.calls = []
        self.rows = {
            '': [{'id': 10, 'number': 1, 'created_at': '2024-01-01T00:00:00Z', 'updated_at': '2024-01-02T00:00:00Z', 'state': 'open', 'closed_at': None, 'user': {'id': 5, 'type': 'User'}, 'comments': 1}],
            '/events': [],
            '/comments': [{'id': 20, 'issue_url': 'https://api.github.com/repos/o/r/issues/1', 'created_at': '2024-01-02T00:00:00Z', 'user': {'id': 6, 'type': 'User'}}],
        }
    def stream_pages(self, path, params, max_pages, pagination_alias):
        suffix = path.split('/issues', 1)[1]
        self.calls.append((suffix, params, pagination_alias))
        yield {'records': self.rows[suffix], 'next_url': None}

def capture(client, **kw):
    return capture_issue_history(client, repo='o/r', run_id='run', repository_detail={'id': 1, 'full_name': 'o/r'}, supported=True, window_start=START, window_end=END, **kw)

def test_capture_and_scope_validation():
    client = Client()
    value = capture(client)
    response = value['response_evidence']
    assert response['status'] == 'complete'
    assert response['issues'] == [{'issue_id': 10, 'author_id': 5, 'expected_count': 1}]
    assert response['comments'] == [{'id': 20, 'issue_id': 10, 'at': '2024-01-02T00:00:00Z', 'author_id': 6, 'kind': 'user'}]
    assert client.calls[-1] == ('/comments', {'sort': 'created', 'direction': 'asc', 'since': '2023-12-31T23:59:59Z', 'per_page': 100}, '/repositories/1/issues/comments')
    validate_issue_history(value, repo='o/r', run_id='run', window_start=START, window_end=END, per_page=100, max_pages=100)
    bad = copy.deepcopy(value)
    bad['response_evidence']['issues'] = []
    bad['response_evidence']['comments'] = []
    bad['content_sha256'] = _digest({k:v for k,v in bad.items() if k != 'content_sha256'})
    with pytest.raises(ValueError):
        validate_issue_history(bad, repo='o/r', run_id='run', window_start=START, window_end=END)

def test_bad_comment_preserves_lifecycle_and_no_window_skips_comments():
    client = Client()
    client.rows['/comments'][0]['issue_url'] = 'https://evil.example/repos/o/r/issues/1'
    value = capture(client)
    assert value['status'] == 'complete'
    assert value['response_evidence'] == {'status': 'unavailable', 'reason': 'history_unverifiable'}
    client = Client()
    value = capture_issue_history(client, repo='o/r', run_id='run', repository_detail={'id': 1, 'full_name': 'o/r'}, supported=True)
    assert value['response_evidence']['status'] == 'unavailable'
    assert [call[0] for call in client.calls] == ['', '/events']

def test_duplicate_and_ambiguous_identity():
    client = Client()
    client.rows['/comments'][0]['user'] = None
    assert capture(client)['response_evidence']['comments'][0]['kind'] == 'unknown'
    client.rows['/comments'].append(copy.deepcopy(client.rows['/comments'][0]))
    assert capture(client)['response_evidence']['reason'] == 'history_unverifiable'
