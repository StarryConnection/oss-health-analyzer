from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics import cli, contributor_extensions
from project_health.analytics.metrics import MetricsError
from project_health.analytics.contributor_extensions import (
    build_contributor_extensions,
    validate_contributor_extensions,
)
from project_health.platforms import repository_identity


MONTHS = ("2026-01", "2026-02", "2026-03")
RESOURCE_NAMES = ("commits", "issues", "pull_requests", "contributors", "releases")


def _summary(
    *,
    platform: str = "gitee",
    instance_url: str = "https://gitee.com",
    repo: str = "org/project",
    run_id: str = "run-contributors-01",
    months: tuple[str, ...] = MONTHS,
    source: bool = True,
    collection_status: str = "complete",
    invalid_count: int = 0,
    actor_status: str = "complete",
    commit_count: int = 0,
    resource_provenance: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    identity = repository_identity(platform, instance_url, "314159", repo, "public")
    start, end = f"{months[0]}-01T00:00:00Z", f"{_next_month(months[-1])}-01T00:00:00Z"
    metrics = [
        {
            "schema_version": 2,
            "repo": identity["path"],
            "source_run_id": run_id,
            "repository_id": identity["repository_id"],
            "period": month,
            "period_start": f"{month}-01T00:00:00Z",
            "period_end": f"{_next_month(month)}-01T00:00:00Z",
        }
        for month in months
    ]
    summary: dict[str, Any] = {
        "schema_version": 2,
        "repo": identity["path"],
        "source_run_id": run_id,
        "repository_identity": identity,
        "period_start": metrics[0]["period_start"] if metrics else None,
        "period_end": metrics[-1]["period_end"] if metrics else None,
        "period_count": len(metrics),
    }
    if source:
        resources = {}
        for name in RESOURCE_NAMES:
            is_commit = name == "commits"
            fetched = commit_count + invalid_count if is_commit else 0
            written = fetched
            status = collection_status if is_commit else "complete"
            collection = {
                "status": status,
                "page_count": 1,
                "fetched": written,
                "written": written,
                "skipped": 0,
                "end_reached": status == "complete",
                "time_field": "author_time" if is_commit else "created_at",
                "snapshot_at": "2026-04-01T00:00:00Z" if name == "contributors" else None,
                "state_requests": None,
            }
            if status != "complete":
                collection["reason"] = "synthetic_page_limit"
            processing_invalid = invalid_count if is_commit else 0
            processed = commit_count if is_commit else 0
            processing = {
                "status": "success",
                "input_records": written,
                "written": processed,
                "invalid": processing_invalid,
                "duplicates": 0,
                "skipped": processing_invalid,
                "invalid_reasons": {"invalid_timestamp": processing_invalid} if processing_invalid else {},
                "filtered": 0,
                "filter_reasons": {},
            }
            actor = (
                {"status": actor_status, "reason": None if actor_status == "complete" else "stable_actor_id_unavailable"}
                if is_commit else {"status": "complete", "reason": None}
            )
            resources[name] = {"collection": collection, "processing": processing, "actor_identity": actor}
        summary["source"] = {
            "schema_version": 2,
            "requested_window": {"start": start, "end_exclusive": end},
            "resources": resources,
        }
        if resource_provenance is not None:
            summary["source"]["resource_provenance"] = deepcopy(resource_provenance)
    return summary, metrics


def _commit(
    number: int,
    month: str,
    author: dict[str, Any] | None,
    *,
    summary: dict[str, Any],
    author_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    identity = summary["repository_identity"]
    raw: dict[str, Any] = {"sha": f"sha-{number}"}
    if author is not None:
        raw["author"] = deepcopy(author)
    if author_extra:
        raw.update(deepcopy(author_extra))
    return {
        "schema_version": 2,
        "resource": "commit",
        "repo": identity["path"],
        "source_run_id": summary["source_run_id"],
        "record_id": f"sha-{number}",
        "event_time": f"{month}-15T12:00:00Z",
        "raw": raw,
    }


def _next_month(month: str) -> str:
    year, number = (int(part) for part in month.split("-"))
    return f"{year + (number == 12):04d}-{1 if number == 12 else number + 1:02d}"


def test_hand_calculated_concentration_retention_and_personal_data_exclusion() -> None:
    summary, metrics = _summary(commit_count=5)
    commits = [
        _commit(1, "2026-01", {"id": 991001, "type": "User", "login": "private-login", "name": "private-name"}, summary=summary),
        _commit(2, "2026-01", {"id": 991001, "type": "User", "email": "private@example.test"}, summary=summary),
        _commit(3, "2026-01", {"id": 991002, "type": "User"}, summary=summary),
        _commit(4, "2026-02", {"id": 991001, "type": "User"}, summary=summary),
        _commit(5, "2026-02", {"id": 991003, "type": "User"}, summary=summary),
    ]

    extension = build_contributor_extensions(summary, metrics, commits)

    jan = extension["periods"][0]
    feb = extension["periods"][1]
    mar = extension["periods"][2]
    assert jan["concentration"]["denominator_commit_count"] == 3
    assert jan["concentration"]["denominator_author_count"] == 2
    assert jan["concentration"]["top1_commit_count"] == 2
    assert jan["concentration"]["top3_commit_count"] == 3
    assert jan["concentration"]["top1_share"] == pytest.approx(2 / 3)
    assert jan["concentration"]["top3_share"] == 1.0
    assert jan["retention"] is None
    assert jan["retention_reason"] == "previous_month_not_in_metrics"
    assert feb["retention"]["base_author_count"] == 2
    assert feb["retention"]["observed_intersection_author_count"] == 1
    assert feb["retention"]["retention_share"] == 0.5
    assert mar["concentration"]["top1_share"] is None
    assert mar["concentration"]["reason"] == "no_identifiable_non_bot_commits"
    assert mar["retention"]["retention_share"] == 0.0

    serialized = json.dumps(extension, sort_keys=True)
    for personal in ("991001", "991002", "991003", "private-login", "private-name", "private@example.test", "sha-1"):
        assert personal not in serialized
    assert validate_contributor_extensions(extension, summary=summary, metric_rows=metrics) == extension


def test_unknown_authors_bots_and_incomplete_resource_remain_distinguishable() -> None:
    summary, metrics = _summary(commit_count=4, actor_status="incomplete")
    commits = [
        _commit(1, "2026-01", None, summary=summary),
        _commit(2, "2026-01", {"id": 5, "type": "Bot"}, summary=summary),
        _commit(3, "2026-01", {"id": 6, "type": "automation"}, summary=summary),
        _commit(4, "2026-01", {"id": 7, "type": "User"}, summary=summary),
    ]
    extension = build_contributor_extensions(summary, metrics, commits)
    period = extension["periods"][0]
    assert period["observed_commit_count"] == 4
    assert period["unknown_author_commit_count"] == 1
    assert period["known_bot_commit_count"] == 1
    assert period["bot_status_unknown_commit_count"] == 1
    assert period["account_id_coverage_share"] == pytest.approx(3 / 4)
    assert period["concentration"]["top1_share"] == 1.0
    assert period["concentration"]["scope"] == "identified_non_bot_commits"

    partial, partial_metrics = _summary(collection_status="incomplete", commit_count=1)
    incomplete = build_contributor_extensions(partial, partial_metrics, [_commit(4, "2026-01", {"id": 7, "type": "User"}, summary=partial)])
    evidence = incomplete["periods"][0]
    assert evidence["status"] == "incomplete"
    assert evidence["resource_status"] == "incomplete"
    assert evidence["concentration"]["denominator_commit_count"] == 1
    assert evidence["concentration"]["top1_share"] is None
    assert evidence["concentration"]["reason"] == "commit_resource_incomplete"
    assert incomplete["source"]["collection_status"] == "incomplete"


def test_source_unknown_actor_identity_is_not_promoted_to_complete() -> None:
    summary, metrics = _summary(
        platform="github", instance_url="https://github.com", repo="org/project",
        actor_status="unavailable", commit_count=1,
    )
    extension = build_contributor_extensions(
        summary, metrics, [_commit(1, "2026-01", {"id": 44, "type": "User"}, summary=summary)]
    )
    assert extension["source"]["actor_identity_status"] == "unavailable"

    legacy, legacy_rows = _legacy_summary_without_source()
    with pytest.raises(ValueError, match="source is missing"):
        build_contributor_extensions(legacy, legacy_rows, [])


def test_legacy_source_without_actor_identity_keeps_that_field_unknown() -> None:
    summary, metrics = _legacy_summary_with_source()
    commit = {
        "schema_version": 1,
        "resource": "commit",
        "repo": summary["repo"],
        "source_run_id": summary["source_run_id"],
        "record_id": "sha-legacy-1",
        "event_time": "2026-01-15T12:00:00Z",
        "raw": {"sha": "sha-legacy-1", "author": {"id": 42, "type": "User"}},
    }

    extension = build_contributor_extensions(summary, metrics, [commit])

    assert extension["curated_schema_version"] == 1
    assert "repository_identity" not in extension
    assert extension["source"]["actor_identity_status"] == "unknown"
    assert extension["periods"][0]["concentration"]["top1_share"] == 1.0


def test_reused_commit_provenance_is_carried_as_fixed_source_evidence() -> None:
    identity = repository_identity("gitee", "https://gitee.com", "314159", "org/project", "public")
    provenance = {
        "schema_version": 1,
        "resources": {
            "commits": {
                "source": "reused",
                "source_run_id": "source-run-01",
                "source_repository_identity": identity,
                "source_snapshot_at": "2026-04-01T00:00:00Z",
                "reused_at": "2026-04-02T00:00:00Z",
                "source_sha256": "a" * 64,
                "parameter_fingerprint": "sha256:" + "b" * 64,
            }
        },
    }
    summary, metrics = _summary(commit_count=1, resource_provenance=provenance)
    extension = build_contributor_extensions(
        summary, metrics,
        [_commit(1, "2026-01", {"id": 3, "type": "User"}, summary=summary)],
    )

    assert extension["source"]["resource_provenance"] == provenance["resources"]["commits"]
    assert validate_contributor_extensions(extension, summary=summary, metric_rows=metrics) == extension
    tampered = deepcopy(extension)
    tampered["source"]["resource_provenance"]["source_sha256"] = "c" * 64
    with pytest.raises(ValueError, match="source reference"):
        validate_contributor_extensions(tampered, summary=summary, metric_rows=metrics)


def test_retention_sides_must_match_their_adjacent_period_summaries() -> None:
    summary, metrics = _summary(commit_count=2)
    commits = [
        _commit(1, "2026-01", {"id": 3, "type": "User"}, summary=summary),
        _commit(2, "2026-02", {"id": 3, "type": "User"}, summary=summary),
    ]
    extension = build_contributor_extensions(summary, metrics, commits)
    tampered = deepcopy(extension)
    side = tampered["periods"][1]["retention"]["current"]
    side["observed_commit_count"] = 2
    side["identified_account_commit_count"] = 2
    side["account_id_coverage_share"] = 1.0
    side["identifiable_non_bot_commit_count"] = 2
    with pytest.raises(ValueError, match="retention side does not match"):
        validate_contributor_extensions(tampered, summary=summary, metric_rows=metrics)


def test_author_identity_status_and_reason_are_derived_from_unknown_counts() -> None:
    summary, metrics = _summary(commit_count=1)
    extension = build_contributor_extensions(
        summary, metrics, [_commit(1, "2026-01", None, summary=summary)]
    )
    tampered = deepcopy(extension)
    tampered["periods"][0]["author_identity_status"] = "complete"
    tampered["periods"][0]["author_identity_reason"] = None
    with pytest.raises(ValueError, match="author identity status is inconsistent"):
        validate_contributor_extensions(tampered, summary=summary, metric_rows=metrics)


def test_invalid_processed_commit_count_blocks_full_month_share() -> None:
    summary, metrics = _summary(commit_count=1, invalid_count=1)
    extension = build_contributor_extensions(
        summary, metrics, [_commit(1, "2026-01", {"id": 17, "type": "User"}, summary=summary)]
    )
    period = extension["periods"][0]
    assert period["resource_status"] == "complete"
    assert period["invalid_count"] == 1
    assert period["status"] == "incomplete"
    assert period["reason"] == "invalid_commit_records"
    assert period["concentration"]["top1_share"] is None
    assert period["concentration"]["reason"] == "invalid_commit_records"


def test_same_gitlab_path_on_different_instances_keeps_distinct_repository_identity() -> None:
    first, first_metrics = _summary(
        platform="gitlab", instance_url="https://one.example.test", repo="group/project",
        run_id="same-run", commit_count=1, actor_status="unavailable",
    )
    second, second_metrics = _summary(
        platform="gitlab", instance_url="https://two.example.test", repo="group/project",
        run_id="same-run", commit_count=1, actor_status="unavailable",
    )
    first_ext = build_contributor_extensions(
        first, first_metrics, [_commit(1, "2026-01", {"id": 771, "type": "User"}, summary=first)]
    )
    second_ext = build_contributor_extensions(
        second, second_metrics, [_commit(1, "2026-01", {"id": 771, "type": "User"}, summary=second)]
    )
    assert first_ext["repo"] == second_ext["repo"]
    assert first_ext["repository_identity"]["repository_id"] != second_ext["repository_identity"]["repository_id"]
    assert first_ext["periods"][0]["unknown_author_commit_count"] == 1
    assert second_ext["periods"][0]["unknown_author_commit_count"] == 1
    with pytest.raises(ValueError, match="repository identity does not match"):
        validate_contributor_extensions(first_ext, summary=second, metric_rows=second_metrics)


def test_extensions_are_additive_and_builder_does_not_mutate_existing_curated_inputs() -> None:
    summary, metrics = _summary()
    before_summary, before_metrics = deepcopy(summary), deepcopy(metrics)
    extension = build_contributor_extensions(summary, metrics, [])
    assert summary == before_summary
    assert metrics == before_metrics
    assert "contributor_extensions" not in summary
    assert extension["curated_schema_version"] == 2


@pytest.mark.parametrize(
    ("change", "message"),
    (
        (lambda value: value.update(schema_version=9), "schema_version"),
        (lambda value: value.update(extra_field=True), "fields"),
        (lambda value: value["repository_identity"].update(remote_id="999"), "repository identity"),
        (lambda value: value["source"].update(page_count=99), "source reference"),
        (lambda value: value["periods"][0]["concentration"].update(top1_share=1.5), "ratio"),
        (lambda value: value["periods"][0].update(unexpected=None), "period fields"),
    ),
)
def test_validator_rejects_unknown_version_fields_bad_identity_source_and_ratios(change, message) -> None:
    summary, metrics = _summary(commit_count=1)
    extension = build_contributor_extensions(
        summary, metrics, [_commit(1, "2026-01", {"id": 8, "type": "User"}, summary=summary)]
    )
    tampered = deepcopy(extension)
    change(tampered)
    with pytest.raises(ValueError, match=message):
        validate_contributor_extensions(tampered, summary=summary, metric_rows=metrics)


def test_validator_rejects_metric_month_and_source_window_mismatch() -> None:
    summary, metrics = _summary()
    extension = build_contributor_extensions(summary, metrics, [])
    tampered = deepcopy(extension)
    tampered["periods"][1]["period"] = "2026-04"
    with pytest.raises(ValueError, match="months do not match"):
        validate_contributor_extensions(tampered, summary=summary, metric_rows=metrics)

    bad_metrics = deepcopy(metrics)
    bad_metrics[1]["source_run_id"] = "other-run"
    with pytest.raises(ValueError, match="metric row does not match"):
        validate_contributor_extensions(extension, summary=summary, metric_rows=bad_metrics)


def _legacy_summary_without_source() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rows = [{
        "schema_version": 1,
        "repo": "org/project",
        "source_run_id": "old-run-01",
        "period": "2026-01",
        "period_start": "2026-01-01T00:00:00Z",
        "period_end": "2026-02-01T00:00:00Z",
    }]
    return ({
        "schema_version": 1, "repo": "org/project", "source_run_id": "old-run-01",
        "period_start": rows[0]["period_start"], "period_end": rows[0]["period_end"],
        "period_count": 1,
    }, rows)


def _legacy_summary_with_source() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    metrics = [{
        "schema_version": 1,
        "repo": "org/project",
        "source_run_id": "legacy-source-01",
        "period": "2026-01",
        "period_start": "2026-01-01T00:00:00Z",
        "period_end": "2026-02-01T00:00:00Z",
    }]
    resources = {}
    for name in RESOURCE_NAMES:
        is_commit = name == "commits"
        count = 1 if is_commit else 0
        resources[name] = {
            "collection": {"status": "success", "page_count": 1, "fetched": count, "written": count, "skipped": 0},
            "processing": {
                "status": "success", "input_records": count, "written": count,
                "invalid": 0, "duplicates": 0, "skipped": 0, "invalid_reasons": {},
            },
        }
    summary = {
        "schema_version": 1,
        "repo": "org/project",
        "source_run_id": "legacy-source-01",
        "period_start": metrics[0]["period_start"],
        "period_end": metrics[0]["period_end"],
        "period_count": 1,
        "source": {
            "schema_version": 1,
            "requested_window": {
                "start": "2026-01-01T00:00:00Z",
                "end_exclusive": "2026-02-01T00:00:00Z",
            },
            "resources": resources,
        },
    }
    return summary, metrics


def _write_run_files(
    processed: Path,
    curated: Path,
    summary: dict[str, Any],
    metrics: list[dict[str, Any]],
    commits: list[dict[str, Any]],
) -> None:
    """写出落盘所需的最小 processed 与 curated 目录。"""

    processed.mkdir(parents=True, exist_ok=True)
    curated.mkdir(parents=True, exist_ok=True)
    (processed / "commits.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in commits), encoding="utf-8"
    )
    (curated / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (curated / "metrics.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in metrics), encoding="utf-8"
    )


def test_cli_landing_writes_extension_the_validator_accepts(tmp_path: Path) -> None:
    """processed→curated 落盘：生成的可选扩展必须能被配套校验器接受。"""

    summary, metrics = _summary(commit_count=2, months=("2026-01",))
    commits = [
        _commit(1, "2026-01", {"id": 991001, "type": "User"}, summary=summary),
        _commit(2, "2026-01", {"id": 991002, "type": "User"}, summary=summary),
    ]
    processed = tmp_path / "processed"
    curated = tmp_path / "curated"
    _write_run_files(processed, curated, summary, metrics, commits)

    target = cli.calculate_contributor_structure(processed, curated)

    assert target.name == cli.CONTRIBUTOR_STRUCTURE_FILE
    extension = json.loads(target.read_text(encoding="utf-8"))
    contributor_extensions.validate_contributor_extensions(
        extension, summary=summary, metric_rows=metrics
    )

    # 既有扩展不被覆盖
    with pytest.raises(MetricsError):
        cli.calculate_contributor_structure(processed, curated)


def test_cli_landing_rejects_summary_without_source(tmp_path: Path) -> None:
    """缺少 source 的历史摘要不可构建扩展；旧 v1 成果保持合法。"""

    summary, metrics = _summary(commit_count=1, months=("2026-01",), source=False)
    processed = tmp_path / "processed"
    curated = tmp_path / "curated"
    _write_run_files(processed, curated, summary, metrics, [])

    with pytest.raises(ValueError):
        cli.calculate_contributor_structure(processed, curated)
    assert not (curated / cli.CONTRIBUTOR_STRUCTURE_FILE).exists()


def test_cli_landing_rejects_commit_count_mismatch(tmp_path: Path) -> None:
    """processed 提交数与 source 记录不一致时必须拒绝。"""

    summary, metrics = _summary(commit_count=3, months=("2026-01",))
    commits = [_commit(1, "2026-01", {"id": 991001, "type": "User"}, summary=summary)]
    processed = tmp_path / "processed"
    curated = tmp_path / "curated"
    _write_run_files(processed, curated, summary, metrics, commits)

    with pytest.raises(ValueError):
        cli.calculate_contributor_structure(processed, curated)
    assert not (curated / cli.CONTRIBUTOR_STRUCTURE_FILE).exists()


def test_page_resumed_commits_are_incomplete_and_keep_provenance() -> None:
    import hashlib
    from datetime import datetime, timezone
    from project_health.ingestion.github_commit_page_rebuild import build_public_commit_request
    summary, metrics = _legacy_summary_with_source()
    second = deepcopy(metrics[0]); second.update(period="2026-02", period_start="2026-02-01T00:00:00Z", period_end="2026-03-01T00:00:00Z")
    metrics.append(second)
    summary.update(period_end=second["period_end"], period_count=2)
    summary["source"]["requested_window"]["end_exclusive"] = second["period_end"]
    request = build_public_commit_request(repo_id=42, repo="org/project", window_start=datetime(2026,1,1,tzinfo=timezone.utc), window_end=datetime(2026,3,1,tzinfo=timezone.utc), per_page=100,max_pages=5)
    digest = hashlib.sha256(json.dumps(request,ensure_ascii=False,sort_keys=True,separators=(",", ":"),allow_nan=False).encode()).hexdigest()
    entry = {"source":"page_resumed","schema_version":1,"request":request,"request_sha256":digest,"checkpoint_index_sha256":"1"*64,"output_sha256":"2"*64,"page_count":1,"first_observed_at":"2026-03-01T00:00:00Z","last_observed_at":"2026-03-01T00:00:00Z","origin_run_ids":["3"*64],"source_run_id":None,"limitation":"pagination_drift_unknown"}
    summary["source"]["resource_provenance"] = {"schema_version":1,"resources":{"commits":entry}}
    commits_source = summary["source"]["resources"]["commits"]
    commits_source["collection"].update(fetched=0, written=0)
    commits_source["processing"].update(input_records=0, written=0)
    result = build_contributor_extensions(summary, metrics, [])
    assert result["source"]["resource_provenance"] == entry
    assert all(item["resource_status"] == "incomplete" and item["reason"] == "commit_resource_incomplete" for item in result["periods"])
    assert result["periods"][1]["retention"]["status"] == "incomplete"
    assert result["periods"][1]["retention"]["retention_share"] is None
    validate_contributor_extensions(result, summary=summary, metric_rows=metrics)
    forged = deepcopy(result); forged["periods"][0]["resource_status"] = "complete"
    with pytest.raises(ValueError): validate_contributor_extensions(forged, summary=summary, metric_rows=metrics)
