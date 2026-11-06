import json
import os
from pathlib import Path

import pytest

from project_health.ingestion.github_page_checkpoint import GitHubPageCheckpoint, PageCheckpointError


FIRST = "https://api.example.test/repos/a/b/issues?per_page=2"
SECOND = "https://api.example.test/repos/a/b/issues?per_page=2&page=2"
IDENTITY = "a" * 64


def checkpoint(path: Path, *, identity: str = IDENTITY) -> GitHubPageCheckpoint:
    return GitHubPageCheckpoint(path, resource="issues", identity=identity, initial_url=FIRST)


def first(store: GitHubPageCheckpoint) -> None:
    store.commit_page(url=FIRST, records=[{"id": 1}, {"id": 2}], next_url=SECOND,
                      stats={"requests": 1, "fetched": 2, "written": 1, "skipped": 1})


def test_resume_preserves_complete_pages_and_statistics(tmp_path: Path) -> None:
    first(checkpoint(tmp_path))
    resumed = checkpoint(tmp_path)
    saved = resumed.load()
    assert saved["next_url"] == SECOND
    assert saved["pages"][0]["records"] == [{"id": 1}, {"id": 2}]
    resumed.commit_page(url=SECOND, records=[{"id": 3}], next_url=None,
                        stats={"requests": 2, "fetched": 3, "written": 2, "skipped": 1})
    saved = checkpoint(tmp_path).load()
    assert saved["next_url"] is None
    assert [p["url"] for p in saved["pages"]] == [FIRST, SECOND]
    with pytest.raises(PageCheckpointError):
        resumed.commit_page(url=SECOND, records=[], next_url=None, stats=saved["stats"])


def test_identity_integrity_and_origin_rejected(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    first(store)
    with pytest.raises(PageCheckpointError, match="identity"):
        checkpoint(tmp_path, identity="b" * 64).load()
    old = (tmp_path / "issues.pages.index.json").read_bytes()
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=SECOND, records=[], next_url="https://evil.test/repos/a/b/issues?page=3",
                          stats={"requests": 2, "fetched": 2, "written": 1, "skipped": 1})
    assert (tmp_path / "issues.pages.index.json").read_bytes() == old
    envelope = json.loads(old)
    page_path = tmp_path / envelope["state"]["pages"][0]["name"]
    page = json.loads(page_path.read_text(encoding="utf-8"))
    page["records"][0]["id"] = 99
    page_path.write_text(json.dumps(page), encoding="utf-8")
    with pytest.raises(PageCheckpointError, match="digest"):
        store.load()


def test_write_failure_preserves_last_committed_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    first(store)
    old = store.load()
    def fail(*args: object) -> None:
        raise OSError("injected")
    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=SECOND, records=[{"id": 3}], next_url=None,
                          stats={"requests": 2, "fetched": 3, "written": 2, "skipped": 1})
    assert store.load() == old
    assert len(list(tmp_path.glob("issues.page-*.json"))) == 2  # failed page is an ignored orphan


def test_rejects_unsafe_filename_link_and_bad_statistics(tmp_path: Path) -> None:
    with pytest.raises(PageCheckpointError):
        GitHubPageCheckpoint(tmp_path, resource="../issues", identity=IDENTITY, initial_url=FIRST)
    store = checkpoint(tmp_path)
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=FIRST, records=[{"id": 1}], next_url=SECOND,
                          stats={"requests": 1, "fetched": 2, "written": 2, "skipped": 0})
    assert not (tmp_path / "issues.pages.index.json").exists()
    target = tmp_path / "real"
    target.write_text("{}", encoding="utf-8")
    try:
        (tmp_path / "issues.pages.index.json").symlink_to(target)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(PageCheckpointError):
        store.load()


def test_hard_link_checkpoint_rejected(tmp_path: Path) -> None:
    target = tmp_path / "other"
    target.write_text("{}", encoding="utf-8")
    os.link(target, tmp_path / "issues.pages.index.json")
    with pytest.raises(PageCheckpointError):
        checkpoint(tmp_path).load()


def test_rejects_wrong_resource_path_and_page_loop(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    for next_url in (FIRST, "https://api.example.test/repos/a/b/pulls?page=2"):
        with pytest.raises(PageCheckpointError):
            store.commit_page(url=FIRST, records=[], next_url=next_url,
                              stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})
    assert store.load()["pages"] == []


