from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.metrics import MetricsError, calculate_metrics


RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


def record(
    resource: str,
    record_id: str,
    event_time: str | None,
    *,
    actor_login: str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    value = {
        "schema_version": 1,
        "resource": resource,
        "repo": "example/project",
        "source_run_id": "run-001",
        "record_id": record_id,
        "event_time": event_time,
        "collected_at": "2026-03-01T00:00:00Z",
        "actor_login": actor_login,
        "raw": {"record_id": record_id},
    }
    value.update(fields)
    return value


def make_processed_run(
    tmp_path: Path,
    payloads: dict[str, list[dict[str, Any]]] | None = None,
    *,
    status: str = "success",
    window: tuple[str, str] | None = None,
) -> tuple[Path, dict[str, bytes]]:
    source_dir = tmp_path / "processed" / "example__project" / "run-001"
    source_dir.mkdir(parents=True)
    manifest = {
        "status": status,
        "repo": "example/project",
        "source_run_id": "run-001",
        "schema_version": 1,
        "processed_at": "2026-03-01T00:00:00Z",
    }
    if window is not None:
        manifest["window"] = {
            "start": window[0],
            "end_exclusive": window[1],
        }
    (source_dir / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    payloads = payloads or {
        "commits": [],
        "issues": [],
        "pull_requests": [],
        "contributors": [],
        "releases": [],
    }
    before: dict[str, bytes] = {}
    for resource, filename in RESOURCE_FILES.items():
        content = "".join(
            json.dumps(item, ensure_ascii=False) + "\n"
            for item in payloads.get(resource, [])
        )
        path = source_dir / filename
        path.write_text(content, encoding="utf-8")
        before[filename] = path.read_bytes()
    return source_dir, before


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def add_complete_source_evidence(source_dir: Path) -> None:
    manifest_path = source_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    collection: dict[str, dict[str, Any]] = {}
    processing: dict[str, dict[str, Any]] = {}
    for resource, filename in RESOURCE_FILES.items():
        count = len((source_dir / filename).read_text(encoding="utf-8").splitlines())
        collection[resource] = {
            "status": "success",
            "page_count": 1,
            "fetched": count,
            "written": count,
            "skipped": 0,
        }
        processing[resource] = {
            "status": "success",
            "input_records": count,
            "written": count,
            "invalid": 0,
            "duplicates": 0,
            "skipped": 0,
            "invalid_reasons": {},
        }
    manifest["source_collection"] = collection
    manifest["resources"] = processing
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def test_calculate_monthly_metrics_and_summary(tmp_path: Path) -> None:
    payloads = {
        "commits": [
            record(
                "commit",
                "c-1",
                "2026-01-01T00:00:00Z",
                actor_login="alice",
                sha="c-1",
            ),
        ],
        "issues": [
            record(
                "issue",
                "i-1",
                "2026-01-10T00:00:00Z",
                actor_login="bob",
                number=1,
                closed_at="2026-02-05T00:00:00Z",
            ),
            record(
                "issue",
                "i-2",
                "2026-01-15T00:00:00Z",
                actor_login="bob",
                number=2,
                closed_at="2026-02-07T00:00:00Z",
            ),
        ],
        "pull_requests": [
            record(
                "pull_request",
                "p-1",
                "2026-01-20T00:00:00Z",
                actor_login="alice",
                number=1,
                closed_at="2026-02-01T00:00:00Z",
                merged_at="2026-02-03T00:00:00Z",
            ),
            record(
                "pull_request",
                "p-2",
                "2026-01-25T00:00:00Z",
                actor_login="carol",
                number=2,
                closed_at="2026-02-20T00:00:00Z",
                merged_at=None,
            ),
        ],
        "contributors": [
            record("contributor", "31", None, actor_login="alice", contributions=10),
            record("contributor", "32", None, actor_login="bob", contributions=3),
        ],
        "releases": [
            record("release", "r-1", "2026-03-01T00:00:00Z"),
        ],
    }
    source_dir, before = make_processed_run(tmp_path, payloads)

    output_dir = calculate_metrics(source_dir, tmp_path / "curated")
    metrics = read_jsonl(output_dir / "metrics.jsonl")
    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))

    assert [item["period"] for item in metrics] == ["2026-01", "2026-02", "2026-03"]
    january, february, march = metrics

    assert january["commit_count"] == 1
    assert january["issue_opened_count"] == 2
    assert january["issue_closed_count"] == 0
    assert january["pr_opened_count"] == 2
    assert january["pr_closed_count"] == 0
    assert january["pr_merge_rate"] is None
    assert january["active_contributor_count"] == 3

    assert february["issue_closed_count"] == 2
    assert february["pr_closed_count"] == 2
    assert february["pr_merged_count"] == 1
    assert february["pr_merge_rate"] == 0.5
    assert february["issue_closed_duration_sample_count"] == 2
    assert february["issue_closed_median_days"] == 24.5
    assert february["pr_merged_duration_sample_count"] == 1
    assert february["pr_merged_median_days"] == 14.0
    assert february["active_contributor_count"] == 0

    assert march["release_count"] == 1
    assert march["commit_count"] == 0
    assert march["active_contributor_count"] == 0

    assert summary["period_start"] == "2026-01-01T00:00:00Z"
    assert summary["period_end"] == "2026-04-01T00:00:00Z"
    assert summary["period_count"] == 3
    assert summary["totals"]["commit_count"] == 1
    assert summary["totals"]["issue_opened_count"] == 2
    assert summary["totals"]["pr_merged_count"] == 1
    assert summary["totals"]["pr_merge_rate"] == 0.5
    assert summary["totals"]["active_contributor_peak"] == 3
    assert summary["snapshot"] == {
        "contributor_count": 2,
        "contribution_total": 13,
        "collected_at": "2026-03-01T00:00:00Z",
    }
    assert "issue_close_rate" not in summary
    assert all("issue_close_rate" not in item for item in metrics)

    for filename, content in before.items():
        assert (source_dir / filename).read_bytes() == content


