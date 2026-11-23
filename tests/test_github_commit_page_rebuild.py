import json
from copy import deepcopy
from datetime import datetime, timezone

import pytest

from project_health.ingestion.github_commit_page_rebuild import rebuild_commit_pages
from test_github_page_checkpoint_v4 import cp, stats, URL, NEXT, ORIGIN


START = datetime(2025, 1, 1, tzinfo=timezone.utc)
END = datetime(2025, 2, 1, tzinfo=timezone.utc)


def record(sha, date):
    return {"sha": sha * 40, "commit": {"author": {"date": date}, "message": "中文"}}


def state(*pages):
    return {"version": 4, "resource": "commits", "termination": "exhausted", "next_url": None,
            "pages": [{"records": list(records), "termination": "complete", "consumed": len(records)} for records in pages]}


def test_rebuild_filters_utc_window_and_deduplicates_in_page_order():
    one = record("a", "2025-01-01T08:00:00+08:00")
    two = record("b", "2025-01-31T23:59:59Z")
    outside = record("c", "2025-02-01T00:00:00Z")
    raw = rebuild_commit_pages(state([one, outside], [deepcopy(one), two]), window_start=START, window_end=END)
    expected = "".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in (one, two))
    assert raw == expected.encode("utf-8")


def test_rebuild_rejects_conflicting_duplicate_even_outside_window():
    first = record("a", "2024-12-01T00:00:00Z")
    other = deepcopy(first)
    other["commit"]["message"] = "changed"
    with pytest.raises(ValueError, match="conflicting"):
        rebuild_commit_pages(state([first], [other]), window_start=START, window_end=END)


def test_rebuild_rejects_incomplete_checkpoint_and_invalid_ids():
    checkpoint = state([record("a", "2025-01-01T00:00:00Z")])
    for change in (lambda x: x.update(version=3), lambda x: x.update(termination="ready"),
                   lambda x: x["pages"][0].update(consumed=0),
                   lambda x: x["pages"][0]["records"][0].update(sha="missing")):
        invalid = deepcopy(checkpoint)
        change(invalid)
        with pytest.raises(ValueError):
            rebuild_commit_pages(invalid, window_start=START, window_end=END)
    with pytest.raises(ValueError, match="window"):
        rebuild_commit_pages(checkpoint, window_start=START.replace(tzinfo=None), window_end=END)


def test_rebuild_from_verified_v4_pages_after_copy(tmp_path):
    first, resumed = cp(tmp_path / "first"), cp(tmp_path / "resumed")
    one, two = record("a", "2025-01-10T00:00:00Z"), record("b", "2025-01-11T00:00:00Z")
    first.commit_page(url=URL, records=[one], next_url=NEXT, stats=stats(1),
                      first_observed_at="2025-01-12T00:00:00Z", origin_run_id=ORIGIN)
    first.copy_to(resumed)
    resumed.commit_page(url=NEXT, records=[two], next_url=None, stats=stats(2),
                        first_observed_at="2025-01-13T00:00:00Z", origin_run_id=ORIGIN)
    loaded = resumed.load()
    raw = rebuild_commit_pages(loaded, window_start=START, window_end=END)
    assert [json.loads(line)["sha"] for line in raw.splitlines()] == [one["sha"], two["sha"]]
    assert loaded["pages"][0]["first_observed_at"] == "2025-01-12T00:00:00Z"


def test_streamed_pages_match_legacy_bytes_and_require_exact_page_count():
    from project_health.ingestion.github_commit_page_rebuild import iter_rebuilt_resource_lines

    one = record("a", "2025-01-10T00:00:00Z")
    two = record("b", "2025-01-11T00:00:00Z")
    full = state([one], [two])
    full["pages"][0].update(url="first", next_url="second")
    full["pages"][1].update(url="second", next_url=None)
    indexed = {**full, "initial_url": "first", "pages": [{"consumed": 1, "termination": "complete"} for _ in range(2)]}
    expected = rebuild_commit_pages(full, window_start=START, window_end=END)
    assert b"".join(iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter(full["pages"]))) == expected
    for supplied in (full["pages"][:1], [*full["pages"], full["pages"][0]]):
        with pytest.raises(ValueError, match="count mismatch"):
            list(iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter(supplied)))


def test_streamed_page_chain_and_boundary_are_checked():
    from project_health.ingestion.github_commit_page_rebuild import iter_rebuilt_resource_lines

    pages = [{"url": "first", "next_url": "second", "records": [{"id": 1, "created_at": "2025-01-01T00:00:00Z"}], "consumed": 1, "termination": "complete"},
             {"url": "second", "next_url": "third", "records": [{"id": 2, "created_at": "2025-02-01T00:00:00Z"}], "consumed": 1, "termination": "window_boundary"}]
    indexed = {"version": 4, "resource": "issues", "termination": "window_boundary", "initial_url": "first", "next_url": "third", "pages": [{"consumed": 1, "termination": p["termination"]} for p in pages]}
    assert [json.loads(line)["id"] for line in iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter(pages))] == [1]
    wrong = deepcopy(pages)
    wrong[1]["url"] = "unrelated"
    with pytest.raises(ValueError, match="order mismatch"):
        list(iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter(wrong)))
    wrong = deepcopy(pages)
    wrong[1]["records"][0]["created_at"] = "2025-01-31T00:00:00Z"
    with pytest.raises(ValueError, match="boundary"):
        list(iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter(wrong)))


def test_streamed_noncommit_duplicate_conflicts_and_missing_next():
    from project_health.ingestion.github_commit_page_rebuild import iter_rebuilt_resource_lines

    first = {"url": "first", "next_url": "second", "records": [{"id": 7, "body": "a", "created_at": "2024-12-01T00:00:00Z"}], "consumed": 1, "termination": "complete"}
    second = {"url": "second", "next_url": None, "records": [{"id": 7, "body": "b", "created_at": "2024-12-01T00:00:00Z"}], "consumed": 1, "termination": "complete"}
    indexed = {"version": 4, "resource": "pull_requests", "termination": "exhausted", "initial_url": "first", "next_url": None, "pages": [{"consumed": 1, "termination": "complete"}] * 2}
    with pytest.raises(ValueError, match="conflicting"):
        list(iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter([first, second])))
    first["next_url"] = None
    with pytest.raises(ValueError, match="order mismatch"):
        list(iter_rebuilt_resource_lines(indexed, window_start=START, window_end=END, pages=iter([first, second])))