@pytest.mark.parametrize("identity", ["token-secret", "A" * 64, "a" * 63, "g" * 64])
def test_rejects_non_fingerprint_identity(tmp_path: Path, identity: str) -> None:
    with pytest.raises(PageCheckpointError):
        checkpoint(tmp_path, identity=identity)


@pytest.mark.parametrize("query", [
    "per_page=2&access_token=secret", "per_page=2&token=secret",
    "per_page=2&unexpected=value", "per_page=2&per_page=3", "per_page=101",
    "per_page=2&page=0", "per_page=2&page=2%ZZ", "per_page=2&state=open",
    "per_page=2&since=2026-99-01T00%3A00%3A00Z",
])
def test_rejects_unsafe_next_query(tmp_path: Path, query: str) -> None:
    store = checkpoint(tmp_path)
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=FIRST, records=[], next_url=f"https://api.example.test/repos/a/b/issues?{query}",
                          stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})
    assert not (tmp_path / "issues.pages.index.json").exists()


def test_rejects_changed_filters_and_url_credentials(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    for next_url in ("https://api.example.test/repos/a/b/issues?per_page=3&page=2",
                     "https://user:secret@api.example.test/repos/a/b/issues?per_page=2&page=2"):
        with pytest.raises(PageCheckpointError):
            store.commit_page(url=FIRST, records=[], next_url=next_url,
                              stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})


def test_all_current_collector_query_fields(tmp_path: Path) -> None:
    first_url = "https://api.example.test/repos/a/b/issues?per_page=100&since=2026-01-01T00%3A00%3A00Z&state=all&sort=created&direction=asc"
    next_url = first_url + "&page=2"
    store = GitHubPageCheckpoint(tmp_path, resource="issues", identity=IDENTITY, initial_url=first_url)
    store.commit_page(url=first_url, records=[], next_url=next_url,
                      stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})
    assert store.load()["next_url"] == next_url


def test_commit_window_query_is_supported(tmp_path: Path) -> None:
    first_url = ("https://api.example.test/repos/a/b/commits?per_page=100"
                 "&since=2026-01-01T00%3A00%3A00Z&until=2026-02-01T00%3A00%3A00Z")
    next_url = first_url + "&page=2"
    store = GitHubPageCheckpoint(tmp_path, resource="commits", identity=IDENTITY, initial_url=first_url)
    store.commit_page(url=first_url, records=[], next_url=next_url,
                      stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})
    assert store.load()["next_url"] == next_url


def test_invalid_until_rejected(tmp_path: Path) -> None:
    with pytest.raises(PageCheckpointError):
        GitHubPageCheckpoint(tmp_path, resource="commits", identity=IDENTITY,
                             initial_url="https://api.example.test/repos/a/b/commits?until=not-a-date")


@pytest.mark.parametrize("next_url", [
    "https://api.example.test/repos/a/b/issues?per_page=2&page=1",
    "https://api.example.test/repos/a/b/issues?per_page=2&page=999",
    "https://api.example.test/repos/a/b/issues?page=1&per_page=2",
])
def test_next_page_must_advance_exactly_one(tmp_path: Path, next_url: str) -> None:
    with pytest.raises(PageCheckpointError):
        checkpoint(tmp_path).commit_page(url=FIRST, records=[], next_url=next_url,
                                       stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})
    assert checkpoint(tmp_path).load()["pages"] == []


def test_three_consecutive_pages_are_accepted(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    third = "https://api.example.test/repos/a/b/issues?page=3&per_page=2"
    first(store)
    store.commit_page(url=SECOND, records=[], next_url=third,
                      stats={"requests": 2, "fetched": 2, "written": 1, "skipped": 1})
    store.commit_page(url=third, records=[], next_url=None,
                      stats={"requests": 3, "fetched": 2, "written": 1, "skipped": 1})
    assert len(store.load()["pages"]) == 3


@pytest.mark.parametrize("base", ["http://localhost:8000", "http://127.0.0.1:8000", "http://[::1]:8000"])
def test_loopback_http_allowed(tmp_path: Path, base: str) -> None:
    url = base + "/repos/a/b/issues?per_page=2"
    store = GitHubPageCheckpoint(tmp_path, resource="issues", identity=IDENTITY, initial_url=url)
    store.commit_page(url=url, records=[], next_url=url + "&page=2",
                      stats={"requests": 1, "fetched": 0, "written": 0, "skipped": 0})
    assert store.load()["next_url"] == url + "&page=2"


@pytest.mark.parametrize("host", ["evil.example", "localhost.evil.example", "127.0.0.2"])
def test_external_http_rejected(tmp_path: Path, host: str) -> None:
    with pytest.raises(PageCheckpointError):
        GitHubPageCheckpoint(tmp_path, resource="issues", identity=IDENTITY,
                             initial_url=f"http://{host}/repos/a/b/issues?per_page=2")


def test_interrupted_page_write_is_not_committed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    first(store)
    saved = store.load()
    real_fsync = os.fsync
    def fail_fsync(fd: int) -> None:
        raise OSError("interrupted page write")
    monkeypatch.setattr(os, "fsync", fail_fsync)
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=SECOND, records=[{"id": 3}], next_url=None,
                          stats={"requests": 2, "fetched": 3, "written": 2, "skipped": 1})
    monkeypatch.setattr(os, "fsync", real_fsync)
    assert checkpoint(tmp_path).load() == saved
    assert len(list(tmp_path.glob("issues.page-*.json"))) == 2


