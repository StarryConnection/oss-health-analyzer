from unittest.mock import patch

import pytest

from project_health.ingestion.github_client import GitHubApiError, GitHubClient, _NoPageRedirectHandler

BASE = "https://api.example.test"
PATH = "/repos/a/b/issues"
PARAMS = {"per_page": 2, "state": "all"}
FIRST = BASE + PATH + "?per_page=2&state=all"
SECOND = FIRST + "&page=2"


def link(url):
    return {"Link": f'<{url}>; rel="next"'}


def test_commit_numeric_alias_is_bound_and_resumable():
    client = GitHubClient(base_url="https://api.github.com")
    path = "/repos/git/git/commits"
    params = {"per_page": 100, "since": "2025-01-01T00:00:00Z", "until": "2025-02-01T00:00:00Z"}
    query = "per_page=100&since=2025-01-01T00%3A00%3A00Z&until=2025-02-01T00%3A00%3A00Z"
    next_url = "https://api.github.com/repositories/1062897/commits?" + query + "&page=2"
    last = next_url.replace("page=2", "page=3")
    with patch.object(client, "_request_json", side_effect=[([], {"Link": f'<{next_url}>; rel="next", <{last}>; rel="last"'}), ([], {})]):
        pages = list(client.stream_pages(path, params=params, pagination_alias="/repositories/1062897/commits"))
    assert pages[0]["next_url"] == pages[1]["url"] == next_url
    with patch.object(client, "_request_json", return_value=([], {})):
        assert list(client.stream_pages(path, params=params, pagination_alias="/repositories/1062897/commits", resume_url=next_url))[0]["url"] == next_url
    for bad in (next_url.replace("1062897", "1062898"), next_url.replace("/commits?", "/issues?"), next_url.replace("page=2", "page=3"), next_url.replace("per_page=100", "per_page=99")):
        with patch.object(client, "_request_json", return_value=([], link(bad))):
            with pytest.raises(GitHubApiError):
                next(client.stream_pages(path, params=params, pagination_alias="/repositories/1062897/commits"))


def test_numeric_alias_interruption_resume_and_downstream_validation(tmp_path):
    import json
    from project_health.analytics.resource_provenance import validate_raw_resource_provenance_with_pages
    from project_health.ingestion.collector import RepositoryCollector
    from test_public_commit_resume_v4 import commit, req
    from test_page_resumed_v2_producer import V2Client as Client

    class AliasClient(Client):
        def _request_json(self, url, *, opener=None):
            self.calls.append(url)
            item = self.pages.pop(0)
            if isinstance(item, Exception):
                raise item
            records, more = item
            alias = url.replace('/repos/owner/repo/commits?', '/repositories/42/commits?') + '&page=2'
            return records, link(alias) if more else {}

    first = RepositoryCollector(AliasClient([([commit(1)], True), GitHubApiError('interrupted')]))
    with pytest.raises(GitHubApiError):
        first.collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True)
    client = AliasClient([([commit(2)], False)])
    run = RepositoryCollector(client).collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True, resume_commit_run=first.last_run_dir)
    assert '/repositories/42/commits?' in client.calls[0]
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['status'] == 'partial_failure'
    assert validate_raw_resource_provenance_with_pages(manifest, run, source_run_id=run.name)[1] == (run / 'commits.jsonl').read_bytes()


def test_complete_pages_and_explicit_resume():
    client = GitHubClient(base_url=BASE, token="synthetic-secret")
    with patch.object(client, "_request_json", side_effect=[([{"id": 1}], link(SECOND)), ([{"id": 2}], {})]) as request:
        pages = list(client.stream_pages(PATH, params=PARAMS))
    assert pages == [{"url": FIRST, "records": [{"id": 1}], "next_url": SECOND},
                     {"url": SECOND, "records": [{"id": 2}], "next_url": None}]
    assert request.call_count == 2
    assert any(isinstance(handler, _NoPageRedirectHandler) for handler in request.call_args.kwargs["opener"].handlers)
    with patch.object(client, "_request_json", return_value=([], {})) as request:
        assert list(client.stream_pages(PATH, params=PARAMS, resume_url=SECOND))[0]["url"] == SECOND
        assert request.call_args.args[0] == SECOND