def test_empty_events_produce_empty_metrics_and_snapshot_summary(tmp_path: Path) -> None:
    payloads = {
        "commits": [],
        "issues": [],
        "pull_requests": [],
        "contributors": [
            record("contributor", "31", None, actor_login="alice", contributions=4)
        ],
        "releases": [],
    }
    source_dir, _ = make_processed_run(tmp_path, payloads)

    output_dir = calculate_metrics(source_dir, tmp_path / "curated")
    metrics_path = output_dir / "metrics.jsonl"
    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))

    assert metrics_path.read_text(encoding="utf-8") == ""
    assert summary["period_start"] is None
    assert summary["period_end"] is None
    assert summary["period_count"] == 0
    assert summary["snapshot"]["contributor_count"] == 1
    assert summary["snapshot"]["contribution_total"] == 4
    assert "source" not in summary


def test_summary_contains_versioned_source_evidence_when_available(
    tmp_path: Path,
) -> None:
    payloads = {
        "commits": [record("commit", "c-1", "2026-01-20T00:00:00Z", sha="c-1")],
        "issues": [],
        "pull_requests": [],
        "contributors": [],
        "releases": [],
    }
    source_dir, _ = make_processed_run(
        tmp_path,
        payloads,
        window=("2026-01-15T00:00:00Z", "2026-02-01T00:00:00Z"),
    )
    add_complete_source_evidence(source_dir)

    output_dir = calculate_metrics(source_dir, tmp_path / "curated")
    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))

    assert summary["schema_version"] == 1
    assert summary["source"]["schema_version"] == 1
    assert summary["source"]["requested_window"] == {
        "start": "2026-01-15T00:00:00Z",
        "end_exclusive": "2026-02-01T00:00:00Z",
    }
    assert summary["source"]["resources"]["commits"] == {
        "collection": {
            "status": "success",
            "page_count": 1,
            "fetched": 1,
            "written": 1,
            "skipped": 0,
        },
        "processing": {
            "status": "success",
            "input_records": 1,
            "written": 1,
            "invalid": 0,
            "duplicates": 0,
            "skipped": 0,
            "invalid_reasons": {},
        },
    }


def test_monthly_merge_rate_rejects_a_value_above_one(tmp_path: Path) -> None:
    payloads = {
        "commits": [],
        "issues": [],
        "pull_requests": [
            record(
                "pull_request", "p-1", "2026-01-01T00:00:00Z",
                number=1, closed_at="2026-02-02T00:00:00Z",
                merged_at="2026-02-02T00:00:00Z",
            ),
            record(
                "pull_request", "p-2", "2026-01-02T00:00:00Z",
                number=2, closed_at=None, merged_at="2026-02-03T00:00:00Z",
            ),
        ],
        "contributors": [],
        "releases": [],
    }
    source_dir, _ = make_processed_run(tmp_path, payloads)

    with pytest.raises(MetricsError, match="merge rate is outside 0..1"):
        calculate_metrics(source_dir, tmp_path / "curated")


