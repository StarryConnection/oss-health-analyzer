import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from project_health.analytics.experiment import (
    ExperimentError,
    _validate_metrics_window,
    evaluate_experiment,
)
from project_health.analytics.health import calculate_health
from project_health.ingestion.batch import load_batch_config


REPOSITORIES = (
    "pallets/flask",
    "fastapi/fastapi",
    "psf/requests",
    "django/django",
    "pandas-dev/pandas",
)
WINDOW = {
    "start": "2025-01-01T00:00:00Z",
    "end_exclusive": "2026-01-01T00:00:00Z",
}
RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}


def _metric_row(repo: str, run_id: str, month: int, base: int) -> dict[str, Any]:
    period = f"2025-{month:02d}"
    next_month = month + 1
    next_period = (
        f"2025-{next_month:02d}" if next_month <= 12 else "2026-01"
    )
    return {
        "schema_version": 1,
        "repo": repo,
        "source_run_id": run_id,
        "period": period,
        "period_start": f"{period}-01T00:00:00Z",
        "period_end": f"{next_period}-01T00:00:00Z",
        "commit_count": base + month,
        "issue_opened_count": 2,
        "issue_closed_count": 1,
        "pr_opened_count": 2,
        "pr_closed_count": 1,
        "pr_merged_count": 1,
        "pr_merge_rate": 1.0,
        "active_contributor_count": 2,
        "release_count": 1,
        "issue_closed_duration_sample_count": 1,
        "issue_closed_median_days": 2.0,
        "pr_merged_duration_sample_count": 1,
        "pr_merged_median_days": 3.0,
    }


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _make_fixture(
    tmp_path: Path,
    *,
    period_count: int = 6,
    failed_repo: str | None = None,
    legacy_repo: str | None = None,
    pipeline_status: str = "success",
) -> dict[str, Path]:
    raw_root = tmp_path / "raw"
    processed_root = tmp_path / "processed"
    curated_root = tmp_path / "curated"
    batch_id = "batch-001"
    batch_items: list[dict[str, Any]] = []
    pipeline_items: list[dict[str, Any]] = []

    for index, repo in enumerate(REPOSITORIES, start=1):
        run_id = f"run-{index:03d}"
        slug = repo.replace("/", "__", 1)
        relative = f"{slug}/{run_id}"
        raw_dir = raw_root / relative
        processed_dir = processed_root / relative
        curated_dir = curated_root / relative
        raw_dir.mkdir(parents=True)
        processed_dir.mkdir(parents=True)
        curated_dir.mkdir(parents=True)

        batch_items.append(
            {
                "repo": repo,
                "status": "success",
                "run_id": run_id,
                "run_directory": relative,
            }
        )
        stages = {
            "processing": "success",
            "metrics": "success",
            "baseline-v1": "success",
            "calibrated-v1": "success",
        }
        item_status = "success"
        if repo == failed_repo:
            stages["metrics"] = "failed"
            item_status = "failed"
        pipeline_items.append(
            {
                "repo": repo,
                "source_run_id": run_id,
                "source_status": "success",
                "status": item_status,
                "run_directory": relative,
                "processed_directory": relative,
                "curated_directory": relative,
                "stages": stages,
                "metrics": None,
                "models": {},
                "errors": [],
            }
        )

        _write_json(
            raw_dir / "manifest.json",
            {
                "status": "success",
                "repo": repo,
                "since": "2025-01-01",
                "until": "2025-12-31",
                "window": WINDOW,
                "resources": {},
            },
        )

        processed_manifest: dict[str, Any] = {
            "status": "success",
            "repo": repo,
            "source_run_id": run_id,
            "schema_version": 1,
            "window": WINDOW,
            "resources": {},
        }
        processed_payloads = {
            "commits": [],
            "issues": [
                {
                    "closed_at": "2026-02-01T00:00:00Z",
                    "raw": {"sensitive_test_marker": "do-not-copy"},
                }
            ],
            "pull_requests": [
                {
                    "closed_at": "2026-02-02T00:00:00Z",
                    "merged_at": "2026-02-03T00:00:00Z",
                    "raw": {"sensitive_test_marker": "do-not-copy"},
                }
            ],
            "contributors": [],
            "releases": [],
        }
        for resource, filename in RESOURCE_FILES.items():
            records = processed_payloads[resource]
            (processed_dir / filename).write_text(
                "".join(json.dumps(record) + "\n" for record in records),
                encoding="utf-8",
            )
            processed_manifest["resources"][resource] = {
                "status": "success",
                "input_records": len(records),
                "written": len(records),
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
            }
        if repo == legacy_repo:
            processed_manifest.pop("window")
        _write_json(processed_dir / "manifest.json", processed_manifest)

        rows = [
            _metric_row(repo, run_id, month, index)
            for month in range(1, period_count + 1)
        ]
        totals = {
            field: sum(row[field] for row in rows)
            for field in (
                "commit_count",
                "issue_opened_count",
                "issue_closed_count",
                "pr_opened_count",
                "pr_closed_count",
                "pr_merged_count",
                "release_count",
            )
        }
        totals.update(
            {
                "pr_merge_rate": 1.0,
                "active_contributor_peak": 2,
                "issue_closed_duration_sample_count": period_count,
                "pr_merged_duration_sample_count": period_count,
            }
        )
        summary = {
            "schema_version": 1,
            "repo": repo,
            "source_run_id": run_id,
            "generated_at": "2026-09-10T00:00:00Z",
            "granularity": "month",
            "period_start": rows[0]["period_start"],
            "period_end": rows[-1]["period_end"],
            "period_count": period_count,
            "totals": totals,
            "snapshot": {
                "contributor_count": 2,
                "contribution_total": 10,
                "collected_at": "2026-09-10T00:00:00Z",
            },
        }
        _write_json(curated_dir / "summary.json", summary)
        (curated_dir / "metrics.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
        calculate_health(curated_dir, curated_dir / "health.json", "baseline-v1")
        calculate_health(
            curated_dir,
            curated_dir / "health-calibrated.json",
            "calibrated-v1",
        )

    _write_json(
        raw_root / "batches" / batch_id / "manifest.json",
        {
            "schema_version": 1,
            "batch_id": batch_id,
            "status": "success",
            "request": {
                "since": "2025-01-01",
                "until": "2025-12-31",
                "per_page": 100,
                "max_pages": 500,
            },
            "items": batch_items,
        },
    )
    _write_json(
        tmp_path / "pipeline.json",
        {
            "schema_version": 1,
            "batch_id": batch_id,
            "status": pipeline_status,
            "repository_count": len(pipeline_items),
            "items": pipeline_items,
        },
    )
    return {
        "pipeline": tmp_path / "pipeline.json",
        "raw": raw_root,
        "processed": processed_root,
        "curated": curated_root,
    }


def test_experiment_report_successfully_audits_and_compares_models(
    tmp_path: Path,
) -> None:
    fixture = _make_fixture(tmp_path)
    output = evaluate_experiment(
        fixture["pipeline"],
        tmp_path / "reports" / "experiment.json",
        fixture["raw"],
        fixture["processed"],
        fixture["curated"],
    )
    report = json.loads(output.read_text(encoding="utf-8"))

    assert report["status"] == "success"
    assert report["provisional"] is True
    assert report["repository_count"] == 5
    assert report["eligible_repository_count"] == 5
    assert report["window"]["end_exclusive"] == "2026-01-01T00:00:00Z"
    assert report["comparison"]["models"][0]["available_count"] == 5
    assert report["comparison"]["score_deltas"][0]["delta"] is not None
    assert report["comparison"]["delta_summary"]["available_count"] == 5
    assert report["comparison"]["coverage"]["total_event_count"] > 0

    first = report["items"][0]
    assert first["data_quality"]["window_audit"] == {
        "out_of_window_close_events": 2,
        "out_of_window_merge_events": 1,
    }
    assert first["models"]["baseline-v1"]["component_average_scores"]
    serialized = output.read_text(encoding="utf-8")
    assert "sensitive_test_marker" not in serialized
    assert str(tmp_path) not in serialized


def test_experiment_audit_handles_unicode_line_separator_in_jsonl(
    tmp_path: Path,
) -> None:
    fixture = _make_fixture(tmp_path)
    path = fixture["processed"] / "pallets__flask" / "run-001" / "pull_requests.jsonl"
    path.write_text(
        json.dumps(
            {
                "closed_at": "2025-01-15T00:00:00Z",
                "merged_at": None,
                "raw": {"body": "first" + chr(0x2028) + "second"},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    output = evaluate_experiment(
        fixture["pipeline"],
        tmp_path / "reports" / "unicode.json",
        fixture["raw"],
        fixture["processed"],
        fixture["curated"],
    )
    report = json.loads(output.read_text(encoding="utf-8"))

    flask = next(item for item in report["items"] if item["repo"] == "pallets/flask")
    assert flask["eligible"] is True


def test_experiment_excludes_legacy_and_short_runs(tmp_path: Path) -> None:
    fixture = _make_fixture(
        tmp_path,
        period_count=5,
        legacy_repo="pallets/flask",
    )
    report = json.loads(
        evaluate_experiment(
            fixture["pipeline"],
            tmp_path / "experiment.json",
            fixture["raw"],
            fixture["processed"],
            fixture["curated"],
        ).read_text(encoding="utf-8")
    )

    assert report["status"] == "failed"
    assert report["eligible_repository_count"] == 0
    reasons = {
        reason
        for item in report["items"]
        for reason in item["exclusion_reasons"]
    }
    assert "legacy_window_unavailable" in reasons
    assert "period_count_below_minimum" in reasons


def test_midmonth_window_accepts_intersecting_buckets_and_marks_partial_periods(
    tmp_path: Path,
) -> None:
    from datetime import date

    fixture = _make_fixture(tmp_path, period_count=6)
    since = "2025-01-15"
    until = "2025-06-20"
    start = f"{since}T00:00:00Z"
    end_exclusive = "2025-06-21T00:00:00Z"
    for repo in REPOSITORIES:
        slug = repo.replace("/", "__", 1)
        for root_name, manifest_name in (("raw", "manifest.json"), ("processed", "manifest.json")):
            manifest_path = fixture[root_name] / slug / f"run-{REPOSITORIES.index(repo) + 1:03d}" / manifest_name
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["window"] = {"start": start, "end_exclusive": end_exclusive}
            if root_name == "raw":
                manifest["since"] = since
                manifest["until"] = until
            _write_json(manifest_path, manifest)

    batch_path = fixture["raw"] / "batches" / "batch-001" / "manifest.json"
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    batch["request"]["since"] = since
    batch["request"]["until"] = until
    _write_json(batch_path, batch)
    config_path = tmp_path / "experiment-config.json"
    _write_json(config_path, {
        "schema_version": 1,
        "since": since,
        "until": until,
        "per_page": 100,
        "max_pages": 500,
        "repositories": list(REPOSITORIES),
    })

    output = evaluate_experiment(
        fixture["pipeline"],
        tmp_path / "partial-window.json",
        fixture["raw"],
        fixture["processed"],
        fixture["curated"],
        experiment_id="health-v1-partial",
        config_file=config_path,
    )
    report = json.loads(output.read_text(encoding="utf-8"))

    assert report["status"] == "success"
    assert all(item["eligible"] for item in report["items"])
    assert all(
        item["data_quality"]["partial_window_periods"] == ["2025-01", "2025-06"]
        for item in report["items"]
    )

    rows = [_metric_row("pallets/flask", "run-001", month, 1) for month in range(1, 7)]
    summary = {"period_count": 6, "period_start": rows[0]["period_start"], "period_end": rows[-1]["period_end"]}
    partial = _validate_metrics_window(summary, rows, (date(2025, 1, 15), date(2025, 6, 21)))
    assert partial == ["2025-01", "2025-06"]


def test_metrics_window_rejects_non_intersecting_buckets_and_summary_mismatch() -> None:
    from datetime import date

    rows = [_metric_row("pallets/flask", "run-001", month, 1) for month in range(1, 7)]
    summary = {"period_count": 6, "period_start": rows[0]["period_start"], "period_end": rows[-1]["period_end"]}
    with pytest.raises(ExperimentError, match="metrics_summary_range_mismatch"):
        _validate_metrics_window(
            {**summary, "period_start": "2025-02-01T00:00:00Z"},
            rows,
            (date(2025, 1, 15), date(2025, 6, 21)),
        )
    with pytest.raises(ExperimentError, match="metrics_period_outside_window"):
        _validate_metrics_window(
            summary,
            rows,
            (date(2025, 7, 1), date(2025, 8, 1)),
        )


def test_failed_pipeline_item_does_not_block_other_items(tmp_path: Path) -> None:
    fixture = _make_fixture(tmp_path, failed_repo="django/django")
    report = json.loads(
        evaluate_experiment(
            fixture["pipeline"],
            tmp_path / "experiment.json",
            fixture["raw"],
            fixture["processed"],
            fixture["curated"],
        ).read_text(encoding="utf-8")
    )

    failed = next(item for item in report["items"] if item["repo"] == "django/django")
    assert report["status"] == "failed"
    assert failed["eligible"] is False
    assert "pipeline_stage_failed:metrics" in failed["exclusion_reasons"]
    assert report["eligible_repository_count"] == 4
    assert report["comparison"]["models"][0]["available_count"] == 4


def test_pipeline_failed_status_is_preserved_and_existing_output_is_protected(
    tmp_path: Path,
) -> None:
    fixture = _make_fixture(tmp_path, pipeline_status="failed")
    output = tmp_path / "experiment.json"
    evaluate_experiment(
        fixture["pipeline"], output, fixture["raw"], fixture["processed"], fixture["curated"]
    )
    with pytest.raises(ExperimentError, match="already exists"):
        evaluate_experiment(
            fixture["pipeline"], output, fixture["raw"], fixture["processed"], fixture["curated"]
        )


@pytest.mark.parametrize("failed_storage_stage", ["metrics_projection", "mysql_monthly"])
def test_storage_failure_preserves_eligible_experiment_results(tmp_path: Path, failed_storage_stage: str) -> None:
    fixture = _make_fixture(tmp_path, pipeline_status="failed")
    payload = json.loads(fixture["pipeline"].read_text(encoding="utf-8"))
    projected, not_scored = payload["items"][:2]
    projected["status"] = not_scored["status"] = "partial_failure"
    projected["stages"][failed_storage_stage] = "failed"
    not_scored["stages"].update(metrics="failed", metrics_projection="skipped")
    fixture["pipeline"].write_text(json.dumps(payload), encoding="utf-8")

    output = evaluate_experiment(
        fixture["pipeline"], tmp_path / "experiment.json",
        fixture["raw"], fixture["processed"], fixture["curated"],
    )
    report = json.loads(output.read_text(encoding="utf-8"))
    eligible = {item["repo"]: item["eligible"] for item in report["items"]}
    assert eligible[projected["repo"]] is True
    assert eligible[not_scored["repo"]] is False
    assert report["input_status"] == report["status"] == "failed"
    assert report["eligible_repository_count"] == 4


def test_path_traversal_in_pipeline_report_is_rejected(tmp_path: Path) -> None:
    fixture = _make_fixture(tmp_path)
    payload = json.loads(fixture["pipeline"].read_text(encoding="utf-8"))
    payload["items"][0]["run_directory"] = "../outside/run-001"
    fixture["pipeline"].write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ExperimentError, match="run directory"):
        evaluate_experiment(
            fixture["pipeline"],
            tmp_path / "experiment.json",
            fixture["raw"],
            fixture["processed"],
            fixture["curated"],
        )


def test_experiment_cli_help_and_success_exit_code(tmp_path: Path) -> None:
    fixture = _make_fixture(tmp_path)
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    help_result = subprocess.run(
        [sys.executable, "-m", "project_health.analytics.experiment_cli", "--help"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--pipeline-report" in help_result.stdout
    assert "--experiment-config" in help_result.stdout

    success_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.experiment_cli",
            "--pipeline-report",
            str(fixture["pipeline"]),
            "--raw-root",
            str(fixture["raw"]),
            "--processed-root",
            str(fixture["processed"]),
            "--curated-root",
            str(fixture["curated"]),
            "--output-file",
            str(tmp_path / "cli-report.json"),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert success_result.returncode == 0


def test_experiment_accepts_explicit_config_and_2024_config_is_valid(
    tmp_path: Path,
) -> None:
    repository_root = Path(__file__).resolve().parents[1]
    config_2024 = load_batch_config(
        repository_root / "config" / "repositories.experiment.2024.json"
    )
    assert config_2024.since.isoformat() == "2024-01-01"
    assert config_2024.until.isoformat() == "2024-12-31"
    assert config_2024.per_page == 100
    assert config_2024.max_pages == 500
    assert config_2024.repositories == REPOSITORIES

    fixture = _make_fixture(tmp_path)
    explicit_config = tmp_path / "repositories.experiment.json"
    explicit_config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "since": "2025-01-01",
                "until": "2025-12-31",
                "per_page": 100,
                "max_pages": 500,
                "repositories": list(REPOSITORIES),
            }
        ),
        encoding="utf-8",
    )
    report = json.loads(
        evaluate_experiment(
            fixture["pipeline"],
            tmp_path / "explicit-config.json",
            fixture["raw"],
            fixture["processed"],
            fixture["curated"],
            config_file=explicit_config,
        ).read_text(encoding="utf-8")
    )

    assert report["status"] == "success"
    assert report["window"]["since"] == "2025-01-01"


def test_experiment_configuration_mismatch_is_reported_as_failed(
    tmp_path: Path,
) -> None:
    fixture = _make_fixture(tmp_path)
    mismatched_config = tmp_path / "repositories.experiment.2024.json"
    mismatched_config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "since": "2024-01-01",
                "until": "2024-12-31",
                "per_page": 100,
                "max_pages": 500,
                "repositories": list(REPOSITORIES),
            }
        ),
        encoding="utf-8",
    )
    report = json.loads(
        evaluate_experiment(
            fixture["pipeline"],
            tmp_path / "mismatched-config.json",
            fixture["raw"],
            fixture["processed"],
            fixture["curated"],
            config_file=mismatched_config,
        ).read_text(encoding="utf-8")
    )

    assert report["status"] == "failed"
    assert any(
        "experiment_configuration_mismatch" in item["exclusion_reasons"]
        for item in report["items"]
    )


def test_experiment_cli_returns_nonzero_for_excluded_run(tmp_path: Path) -> None:
    fixture = _make_fixture(tmp_path, period_count=5)
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.experiment_cli",
            "--pipeline-report",
            str(fixture["pipeline"]),
            "--raw-root",
            str(fixture["raw"]),
            "--processed-root",
            str(fixture["processed"]),
            "--curated-root",
            str(fixture["curated"]),
            "--output-file",
            str(tmp_path / "failed-report.json"),
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    assert result.returncode == 1
    assert (tmp_path / "failed-report.json").is_file()
