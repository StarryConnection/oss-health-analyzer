from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from project_health.bigdata.hive_warehouse import (
    EXPECTED_STACK_VERSIONS,
    EXPECTED_REPOSITORIES,
    METRIC_FIELDS,
    RESOURCE_FILES,
    SUMMARY_TOTAL_FIELDS,
    HiveWarehouseError,
    prepare_hive_stage,
    render_partition_sql,
    render_validation_queries,
    verify_hive_results,
    write_report_atomic,
)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    processed_root = tmp_path / "processed"
    curated_root = tmp_path / "curated"
    report_paths: dict[int, Path] = {}
    for year in (2024, 2025):
        window = {
            "since": f"{year}-01-01",
            "until": f"{year}-12-31",
            "start": f"{year}-01-01T00:00:00Z",
            "end_exclusive": f"{year + 1}-01-01T00:00:00Z",
        }
        items = []
        for index, repo in enumerate(EXPECTED_REPOSITORIES):
            run_id = f"run{year}{index:02d}"
            slug = repo.replace("/", "__")
            processed = processed_root / slug / run_id
            curated = curated_root / slug / run_id
            collected_at = "2026-09-20T12:00:00Z"
            resource_rows = {
                "commits": {
                    "schema_version": 1, "resource": "commit", "repo": repo,
                    "source_run_id": run_id, "record_id": f"sha-{index}-{year}",
                    "event_time": f"{year}-01-10T10:00:00Z", "collected_at": collected_at,
                    "actor_login": "alice", "sha": f"sha-{index}-{year}",
                    "message": "a commit", "author_login": "alice",
                    "committer_login": "alice", "parent_count": 1,
                    "page_url": "https://example.invalid/commit", "raw": {"keep_out": True},
                },
                "issues": {
                    "schema_version": 1, "resource": "issue", "repo": repo,
                    "source_run_id": run_id, "record_id": f"issue-{index}-{year}",
                    "event_time": f"{year}-01-11T10:00:00Z", "collected_at": collected_at,
                    "actor_login": "alice", "number": 10, "title": "issue",
                    "state": "closed", "updated_at": f"{year}-02-11T10:00:00Z",
                    "closed_at": f"{year}-02-11T10:00:00Z", "comments": 3,
                    "author_login": "alice", "label_names": ["bug"], "raw": {"x": 1},
                },
                "pull_requests": {
                    "schema_version": 1, "resource": "pull_request", "repo": repo,
                    "source_run_id": run_id, "record_id": f"pr-{index}-{year}",
                    "event_time": f"{year}-01-12T10:00:00Z", "collected_at": collected_at,
                    "actor_login": "bob", "number": 20, "title": "pr", "state": "closed",
                    "draft": False, "updated_at": f"{year}-02-12T10:00:00Z",
                    "closed_at": f"{year}-02-12T10:00:00Z",
                    "merged_at": f"{year}-02-12T10:00:00Z", "author_login": "bob",
                    "base_ref": "main", "head_ref": "feature", "raw": {"x": 2},
                },
                "contributors": {
                    "schema_version": 1, "resource": "contributor", "repo": repo,
                    "source_run_id": run_id, "record_id": f"{index + 1}",
                    "event_time": None, "collected_at": collected_at,
                    "actor_login": "alice", "user_id": index + 1, "login": "alice",
                    "contributions": 5, "type": "User", "raw": {"x": 3},
                },
                "releases": {
                    "schema_version": 1, "resource": "release", "repo": repo,
                    "source_run_id": run_id, "record_id": f"release-{index}-{year}",
                    "event_time": f"{year}-02-13T10:00:00Z", "collected_at": collected_at,
                    "actor_login": "alice", "release_id": index + 1, "tag_name": "v1.0",
                    "name": "release", "created_at": f"{year}-02-13T10:00:00Z",
                    "published_at": f"{year}-02-13T10:00:00Z", "draft": False,
                    "prerelease": False, "author_login": "alice", "raw": {"x": 4},
                },
            }
            _write_json(processed / "manifest.json", {
                "schema_version": 1, "status": "success", "repo": repo,
                "source_run_id": run_id, "processed_at": collected_at,
                "window": {"start": window["start"], "end_exclusive": window["end_exclusive"]},
                "resources": {
                    name: {"status": "success", "written": 1}
                    for name in RESOURCE_FILES
                },
            })
            for resource, row in resource_rows.items():
                (processed / RESOURCE_FILES[resource]).write_text(
                    json.dumps(row) + "\n", encoding="utf-8"
                )

            totals = {
                "commit_count": 1, "issue_opened_count": 1, "issue_closed_count": 1,
                "pr_opened_count": 1, "pr_closed_count": 1, "pr_merged_count": 1,
                "release_count": 1, "pr_merge_rate": 1.0,
                "active_contributor_peak": 1, "issue_closed_duration_sample_count": 1,
                "pr_merged_duration_sample_count": 1,
            }
            summary = {
                "schema_version": 1, "repo": repo, "source_run_id": run_id,
                "generated_at": collected_at, "granularity": "month",
                "period_start": window["start"], "period_end": window["end_exclusive"],
                "period_count": 12, "totals": totals,
                "snapshot": {"contributor_count": 1, "contribution_total": 5, "collected_at": collected_at},
            }
            rows = []
            for month in range(1, 13):
                next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
                period = f"{year}-{month:02d}"
                opened = month == 1
                closed = month == 2
                row = {
                    "schema_version": 1, "repo": repo, "source_run_id": run_id,
                    "period": period, "period_start": f"{period}-01T00:00:00Z",
                    "period_end": f"{next_year}-{next_month:02d}-01T00:00:00Z",
                    "commit_count": int(opened), "issue_opened_count": int(opened),
                    "issue_closed_count": int(closed), "pr_opened_count": int(opened),
                    "pr_closed_count": int(closed), "pr_merged_count": int(closed),
                    "pr_merge_rate": 1.0 if closed else None,
                    "active_contributor_count": int(opened), "release_count": int(closed),
                    "issue_closed_duration_sample_count": int(closed),
                    "issue_closed_median_days": 1.25 if closed else None,
                    "pr_merged_duration_sample_count": int(closed),
                    "pr_merged_median_days": 1.5 if closed else None,
                }
                rows.append(row)
            _write_json(curated / "summary.json", summary)
            (curated / "metrics.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
            items.append({
                "repo": repo, "source_run_id": run_id, "eligible": True,
                "data_quality": {"period_count": 12},
            })

        report = {
            "schema_version": 1, "experiment_id": f"health-v1-{year}",
            "batch_id": f"batch{year}01", "generated_at": "2026-09-20T12:00:00Z",
            "status": "success", "repository_count": 5, "eligible_repository_count": 5,
            "excluded_repository_count": 0, "window": window, "items": items,
        }
        report_path = tmp_path / f"report-{year}.json"
        _write_json(report_path, report)
        report_paths[year] = report_path
    return report_paths[2024], report_paths[2025], processed_root, curated_root


def _stage(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    stage = tmp_path / "stage"
    prepare_hive_stage(
        report_2024=report_2024,
        report_2025=report_2025,
        processed_root=processed,
        curated_root=curated,
        staging_dir=stage,
        attempt_id="test-attempt-01",
    )
    return stage, processed, curated, report_2024


def _csv(rows: list[dict[str, object]], fieldnames: tuple[str, ...]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _expected_query_csvs(stage: Path) -> dict[str, str]:
    manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))
    count_rows = []
    summary_rows = []
    metric_rows = []
    grouped_rows = []
    for run in manifest["runs"]:
        year = run["experiment_year"]
        repo = run["repo"]
        run_id = run["source_run_id"]
        slug = repo.replace("/", "__")
        for table, count in run["resource_counts"].items():
            if count:
                count_rows.append({"dataset": table, "experiment_year": year, "repo": repo, "row_count": count})
        count_rows.append({"dataset": "run_summaries", "experiment_year": year, "repo": repo, "row_count": 1})
        count_rows.append({"dataset": "monthly_metrics", "experiment_year": year, "repo": repo, "row_count": 12})
        summary_path = stage / "tables" / "run_summaries" / f"attempt_id={manifest['attempt_id']}" / f"experiment_year={year}" / f"{slug}__{run_id}.jsonl"
        summary = json.loads(summary_path.read_text(encoding="utf-8").strip())
        summary_row = {
            "experiment_year": year, "repo": repo, "source_run_id": run_id,
            "period_count": summary["period_count"], "period_start": summary["period_start"],
            "period_end": summary["period_end"],
            **{f"total_{field}": summary["totals"][field] for field in SUMMARY_TOTAL_FIELDS},
            "contributor_count": summary["snapshot"]["contributor_count"],
            "contribution_total": summary["snapshot"]["contribution_total"],
            "collected_at": summary["snapshot"]["collected_at"],
        }
        summary_rows.append(summary_row)
        metric_path = stage / "tables" / "monthly_metrics" / f"attempt_id={manifest['attempt_id']}" / f"experiment_year={year}" / f"{slug}__{run_id}.jsonl"
        monthly = [json.loads(line) for line in metric_path.read_text(encoding="utf-8").splitlines() if line]
        for metric in monthly:
            metric_rows.append({
                "experiment_year": year,
                **{field: metric[field] for field in (
                    "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS,
                )},
            })
        grouped_rows.append({
            "experiment_year": year, "repo": repo, "month_count": summary["period_count"],
            **{field: summary["totals"][field] for field in (
                "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
                "pr_closed_count", "pr_merged_count", "release_count",
                "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
            )},
            "pr_merge_rate": summary["totals"]["pr_merge_rate"],
        })
    return {
        "counts": _csv(count_rows, ("dataset", "experiment_year", "repo", "row_count")),
        "summaries": _csv(summary_rows, (
            "experiment_year", "repo", "source_run_id", "period_count", "period_start", "period_end",
            *(f"total_{field}" for field in SUMMARY_TOTAL_FIELDS),
            "contributor_count", "contribution_total", "collected_at",
        )),
        "metrics": _csv(metric_rows, ("experiment_year", "repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS)),
        "grouped": _csv(grouped_rows, (
            "experiment_year", "repo", "month_count", "commit_count", "issue_opened_count",
            "issue_closed_count", "pr_opened_count", "pr_closed_count", "pr_merged_count",
            "release_count", "issue_closed_duration_sample_count", "pr_merged_duration_sample_count",
            "pr_merge_rate",
        )),
    }


def _verify(stage: Path, processed: Path, curated: Path, outputs: dict[str, str]) -> dict[str, object]:
    return verify_hive_results(
        staging_dir=stage, counts_csv=outputs["counts"], summaries_csv=outputs["summaries"],
        metrics_csv=outputs["metrics"], grouped_csv=outputs["grouped"],
        processed_root=processed, curated_root=curated,
        versions=EXPECTED_STACK_VERSIONS,
    )


def test_local_hive_server_does_not_impersonate_query_user() -> None:
    config_path = Path(__file__).parents[1] / "docker" / "hive" / "conf" / "hive-site.xml"
    properties = {
        element.findtext("name"): element.findtext("value")
        for element in ET.parse(config_path).getroot().findall("property")
    }

    assert properties["hive.server2.enable.doAs"] == "false"


def test_stage_contains_only_fixed_runs_and_strips_raw(tmp_path: Path) -> None:
    stage, _, _, _ = _stage(tmp_path)
    manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))

    assert len(manifest["runs"]) == 10
    assert manifest["table_year_counts"]["run_summaries"] == {"2024": 5, "2025": 5}
    assert manifest["table_year_counts"]["monthly_metrics"] == {"2024": 60, "2025": 60}
    assert len(manifest["input_hashes"]) == 80
    for staged_file in (stage / "tables").rglob("*.jsonl"):
        for line in staged_file.read_text(encoding="utf-8").splitlines():
            if line:
                assert "raw" not in json.loads(line)
    sample = next((stage / "tables" / "commits").rglob("*.jsonl"))
    assert json.loads(sample.read_text(encoding="utf-8").splitlines()[0])["sha"].startswith("sha-")
    assert "raw" not in (stage / "stage_manifest.json").read_text(encoding="utf-8")


def test_stage_rejects_bad_experiment_and_keeps_target_absent(tmp_path: Path) -> None:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    document = json.loads(report_2025.read_text(encoding="utf-8"))
    document["status"] = "failed"
    _write_json(report_2025, document)
    target = tmp_path / "stage-failed"

    with pytest.raises(HiveWarehouseError, match="report for 2025 is invalid"):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=target, attempt_id="test-attempt-02",
        )
    assert not target.exists()