@pytest.mark.parametrize("payload", [{"id": 1}, [1], [{"id": 1}, None]])
def test_malformed_page_not_yielded(payload):
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=(payload, {})):
        with pytest.raises(GitHubApiError, match="complete list"):
            list(client.stream_pages(PATH, params=PARAMS))


@pytest.mark.parametrize("next_url", [
    "https://evil.example/repos/a/b/issues?per_page=2&state=all&page=2",
    BASE + "/repos/a/b/pulls?per_page=2&state=all&page=2",
    BASE + PATH + "?per_page=3&state=all&page=2",
    BASE + PATH + "?per_page=2&state=all&page=3",
    BASE + PATH + "?per_page=2&state=all&page=2&token=secret",
])
def test_bad_next_rejected_before_yield(next_url):
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=([{"id": 1}], link(next_url))) as request:
        with pytest.raises(GitHubApiError):
            next(client.stream_pages(PATH, params=PARAMS))
        assert request.call_count == 1


@pytest.mark.parametrize("resume", [BASE + PATH + "?per_page=3&state=all&page=2",
                                   "https://evil.example/repos/a/b/issues?per_page=2&state=all&page=2",
                                   FIRST + "&page=0", FIRST + "&page=9"])
def test_bad_resume_rejected_without_request(resume):
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json") as request:
        with pytest.raises(ValueError):
            list(client.stream_pages(PATH, params=PARAMS, resume_url=resume, max_pages=3))
        request.assert_not_called()


def test_page_limit_counts_from_first_page_on_resume():
    client = GitHubClient(base_url=BASE)
    third = FIRST + "&page=3"
    with patch.object(client, "_request_json", return_value=([{"id": 2}], link(third))) as request:
        pages = client.stream_pages(PATH, params=PARAMS, resume_url=SECOND, max_pages=2)
        assert next(pages)["next_url"] == third
        with pytest.raises(GitHubApiError, match="limit"):
            next(pages)
        assert request.call_count == 1


def test_legacy_iterator_retains_old_contract():
    client = GitHubClient(base_url=BASE)
    events = []
    with patch.object(client, "_request_json", side_effect=[([{"id": 1}], link(SECOND)), ([{"id": 2}], {})]) as request:
        assert list(client.paginate(PATH, params=PARAMS, on_page=events.append)) == [{"id": 1}, {"id": 2}]
    assert events == [1, 2]
    assert all(not call.kwargs for call in request.call_args_list)


def test_stream_redirect_handler_rejects_same_origin_redirect():
    from urllib.error import HTTPError
    from urllib.request import Request
    handler = _NoPageRedirectHandler()
    with pytest.raises(HTTPError, match="page stream redirect refused"):
        handler.redirect_request(Request(FIRST), None, 302, "redirect", {}, SECOND)



def test_unquoted_next_and_valid_prev_last():
    client = GitHubClient(base_url=BASE)
    header = f'<{SECOND}>; rel=next, <{FIRST}>; rel="first", <{FIRST}&page=9>; rel=last'
    with patch.object(client, "_request_json", return_value=([{"id": 1}], {"Link": header})):
        assert next(client.stream_pages(PATH, params=PARAMS))["next_url"] == SECOND
    with patch.object(client, "_request_json", return_value=([], {"Link": f'<{FIRST}>; rel=prev, <{SECOND}>; rel="last"'})):
        assert list(client.stream_pages(PATH, params=PARAMS, resume_url=SECOND))[0]["next_url"] is None
    with patch.object(client, "_request_json", return_value=([], {})):
        assert list(client.stream_pages(PATH, params=PARAMS))[0]["next_url"] is None


