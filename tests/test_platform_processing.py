"""Synthetic end-to-end coverage for platform-v2 processing and metrics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.coverage import build_coverage
from project_health.analytics.health import calculate_health
from project_health.analytics.health_explanation import explain_health
from project_health.analytics.metrics import calculate_metrics
from project_health.platforms import repository_identity
from project_health.processing.normalizer import process_run


WINDOW_START = "2024-01-01T00:00:00Z"
WINDOW_END = "2024-02-01T00:00:00Z"
COLLECTED_AT = "2024-02-01T01:00:00Z"
RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )


def _platform_run(
    base: Path,
    *,
    platform: str = "gitee",
    records: dict[str, list[dict[str, Any]]] | None = None,
    statuses: dict[str, tuple[str, str | None]] | None = None,
) -> tuple[Path, dict[str, str]]:
    records = records or {resource: [] for resource in RESOURCE_FILES}
    statuses = statuses or {}
    instance = {
        "gitee": "https://gitee.com",
        "gitlab": "https://gitlab.example.test",
    }[platform]
    path = "owner/project" if platform == "gitee" else "group/subgroup/project"
    identity = repository_identity(platform, instance, 314159, path, "public")
    run_id = f"synthetic-{platform}-001"
    raw_dir = base / "raw" / identity["repository_id"] / run_id
    raw_dir.mkdir(parents=True)

    resource_manifest: dict[str, Any] = {
        "repository": {"status": "complete", "fetched": 1, "written": 1}
    }
    for resource, filename in RESOURCE_FILES.items():
        state, reason = statuses.get(resource, ("complete", None))
        rows = records.get(resource, [])
        if state != "unavailable":
            _write_jsonl(raw_dir / filename, rows)
        requests = 0 if state == "unavailable" else 1
        item: dict[str, Any] = {
            "status": state,
            "pages": requests,
            "requests": requests,
            "fetched": len(rows),
            "written": len(rows),
            "skipped": 0,
            "end_reached": state == "complete" or state == "incomplete",
            "time_field": {
                "commits": "author_time",
                "issues": "created_at",
                "pull_requests": "created_at",
                "contributors": "snapshot",
                "releases": "published_at",
            }[resource],
        }
        if state != "complete":
            item["reason"] = reason or "synthetic_resource_unavailable"
        if resource == "contributors":
            item["snapshot_at"] = COLLECTED_AT
        if platform == "gitee" and resource in {"issues", "pull_requests"}:
            labels = (
                ("open", "progressing", "closed", "rejected")
                if resource == "issues"
                else ("open", "closed", "merged")
            )
            item["state_requests"] = {
                label: {
                    "status": "complete",
                    "requests": 1,
                    "pages": 1,
                    "fetched": sum(row.get("state") == label for row in rows),
                    "end_reached": True,
                }
                for label in labels
            }
            item["pages"] = len(labels)
            item["requests"] = len(labels)
        elif platform == "gitee" and resource == "commits":
            item["state_requests"] = {
                "default_branch": {
                    "status": "complete",
                    "requests": 1,
                    "pages": 1,
                    "fetched": len(rows),
                    "end_reached": True,
                }
            }
        resource_manifest[resource] = item

    source_status = (
        "partial_failure"
        if any(status != "complete" for status, _ in statuses.values())
        else "success"
    )
    manifest = {
        "schema_version": 2,
        "status": source_status,
        "repo": identity["path"],
        "repository_identity": identity,
        "source_run_id": run_id,
        "since": WINDOW_START,
        "until": WINDOW_END,
        "window": {"start": WINDOW_START, "end_exclusive": WINDOW_END},
        "api_url": instance,
        "started_at": "2024-02-01T00:59:00Z",
        "completed_at": COLLECTED_AT,
        "resources": resource_manifest,
    }
    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return raw_dir, identity


def _gitee_events() -> dict[str, list[dict[str, Any]]]:
    actor = {"id": 7, "login": "alice"}
    issue_states = ("open", "progressing", "closed", "rejected")
    issues = []
    for index, state in enumerate(issue_states, start=1):
        issue = {
            "id": 100 + index,
            "number": str(900 + index),
            "title": f"Issue {index}",
            "state": state,
            "created_at": f"2024-01-{index + 1:02d}T00:00:00Z",
            "finished_at": {
                "open": "2024-01-03T00:00:00Z",
                "progressing": "2024-01-04T00:00:00Z",
                "closed": "2024-01-05T00:00:00Z",
                "rejected": "2024-01-11T00:00:00Z",
            }[state],
            "user": actor,
        }
        issues.append(issue)
    return {
        "commits": [
            {
                "sha": "commit-1",
                "commit": {
                    "author": {"name": "Alice", "date": "2024-01-01T00:00:00Z"},
                    "committer": {"name": "Other", "date": "2024-02-01T00:00:00Z"},
                    "message": "Synthetic commit",
                },
                "author": actor,
                "committer": {"id": 8, "login": "other"},
            },
            {
                "sha": "commit-at-window-end",
                "commit": {
                    "author": {"name": "Alice", "date": None},
                    "committer": {"name": "Alice", "date": WINDOW_END},
                    "message": "Must be excluded at end-exclusive boundary",
                },
                "author": actor,
            },
        ],
        "issues": issues,
        "pull_requests": [
            {
                "id": 501,
                "number": "22",
                "title": "Synthetic PR",
                "state": "merged",
                "created_at": "2024-01-02T00:00:00Z",
                "closed_at": "2024-01-04T00:00:00Z",
                "merged_at": "2024-01-04T00:00:00Z",
                "user": actor,
            }
        ],
        "contributors": [{"id": 7, "login": "alice", "contributions": 6}],
        "releases": [
            {
                "id": 601,
                "tag_name": "v1.0",
                "name": "Synthetic release",
                "created_at": "2024-01-19T00:00:00Z",
                "published_at": "2024-01-20T00:00:00Z",
                "author": actor,
            }
        ],
    }


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_gitee_processing_metrics_health_and_explanation_use_platform_native_fields(
    tmp_path: Path,
) -> None:
    raw_dir, identity = _platform_run(tmp_path, records=_gitee_events())
    processed = process_run(raw_dir, tmp_path / "processed")
    issue_rows = _read_jsonl(processed / "issues.jsonl")
    assert [row["number"] for row in issue_rows] == ["901", "902", "903", "904"]
    assert [row["closed_at"] is not None for row in issue_rows] == [False, False, True, True]
    assert issue_rows[-1]["closed_at_basis"] == "finished_at"

    commit_rows = _read_jsonl(processed / "commits.jsonl")
    assert len(commit_rows) == 1
    assert commit_rows[0]["event_time"] == "2024-01-01T00:00:00Z"
    assert commit_rows[0]["event_time_basis"] == "commit.author.date"
    assert commit_rows[0]["actor_login"] == "gitee:https://gitee.com:7"
    processed_manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert processed_manifest["resources"]["commits"]["filter_reasons"] == {
        "outside_source_window": 1
    }

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    metrics = _read_jsonl(curated / "metrics.jsonl")
    assert summary["schema_version"] == 2
    assert summary["repository_identity"] == identity
    assert len(metrics) == 1
    row = metrics[0]
    assert row["repository_id"] == identity["repository_id"]
    assert (row["commit_count"], row["issue_opened_count"], row["issue_closed_count"]) == (1, 4, 2)
    assert (row["pr_opened_count"], row["pr_closed_count"], row["pr_merged_count"]) == (1, 1, 1)
    assert row["pr_merge_rate"] == 1.0
    assert row["active_contributor_count"] == 1
    assert row["release_count"] == 1
    assert row["issue_closed_duration_sample_count"] == 2
    assert row["issue_closed_median_days"] == 3.5
    assert row["pr_merged_duration_sample_count"] == 1
    assert row["pr_merged_median_days"] == 2.0

    health_path = calculate_health(curated)
    health = json.loads(health_path.read_text(encoding="utf-8"))
    period = health["periods"][0]
    # activity=(10+40+10+100)/4=40; collaboration=(20+100)/2=60;
    # responsiveness=((1-3.5/30)+(1-2/30))*50=90.83;
    # weighted score=40*.4+60*.35+90.83*.25=59.71.
    assert period["components"] == {
        "activity": 40.0,
        "collaboration": 60.0,
        "responsiveness": 90.83,
    }
    assert period["score"] == 59.71
    assert health["schema_version"] == 2
    assert health["repository_identity"] == identity

    coverage = build_coverage(summary, metrics)
    assert coverage["version"] == coverage["schema_version"] == 2
    assert coverage["repository_identity"] == identity
    assert coverage["status"] == "full"
    explanation = explain_health(metrics, health)
    assert explanation["schema_version"] == 2
    assert explanation["periods"][0]["available"] is True


def test_gitlab_uses_authored_date_then_committed_date_and_never_joins_email(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    records["commits"] = [
        {
            "id": "a" * 40,
            "authored_date": "2024-01-12T12:00:00Z",
            "committed_date": "2024-02-03T12:00:00Z",
            "author_name": "Alice",
            "author_email": "same@example.test",
        },
        {
            "id": "b" * 40,
            "authored_date": None,
            "committed_date": "2024-01-20T12:00:00Z",
            "author_name": "Alice",
            "author_email": "same@example.test",
        },
    ]
    records["issues"] = [
        {
            "id": 77,
            "iid": 9,
            "state": "opened",
            "created_at": "2024-01-05T00:00:00Z",
            "closed_at": None,
            "author": {"id": 7, "username": "alice", "email": "same@example.test"},
        }
    ]
    raw_dir, identity = _platform_run(
        tmp_path,
        platform="gitlab",
        records=records,
        statuses={"releases": ("unavailable", "release_endpoint_unavailable")},
    )
    processed = process_run(raw_dir, tmp_path / "processed")
    commits = _read_jsonl(processed / "commits.jsonl")
    assert [row["event_time"] for row in commits] == [
        "2024-01-12T12:00:00Z",
        "2024-01-20T12:00:00Z",
    ]
    assert commits[0]["event_time_basis"] == "authored_date"
    assert commits[1]["event_time_basis"] == "committed_date"
    assert [row["actor_login"] for row in commits] == [None, None]

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert summary["repo"] == "group/subgroup/project"
    assert row["commit_count"] == 2
    assert row["issue_opened_count"] == 1
    assert row["release_count"] is None
    assert row["active_contributor_count"] is None
    assert summary["source"]["resources"]["commits"]["actor_identity"] == {
        "status": "unavailable",
        "reason": "stable_actor_id_unavailable",
    }
    assert row["repository_id"] == identity["repository_id"]

    health_path = calculate_health(curated)
    health = json.loads(health_path.read_text(encoding="utf-8"))
    assert health["periods"][0]["components"] == {
        "activity": None,
        "collaboration": None,
        "responsiveness": None,
    }
    assert health["periods"][0]["score"] is None
    explanation = explain_health([row], health)
    assert explanation["periods"][0]["available"] is True
    component_reasons = {
        item["key"]: item.get("unavailable_reason")
        for item in explanation["periods"][0]["components"]
    }
    assert component_reasons["activity"]["code"] == "required_activity_input_missing"
    assert component_reasons["collaboration"]["code"] == "reliable_active_contributor_count_unavailable"
    coverage = build_coverage(summary, [row])
    assert coverage["status"] == "partial"
    assert coverage["resources"]["releases"]["collection"]["status"] == "unavailable"


def test_complete_empty_platform_window_proves_zero_but_keeps_empty_samples_null(
    tmp_path: Path,
) -> None:
    raw_dir, _ = _platform_run(tmp_path)
    processed = process_run(raw_dir, tmp_path / "processed")
    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    rows = _read_jsonl(curated / "metrics.jsonl")
    assert summary["period_count"] == 1
    assert len(rows) == 1
    row = rows[0]
    for field in (
        "commit_count",
        "issue_opened_count",
        "issue_closed_count",
        "pr_opened_count",
        "pr_closed_count",
        "pr_merged_count",
        "active_contributor_count",
        "release_count",
        "issue_closed_duration_sample_count",
        "pr_merged_duration_sample_count",
    ):
        assert row[field] == 0
    assert row["pr_merge_rate"] is None
    assert row["issue_closed_median_days"] is None
    assert row["pr_merged_median_days"] is None
    health = json.loads(calculate_health(curated).read_text(encoding="utf-8"))
    assert health["periods"][0]["components"] == {
        "activity": 0.0,
        "collaboration": 0.0,
        "responsiveness": None,
    }
    assert health["periods"][0]["score"] == 0.0


def test_complete_collection_window_filters_and_duplicate_rows_keep_known_metrics(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    commit = _gitee_events()["commits"][0]
    records["commits"] = [commit, commit]
    raw_dir, _ = _platform_run(tmp_path, records=records)

    raw_manifest_path = raw_dir / "manifest.json"
    raw_manifest = json.loads(raw_manifest_path.read_text(encoding="utf-8"))
    commit_collection = raw_manifest["resources"]["commits"]
    # Two records were excluded upstream (window filtering / collection dedupe),
    # while the two written lines include one duplicate for normalizer dedupe.
    commit_collection.update(fetched=4, written=2, skipped=2)
    commit_collection["state_requests"]["default_branch"]["fetched"] = 4
    raw_manifest_path.write_text(json.dumps(raw_manifest, indent=2), encoding="utf-8")

    processed = process_run(raw_dir, tmp_path / "processed")
    processed_manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    commit_processing = processed_manifest["resources"]["commits"]
    assert commit_processing["invalid"] == 0
    assert commit_processing["duplicates"] == 1

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert summary["source"]["resources"]["commits"]["collection"]["skipped"] == 2
    assert summary["source"]["resources"]["commits"]["processing"]["duplicates"] == 1
    assert row["commit_count"] == 1
    assert row["active_contributor_count"] == 1
    coverage = build_coverage(summary, [row])
    assert coverage["status"] == "full"
    assert coverage["resources"]["commits"]["status"] == "full"
    assert coverage["resources"]["commits"]["reasons"] == []
    assert {
        item["code"] for item in coverage["limitations"]
    } >= {"collection_records_excluded", "duplicate_records_removed"}


def test_gitlab_merged_mr_uses_native_merged_at_as_closed_at_fallback(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    records["pull_requests"] = [{
        "id": 800,
        "iid": 17,
        "state": "merged",
        "created_at": "2024-01-02T00:00:00Z",
        "closed_at": None,
        "merged_at": "2024-01-09T00:00:00Z",
        "author": {"id": 17, "username": "reviewer"},
    }]
    raw_dir, _ = _platform_run(tmp_path, platform="gitlab", records=records)
    processed = process_run(raw_dir, tmp_path / "processed")
    mr = _read_jsonl(processed / "pull_requests.jsonl")[0]
    assert mr["merged_at"] == "2024-01-09T00:00:00Z"
    assert mr["closed_at"] == "2024-01-09T00:00:00Z"
    assert mr["closed_at_basis"] == "merged_at_fallback"

    curated = calculate_metrics(processed, tmp_path / "curated")
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert row["pr_closed_count"] == 1
    assert row["pr_merged_count"] == 1
    assert row["pr_merge_rate"] == 1.0


def test_future_release_is_filtered_without_turning_known_zero_into_null(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    records["releases"] = [{
        "id": 901,
        "tag_name": "future",
        "created_at": "2024-01-30T00:00:00Z",
        "published_at": "2024-02-02T00:00:00Z",
    }]
    raw_dir, _ = _platform_run(tmp_path, records=records)
    processed = process_run(raw_dir, tmp_path / "processed")
    manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["resources"]["releases"]["filtered"] == 1
    assert manifest["resources"]["releases"]["filter_reasons"] == {"future_release": 1}

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert row["release_count"] == 0
    assert summary["source"]["resources"]["releases"]["processing"]["filter_reasons"] == {
        "future_release": 1
    }


def test_incomplete_page_data_with_complete_state_requests_is_accepted_as_null(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    records["commits"] = [{"sha": None, "commit": {"author": {"date": None}}}]
    raw_dir, _ = _platform_run(
        tmp_path,
        records=records,
        statuses={"commits": ("incomplete", "missing_commit_time_or_id")},
    )
    processed = process_run(raw_dir, tmp_path / "processed")
    manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_collection"]["commits"]["status"] == "incomplete"
    assert manifest["source_collection"]["commits"]["state_requests"]["default_branch"]["status"] == "complete"
    curated = calculate_metrics(processed, tmp_path / "curated")
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert row["commit_count"] is None


def test_missing_commit_timestamp_or_stable_id_keeps_metrics_null(tmp_path: Path) -> None:
    actor = {"id": 7, "login": "alice"}
    incomplete_records = {
        "missing_timestamp": {
            "sha": "commit-missing-time",
            "commit": {
                "author": {"name": "Alice", "date": None},
                "committer": {"name": "Alice", "date": None},
            },
            "author": actor,
        },
        "missing_id": {
            "sha": None,
            "commit": {"author": {"name": "Alice", "date": "2024-01-12T00:00:00Z"}},
            "author": actor,
        },
    }
    for case, commit in incomplete_records.items():
        case_root = tmp_path / case
        records = {resource: [] for resource in RESOURCE_FILES}
        records["commits"] = [commit]
        raw_dir, _ = _platform_run(
            case_root,
            records=records,
            statuses={"commits": ("incomplete", f"missing_{case}")},
        )
        raw_manifest_path = raw_dir / "manifest.json"
        raw_manifest = json.loads(raw_manifest_path.read_text(encoding="utf-8"))
        collection = raw_manifest["resources"]["commits"]
        collection.update(fetched=1, written=0, skipped=1)
        collection["reason"] = (
            "one or more records had no usable analysis timestamp"
            if case == "missing_timestamp"
            else "one or more records had no stable identity for deduplication"
        )
        collection["state_requests"]["default_branch"]["fetched"] = 1
        # The collector omits unusable events from JSONL while retaining an
        # incomplete resource manifest, so no processing invalid is needed
        # for these missing collection-time or identity cases.
        _write_jsonl(raw_dir / RESOURCE_FILES["commits"], [])
        raw_manifest_path.write_text(json.dumps(raw_manifest, indent=2), encoding="utf-8")

        processed = process_run(raw_dir, case_root / "processed")
        processed_manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
        assert processed_manifest["resources"]["commits"]["invalid"] == 0
        curated = calculate_metrics(processed, case_root / "curated")
        summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
        row = _read_jsonl(curated / "metrics.jsonl")[0]
        assert row["commit_count"] is None
        assert summary["source"]["resources"]["commits"]["collection"]["status"] == "incomplete"
        coverage = build_coverage(summary, [row])
        assert coverage["status"] == "partial"
        assert coverage["resources"]["commits"]["status"] == "partial"


def test_processing_invalid_records_make_metrics_and_coverage_partial(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    records["commits"] = [{"id": "commit-without-time", "authored_date": None, "committed_date": None}]
    raw_dir, _ = _platform_run(tmp_path, records=records)
    processed = process_run(raw_dir, tmp_path / "processed")
    manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_collection"]["commits"]["status"] == "complete"
    assert manifest["resources"]["commits"]["invalid"] == 1

    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert row["commit_count"] is None
    coverage = build_coverage(summary, [row])
    assert coverage["status"] == "partial"
    assert coverage["resources"]["commits"]["status"] == "partial"
    assert "invalid_records_excluded" in coverage["resources"]["commits"]["reasons"]


@pytest.mark.parametrize(
    ("collection_status", "invalid", "actor_status", "expected_reasons"),
    [
        ("complete", False, "complete", set()),
        ("complete", False, "unavailable", {"actor_identity_incomplete"}),
        ("complete", False, "incomplete", {"actor_identity_incomplete"}),
        ("incomplete", False, "complete", {"collection_incomplete"}),
        ("unavailable", False, "complete", {"resource_unavailable"}),
        ("complete", True, "complete", {"invalid_records_excluded"}),
        ("incomplete", True, "unavailable", {
            "collection_incomplete", "invalid_records_excluded", "actor_identity_incomplete",
        }),
        ("unavailable", False, "incomplete", {
            "resource_unavailable", "actor_identity_incomplete",
        }),
    ],
)
def test_v2_period_coverage_preserves_the_distinct_restriction_causes(
    tmp_path: Path,
    collection_status: str,
    invalid: bool,
    actor_status: str,
    expected_reasons: set[str],
) -> None:
    issue = {
        "id": 101, "number": "1", "state": "open",
        "created_at": "2024-01-10T00:00:00Z",
        "user": {} if actor_status == "unavailable" else {"id": 7, "login": "alice"},
    }
    records = {resource: [] for resource in RESOURCE_FILES}
    records["issues"] = [issue]
    if actor_status == "incomplete":
        records["issues"].append({**issue, "id": 102, "number": "2", "user": {}})
    if invalid:
        records["commits"] = [{"sha": "missing-time", "commit": {}}]
    statuses = {} if collection_status == "complete" else {
        "releases": (collection_status, "synthetic_collection_restriction"),
    }
    raw_dir, _ = _platform_run(tmp_path, records=records, statuses=statuses)
    processed = process_run(raw_dir, tmp_path / "processed")
    curated = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    original_inputs = json.dumps([summary, row], sort_keys=True)

    coverage = build_coverage(summary, [row])

    specific_codes = {
        "collection_incomplete", "resource_unavailable",
        "invalid_records_excluded", "actor_identity_incomplete",
    }
    reasons = coverage["periods"][0]["reasons"]
    assert set(reasons) & specific_codes == expected_reasons
    ordered_reasons = [code for code in (
        "invalid_records_excluded", "actor_identity_incomplete",
        "collection_incomplete", "resource_unavailable",
    ) if code in expected_reasons]
    assert reasons == ordered_reasons + (["source_incomplete"] if expected_reasons else [])
    expected_status = "partial" if expected_reasons else "full"
    assert coverage["status"] == coverage["periods"][0]["status"] == expected_status
    assert coverage["periods"][0]["window_status"] == "full"
    assert {name: resource["status"] for name, resource in coverage["resources"].items()} == {
        "commits": "partial" if invalid else "full",
        "issues": "partial" if actor_status != "complete" else "full",
        "pull_requests": "full", "contributors": "full",
        "releases": "full" if collection_status == "complete" else "partial",
    }
    assert coverage["resources"]["releases"]["collection"]["status"] == collection_status
    assert coverage["resources"]["issues"]["actor_identity"]["status"] == actor_status
    assert row["issue_opened_count"] == len(records["issues"])
    if actor_status != "complete":
        assert row["active_contributor_count"] is None
    assert json.dumps([summary, row], sort_keys=True) == original_inputs


def test_closed_platform_event_without_its_native_timestamp_cannot_be_counted_as_zero(
    tmp_path: Path,
) -> None:
    records = {resource: [] for resource in RESOURCE_FILES}
    records["issues"] = [{
        "id": 99,
        "number": "7",
        "state": "closed",
        "created_at": "2024-01-10T00:00:00Z",
        "finished_at": None,
        "user": {"id": 7, "login": "alice"},
    }]
    raw_dir, _ = _platform_run(tmp_path, records=records)
    processed = process_run(raw_dir, tmp_path / "processed")
    manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["resources"]["issues"]["invalid_reasons"] == {"invalid_timestamp": 1}

    curated = calculate_metrics(processed, tmp_path / "curated")
    row = _read_jsonl(curated / "metrics.jsonl")[0]
    assert row["issue_opened_count"] is None
    assert row["issue_closed_count"] is None
    assert row["issue_closed_duration_sample_count"] is None