def test_stage_rejects_missing_resource_and_unsafe_attempt(tmp_path: Path) -> None:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    run = json.loads(report_2024.read_text(encoding="utf-8"))["items"][0]
    missing = processed / run["repo"].replace("/", "__") / run["source_run_id"] / "releases.jsonl"
    missing.unlink()

    with pytest.raises(HiveWarehouseError):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "missing-stage", attempt_id="safe-id",
        )
    with pytest.raises(HiveWarehouseError, match="attempt identifier"):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=tmp_path / "unsafe-stage", attempt_id="../escape",
        )
    assert not (tmp_path / "missing-stage").exists()


@pytest.mark.parametrize("missing_kind", ("resource_field", "metric_field"))
def test_stage_rejects_missing_nullable_schema_fields(tmp_path: Path, missing_kind: str) -> None:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    first_run = json.loads(report_2024.read_text(encoding="utf-8"))["items"][0]
    run_path = Path(first_run["repo"].replace("/", "__")) / first_run["source_run_id"]
    if missing_kind == "resource_field":
        path = processed / run_path / "commits.jsonl"
        row = json.loads(path.read_text(encoding="utf-8"))
        row.pop("parent_count")
        _write_json(path, row)
    else:
        path = curated / run_path / "metrics.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        rows[0].pop("pr_merge_rate")
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    target = tmp_path / "missing-nullable-field-stage"
    with pytest.raises(HiveWarehouseError):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=target, attempt_id="test-attempt-05",
        )
    assert not target.exists()


