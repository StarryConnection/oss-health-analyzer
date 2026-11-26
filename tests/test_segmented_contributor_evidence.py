from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json

import pytest

from project_health.ingestion.github_client import GitHubApiError, GitHubClient
from project_health.ingestion.github_commit_segments import (
    rebuild_commit_segments, require_segment_collection, validate_commit_segments,
)
from project_health.ingestion.github_contributor_snapshot import (
    rebuild_contributor_snapshot, require_contributor_collection, validate_contributor_snapshot,
)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return sha256(value).hexdigest()


def reader(files):
    def read(path, limit, expected):
        value = files[str(path).replace("\\", "/")]
        if len(value) > limit or digest(value) != expected:
            raise ValueError("evidence mismatch")
        return value
    return read


def commit_fixture():
    client = GitHubClient()
    anchor = "a" * 40
    start, end = "2025-01-01T00:00:00Z", "2025-02-01T00:00:00Z"
    row = {"sha": "b" * 40, "commit": {"committer": {"date": "2025-01-10T00:00:00Z"}}}
    url = client._build_url("/repos/example/repo/commits", {"sha": anchor, "per_page": 100,
        "since": "2024-12-31T23:59:59Z", "until": end})
    page = encoded({"url": url, "payload": [row], "headers": {"Link": ""}})
    ref = (row["sha"] + "\t2025-01-10T00:00:00Z\n").encode()
    output = encoded(row) + b"\n"
    proof = {"source": "segmented_commits", "schema_version": 1,
        "request": {"repository_id": "42", "repository_path": "example/repo", "commit_time_basis": "committed_at",
                    "anchor": anchor, "window_start": start, "window_end_exclusive": end},
        "segments": [{"end_exclusive": end, "page_sha256": [digest(page)]}],
        "reference_sha256": digest(ref), "output_sha256": digest(output), "byte_count": len(output), "record_count": 1}
    return proof, {"commit-reference.tsv": ref, "commit-pages/0001-0001.json": page}, output


def contributor_fixture():
    row = {"id": 7, "login": "synthetic", "contributions": 3}
    stamp = "2025-02-03T00:00:00Z"
    url = GitHubClient()._build_url("/repos/example/repo/contributors", {"per_page": 100})
    page = encoded({"url": url, "payload": [row], "headers": {"Link": "", "Date": "Mon, 03 Feb 2025 00:00:00 GMT"}})
    output = encoded(row) + b"\n"
    proof = {"source": "archived_contributor_snapshot", "schema_version": 1, "repository_id": "42",
        "repository_path": "example/repo", "snapshot_at": stamp, "page_sha256": [digest(page)],
        "output_sha256": digest(output), "byte_count": len(output), "record_count": 1, "contribution_total": 3}
    return proof, {"contributor-pages/0001.json": page}, output


