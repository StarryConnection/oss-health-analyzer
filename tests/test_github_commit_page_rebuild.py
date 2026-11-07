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