@pytest.mark.parametrize(
    "invalid_kind",
    (
        "rate-zero-denominator",
        "rate-mismatch",
        "duration-without-samples",
        "samples-without-duration",
    ),
)
def test_stage_rejects_inconsistent_metric_null_contract(
    tmp_path: Path,
    invalid_kind: str,
) -> None:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    first_run = json.loads(report_2024.read_text(encoding="utf-8"))["items"][0]
    run_path = Path(first_run["repo"].replace("/", "__")) / first_run["source_run_id"]
    metrics_path = curated / run_path / "metrics.jsonl"
    rows = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines()]
    if invalid_kind == "rate-zero-denominator":
        rows[0]["pr_merge_rate"] = 0.0
    elif invalid_kind == "rate-mismatch":
        rows[1]["pr_merge_rate"] = 0.5
    elif invalid_kind == "duration-without-samples":
        rows[0]["issue_closed_median_days"] = 0.0
    else:
        rows[1]["issue_closed_median_days"] = None
    metrics_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )

    target = tmp_path / f"invalid-metric-stage-{invalid_kind}"
    with pytest.raises(HiveWarehouseError):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=target, attempt_id="test-attempt-06",
        )
    assert not target.exists()


def test_stage_rejects_inconsistent_summary_merge_rate(tmp_path: Path) -> None:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    first_run = json.loads(report_2024.read_text(encoding="utf-8"))["items"][0]
    run_path = Path(first_run["repo"].replace("/", "__")) / first_run["source_run_id"]
    summary_path = curated / run_path / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["totals"]["pr_merge_rate"] = 0.5
    _write_json(summary_path, summary)

    target = tmp_path / "invalid-summary-merge-rate-stage"
    with pytest.raises(HiveWarehouseError, match="summary pull request merge rate"):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=target, attempt_id="test-attempt-07",
        )
    assert not target.exists()


