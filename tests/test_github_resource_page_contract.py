import json
from copy import deepcopy
from datetime import datetime, timezone

import pytest

from project_health.ingestion.github_commit_page_rebuild import (
    build_public_commit_request, build_public_page_request, public_page_crosses_window,
    rebuild_resource_pages,
)
from project_health.ingestion.github_page_checkpoint import GitHubPageCheckpointV4, PageCheckpointError
from project_health.ingestion.github_client import GitHubClient

START = datetime(2025, 1, 1, tzinfo=timezone.utc)
END = datetime(2025, 2, 1, tzinfo=timezone.utc)
ARGS = dict(repo_id=42, repo="Owner/Repo", window_start=START, window_end=END, per_page=100, max_pages=10)


def test_request_contract():
    assert build_public_page_request("commits", **ARGS) == build_public_commit_request(**ARGS)
    expected = {
        "issues": "issues?per_page=100&since=2025-01-01T00%3A00%3A00Z&state=all&sort=created&direction=asc",
        "pull_requests": "pulls?per_page=100&state=all&sort=created&direction=desc",
        "contributors": "contributors?per_page=100", "releases": "releases?per_page=100",
    }
    for resource, suffix in expected.items():
        descriptor = build_public_page_request(resource, **ARGS)
        assert descriptor["initial_url"] == "https://api.github.com/repos/Owner/Repo/" + suffix
        assert descriptor["resource"] == resource


def test_boundary_requires_ordered_valid_full_page():
    records = [{"id": 1, "created_at": "2025-01-15T00:00:00Z"},
               {"id": 2, "created_at": "2025-02-01T00:00:00Z", "pull_request": {}}]
    assert public_page_crosses_window("issues", records, window_start=START, window_end=END)
    assert not public_page_crosses_window("issues", records[::-1], window_start=START, window_end=END)
    assert not public_page_crosses_window("issues", records + [{"id": 3}], window_start=START, window_end=END)
    assert public_page_crosses_window("pull_requests", [records[0], {"created_at": "2024-12-31T00:00:00Z"}], window_start=START, window_end=END)
    assert not public_page_crosses_window("releases", records, window_start=START, window_end=END)


def test_rebuild_boundary_and_duplicates():
    rows = [{"id": 1, "created_at": "2025-01-15T00:00:00Z"},
            {"id": 2, "created_at": "2025-02-01T00:00:00Z", "pull_request": {}}]
    state = {"version": 4, "resource": "issues", "termination": "window_boundary", "next_url": "next",
             "pages": [{"records": rows, "consumed": 2, "termination": "window_boundary", "next_url": "next"}]}
    assert [json.loads(line) for line in rebuild_resource_pages(state, window_start=START, window_end=END).splitlines()] == [rows[0]]
    invalid = deepcopy(state)
    invalid["pages"][0]["consumed"] = 1
    with pytest.raises(ValueError):
        rebuild_resource_pages(invalid, window_start=START, window_end=END)
    state = {"version": 4, "resource": "contributors", "termination": "exhausted", "next_url": None,
             "pages": [{"records": [rows[0], deepcopy(rows[0])], "consumed": 2, "termination": "complete"}]}
    assert len(rebuild_resource_pages(state, window_start=START, window_end=END).splitlines()) == 1
    state["pages"][0]["records"][1]["other"] = 1
    with pytest.raises(ValueError, match="conflicting"):
        rebuild_resource_pages(state, window_start=START, window_end=END)


def test_checkpoint_alias_is_resource_and_id_bound(tmp_path):
    for resource in ("commits", "issues", "pull_requests", "contributors", "releases"):
        descriptor = build_public_page_request(resource, **ARGS)
        cp = GitHubPageCheckpointV4(tmp_path, resource=resource, identity="a" * 64,
                                    initial_url=descriptor["initial_url"], repository_id="42")
        assert cp.alias_initial.replace("/repositories/42/", "/repos/Owner/Repo/") == descriptor["initial_url"]
        with pytest.raises(PageCheckpointError):
            GitHubPageCheckpointV4(tmp_path, resource=resource, identity="a" * 64,
                                   initial_url=descriptor["initial_url"], repository_id="042")
    client = GitHubClient()
    with pytest.raises(ValueError):
        next(client.stream_pages("/repos/Owner/Repo/pulls", params={"per_page": 100}, pagination_alias="/repositories/42/issues"))


def test_release_fallback_and_invalid_ids():
    rows = [{"id": 1, "published_at": None, "created_at": "2025-01-02T00:00:00Z"},
            {"id": 2, "published_at": "2025-02-01T00:00:00Z", "created_at": "2025-01-02T00:00:00Z"}]
    state = {"version": 4, "resource": "releases", "termination": "exhausted", "next_url": None,
             "pages": [{"records": rows, "consumed": 2, "termination": "complete"}]}
    assert [json.loads(line)["id"] for line in rebuild_resource_pages(state, window_start=START, window_end=END).splitlines()] == [1]
    for bad in (True, 0, "1", None):
        state["pages"][0]["records"][0]["id"] = bad
        with pytest.raises(ValueError, match="identity"):
            rebuild_resource_pages(state, window_start=START, window_end=END)