def test_fixed_head_archive_rebuild_and_boundaries():
    proof, files, expected = commit_fixture()
    proof = validate_commit_segments(proof, repo="example/repo", window={"start": "2025-01-01T00:00:00Z", "end_exclusive": "2025-02-01T00:00:00Z"})
    target = BytesIO()
    assert rebuild_commit_segments(proof, reader(files), target) == 1
    assert target.read() == expected
    require_segment_collection(proof, {"status": "complete", "end_reached": True, "page_count": 1, "written": 1})
    bad = deepcopy(proof)
    bad["segments"][0]["end_exclusive"] = "2025-01-31T00:00:00Z"
    with pytest.raises(ValueError):
        validate_commit_segments(bad)
    bad = deepcopy(proof)
    bad["reference_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        rebuild_commit_segments(bad, reader(files), BytesIO())
    with pytest.raises(ValueError):
        require_segment_collection(proof, {"status": "complete", "end_reached": False, "page_count": 1, "written": 1})


def test_contributor_snapshot_requires_page_count_timestamp_and_matching_total():
    proof, files, expected = contributor_fixture()
    proof = validate_contributor_snapshot(proof, repo="example/repo")
    target = BytesIO()
    rebuild_contributor_snapshot(proof, reader(files), target)
    assert target.read() == expected
    stats = {"status": "complete", "end_reached": True, "page_count": 1, "fetched": 1, "written": 1,
             "skipped": 0, "snapshot_at": proof["snapshot_at"]}
    require_contributor_collection(proof, stats)
    for key, value in (("repository_path", "other/repo"), ("snapshot_at", "2025-02-03T00:00:01Z"), ("contribution_total", 4)):
        bad = deepcopy(proof)
        bad[key] = value
        with pytest.raises(ValueError):
            validate_contributor_snapshot(bad, repo="example/repo") if key == "repository_path" else rebuild_contributor_snapshot(bad, reader(files), BytesIO())
    stats["page_count"] = 2
    with pytest.raises(ValueError):
        require_contributor_collection(proof, stats)


def test_archive_rejects_off_origin_pagination_even_with_matching_digest():
    proof, files, _ = contributor_fixture()
    page = json.loads(files["contributor-pages/0001.json"])
    page["headers"]["Link"] = '<https://attacker.test/repos/example/repo/contributors?per_page=100&page=2>; rel="next"'
    files["contributor-pages/0001.json"] = encoded(page)
    proof["page_sha256"][0] = digest(files["contributor-pages/0001.json"])
    with pytest.raises(GitHubApiError):
        rebuild_contributor_snapshot(proof, reader(files), BytesIO())


def test_local_archive_reader_rejects_changed_and_oversized_files(tmp_path):
    from project_health.analytics.resource_provenance import _local_archive_reader
    (tmp_path / "page").write_bytes(b"data")
    read = _local_archive_reader(tmp_path)
    assert read("page", 4, digest(b"data")) == b"data"
    with pytest.raises(ValueError):
        read("page", 3, digest(b"data"))
    with pytest.raises(ValueError):
        read("page", 4, digest(b"other"))


def test_local_archive_reader_rejects_symlink_parent(tmp_path):
    from project_health.analytics.resource_provenance import ResourceProvenanceError, _local_archive_reader
    real = tmp_path / "real"
    real.mkdir()
    (real / "page").write_bytes(b"data")
    try:
        (tmp_path / "link").symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlink creation unavailable")
    with pytest.raises(ResourceProvenanceError, match="unsafe"):
        _local_archive_reader(tmp_path)("link/page", 4, digest(b"data"))


def test_synthetic_evidence_reaches_metrics_and_storage(tmp_path):
    from project_health.analytics.coverage import build_coverage
    from project_health.analytics.metrics import calculate_metrics
    from project_health.platforms import repository_identity
    from project_health.processing.normalizer import ProcessingError, process_run
    from project_health.storage.monthly_partitions import read_contributor_snapshot
    from project_health.storage.mysql_monthly_sources import prepare_bundle

    commits, commit_files, commit_bytes = commit_fixture()
    contributors, contributor_files, contributor_bytes = contributor_fixture()
    raw = tmp_path / "raw" / "synthetic-run"
    raw.mkdir(parents=True)
    for relative, contents in (commit_files | contributor_files).items():
        path = raw / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
    (raw / "commits.jsonl").write_bytes(commit_bytes)
    (raw / "contributors.jsonl").write_bytes(contributor_bytes)
    absent = {"status": "unavailable", "pages": 0, "requests": 0, "fetched": 0,
              "written": 0, "skipped": 0, "end_reached": False, "reason": "not_observed"}
    manifest = {"schema_version": 2, "status": "partial_failure", "repo": "example/repo",
        "api_url": "https://api.github.com",
        "repository_identity": repository_identity("github", "https://github.com", 42, "example/repo", "public"),
        "repository_detail": {"id": 42, "full_name": "example/repo", "private": False},
        "window": {"start": "2025-01-01T00:00:00Z", "end_exclusive": "2025-02-01T00:00:00Z"},
        "completed_at": "2025-02-04T00:00:00Z", "commit_time_basis": "committed_at",
        "resources": {"repository": {"status": "complete"},
            "commits": {"status": "complete", "path": "commits.jsonl", "pages": 1, "requests": 1,
                "fetched": 1, "written": 1, "skipped": 0, "end_reached": True, "time_field": "commit.committer.date"},
            "contributors": {"status": "complete", "path": "contributors.jsonl", "pages": 1, "requests": 1,
                "fetched": 1, "written": 1, "skipped": 0, "end_reached": True, "snapshot_at": contributors["snapshot_at"]},
            "issues": dict(absent), "pull_requests": dict(absent), "releases": dict(absent)},
        "resource_provenance": {"schema_version": 1, "resources": {"commits": commits, "contributors": contributors}}}
    (raw / "manifest.json").write_bytes(encoded(manifest))
    processed = process_run(raw, tmp_path / "processed")
    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_bytes())
    rows = [json.loads(line) for line in (curated / "metrics.jsonl").read_bytes().splitlines()]
    assert summary["snapshot"] == {"contributor_count": 1, "contribution_total": 3, "collected_at": contributors["snapshot_at"]}
    assert rows[0]["commit_count"] == 1 and rows[0]["issue_opened_count"] is None
    assert build_coverage(summary, rows)["status"] == "partial"
    stage = tmp_path / "stage"
    stage.mkdir()
    assert prepare_bundle(raw, processed, curated, stage)["coverage"]["status"] == "partial"
    snapshot = read_contributor_snapshot(stage / "processed")
    assert len(snapshot) == 1 and snapshot[0]["event_time"] is None
    assert snapshot[0]["collected_at"] == contributors["snapshot_at"]
    manifest["resources"]["issues"]["status"] = "complete"
    manifest["resources"]["issues"]["end_reached"] = True
    (raw / "manifest.json").write_bytes(encoded(manifest))
    with pytest.raises(ProcessingError):
        process_run(raw, tmp_path / "bad")
