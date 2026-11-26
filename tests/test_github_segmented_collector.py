import json
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

import pytest

import project_health.ingestion.github_segmented_collector as producer
from project_health.ingestion.github_client import GitHubClient, GitHubApiError
from project_health.ingestion.github_commit_segments import rebuild_commit_segments
from project_health.ingestion.github_segmented_collector import collect_segmented_commits
from project_health.platforms import repository_identity


ANCHOR = "a" * 40
FIRST = "b" * 40
SECOND = "c" * 40
START = "2025-01-01T00:00:00Z"
MIDDLE = "2025-02-01T00:00:00Z"
END = "2025-03-01T00:00:00Z"
IDENTITY = repository_identity("github", "https://github.com", 42, "owner/repo", "public")


def record(commit, stamp):
    return {"sha": commit, "commit": {"committer": {"date": stamp}}}


def reference(*rows):
    return "".join(f"{commit}\t{stamp}\n" for commit, stamp in rows).encode()


class FakeClient(GitHubClient):
    def __init__(self, responder):
        super().__init__(base_url="https://api.github.com", token=None)
        self.responder = responder
        self.urls = []

    def get_json(self, path):
        assert path == "/repos/owner/repo"
        return {"id": 42, "full_name": "owner/repo", "private": False}

    def _request_json(self, url, *, opener=None):
        self.urls.append(url)
        return self.responder(url)


def collect(client, target, *, ref=b"", ends=(MIDDLE, END), **kwargs):
    return collect_segmented_commits(client, target, identity=IDENTITY, window_start=START,
                                     window_end_exclusive=END, segment_ends=ends,
                                     anchor=ANCHOR, reference_bytes=ref, **kwargs)


def test_segments_alias_boundaries_and_replay(tmp_path):
    first = record(FIRST, "2025-01-15T00:00:00Z")
    second = record(SECOND, MIDDLE)

    def response(url):
        query = parse_qs(urlsplit(url).query)
        assert query["sha"] == [ANCHOR]
        if query["until"] == [MIDDLE] and "page" not in query:
            alias = url.replace("/repos/owner/repo/", "/repositories/42/") + "&page=2"
            return [first, second], {"Link": f'<{alias}>; rel="next"'}
        if query["until"] == [MIDDLE]:
            return [], {}
        return [second], {}

    client = FakeClient(response)
    root = tmp_path / "attempt"
    result = collect(client, root, ref=reference((FIRST, "2025-01-15T00:00:00Z"), (SECOND, MIDDLE)))
    proof = result.proof
    assert result.fetched == 3
    assert result.repository_detail == {"id": 42, "full_name": "owner/repo", "private": False}
    assert len(client.urls) == 3 and "/repositories/42/" in client.urls[1]
    assert proof["record_count"] == 2
    assert [json.loads(line)["sha"] for line in (root / "commits.jsonl").read_text().splitlines()] == [FIRST, SECOND]
    assert json.loads((root / "proof.json").read_text()) == proof

    def read(relative, limit, digest):
        data = (root / relative).read_bytes()
        assert len(data) <= limit and sha256(data).hexdigest() == digest
        return data

    with (tmp_path / "replay").open("w+b") as output:
        assert rebuild_commit_segments(proof, read, output) == 3
        assert output.read() == (root / "commits.jsonl").read_bytes()


def test_empty_window_and_new_directory_retry(tmp_path):
    client = FakeClient(lambda url: ([], {}))
    target = tmp_path / "empty"
    proof = collect(client, target).proof
    assert proof["record_count"] == 0 and (target / "commits.jsonl").read_bytes() == b""
    with pytest.raises(FileExistsError):
        collect(client, target)
    assert collect(client, tmp_path / "retry").proof["record_count"] == 0


@pytest.mark.parametrize("mode", ["missing", "duplicate", "different_time", "bad_link", "transport", "cancel"])
def test_failure_never_publishes_proof(tmp_path, mode):
    stamp = "2025-01-15T00:00:00Z"
    row = record(FIRST, stamp)

    def response(url):
        if mode == "transport":
            raise GitHubApiError("interrupted")
        if mode == "bad_link":
            return [row], {"Link": '<https://evil.example/commits?page=2>; rel="next"'}
        if mode == "missing":
            return [], {}
        if mode == "different_time":
            return [record(FIRST, "2025-01-16T00:00:00Z")], {}
        if mode == "duplicate":
            return [row, row], {}
        return [row], {}

    client = FakeClient(response)
    root = tmp_path / mode
    with pytest.raises((ValueError, GitHubApiError)):
        collect(client, root, ref=reference((FIRST, stamp)), cancel_check=(lambda: mode == "cancel"))
    assert not (root / "proof.json").exists()
    assert not (root / "commits.jsonl").exists()


