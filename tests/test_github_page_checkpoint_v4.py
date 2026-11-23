import hashlib
import json
import os
from copy import deepcopy

import pytest
from project_health.ingestion.github_page_checkpoint import GitHubPageCheckpoint, GitHubPageCheckpointV4, PageCheckpointError

IDENTITY = hashlib.sha256(b"repository-window-principal").hexdigest()
ORIGIN = hashlib.sha256(b"synthetic-run-a").hexdigest()
URL = "https://api.github.com/repos/a/b/commits?per_page=100&page=1"
NEXT = "https://api.github.com/repos/a/b/commits?per_page=100&page=2"


def cp(path, cls=GitHubPageCheckpointV4, identity=IDENTITY):
    path.mkdir()
    return cls(path, resource="commits", identity=identity, initial_url=URL)


def stats(n):
    return {"requests": n, "fetched": n, "consumed": n, "written": n, "skipped": 0}


@pytest.mark.skipif(os.name != "nt", reason="Windows file sharing guard")
def test_append_reuses_a_verified_page_while_writes_are_denied(tmp_path, monkeypatch):
    store = cp(tmp_path / "store")
    first = dict(url=URL, records=[{"id": 1}], next_url=NEXT, stats=stats(1),
                 first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    store.commit_page(**first)
    index_before = json.loads((store.run_dir / store.filename).read_bytes())
    page = store.run_dir / index_before["state"]["pages"][0]["name"]
    raw = page.read_bytes()
    reads = []
    original = store._read_file

    def read(name):
        if name == page.name:
            reads.append(name)
        return original(name)

    monkeypatch.setattr(store, "_read_file", read)
    third = NEXT.replace("page=2", "page=3")
    with store.append_session() as initial:
        assert initial["next_url"] == NEXT
        with pytest.raises(PermissionError):
            with page.open("r+b"):
                pass
        store.commit_page(**dict(first, url=NEXT, next_url=third, stats=stats(2)))
        store.commit_page(**dict(first, url=third, next_url=None, stats=stats(3)))
        assert len(reads) == 1
    with page.open("r+b") as reopened:
        assert reopened.read() == raw
    assert len(store.load()["pages"]) == 3 and len(reads) == 2


def test_unavailable_guard_still_detects_same_length_corruption(tmp_path, monkeypatch):
    from project_health.ingestion import github_page_checkpoint as module

    def unavailable(path):
        raise OSError("no sharing guard")

    monkeypatch.setattr(module, "_open_windows_page_guard", unavailable)
    store = cp(tmp_path / "store")
    first = dict(url=URL, records=[{"id": 1}], next_url=NEXT, stats=stats(1),
                 first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    store.commit_page(**first)
    index = store.run_dir / store.filename
    saved_index = index.read_bytes()
    page = store.run_dir / json.loads(saved_index)["state"]["pages"][0]["name"]
    with store.append_session():
        payload = page.read_bytes()
        changed = payload.replace(b'"id":1', b'"id":2')
        assert changed != payload and len(changed) == len(payload)
        page.write_bytes(changed)
        with pytest.raises(PageCheckpointError, match="page digest mismatch"):
            store.commit_page(**dict(first, url=NEXT, next_url=None, stats=stats(2)))
    assert index.read_bytes() == saved_index


def test_page_reader_checks_the_index_again_when_exhausted(tmp_path):
    store = cp(tmp_path / "store")
    store.commit_page(url=URL, records=[{"id": 1}], next_url=None, stats=stats(1),
                      first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    header, pages = store.read_pages()
    assert len(header["pages"]) == 1 and next(pages)["records"] == [{"id": 1}]
    index = store.run_dir / store.filename
    index.write_bytes(index.read_bytes() + b" ")
    with pytest.raises(PageCheckpointError, match="index changed while scanning"):
        next(pages)


def test_commit_alias_checkpoint_reopen_copy_and_binding(tmp_path):
    alias = "https://api.github.com/repositories/1062897/commits?per_page=100&page=2"
    def bound(path, rid="1062897"):
        return GitHubPageCheckpointV4(path, resource="commits", identity=IDENTITY, initial_url=URL, repository_id=rid)
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    store = bound(a)
    store.commit_page(url=URL, records=[{}], next_url=alias, stats=stats(1), first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    assert bound(a).load()["next_url"] == alias
    with pytest.raises(PageCheckpointError): bound(a, "1062898").load()
    with pytest.raises(PageCheckpointError): GitHubPageCheckpointV4(a, resource="commits", identity=IDENTITY, initial_url=URL).load()
    store.copy_to(bound(b))
    resumed = bound(b)
    resumed.commit_page(url=alias, records=[{}], next_url=None, stats=stats(2), first_observed_at="2025-01-02T00:00:00Z", origin_run_id=ORIGIN)
    assert bound(b).load()["termination"] == "exhausted"


def test_repeated_copy_retains_first_provenance(tmp_path):
    a, b, c = (cp(tmp_path / name) for name in "abc")
    a.commit_page(url=URL, records=[{"id": 1}], next_url=NEXT, stats=stats(1), first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    a.copy_to(b)
    b.commit_page(url=NEXT, records=[{"id": 2}], next_url=None, stats=stats(2), first_observed_at="2025-01-02T00:00:00Z", origin_run_id=hashlib.sha256(b"b").hexdigest())
    b.copy_to(c)
    assert c.load() == b.load()
    assert c.load()["pages"][0]["origin_run_id"] == ORIGIN
    assert c.load()["pages"][0]["first_observed_at"] == "2025-01-01T00:00:00Z"
    with pytest.raises(PageCheckpointError): a.copy_to(c)


def test_timing_chain_and_identity_fail_closed(tmp_path):
    a, b = cp(tmp_path / "a"), cp(tmp_path / "b", identity="f" * 64)
    a.commit_page(url=URL, records=[{}], next_url=NEXT, stats=stats(1), first_observed_at="2025-01-02T00:00:00Z", origin_run_id=ORIGIN)
    for stamp in ("2025-01-01T00:00:00Z", "9999-01-01T00:00:00Z", "bad"):
        with pytest.raises(PageCheckpointError):
            a.commit_page(url=NEXT, records=[{}], next_url=None, stats=stats(2), first_observed_at=stamp, origin_run_id=ORIGIN)
    with pytest.raises(PageCheckpointError): a.copy_to(b)
    with pytest.raises(PageCheckpointError):
        a.commit_page(url=NEXT, records=[{}], next_url=None, stats=stats(2), first_observed_at="2025-01-03T00:00:00Z", origin_run_id="secret")


def test_corruption_and_old_not_migrated(tmp_path):
    old = cp(tmp_path / "old", GitHubPageCheckpoint)
    old.commit_page(url=URL, records=[{}], next_url=None, stats=stats(1))
    reader = GitHubPageCheckpointV4(old.run_dir, resource="commits", identity=IDENTITY, initial_url=URL)
    assert reader.load()["version"] == 3
    with pytest.raises(PageCheckpointError): reader.copy_to(cp(tmp_path / "new"))
    a = cp(tmp_path / "a")
    a.commit_page(url=URL, records=[{}], next_url=None, stats=stats(1), first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    index = json.loads((a.run_dir / a.filename).read_text(encoding="utf-8"))
    page = a.run_dir / index["state"]["pages"][0]["name"]
    page.write_bytes(page.read_bytes() + b" ")
    with pytest.raises(PageCheckpointError): a.load()

def test_interrupted_replay_preserves_immutable_page(tmp_path):
    a, b = cp(tmp_path / "a"), cp(tmp_path / "b")
    a.commit_page(url=URL, records=[{"x": 1}, {"x": 2}], next_url=None,
                  stats={"requests": 1, "fetched": 2, "consumed": 1, "written": 1, "skipped": 0},
                  consumed=1, termination="interrupted", first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    a.copy_to(b)
    b.advance_page(consumed=2, termination="complete", stats={"requests": 1, "fetched": 2, "consumed": 2, "written": 2, "skipped": 0})
    assert b.load()["pages"][0]["first_observed_at"] == "2025-01-01T00:00:00Z"
    assert b.load()["pages"][0]["origin_run_id"] == ORIGIN
    index = b.run_dir / b.filename
    data = json.loads(index.read_text(encoding="utf-8")); data["state"]["pages"][0]["consumed"] = 1
    index.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(PageCheckpointError): b.load()


def test_secret_url_and_symlink_directory_rejected(tmp_path):
    with pytest.raises(PageCheckpointError):
        GitHubPageCheckpointV4(tmp_path, resource="commits", identity=IDENTITY, initial_url=URL + "&token=SECRET")
    if not hasattr(tmp_path, "symlink_to"):
        pytest.skip("symlinks unavailable")
    target = tmp_path / "target"; target.mkdir()
    link = tmp_path / "link"
    try: link.symlink_to(target, target_is_directory=True)
    except OSError: pytest.skip("symlink creation unavailable")
    with pytest.raises(PageCheckpointError):
        GitHubPageCheckpointV4(link, resource="commits", identity=IDENTITY, initial_url=URL)


@pytest.mark.parametrize("failure", ["page", "index"])
def test_copy_failure_leaves_target_unusable(tmp_path, monkeypatch, failure):
    a, b, c = (cp(tmp_path / name) for name in "abc")
    a.commit_page(url=URL, records=[{}], next_url=NEXT, stats=stats(1), first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    a.commit_page(url=NEXT, records=[{}], next_url=None, stats=stats(2), first_observed_at="2025-01-02T00:00:00Z", origin_run_id=ORIGIN)
    method = "_write_page" if failure == "page" else "_write_index"
    original = getattr(b, method)
    calls = 0
    def fail_second(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PageCheckpointError("injected")
        return original(*args, **kwargs)
    monkeypatch.setattr(b, method, fail_second)
    with pytest.raises(PageCheckpointError): a.copy_to(b)
    recovered = GitHubPageCheckpointV4(b.run_dir, resource="commits", identity=IDENTITY, initial_url=URL)
    with pytest.raises(PageCheckpointError): recovered.load()
    with pytest.raises(PageCheckpointError): recovered.copy_to(c)
    with pytest.raises(PageCheckpointError):
        recovered.commit_page(url=NEXT, records=[{}], next_url=None, stats=stats(2), first_observed_at="2025-01-02T00:00:00Z", origin_run_id=ORIGIN)
    with pytest.raises(PageCheckpointError): a.copy_to(recovered)


def test_empty_copy_and_marker_conflict(tmp_path):
    a, b = cp(tmp_path / "a"), cp(tmp_path / "b")
    with pytest.raises(PageCheckpointError): a.copy_to(b)
    marker = b.run_dir / "commits.pages.copy-in-progress"
    marker.write_text("interrupted", encoding="utf-8")
    with pytest.raises(PageCheckpointError): b.load()
    with pytest.raises(PageCheckpointError): a.copy_to(b)


def test_nonempty_source_cannot_copy_to_same_directory(tmp_path):
    a = cp(tmp_path / "a")
    a.commit_page(url=URL, records=[{}], next_url=None, stats=stats(1), first_observed_at="2025-01-01T00:00:00Z", origin_run_id=ORIGIN)
    alias = GitHubPageCheckpointV4(a.run_dir, resource="commits", identity=IDENTITY, initial_url=URL)
    for target in (a, alias):
        with pytest.raises(PageCheckpointError): a.copy_to(target)
    assert len(a.load()["pages"]) == 1