def test_summary_merge_rate_rejects_a_value_above_one(tmp_path: Path) -> None:
    payloads = {
        "commits": [],
        "issues": [],
        "pull_requests": [
            record(
                "pull_request", "p-1", "2026-01-01T00:00:00Z",
                number=1, closed_at=None, merged_at="2026-02-02T00:00:00Z",
            ),
            record(
                "pull_request", "p-2", "2026-01-02T00:00:00Z",
                number=2, closed_at=None, merged_at="2026-02-03T00:00:00Z",
            ),
            record(
                "pull_request", "p-3", "2026-01-03T00:00:00Z",
                number=3, closed_at="2026-03-02T00:00:00Z", merged_at=None,
            ),
        ],
        "contributors": [],
        "releases": [],
    }
    source_dir, _ = make_processed_run(tmp_path, payloads)

    with pytest.raises(MetricsError, match="summary PR merge rate is outside 0..1"):
        calculate_metrics(source_dir, tmp_path / "curated")


def test_window_excludes_out_of_window_issue_and_pull_request_actions(
    tmp_path: Path,
) -> None:
    payloads = {
        "commits": [],
        "issues": [
            record(
                "issue",
                "i-in",
                "2026-01-05T00:00:00Z",
                number=1,
                closed_at="2026-01-20T00:00:00Z",
            ),
            record(
                "issue",
                "i-out",
                "2026-01-06T00:00:00Z",
                number=2,
                closed_at="2026-02-05T00:00:00Z",
            ),
        ],
        "pull_requests": [
            record(
                "pull_request",
                "pr-in",
                "2026-01-07T00:00:00Z",
                number=1,
                closed_at="2026-01-21T00:00:00Z",
                merged_at="2026-01-22T00:00:00Z",
            ),
            record(
                "pull_request",
                "pr-out",
                "2026-01-08T00:00:00Z",
                number=2,
                closed_at="2026-02-06T00:00:00Z",
                merged_at="2026-02-07T00:00:00Z",
            ),
        ],
        "contributors": [],
        "releases": [],
    }
    source_dir, before = make_processed_run(
        tmp_path,
        payloads,
        window=("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"),
    )

    output_dir = calculate_metrics(source_dir, tmp_path / "curated")
    metrics = read_jsonl(output_dir / "metrics.jsonl")

    assert [item["period"] for item in metrics] == ["2026-01"]
    assert metrics[0]["issue_opened_count"] == 2
    assert metrics[0]["issue_closed_count"] == 1
    assert metrics[0]["pr_opened_count"] == 2
    assert metrics[0]["pr_closed_count"] == 1
    assert metrics[0]["pr_merged_count"] == 1
    assert metrics[0]["issue_closed_duration_sample_count"] == 1
    assert metrics[0]["pr_merged_duration_sample_count"] == 1

    for filename, content in before.items():
        assert (source_dir / filename).read_bytes() == content


def test_invalid_source_or_record_is_rejected(tmp_path: Path) -> None:
    failed_source, _ = make_processed_run(tmp_path / "failed", status="failed")
    with pytest.raises(MetricsError, match="status must be success"):
        calculate_metrics(failed_source, tmp_path / "curated")

    invalid_payloads = {
        "commits": [record("commit", "c-1", None, actor_login="alice")],
        "issues": [],
        "pull_requests": [],
        "contributors": [],
        "releases": [],
    }
    invalid_source, _ = make_processed_run(tmp_path / "invalid", invalid_payloads)
    with pytest.raises(MetricsError, match="event_time must be a timestamp"):
        calculate_metrics(invalid_source, tmp_path / "curated")

    missing_source, _ = make_processed_run(tmp_path / "missing")
    (missing_source / "issues.jsonl").unlink()
    with pytest.raises(MetricsError, match="missing resource files"):
        calculate_metrics(missing_source, tmp_path / "curated")


def test_existing_output_is_not_overwritten(tmp_path: Path) -> None:
    source_dir, _ = make_processed_run(tmp_path)
    output_root = tmp_path / "curated"
    output_dir = calculate_metrics(source_dir, output_root)
    marker = output_dir / "marker.txt"
    marker.write_text("keep", encoding="utf-8")

    with pytest.raises(MetricsError, match="already exists"):
        calculate_metrics(source_dir, output_root)
    assert marker.read_text(encoding="utf-8") == "keep"


def test_metrics_cli_help_and_success(tmp_path: Path) -> None:
    source_dir, _ = make_processed_run(tmp_path)
    environment = os.environ.copy()
    source_root = Path(__file__).resolve().parents[1] / "src"
    environment["PYTHONPATH"] = str(source_root)

    help_result = subprocess.run(
        [sys.executable, "-m", "project_health.analytics.cli", "--help"],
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
            "project_health.analytics.cli",
            "--input-dir",
            str(source_dir),
            "--output-dir",
            str(tmp_path / "curated"),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert success_result.returncode == 0
    assert "Metrics completed:" in success_result.stdout