def test_bad_reference_and_boundaries_fail_before_directory_or_requests(tmp_path):
    client = FakeClient(lambda url: ([], {}))
    root = tmp_path / "bad"
    with pytest.raises(ValueError):
        collect(client, root, ref=reference((FIRST, START), (FIRST, START)))
    with pytest.raises(ValueError):
        collect(client, root, ends=(END, MIDDLE))
    assert not root.exists() and not client.urls


@pytest.mark.parametrize("mode", ["transport", "limit", "cancel"])
def test_interruption_after_first_page_never_publishes(tmp_path, mode):
    stamp = "2025-01-15T00:00:00Z"

    def response(url):
        if "page=2" in url:
            raise GitHubApiError("interrupted")
        alias = url.replace("/repos/owner/repo/", "/repositories/42/") + "&page=2"
        return [record(FIRST, stamp)], {"Link": f'<{alias}>; rel="next"'}

    client = FakeClient(response)
    root = tmp_path / mode
    with pytest.raises((ValueError, GitHubApiError)):
        collect(client, root, ref=reference((FIRST, stamp)),
                max_pages=1 if mode == "limit" else 100,
                cancel_check=(lambda: mode == "cancel" and bool(client.urls)))
    assert len(list((root / "commit-pages").iterdir())) == 1
    assert not (root / "proof.json").exists()
    assert not (root / "commits.jsonl").exists()


@pytest.mark.parametrize("remote_id", ["42", True, 42.0])
def test_repository_metadata_requires_integer_id(tmp_path, remote_id):
    client = FakeClient(lambda url: ([], {}))
    client.get_json = lambda path: {"id": remote_id, "full_name": "owner/repo", "private": False}
    root = tmp_path / "bad-id"
    with pytest.raises(ValueError, match="identity differs"):
        collect(client, root)
    assert not client.urls
    assert not (root / "proof.json").exists()


def test_cancel_after_replay_does_not_publish(tmp_path, monkeypatch):
    finished = False
    replay = producer.rebuild_commit_segments

    def replay_then_cancel(*args, **kwargs):
        nonlocal finished
        result = replay(*args, **kwargs)
        finished = True
        return result

    monkeypatch.setattr(producer, "rebuild_commit_segments", replay_then_cancel)
    root = tmp_path / "cancel-replay"
    with pytest.raises(ValueError, match="cancelled"):
        collect(FakeClient(lambda url: ([], {})), root, cancel_check=lambda: finished)
    assert not (root / "commits.jsonl").exists()
    assert not (root / "proof.json").exists()


def test_cancel_after_output_publish_leaves_no_completion_marker(tmp_path, monkeypatch):
    published = False
    original = producer.Path.replace

    def replace_and_cancel(path, destination):
        nonlocal published
        result = original(path, destination)
        if path.name == ".commits.pending":
            published = True
        return result

    monkeypatch.setattr(producer.Path, "replace", replace_and_cancel)
    root = tmp_path / "cancel-before-marker"
    with pytest.raises(ValueError, match="cancelled"):
        collect(FakeClient(lambda url: ([], {})), root, cancel_check=lambda: published)
    assert (root / "commits.jsonl").exists()
    assert not (root / "proof.json").exists()


def test_proof_rename_failure_leaves_no_completion_marker(tmp_path, monkeypatch):
    original = producer.Path.replace

    def fail_proof_rename(path, destination):
        if path.name == ".proof.pending":
            raise OSError("simulated rename failure")
        return original(path, destination)

    monkeypatch.setattr(producer.Path, "replace", fail_proof_rename)
    root = tmp_path / "failed-marker"
    with pytest.raises(OSError, match="rename failure"):
        collect(FakeClient(lambda url: ([], {})), root)
    assert (root / "commits.jsonl").exists()
    assert not (root / "proof.json").exists()
