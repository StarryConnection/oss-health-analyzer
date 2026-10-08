from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from project_health.processing.normalizer import ProcessingError, process_run


RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


def make_source_run(
    tmp_path: Path,
    payloads: dict[str, list[Any]] | None = None,
    *,
    status: str = "success",
    raw_lines: dict[str, list[str]] | None = None,
    collection_evidence: bool = False,
) -> tuple[Path, dict[str, bytes]]:
    source_dir = tmp_path / "raw" / "example__project" / "run-001"
    source_dir.mkdir(parents=True)
    manifest = {
        "status": status,
        "repo": "example/project",
        "window": {
            "start": "2026-01-01T00:00:00Z",
            "end_exclusive": "2026-02-01T00:00:00Z",
        },
        "started_at": "2026-02-01T00:00:00Z",
        "completed_at": "2026-02-01T00:00:05Z",
    }
    (source_dir / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    default_payloads = {
        "commits": [
            {
                "sha": "abc123",
                "html_url": "https://github.com/example/project/commit/abc123",
                "author": {"login": "alice"},
                "committer": {"login": "alice"},
                "commit": {
                    "author": {"date": "2026-01-01T08:00:00+08:00"},
                    "committer": {"date": "2026-01-01T00:00:00Z"},
                    "message": "initial commit",
                    "parents": [],
                },
            }
        ],
        "issues": [
            {
                "id": 11,
                "number": 1,
                "title": "First issue",
                "state": "open",
                "created_at": "2026-01-02T12:00:00+08:00",
                "updated_at": "2026-01-02T13:00:00+08:00",
                "closed_at": None,
                "comments": 2,
                "user": {"login": "bob"},
                "labels": [{"name": "bug"}],
            }
        ],
        "pull_requests": [
            {
                "id": 21,
                "number": 2,
                "title": "Add feature",
                "state": "closed",
                "draft": False,
                "created_at": "2026-01-03T00:00:00Z",
                "updated_at": "2026-01-04T00:00:00Z",
                "closed_at": "2026-01-05T00:00:00Z",
                "merged_at": "2026-01-05T01:00:00Z",
                "user": {"login": "carol"},
                "base": {"ref": "main"},
                "head": {"ref": "feature"},
            }
        ],
        "contributors": [
            {
                "id": 31,
                "login": "alice",
                "contributions": 10,
                "type": "User",
            }
        ],
        "releases": [
            {
                "id": 41,
                "tag_name": "v1.0.0",
                "name": "First release",
                "created_at": "2026-01-10T00:00:00Z",
                "published_at": None,
                "draft": False,
                "prerelease": False,
                "author": {"login": "alice"},
            }
        ],
    }
    payloads = payloads or default_payloads
    before: dict[str, bytes] = {}
    for resource, filename in RESOURCE_FILES.items():
        path = source_dir / filename
        if raw_lines and resource in raw_lines:
            content = "\n".join(raw_lines[resource]) + "\n"
        else:
            content = "".join(
                json.dumps(record, ensure_ascii=False) + "\n"
                for record in payloads.get(resource, [])
            )
        path.write_text(content, encoding="utf-8")
        before[filename] = path.read_bytes()
    if collection_evidence:
        manifest["resources"] = {
            resource: {
                "path": filename,
                "status": "success",
                "requests": 2,
                "fetched": len(before[filename].splitlines()),
                "written": len(before[filename].splitlines()),
                "skipped": 0,
            }
            for resource, filename in RESOURCE_FILES.items()
        }
        (source_dir / "manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
    return source_dir, before


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_process_run_writes_all_resources_and_preserves_raw(
    tmp_path: Path,
) -> None:
    source_dir, before = make_source_run(tmp_path)

    output_dir = process_run(source_dir, tmp_path / "processed")
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["status"] == "success"
    assert manifest["repo"] == "example/project"
    assert manifest["source_run_id"] == "run-001"
    assert manifest["schema_version"] == 1
    assert manifest["window"] == {
        "start": "2026-01-01T00:00:00Z",
        "end_exclusive": "2026-02-01T00:00:00Z",
    }

    expected_written = {
        "commits": 1,
        "issues": 1,
        "pull_requests": 1,
        "contributors": 1,
        "releases": 1,
    }
    for resource, filename in RESOURCE_FILES.items():
        path = output_dir / filename
        assert path.is_file()
        records = read_jsonl(path)
        assert len(records) == expected_written[resource]
        stats = manifest["resources"][resource]
        assert stats["written"] == len(records)
        assert stats["input_records"] == 1
        assert stats["invalid"] == 0
        assert stats["duplicates"] == 0
        assert stats["skipped"] == 0
        assert stats["invalid_reasons"] == {}
        assert not path.with_name(path.name + ".partial").exists()

    commit = read_jsonl(output_dir / "commits.jsonl")[0]
    assert commit["resource"] == "commit"
    assert commit["record_id"] == "abc123"
    assert commit["event_time"] == "2026-01-01T00:00:00Z"
    assert commit["actor_login"] == "alice"
    assert commit["message"] == "initial commit"
    assert commit["parent_count"] == 0
    assert commit["raw"]["sha"] == "abc123"

    issue = read_jsonl(output_dir / "issues.jsonl")[0]
    assert issue["resource"] == "issue"
    assert issue["event_time"] == "2026-01-02T04:00:00Z"
    assert issue["updated_at"] == "2026-01-02T05:00:00Z"
    assert issue["label_names"] == ["bug"]

    pull_request = read_jsonl(output_dir / "pull_requests.jsonl")[0]
    assert pull_request["resource"] == "pull_request"
    assert pull_request["base_ref"] == "main"
    assert pull_request["head_ref"] == "feature"
    assert pull_request["merged_at"] == "2026-01-05T01:00:00Z"

    contributor = read_jsonl(output_dir / "contributors.jsonl")[0]
    assert contributor["resource"] == "contributor"
    assert contributor["event_time"] is None
    assert contributor["collected_at"] == "2026-02-01T00:00:05Z"
    assert contributor["contributions"] == 10

    release = read_jsonl(output_dir / "releases.jsonl")[0]
    assert release["resource"] == "release"
    assert release["event_time"] == "2026-01-10T00:00:00Z"
    assert release["published_at"] is None

    for filename, content in before.items():
        assert (source_dir / filename).read_bytes() == content


def test_process_run_copies_only_successful_collection_evidence(
    tmp_path: Path,
) -> None:
    source_dir, _ = make_source_run(tmp_path, collection_evidence=True)

    output_dir = process_run(source_dir, tmp_path / "processed")
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

    assert set(manifest["source_collection"]) == set(RESOURCE_FILES)
    assert manifest["source_collection"]["commits"] == {
        "status": "success",
        "page_count": 2,
        "fetched": 1,
        "written": 1,
        "skipped": 0,
    }
    assert all("path" not in item for item in manifest["source_collection"].values())

def test_incomplete_collection_evidence_is_not_promoted_as_complete(
    tmp_path: Path,
) -> None:
    source_dir, _ = make_source_run(tmp_path, collection_evidence=True)
    manifest_path = source_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["resources"]["issues"]["status"] = "failed"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    output_dir = process_run(source_dir, tmp_path / "processed")
    processed = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

    assert "source_collection" not in processed


def test_invalid_records_and_duplicates_are_counted(tmp_path: Path) -> None:
    valid_commit = {
        "sha": "same",
        "commit": {"author": {"date": "2026-01-01T00:00:00Z"}},
    }
    invalid_commit = {"commit": {"author": {"date": "2026-01-01T00:00:00Z"}}}
    bad_time_commit = {
        "sha": "bad-time",
        "commit": {"author": {"date": "not-a-time"}},
    }
    outside_commit = {
        "sha": "outside",
        "commit": {"author": {"date": "2026-02-01T00:00:00Z"}},
    }
    issue = {
        "id": 1,
        "number": 1,
        "created_at": "2026-01-01T00:00:00Z",
    }
    issue_pr = {
        "id": 2,
        "number": 2,
        "created_at": "2026-01-01T00:00:00Z",
        "pull_request": {"url": "https://example.test/pulls/2"},
    }
    contributor = {"id": 3, "login": "ok", "contributions": 1}
    bad_contributor = {"id": 4, "login": "bad", "contributions": "one"}
    payloads = {
        "commits": [valid_commit, valid_commit, invalid_commit, bad_time_commit, outside_commit],
        "issues": [issue, issue_pr],
        "pull_requests": [],
        "contributors": [contributor, contributor, bad_contributor],
        "releases": [],
    }
    source_dir, _ = make_source_run(tmp_path, payloads)

    output_dir = process_run(source_dir, tmp_path / "processed")
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

    commit_stats = manifest["resources"]["commits"]
    assert commit_stats["input_records"] == 5
    assert commit_stats["written"] == 1
    assert commit_stats["duplicates"] == 1
    assert commit_stats["invalid"] == 3
    assert commit_stats["skipped"] == 4
    assert commit_stats["invalid_reasons"] == {
        "invalid_timestamp": 1,
        "missing_id": 1,
        "outside_source_window": 1,
    }

    issue_stats = manifest["resources"]["issues"]
    assert issue_stats["written"] == 1
    assert issue_stats["invalid_reasons"] == {"issue_is_pull_request": 1}

    contributor_stats = manifest["resources"]["contributors"]
    assert contributor_stats["written"] == 1
    assert contributor_stats["duplicates"] == 1
    assert contributor_stats["invalid_reasons"] == {"invalid_field_type": 1}


def test_processing_rejects_failed_or_incomplete_source(tmp_path: Path) -> None:
    source_dir, _ = make_source_run(tmp_path, status="failed")
    with pytest.raises(ProcessingError, match="status must be success"):
        process_run(source_dir, tmp_path / "processed")

    missing_source, _ = make_source_run(tmp_path / "missing", status="success")
    (missing_source / "issues.jsonl").unlink()
    with pytest.raises(ProcessingError, match="missing resource files"):
        process_run(missing_source, tmp_path / "processed")

    with pytest.raises(ProcessingError, match="does not exist"):
        process_run(tmp_path / "not-found", tmp_path / "processed")


def test_existing_output_directory_is_not_overwritten(tmp_path: Path) -> None:
    source_dir, _ = make_source_run(tmp_path)
    output_root = tmp_path / "processed"
    first_output = process_run(source_dir, output_root)
    marker = first_output / "marker.txt"
    marker.write_text("keep", encoding="utf-8")

    with pytest.raises(ProcessingError, match="already exists"):
        process_run(source_dir, output_root)
    assert marker.read_text(encoding="utf-8") == "keep"


def test_invalid_json_is_skipped_and_empty_resources_are_written(tmp_path: Path) -> None:
    source_dir, _ = make_source_run(
        tmp_path,
        raw_lines={
            "commits": ["{not-json"],
            "issues": [],
            "pull_requests": [],
            "contributors": [],
            "releases": [],
        },
    )

    output_dir = process_run(source_dir, tmp_path / "processed")
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    stats = manifest["resources"]["commits"]
    assert stats["input_records"] == 1
    assert stats["written"] == 0
    assert stats["invalid_reasons"] == {"invalid_json": 1}
    for filename in RESOURCE_FILES.values():
        assert (output_dir / filename).read_text(encoding="utf-8") == ""


def test_processing_cli_help_and_success(tmp_path: Path) -> None:
    source_dir, _ = make_source_run(tmp_path)
    environment = os.environ.copy()
    source_root = Path(__file__).resolve().parents[1] / "src"
    environment["PYTHONPATH"] = str(source_root)

    help_result = subprocess.run(
        [sys.executable, "-m", "project_health.processing.cli", "--help"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--input-dir" in help_result.stdout

    success_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.processing.cli",
            "--input-dir",
            str(source_dir),
            "--output-dir",
            str(tmp_path / "processed"),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert success_result.returncode == 0
    assert "Processing completed:" in success_result.stdout