def test_interruption_after_index_replace_keeps_committed_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    first(store)
    real_replace = os.replace
    def replace_then_fail(source: object, target: object) -> None:
        real_replace(source, target)
        raise OSError("interrupted after replace")
    monkeypatch.setattr(os, "replace", replace_then_fail)
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=SECOND, records=[{"id": 3}], next_url=None,
                          stats={"requests": 2, "fetched": 3, "written": 2, "skipped": 1})
    recovered = checkpoint(tmp_path).load()
    assert recovered["next_url"] is None
    assert [r["id"] for p in recovered["pages"] for r in p["records"]] == [1, 2, 3]


def test_legacy_file_is_preserved_and_not_reused(tmp_path: Path) -> None:
    legacy = tmp_path / "issues.pages.json"
    legacy.write_text("old evidence", encoding="utf-8")
    with pytest.raises(PageCheckpointError, match="legacy"):
        checkpoint(tmp_path).load()
    assert legacy.read_text(encoding="utf-8") == "old evidence"


def test_retry_after_uncommitted_orphan_does_not_duplicate_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    first(store)
    real_replace = os.replace
    def fail_replace(*args: object) -> None:
        raise OSError("before index commit")
    monkeypatch.setattr(os, "replace", fail_replace)
    stats = {"requests": 2, "fetched": 3, "written": 2, "skipped": 1}
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=SECOND, records=[{"id": 3}], next_url=None, stats=stats)
    monkeypatch.setattr(os, "replace", real_replace)
    checkpoint(tmp_path).commit_page(url=SECOND, records=[{"id": 3}], next_url=None, stats=stats)
    recovered = checkpoint(tmp_path).load()
    assert [r["id"] for p in recovered["pages"] for r in p["records"]] == [1, 2, 3]
    assert len(list(tmp_path.glob("issues.page-*.json"))) == 3


