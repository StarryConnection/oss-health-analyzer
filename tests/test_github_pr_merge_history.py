from datetime import datetime, timezone
from urllib.parse import urlencode
import pytest
from project_health.ingestion.github_client import GitHubApiError
from project_health.ingestion.github_pr_merge_history import capture_pr_merge_history, validate_pr_merge_history

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
END = datetime(2024, 2, 1, tzinfo=timezone.utc)
DETAIL = {'id': 12, 'full_name': 'owner/repo', 'private': False}
def item(n):
    return {'number': n, 'created_at': '2023-12-01T00:00:00Z', 'repository_url': 'https://api.github.com/repos/owner/repo', 'pull_request': {'url': f'https://api.github.com/repos/owner/repo/pulls/{n}', 'merged_at': '2024-01-02T00:00:00Z'}}
class Fake:
    base_url = 'https://api.github.com'
    max_retries = 3
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []
    def _build_url(self, path, params):
        return self.base_url + path + '?' + urlencode(params)
    def _request_json(self, url, *, opener):
        self.calls.append(url)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response if isinstance(response, tuple) else (response, {})
def capture(client):
    return capture_pr_merge_history(client, repo='owner/repo', run_id='run', repository_detail=DETAIL, window_start=START, window_end=END)
def payload(items):
    return {'total_count': len(items), 'incomplete_results': False, 'items': items}
def test_two_pass_and_tamper():
    client = Fake([payload([item(2), item(1)]), payload([item(1), item(2)])])
    value = capture(client)
    assert [x['number'] for x in value['periods'][0]['items']] == [1, 2]
    assert len(client.calls) == 2
    value['periods'][0]['count'] = 3
    with pytest.raises(ValueError):
        validate_pr_merge_history(value, repo='owner/repo', run_id='run', repository_id='12', window_start=START, window_end=END)
@pytest.mark.parametrize(('responses', 'reason'), [
    ([payload([item(1)]), payload([item(2)])], 'index_changed'),
    ([{'total_count': 0, 'incomplete_results': True, 'items': []}], 'search_incomplete'),
    ([{'total_count': 1001, 'incomplete_results': False, 'items': []}], 'capture_limit'),
    ([GitHubApiError('rate', status=429)], 'capture_failed'),
    ([payload([item(1), item(1)])], 'search_incomplete'),
])
def test_failure_is_unknown(responses, reason):
    row = capture(Fake(responses))['periods'][0]
    assert (row['status'], row['reason'], row['count'], row['items']) == ('unavailable', reason, None, [])
def test_partial_and_identity():
    client = Fake([])
    value = capture_pr_merge_history(client, repo='owner/repo', run_id='run', repository_detail=DETAIL, window_start=datetime(2024, 1, 2, tzinfo=timezone.utc), window_end=END)
    assert value['periods'][0]['reason'] == 'window_partial'
    assert capture_pr_merge_history(client, repo='owner/repo', run_id='run', repository_detail={**DETAIL, 'private': True}, window_start=START, window_end=END) is None


def test_validates_both_complete_pagination_passes():
    params = {
        'q': 'repo:owner/repo is:pr is:merged is:public merged:2024-01-01..2024-01-31',
        'sort': 'created', 'order': 'asc', 'per_page': 100, 'page': 2,
    }
    page_two = 'https://api.github.com/search/issues?' + urlencode(params)
    first = {**payload([item(n) for n in range(1, 101)]), 'total_count': 101}
    second = {**payload([item(101)]), 'total_count': 101}
    client = Fake([(first, {'Link': f'<{page_two}>; rel="next"'}), second] * 2)
    captured = capture(client)
    assert captured['periods'][0]['count'] == 101
    assert len(client.calls) == 4


def test_conflicting_merge_times_for_same_pr_withhold_both_months():
    earlier = item(1)
    later = item(1)
    later['pull_request']['merged_at'] = '2024-02-01T00:00:00Z'
    client = Fake([payload([earlier])] * 2 + [payload([later])] * 2)
    captured = capture_pr_merge_history(client, repo='owner/repo', run_id='run', repository_detail=DETAIL,
                                        window_start=START, window_end=datetime(2024, 3, 1, tzinfo=timezone.utc))
    assert [row['reason'] for row in captured['periods']] == ['index_changed', 'index_changed']
    assert all(row['count'] is None and row['items'] == [] for row in captured['periods'])