def test_stage_allows_nullable_parent_count_and_rejects_malformed_item(tmp_path: Path) -> None:
    report_2024, report_2025, processed, curated = _fixture(tmp_path)
    first_run = json.loads(report_2024.read_text(encoding="utf-8"))["items"][0]
    commit_path = processed / first_run["repo"].replace("/", "__") / first_run["source_run_id"] / "commits.jsonl"
    commit = json.loads(commit_path.read_text(encoding="utf-8"))
    commit["parent_count"] = None
    _write_json(commit_path, commit)
    nullable_target = tmp_path / "nullable-stage"
    prepare_hive_stage(
        report_2024=report_2024, report_2025=report_2025,
        processed_root=processed, curated_root=curated,
        staging_dir=nullable_target, attempt_id="test-attempt-03",
    )
    staged_commit = (
        nullable_target / "tables" / "commits"
        / "attempt_id=test-attempt-03" / "experiment_year=2024"
        / f"{first_run['repo'].replace('/', '__')}__{first_run['source_run_id']}.jsonl"
    )
    assert json.loads(staged_commit.read_text(encoding="utf-8").splitlines()[0])["parent_count"] is None

    for report_path in (report_2024, report_2025):
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["items"][0]["data_quality"] = "invalid"
        _write_json(report_path, report)
    target = tmp_path / "malformed-stage"

    with pytest.raises(HiveWarehouseError, match="invalid repository item"):
        prepare_hive_stage(
            report_2024=report_2024, report_2025=report_2025,
            processed_root=processed, curated_root=curated,
            staging_dir=target, attempt_id="test-attempt-04",
        )
    assert not target.exists()


