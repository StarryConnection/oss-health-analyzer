from unittest.mock import patch

import pytest

from project_health.ingestion.github_client import GitHubApiError, GitHubClient


PATH = "/repos/example/repo/commits"
PARAMS = {"sha": "a" * 40, "per_page": 100, "since": "2024-12-31T23:59:59Z", "until": "2025-02-01T00:00:00Z"}


def test_fixed_head_full_page_may_end_with_one_empty_page():
    client = GitHubClient()
    first = client._build_url(PATH, PARAMS)
    second = first + "&page=2"
    links = {"Link": f'<{second}>; rel="next", <{first}>; rel="last"'}
    with patch.object(client, "_request_json", side_effect=[([{"sha": str(i)} for i in range(100)], links), ([], {})]):
        pages = list(client.stream_pages(PATH, params=PARAMS))
    assert len(pages) == 2 and pages[-1]["records"] == []
    with patch.object(client, "_request_json", side_effect=[([{}] * 100, links), ([{}], {})]):
        with pytest.raises(GitHubApiError, match="empty terminal"):
            list(client.stream_pages(PATH, params=PARAMS))


def test_fixed_head_does_not_resume_without_terminal_page_state():
    client = GitHubClient()
    second = client._build_url(PATH, PARAMS) + "&page=2"
    with patch.object(client, "_request_json") as request:
        with pytest.raises(ValueError, match="resume is not supported"):
            list(client.stream_pages(PATH, params=PARAMS, resume_url=second))
        request.assert_not_called()


@pytest.mark.parametrize("path,params,origin", [
    ("/repos/example/repo/issues", PARAMS, "https://api.github.com"),
    (PATH, {**PARAMS, "sha": "main"}, "https://api.github.com"),
    (PATH, {**PARAMS, "state": "all"}, "https://api.github.com"),
    (PATH, {**PARAMS, "per_page": 2}, "https://api.github.com"),
    (PATH, {key: value for key, value in PARAMS.items() if key != "until"}, "https://api.github.com"),
    (PATH, PARAMS, "https://other.example"),
])
def test_invalid_fixed_head_requests_fail_before_request(path, params, origin):
    client = GitHubClient(base_url=origin)
    with patch.object(client, "_request_json") as request:
        with pytest.raises(ValueError, match="invalid initial page request"):
            list(client.stream_pages(path, params=params))
        request.assert_not_called()
