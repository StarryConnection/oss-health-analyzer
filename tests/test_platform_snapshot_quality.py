"""Synthetic regression coverage for platform contributor snapshot identity."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health.analytics.coverage import validate_source
from project_health.analytics.health import calculate_health
from project_health.analytics.health_explanation import explain_health
from project_health.analytics.metrics import calculate_metrics
from project_health.api import curated as curated_api
from project_health.api.platform_curated import load_platform_run
from project_health.platforms import repository_identity
from project_health.processing.normalizer import process_run


WINDOW_START = "2024-01-01T00:00:00Z"
WINDOW_END = "2024-02-01T00:00:00Z"
COLLECTED_AT = "2024-02-01T01:00:00Z"
RESOURCES = (
    "commits",
    "issues",
    "pull_requests",
    "contributors",
    "releases",
)
_FILENAMES = {resource: f"{resource}.jsonl" for resource in RESOURCES}
_OMIT = object()


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )


def _contributor(
    platform: str,
    contributions: int,
    *,
    account_id: Any = _OMIT,
    login: str | None = None,
    name: str | None = None,
    email: str | None = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {}
    if account_id is not _OMIT:
        record["id"] = account_id
    if login is not None:
        record["login"] = login
    if name is not None:
        record["name"] = name
    if email is not None:
        record["email"] = email
    record["contributions" if platform == "gitee" else "commits"] = contributions
    return record


def _commit_without_actor(platform: str) -> dict[str, Any]:
    if platform == "gitee":
        return {
            "sha": "synthetic-commit-without-actor",
            "commit": {
                "author": {"name": "Unknown", "date": "2024-01-15T12:00:00Z"},
                "committer": {"name": "Unknown", "date": "2024-01-15T12:00:00Z"},
            },
        }
    return {
        "id": "synthetic-commit-without-actor",
        "authored_date": "2024-01-15T12:00:00Z",
        "committed_date": "2024-01-15T12:00:00Z",
        "author_name": "Unknown",
        "author_email": "unknown@example.test",
    }


def _write_v2_run(
    root: Path,
    *,
    platform: str,
    contributors: list[dict[str, Any]],
    commits: list[dict[str, Any]] | None = None,
) -> tuple[Path, dict[str, str]]:
    instance = (
        "https://gitee.com"
        if platform == "gitee"
        else "https://gitlab.example.test"
    )
    repo = "owner/project" if platform == "gitee" else "group/subgroup/project"
    identity = repository_identity(platform, instance, 314159, repo, "public")
    run_id = f"snapshot-quality-{platform}"
    raw_dir = root / "raw" / identity["repository_id"] / run_id
    raw_dir.mkdir(parents=True)

    records: dict[str, list[dict[str, Any]]] = {
        resource: [] for resource in RESOURCES
    }
    records["contributors"] = contributors
    records["commits"] = commits or []

    manifest_resources: dict[str, Any] = {
        "repository": {"status": "complete", "fetched": 1, "written": 1}
    }
    time_fields = {
        "commits": "author_time",
        "issues": "created_at",
        "pull_requests": "created_at",
        "contributors": "snapshot",
        "releases": "published_at",
    }
    for resource in RESOURCES:
        rows = records[resource]
        count = len(rows)
        item: dict[str, Any] = {
            "status": "complete",
            "pages": 1,
            "requests": 1,
            "fetched": count,
            "written": count,
            "skipped": 0,
            "end_reached": True,
            "time_field": time_fields[resource],
        }
        if resource == "contributors":
            item["snapshot_at"] = COLLECTED_AT
        manifest_resources[resource] = item
        _write_jsonl(raw_dir / _FILENAMES[resource], rows)

    manifest = {
        "schema_version": 2,
        "status": "success",
        "repo": repo,
        "repository_identity": identity,
        "source_run_id": run_id,
        "window": {"start": WINDOW_START, "end_exclusive": WINDOW_END},
        "api_url": instance,
        "started_at": "2024-02-01T00:59:00Z",
        "completed_at": COLLECTED_AT,
        "resources": manifest_resources,
    }
    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return raw_dir, identity


def _pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    platform: str,
    contributors: list[dict[str, Any]],
    commits: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    raw_dir, identity = _write_v2_run(
        tmp_path, platform=platform, contributors=contributors, commits=commits
    )
    processed_dir = process_run(raw_dir, tmp_path / "processed")
    processed_manifest = json.loads(
        (processed_dir / "manifest.json").read_text(encoding="utf-8")
    )
    contributor_rows = [
        json.loads(line)
        for line in (processed_dir / "contributors.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    curated_dir = calculate_metrics(processed_dir, tmp_path / "curated")
    summary = json.loads((curated_dir / "summary.json").read_text(encoding="utf-8"))
    metrics_rows = [
        json.loads(line)
        for line in (curated_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    health = json.loads(calculate_health(curated_dir).read_text(encoding="utf-8"))
    explanation = explain_health(metrics_rows, health)

    # Exercise the same strict source schema used by metrics, explanations, and
    # the protected v2 curated reader; contributor identity remains under the
    # existing actor_identity/status/reason fields.
    assert validate_source(
        summary["source"], repository_identity=identity, repo=summary["repo"]
    ) == summary["source"]
    monkeypatch.setattr(curated_api, "_curated_root", lambda: tmp_path / "curated")
    strict_summary, strict_rows = load_platform_run(curated_dir)
    assert strict_summary == summary
    assert strict_rows == metrics_rows

    return {
        "identity": identity,
        "processed_dir": processed_dir,
        "processed_manifest": processed_manifest,
        "contributor_rows": contributor_rows,
        "curated_dir": curated_dir,
        "summary": summary,
        "metrics_rows": metrics_rows,
        "health": health,
        "explanation": explanation,
    }


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
@pytest.mark.parametrize(
    ("snapshot_kind", "expected_status", "expected_reason", "expected_count", "expected_total"),
    [
        ("empty", "complete", None, 0, 0),
        ("all_ids", "complete", None, 2, 5),
        (
            "mixed",
            "incomplete",
            "snapshot_stable_actor_id_missing",
            2,
            5,
        ),
        (
            "name_email_only",
            "unavailable",
            "snapshot_stable_actor_id_unavailable",
            1,
            3,
        ),
        (
            "login_only",
            "unavailable",
            "snapshot_stable_actor_id_unavailable",
            1,
            2,
        ),
    ],
)
def test_v2_contributor_snapshot_identity_quality_flows_through_strict_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    snapshot_kind: str,
    expected_status: str,
    expected_reason: str | None,
    expected_count: int,
    expected_total: int,
) -> None:
    if snapshot_kind == "empty":
        contributors = []
    elif snapshot_kind == "all_ids":
        contributors = [
            _contributor(platform, 2, account_id=17, login="user-seventeen"),
            _contributor(platform, 3, account_id="18", login="user-eighteen"),
        ]
    elif snapshot_kind == "mixed":
        contributors = [
            _contributor(platform, 2, account_id=17, login="user-seventeen"),
            _contributor(
                platform,
                3,
                name="Anonymous Name",
                email="anonymous@example.test",
            ),
        ]
    elif snapshot_kind == "name_email_only":
        contributors = [
            _contributor(
                platform,
                3,
                name="Snapshot Name",
                email="snapshot@example.test",
            )
        ]
    else:
        contributors = [
            _contributor(platform, 2, login="login-is-not-an-account-id")
        ]

    result = _pipeline(
        tmp_path,
        monkeypatch,
        platform=platform,
        contributors=contributors,
    )
    processed_contributors = result["processed_manifest"]["resources"]["contributors"]
    actor_identity = processed_contributors["actor_identity"]
    assert actor_identity == {"status": expected_status, "reason": expected_reason}
    assert processed_contributors["written"] == expected_count
    assert len(result["contributor_rows"]) == expected_count

    snapshot = result["summary"]["snapshot"]
    assert snapshot["contributor_count"] == expected_count
    assert snapshot["contribution_total"] == expected_total
    assert (
        result["summary"]["source"]["resources"]["contributors"]["actor_identity"]
        == actor_identity
    )
    assert set(result["summary"]["source"]) == {
        "schema_version",
        "requested_window",
        "resources",
    }
    assert result["metrics_rows"][0]["active_contributor_count"] == 0
    assert result["explanation"]["schema_version"] == 2
    assert result["explanation"]["periods"][0]["available"] is True
    assert result["health"]["source"] == result["summary"]["source"]

    if snapshot_kind in {"name_email_only", "login_only", "mixed"}:
        anonymous_rows = [
            row
            for row in result["contributor_rows"]
            if row["actor_login"] is None
        ]
        assert anonymous_rows
        assert all(row["user_id"] is None for row in anonymous_rows)
        assert all(row["record_id"].startswith("snapshot:") for row in anonymous_rows)
    if snapshot_kind == "all_ids":
        assert [row["user_id"] for row in result["contributor_rows"]] == [17, 18]
        assert [row["actor_login"] for row in result["contributor_rows"]] == [
            f"{platform}:{result['identity']['instance_url']}:17",
            f"{platform}:{result['identity']['instance_url']}:18",
        ]


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_snapshot_numeric_account_aliases_share_one_canonical_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
) -> None:
    result = _pipeline(
        tmp_path,
        monkeypatch,
        platform=platform,
        contributors=[
            _contributor(platform, 3, account_id=value)
            for value in (17, "017", "17", "١٧")
        ],
    )
    rows = result["contributor_rows"]
    assert len(rows) == 1
    assert rows[0]["record_id"] == "17"
    assert rows[0]["user_id"] == 17
    assert rows[0]["actor_login"] == f"{platform}:{result['identity']['instance_url']}:17"
    assert result["summary"]["snapshot"]["contributor_count"] == 1
    assert result["summary"]["snapshot"]["contribution_total"] == 3
    assert result["processed_manifest"]["resources"]["contributors"]["duplicates"] == 3
    assert result["summary"]["source"]["resources"]["contributors"]["actor_identity"] == {
        "status": "complete", "reason": None
    }


def test_gitee_identityless_snapshot_rows_keep_independent_count_and_contributions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [
        _contributor("gitee", 4),
        _contributor("gitee", 4),
    ]
    result = _pipeline(
        tmp_path,
        monkeypatch,
        platform="gitee",
        contributors=rows,
        commits=[_commit_without_actor("gitee")],
    )

    contributor_stats = result["processed_manifest"]["resources"]["contributors"]
    assert contributor_stats["written"] == 2
    assert contributor_stats["duplicates"] == 0
    assert contributor_stats["invalid"] == 0
    assert contributor_stats["actor_identity"] == {
        "status": "unavailable",
        "reason": "snapshot_stable_actor_id_unavailable",
    }
    normalized = result["contributor_rows"]
    assert [row["record_id"] for row in normalized] == [
        "snapshot-row:1",
        "snapshot-row:2",
    ]
    assert [row["raw"] for row in normalized] == rows
    assert all(row["actor_login"] is None for row in normalized)
    assert all(row["user_id"] is None for row in normalized)
    assert all(row["login"] is None for row in normalized)

    assert result["summary"]["snapshot"]["contributor_count"] == 2
    assert result["summary"]["snapshot"]["contribution_total"] == 8
    assert (
        result["summary"]["source"]["resources"]["contributors"]["collection"]["status"]
        == "complete"
    )
    assert result["metrics_rows"][0]["commit_count"] == 1
    assert result["metrics_rows"][0]["active_contributor_count"] is None
    health_components = result["health"]["periods"][0]["components"]
    assert health_components["activity"] is not None
    assert health_components["collaboration"] is None


def test_gitee_position_keys_skip_blank_bad_json_and_require_contributions(
    tmp_path: Path,
) -> None:
    raw_rows = [
        _contributor("gitee", 4),
        {"name": "No contribution count", "email": "missing@example.test"},
        _contributor("gitee", 4),
    ]
    raw_dir, _ = _write_v2_run(
        tmp_path, platform="gitee", contributors=raw_rows
    )
    contributor_path = raw_dir / _FILENAMES["contributors"]
    contributor_path.write_text(
        "\n{bad-json\n"
        + "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in raw_rows),
        encoding="utf-8",
    )

    processed = process_run(raw_dir, tmp_path / "processed")
    stats = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))["resources"]["contributors"]
    normalized = [
        json.loads(line)
        for line in (processed / _FILENAMES["contributors"])
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert stats["written"] == 2
    assert stats["invalid"] == 3
    assert stats["invalid_reasons"] == {
        "invalid_json": 2,
        "missing_required_field": 1,
    }
    assert stats["actor_identity"] == {
        "status": "unavailable",
        "reason": "snapshot_stable_actor_id_unavailable",
    }
    assert [row["record_id"] for row in normalized] == [
        "snapshot-row:3",
        "snapshot-row:5",
    ]
    assert [row["contributions"] for row in normalized] == [4, 4]


def test_gitlab_rows_without_snapshot_deduplication_identity_keep_existing_rejection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _pipeline(
        tmp_path,
        monkeypatch,
        platform="gitlab",
        contributors=[_contributor("gitlab", 5)],
    )
    contributor_stats = result["processed_manifest"]["resources"]["contributors"]
    assert contributor_stats["invalid"] == 1
    assert contributor_stats["invalid_reasons"] == {"missing_id": 1}
    assert contributor_stats["written"] == 0
    assert result["contributor_rows"] == []


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
def test_v2_missing_event_actor_nulls_collaboration_not_activity_counts_or_component(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
) -> None:
    result = _pipeline(
        tmp_path,
        monkeypatch,
        platform=platform,
        contributors=[_contributor(platform, 1, account_id="27")],
        commits=[_commit_without_actor(platform)],
    )
    commit_quality = result["summary"]["source"]["resources"]["commits"]["actor_identity"]
    assert commit_quality == {
        "status": "unavailable",
        "reason": "stable_actor_id_unavailable",
    }
    assert result["processed_manifest"]["resources"]["commits"]["written"] == 1
    commit = json.loads(
        (result["processed_dir"] / "commits.jsonl").read_text(encoding="utf-8")
    )
    assert commit["actor_login"] is None

    row = result["metrics_rows"][0]
    assert row["commit_count"] == 1
    assert row["active_contributor_count"] is None
    components = result["health"]["periods"][0]["components"]
    assert components["activity"] is not None
    assert components["collaboration"] is None
    explanation_components = {
        item["key"]: item for item in result["explanation"]["periods"][0]["components"]
    }
    assert explanation_components["activity"]["available"] is True
    assert explanation_components["collaboration"]["available"] is False
    assert explanation_components["collaboration"]["unavailable_reason"]["code"] == (
        "reliable_active_contributor_count_unavailable"
    )
    assert any(
        item["resource"] == "commits"
        and item["reason"] == "stable_actor_id_unavailable"
        for item in explanation_components["collaboration"]["unavailable_reason"]["resources"]
    )


@pytest.mark.parametrize("platform", ["gitee", "gitlab"])
@pytest.mark.parametrize("invalid_id", [True, -7, "-7"])
def test_v2_boolean_and_negative_contributor_ids_are_rejected_not_counted_as_accounts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    invalid_id: Any,
) -> None:
    result = _pipeline(
        tmp_path,
        monkeypatch,
        platform=platform,
        contributors=[_contributor(platform, 4, account_id=invalid_id)],
    )
    contributor_stats = result["processed_manifest"]["resources"]["contributors"]
    assert contributor_stats["invalid"] == 1
    assert contributor_stats["invalid_reasons"] == {"invalid_id": 1}
    assert contributor_stats["written"] == 0
    assert result["contributor_rows"] == []
    assert result["summary"]["snapshot"]["contributor_count"] is None
    assert result["summary"]["snapshot"]["contribution_total"] is None


def test_v1_contributor_login_and_identity_semantics_remain_unchanged(
    tmp_path: Path,
) -> None:
    raw_dir = tmp_path / "raw" / "owner__project" / "legacy-v1"
    raw_dir.mkdir(parents=True)
    rows = {resource: [] for resource in RESOURCES}
    rows["commits"] = [
        {
            "sha": "legacy-commit",
            "commit": {
                "author": {"name": "Legacy", "date": "2024-01-15T12:00:00Z"},
                "committer": {"name": "Legacy", "date": "2024-01-15T12:00:00Z"},
                "message": "Legacy event identity remains unchanged",
            },
            "author": {"id": 17, "login": "legacy-login"},
        }
    ]
    rows["contributors"] = [
        {"id": 17, "login": "legacy-login", "contributions": 4}
    ]
    raw_resources: dict[str, Any] = {}
    for resource in RESOURCES:
        values = rows[resource]
        count = len(values)
        raw_resources[resource] = {
            "status": "success",
            "requests": 1,
            "fetched": count,
            "written": count,
            "skipped": 0,
        }
        _write_jsonl(raw_dir / _FILENAMES[resource], values)
    manifest = {
        "schema_version": 1,
        "status": "success",
        "repo": "owner/project",
        "window": {"start": WINDOW_START, "end_exclusive": WINDOW_END},
        "started_at": "2024-02-01T00:59:00Z",
        "completed_at": COLLECTED_AT,
        "resources": raw_resources,
    }
    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    processed = process_run(raw_dir, tmp_path / "processed")
    processed_manifest = json.loads(
        (processed / "manifest.json").read_text(encoding="utf-8")
    )
    legacy = json.loads(
        (processed / "contributors.jsonl").read_text(encoding="utf-8")
    )
    assert legacy["schema_version"] == 1
    assert legacy["record_id"] == "17"
    assert legacy["actor_login"] == "legacy-login"
    assert legacy["user_id"] == 17
    assert "actor_identity" not in processed_manifest["resources"]["contributors"]

    curated_dir = calculate_metrics(processed, tmp_path / "curated")
    summary = json.loads((curated_dir / "summary.json").read_text(encoding="utf-8"))
    metric = json.loads(
        (curated_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert summary["schema_version"] == 1
    assert summary["snapshot"]["contributor_count"] == 1
    assert summary["snapshot"]["contribution_total"] == 4
    assert metric["schema_version"] == 1
    assert metric["active_contributor_count"] == 1
    assert summary["source"]["schema_version"] == 1
    assert "actor_identity" not in summary["source"]["resources"]["contributors"]
    validate_source(summary["source"], repo="owner/project")