def test_sql_paths_and_queries_are_attempt_scoped() -> None:
    ddl = render_partition_sql("attempt_2026_09")
    queries = render_validation_queries("attempt_2026_09")
    assert ddl.count("ALTER TABLE") == 14
    assert "attempt_id='attempt_2026_09', experiment_year=2024" in ddl
    assert all("attempt_2026_09" in query for query in queries.values())
    assert set(queries) == {"counts", "summaries", "metrics", "grouped"}
    assert "raw" not in ddl.lower()


def test_hive_outputs_match_source_and_cover_13_metrics(tmp_path: Path) -> None:
    stage, processed, curated, _ = _stage(tmp_path)
    report = _verify(stage, processed, curated, _expected_query_csvs(stage))

    assert report["status"] == "success"
    assert report["summary_rows"] == 10
    assert report["monthly_metric_rows"] == 120
    assert report["comparison"]["mismatch_count"] == 0
    assert report["comparison"]["source_hashes_unchanged"] is True
    assert report["metric_fields_compared"] == list(METRIC_FIELDS)


def test_metric_mismatch_and_source_mutation_fail_report(tmp_path: Path) -> None:
    stage, processed, curated, _ = _stage(tmp_path)
    outputs = _expected_query_csvs(stage)
    rows = list(csv.DictReader(io.StringIO(outputs["metrics"])))
    rows[0]["commit_count"] = "99"
    outputs["metrics"] = _csv(rows, tuple(rows[0]))
    source_manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))
    changed_run = source_manifest["runs"][0]
    changed_path = processed / changed_run["processed_directory"] / "manifest.json"
    changed_path.write_text(changed_path.read_text(encoding="utf-8") + " ", encoding="utf-8")

    report = _verify(stage, processed, curated, outputs)
    assert report["status"] == "failed"
    assert report["comparison"]["monthly_mismatch_count"] == 1
    assert report["comparison"]["source_hash_mismatch_count"] == 1
    encoded = json.dumps(report, ensure_ascii=False)
    assert str(tmp_path) not in encoded
    assert "raw" not in encoded


def test_verifier_rejects_tampered_stage_paths(tmp_path: Path) -> None:
    stage, processed, curated, _ = _stage(tmp_path)
    manifest_path = stage / "stage_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["input_hashes"][0]["source_run_id"] = "../outside"
    _write_json(manifest_path, manifest)

    with pytest.raises(HiveWarehouseError, match="source hash identity"):
        _verify(stage, processed, curated, _expected_query_csvs(stage))


def test_report_write_is_atomic_and_refuses_overwrite(tmp_path: Path) -> None:
    destination = tmp_path / "report.json"
    write_report_atomic(destination, {"status": "success"})
    original = destination.read_bytes()

    with pytest.raises(HiveWarehouseError, match="already exists"):
        write_report_atomic(destination, {"status": "failed"})
    assert destination.read_bytes() == original


def test_report_items_match_summary_and_monthly_counts(tmp_path: Path) -> None:
    stage, processed, curated, _ = _stage(tmp_path)
    outputs = _expected_query_csvs(stage)
    report = _verify(stage, processed, curated, outputs)
    assert report["table_counts"]["commits"] == {"2024": 5, "2025": 5}
    assert report["table_counts"]["issues"] == {"2024": 5, "2025": 5}
    assert report["table_counts"]["run_summaries"] == {"2024": 5, "2025": 5}
    assert report["table_counts"]["monthly_metrics"] == {"2024": 60, "2025": 60}