def test_rejects_fetched_count_below_complete_page_length(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    with pytest.raises(PageCheckpointError, match="statistics"):
        store.commit_page(url=FIRST, records=[{"id": 1}, {"id": 2}], next_url=SECOND,
                          stats={"requests": 1, "fetched": 1, "written": 1, "skipped": 0})
    assert list(tmp_path.iterdir()) == []


def test_first_orphan_without_index_is_uncertain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    def fail_replace(*args: object) -> None:
        raise OSError("before first index commit")
    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(PageCheckpointError):
        first(store)
    pages = list(tmp_path.glob("issues.page-*.json"))
    assert len(pages) == 1
    original = pages[0].read_bytes()
    with pytest.raises(PageCheckpointError, match="index missing.*uncertain"):
        store.load()
    with pytest.raises(PageCheckpointError, match="index missing.*uncertain"):
        first(store)
    assert pages[0].read_bytes() == original
    assert list(tmp_path.glob("issues.page-*.json")) == pages


def test_lost_committed_index_is_uncertain_and_preserves_pages(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    first(store)
    page = next(tmp_path.glob("issues.page-*.json"))
    original = page.read_bytes()
    (tmp_path / "issues.pages.index.json").unlink()
    with pytest.raises(PageCheckpointError, match="index missing.*uncertain"):
        checkpoint(tmp_path).load()
    with pytest.raises(PageCheckpointError, match="index missing.*uncertain"):
        first(checkpoint(tmp_path))
    assert page.read_bytes() == original
    assert list(tmp_path.glob("issues.page-*.json")) == [page]
    assert not (tmp_path / "issues.pages.index.json").exists()


def test_interrupted_page_consumption_resume_and_boundary(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    page = [{"id": 1}, {"id": 2}, {"id": 3}]
    store.commit_page(url=FIRST, records=page, next_url=SECOND, consumed=1,
                      termination="interrupted", stats={"requests": 1, "fetched": 3, "consumed": 1, "written": 1, "skipped": 0})
    saved = checkpoint(tmp_path).load()
    assert saved["termination"] == "interrupted"
    assert saved["pages"][-1]["records"][saved["pages"][-1]["consumed"]:] == page[1:]
    with pytest.raises(PageCheckpointError):
        store.commit_page(url=SECOND, records=[], next_url=None,
                          stats={"requests": 2, "fetched": 3, "written": 1, "skipped": 0})
    store.advance_page(consumed=2, termination="window_boundary",
                       stats={"requests": 1, "fetched": 3, "consumed": 2, "written": 1, "skipped": 1})
    recovered = checkpoint(tmp_path).load()
    assert recovered["termination"] == "window_boundary"
    assert recovered["pages"][-1]["records"][2:] == [{"id": 3}]
    assert recovered["stats"] == {"requests": 1, "fetched": 3, "consumed": 2, "written": 1, "skipped": 1}
    with pytest.raises(PageCheckpointError):
        store.advance_page(consumed=3, termination="complete", stats=recovered["stats"])


def test_interrupted_full_page_resumes_to_next_page(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    store.commit_page(url=FIRST, records=[{"id": 1}], next_url=SECOND, consumed=0,
                      termination="interrupted", stats={"requests": 1, "fetched": 1, "written": 0, "skipped": 0})
    store.advance_page(consumed=1, termination="complete", stats={"requests": 1, "fetched": 1, "written": 1, "skipped": 0})
    assert store.load()["termination"] == "ready"
    store.commit_page(url=SECOND, records=[], next_url=None,
                      stats={"requests": 2, "fetched": 1, "written": 1, "skipped": 0})
    assert store.load()["termination"] == "exhausted"


@pytest.mark.parametrize("consumed,termination,stats", [
    (1, "complete", {"requests": 1, "fetched": 2, "consumed": 1, "written": 1, "skipped": 0}),
    (0, "window_boundary", {"requests": 1, "fetched": 2, "consumed": 0, "written": 0, "skipped": 0}),
    (3, "interrupted", {"requests": 1, "fetched": 2, "consumed": 3, "written": 3, "skipped": 0}),
    (1, "interrupted", {"requests": 1, "fetched": 2, "consumed": 2, "written": 1, "skipped": 1}),
])
def test_rejects_inconsistent_consumption(tmp_path: Path, consumed: int, termination: str, stats: dict) -> None:
    with pytest.raises(PageCheckpointError):
        checkpoint(tmp_path).commit_page(url=FIRST, records=[{"id": 1}, {"id": 2}], next_url=SECOND,
                                         consumed=consumed, termination=termination, stats=stats)
    assert list(tmp_path.iterdir()) == []


def test_advance_crash_keeps_previous_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    store.commit_page(url=FIRST, records=[{"id": 1}, {"id": 2}], next_url=SECOND, consumed=1,
                      termination="interrupted", stats={"requests": 1, "fetched": 2, "written": 1, "skipped": 0})
    before = store.load()
    def fail(*args: object) -> None:
        raise OSError("before index commit")
    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PageCheckpointError):
        store.advance_page(consumed=2, termination="complete", stats={"requests": 1, "fetched": 2, "written": 2, "skipped": 0})
    assert checkpoint(tmp_path).load() == before


def test_v1_checkpoint_is_read_only(tmp_path: Path) -> None:
    import hashlib
    page = {"url": FIRST, "records": [{"id": 1}], "next_url": SECOND,
            "stats": {"requests": 1, "fetched": 1, "written": 1, "skipped": 0}}
    canonical = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    raw = canonical(page)
    name = "issues.page-" + "f" * 32 + ".json"
    (tmp_path / name).write_bytes(raw)
    index = {"version": 1, "resource": "issues", "identity": IDENTITY, "initial_url": FIRST,
             "pages": [{"name": name, "sha256": hashlib.sha256(raw).hexdigest()}],
             "next_url": SECOND, "stats": page["stats"]}
    (tmp_path / "issues.pages.index.json").write_bytes(canonical({"state": index, "sha256": hashlib.sha256(canonical(index)).hexdigest()}))
    store = checkpoint(tmp_path)
    assert store.load()["version"] == 1
    with pytest.raises(PageCheckpointError, match="read-only"):
        store.commit_page(url=SECOND, records=[], next_url=None, stats=page["stats"])


def test_digest_valid_but_inconsistent_consumption_rejected(tmp_path: Path) -> None:
    import hashlib
    store = checkpoint(tmp_path)
    store.commit_page(url=FIRST, records=[{"id": 1}, {"id": 2}], next_url=SECOND, consumed=1,
                      termination="interrupted", stats={"requests": 1, "fetched": 2, "written": 1, "skipped": 0})
    index_path = tmp_path / "issues.pages.index.json"
    envelope = json.loads(index_path.read_text(encoding="utf-8"))
    ref = envelope["state"]["pages"][0]
    ref["consumed"] = 2
    canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    envelope["sha256"] = hashlib.sha256(canonical(envelope["state"])).hexdigest()
    index_path.write_bytes(canonical(envelope))
    with pytest.raises(PageCheckpointError, match="consumption"):
        checkpoint(tmp_path).load()


def test_advance_after_index_replace_recovers_new_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = checkpoint(tmp_path)
    store.commit_page(url=FIRST, records=[{"id": 1}, {"id": 2}], next_url=SECOND, consumed=1,
                      termination="interrupted", stats={"requests": 1, "fetched": 2, "written": 1, "skipped": 0})
    real_replace = os.replace
    def fail_after(source: object, target: object) -> None:
        real_replace(source, target)
        raise OSError("after index commit")
    monkeypatch.setattr(os, "replace", fail_after)
    with pytest.raises(PageCheckpointError):
        store.advance_page(consumed=2, termination="complete", stats={"requests": 1, "fetched": 2, "written": 2, "skipped": 0})
    saved = checkpoint(tmp_path).load()
    assert saved["termination"] == "ready"
    assert saved["pages"][-1]["consumed"] == 2
    assert saved["pages"][-1]["records"] == [{"id": 1}, {"id": 2}]


def test_advancing_consumption_reuses_immutable_page(tmp_path: Path) -> None:
    store = checkpoint(tmp_path)
    store.commit_page(url=FIRST, records=[{"id": n} for n in range(10)], next_url=SECOND,
                      consumed=0, termination="interrupted", stats={"requests": 1, "fetched": 10, "written": 0, "skipped": 0})
    original_pages = {p.name: p.read_bytes() for p in tmp_path.glob("issues.page-*.json")}
    for n in range(1, 11):
        store.advance_page(consumed=n, termination="complete" if n == 10 else "interrupted",
                           stats={"requests": 1, "fetched": 10, "written": n, "skipped": 0})
    assert {p.name: p.read_bytes() for p in tmp_path.glob("issues.page-*.json")} == original_pages
    assert store.load()["pages"][-1]["consumed"] == 10
    assert store.load()["termination"] == "ready"


def test_v2_checkpoint_is_read_only(tmp_path: Path) -> None:
    import hashlib
    stats = {"requests": 1, "fetched": 2, "consumed": 1, "written": 1, "skipped": 0}
    page = {"url": FIRST, "records": [{"id": 1}, {"id": 2}], "next_url": SECOND,
            "stats": stats, "consumed": 1, "termination": "interrupted"}
    canonical = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    raw = canonical(page)
    name = "issues.page-" + "e" * 32 + ".json"
    (tmp_path / name).write_bytes(raw)
    index = {"version": 2, "resource": "issues", "identity": IDENTITY, "initial_url": FIRST,
             "pages": [{"name": name, "sha256": hashlib.sha256(raw).hexdigest()}],
             "next_url": SECOND, "stats": stats, "termination": "interrupted"}
    index_path = tmp_path / "issues.pages.index.json"
    index_path.write_bytes(canonical({"state": index, "sha256": hashlib.sha256(canonical(index)).hexdigest()}))
    old_index = index_path.read_bytes()
    store = checkpoint(tmp_path)
    assert store.load()["pages"][0] == page
    with pytest.raises(PageCheckpointError):
        store.advance_page(consumed=2, termination="complete", stats={**stats, "consumed": 2, "written": 2})
    assert index_path.read_bytes() == old_index
    assert (tmp_path / name).read_bytes() == raw