@pytest.mark.parametrize("header", [
    "", " ", "not-a-link", f'<{SECOND}>; rel=',
    f'<{SECOND}>; rel="next', f'<{SECOND}>; rel="next", <{SECOND}>; rel=next',
    f'<{SECOND}>; rel="next next"', f'<{SECOND}>; rel=unknown',
    f'<{SECOND}>; rel="next"; title="x"', f'<{SECOND}>; rel="ne\\xt"',
    f'<https://evil.example/repos/a/b/issues?per_page=2&state=all&page=2>; rel=last',
    f'<{SECOND}>, <{FIRST}>; rel=prev', f'<{SECOND}>; rel=next,',
])
def test_bad_link_header_fails_before_page_yield(header):
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=([{"id": 1}], {"Link": header})):
        with pytest.raises(GitHubApiError):
            next(client.stream_pages(PATH, params=PARAMS))


def test_multiple_header_lines_cannot_hide_duplicate_next():
    from email.message import Message
    headers = Message()
    headers.add_header("Link", f'<{SECOND}>; rel="next"')
    headers.add_header("Link", f'<{SECOND}>; rel=next')
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=([], headers)):
        with pytest.raises(GitHubApiError, match="duplicate"):
            next(client.stream_pages(PATH, params=PARAMS))


def test_last_link_without_next_must_equal_current_page():
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=([], {"Link": f'<{SECOND}>; rel=last'})):
        with pytest.raises(GitHubApiError, match="last page"):
            next(client.stream_pages(PATH, params=PARAMS))
    with patch.object(client, "_request_json", return_value=([], {"Link": f'<{SECOND}>; rel=last'})):
        assert list(client.stream_pages(PATH, params=PARAMS, resume_url=SECOND))[0]["next_url"] is None


@pytest.mark.parametrize("header,resume", [
    (f'<{SECOND}>; rel=next, <{FIRST}>; rel=last', None),
    (f'<{FIRST}>; rel=last', SECOND),
    (f'<{SECOND}>; rel=last, <{SECOND}>; rel=last', None),
    (f'<{SECOND}>; rel="last last"', None),
])
def test_contradictory_last_fails_closed(header, resume):
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=([{"id": 1}], {"Link": header})):
        with pytest.raises(GitHubApiError):
            next(client.stream_pages(PATH, params=PARAMS, resume_url=resume))


def test_next_equal_last_is_valid():
    client = GitHubClient(base_url=BASE)
    header = f'<{SECOND}>; rel=next, <{SECOND}>; rel=last'
    with patch.object(client, "_request_json", return_value=([], {"Link": header})):
        assert next(client.stream_pages(PATH, params=PARAMS))["next_url"] == SECOND


@pytest.mark.parametrize("header,resume", [
    (f'<{SECOND}>; rel=prev', None),
    (f'<{SECOND}>; rel=first', None),
    (f'<{FIRST}>; rel=first, <{FIRST}>; rel=first', None),
    (f'<{FIRST}>; rel=prev, <{FIRST}>; rel=prev', SECOND),
    (f'<{SECOND}>; rel=prev', SECOND),
    (f'<{FIRST}>; rel="first first"', None),
])
def test_contradictory_first_and_prev_are_rejected(header, resume):
    client = GitHubClient(base_url=BASE)
    with patch.object(client, "_request_json", return_value=([{"id": 1}], {"Link": header})):
        with pytest.raises(GitHubApiError):
            next(client.stream_pages(PATH, params=PARAMS, resume_url=resume))


def test_valid_first_and_prev_at_resume():
    client = GitHubClient(base_url=BASE)
    header = f'<{FIRST}>; rel=first, <{FIRST}>; rel=prev, <{SECOND}>; rel=last'
    with patch.object(client, "_request_json", return_value=([], {"Link": header})):
        assert list(client.stream_pages(PATH, params=PARAMS, resume_url=SECOND))[0]["next_url"] is None