def test_issue_cursor_links_are_bound_and_preserved(tmp_path):
    from unittest.mock import patch
    from project_health.ingestion.github_client import GitHubApiError

    client = GitHubClient()
    path = "/repos/Owner/Repo/issues"
    params = {"per_page": 10, "since": "2025-01-01T00:00:00Z", "state": "all", "sort": "created", "direction": "asc"}
    base = "https://api.github.com/repositories/42/issues?per_page=10&since=2025-01-01T00%3A00%3A00Z&state=all&sort=created&direction=asc"
    after = "Y3Vyc29yOnYyOpLPAAABk71veqDOoyVRrA%3D%3D"
    before = "Y3Vyc29yOnYyOpLPAAABlBduX6jOpLGbfQ%3D%3D"
    second = base + "&after=" + after + "&page=2"
    third = base + "&after=" + after + "&page=3"
    previous = base + "&page=1&before=" + before
    headers = [{"Link": f'<{second}>; rel="next"'},
               {"Link": f'<{third}>; rel="next", <{previous}>; rel="prev"'}, {}]
    with patch.object(client, "_request_json", side_effect=[([], h) for h in headers]):
        pages = list(client.stream_pages(path, params=params, pagination_alias="/repositories/42/issues"))
    assert [p["url"] for p in pages][1:] == [second, third]
    descriptor = build_public_page_request("issues", **{**ARGS, "per_page": 10})
    cp = GitHubPageCheckpointV4(tmp_path, resource="issues", identity="a" * 64,
                                initial_url=descriptor["initial_url"], repository_id="42")
    stats = {"requests": 1, "fetched": 0, "written": 0, "skipped": 0, "consumed": 0}
    cp.commit_page(url=descriptor["initial_url"], records=[], next_url=second, stats=stats,
                   first_observed_at="2025-01-12T00:00:00Z", origin_run_id="b" * 64)
    assert cp.load()["next_url"] == second
    for bad in (second.replace("/issues?", "/pulls?"), second.replace("/42/", "/43/"),
                second.replace("state=all", "state=closed"), second.replace("after=", "before="),
                second.replace("page=2", "page=1"), second.replace(after, "YWJj"),
                second + "&before=" + before, second.replace(after, "A" * 300)):
        with patch.object(client, "_request_json", return_value=([], {"Link": f'<{bad}>; rel="next"'})):
            with pytest.raises(GitHubApiError):
                next(client.stream_pages(path, params=params, pagination_alias="/repositories/42/issues"))
    for relation in ("first", "prev", "last"):
        with patch.object(client, "_request_json", return_value=([], {"Link": f'<{second}>; rel="{relation}"'})):
            with pytest.raises(GitHubApiError):
                next(client.stream_pages(path, params=params, pagination_alias="/repositories/42/issues"))
    with pytest.raises(ValueError):
        next(client.stream_pages(path, params=params, pagination_alias="/repositories/42/issues", resume_url=previous))


def test_issue_urlsafe_cursor_real_link_and_mixed_alphabet_rejected():
    from unittest.mock import patch
    from project_health.ingestion.github_client import GitHubApiError

    client = GitHubClient()
    path = "/repos/Owner/Repo/issues"
    params = {"per_page": 10, "since": "2025-01-01T00:00:00Z", "state": "all", "sort": "created", "direction": "asc"}
    base = "https://api.github.com/repositories/42/issues?per_page=10&since=2025-01-01T00%3A00%3A00Z&state=all&sort=created&direction=asc"
    current = base + "&after=Y3Vyc29yOnYyOpLPAAABlhO0M7jOsYlvpQ%3D%3D&page=3"
    next_url = base + "&after=Y3Vyc29yOnYyOpLPAAABnDCoUJjO6LiW-g%3D%3D&page=4"
    prev_url = base + "&page=2&before=Y3Vyc29yOnYyOpLPAAABlh-EfnjOsfGE1Q%3D%3D"
    header = f'<{next_url}>; rel="next", <{prev_url}>; rel="prev"'
    with patch.object(client, "_request_json", return_value=([], {"Link": header})):
        assert next(client.stream_pages(path, params=params, pagination_alias="/repositories/42/issues", resume_url=current))["next_url"] == next_url
    bad = next_url.replace("W-g", "W-%2Bg")
    with patch.object(client, "_request_json", return_value=([], {"Link": f'<{bad}>; rel="next"'})):
        with pytest.raises(GitHubApiError):
            next(client.stream_pages(path, params=params, pagination_alias="/repositories/42/issues", resume_url=current))
