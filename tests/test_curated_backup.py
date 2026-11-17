from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

import pytest

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import RESOURCE_FILES, calculate_metrics
from project_health.application import curated_backup
from project_health.application.curated_backup import (
    CuratedBackupError,
    build_curated_backup,
)
from project_health.platforms import repository_identity


_COMMIT_EVENTS = (
    ("commit-jan", "2025-01-15T00:00:00Z"),
    ("commit-feb", "2025-02-15T00:00:00Z"),
)


def _make_v1_run(
    workspace: Path,
    *,
    repo: str = "example/project",
    run_id: str = "run-001",
    calibrated: bool = True,
    include_active_days: bool = False,
) -> Path:
    repository_slug = repo.replace("/", "__", 1)
    processed = workspace / "data" / "processed" / repository_slug / run_id
    processed.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "status": "success",
        "repo": repo,
        "source_run_id": run_id,
        "processed_at": "2026-10-12T00:00:00Z",
        "window": {
            "start": "2025-01-01T00:00:00Z",
            "end_exclusive": "2025-03-01T00:00:00Z",
        },
    }
    (processed / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for filename in RESOURCE_FILES.values():
        (processed / filename).write_text("", encoding="utf-8")
    commit_rows = [
        {
            "schema_version": 1,
            "resource": "commit",
            "repo": repo,
            "source_run_id": run_id,
            "record_id": record_id,
            "event_time": event_time,
            "collected_at": "2026-10-12T00:00:00Z",
            "actor_login": "synthetic-contributor",
            "sha": record_id,
            "raw": {"record_id": record_id},
        }
        for record_id, event_time in _COMMIT_EVENTS
    ]
    (processed / RESOURCE_FILES["commits"]).write_text(
        "".join(json.dumps(row) + "\n" for row in commit_rows), encoding="utf-8"
    )
    run_dir = calculate_metrics(processed, output_root=workspace / "data" / "curated")
    if not include_active_days:
        # Historical archive fixtures predate the activity-days extension.
        (run_dir / "activity-days.json").unlink()
    calculate_health(run_dir)
    if calibrated:
        calculate_health(run_dir, model_name="calibrated-v1")
    return run_dir


def _v2_source() -> dict[str, object]:
    resources: dict[str, object] = {}
    for resource in ("commits", "issues", "pull_requests", "contributors", "releases"):
        count = len(_COMMIT_EVENTS) if resource == "commits" else 0
        resources[resource] = {
            "collection": {
                "status": "complete",
                "page_count": 1,
                "fetched": count,
                "written": count,
                "skipped": 0,
                "end_reached": True,
            },
            "processing": {
                "status": "success",
                "input_records": count,
                "written": count,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
                "filtered": 0,
                "filter_reasons": {},
            },
            "actor_identity": {"status": "complete", "reason": None},
        }
    return {
        "schema_version": 2,
        "requested_window": {
            "start": "2025-01-01T00:00:00Z",
            "end_exclusive": "2025-03-01T00:00:00Z",
        },
        "resources": resources,
    }


def _make_v2_run(
    workspace: Path,
    *,
    platform: str,
    instance_url: str,
    remote_id: int,
    repo: str = "acme/same-name",
    final_run_id: str = "shared-run",
    visibility: str = "private",
) -> tuple[Path, dict[str, str]]:
    generated_run_id = f"staging-{platform}-{remote_id}"
    staged = _make_v1_run(
        workspace,
        repo=repo,
        run_id=generated_run_id,
        calibrated=True,
    )
    identity = repository_identity(platform, instance_url, remote_id, repo, visibility)
    source = _v2_source()

    summary_path = staged / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary.update(
        schema_version=2,
        repo=repo,
        source_run_id=final_run_id,
        repository_identity=identity,
        source=source,
    )
    summary_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")

    metrics_path = staged / "metrics.jsonl"
    metrics_rows = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines()]
    for row in metrics_rows:
        row.update(schema_version=2, repo=repo, source_run_id=final_run_id,
                   repository_id=identity["repository_id"])
    metrics_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in metrics_rows),
        encoding="utf-8",
    )

    for filename in ("health.json", "health-calibrated.json"):
        health_path = staged / filename
        health = json.loads(health_path.read_text(encoding="utf-8"))
        health.update(
            schema_version=2,
            repo=repo,
            source_run_id=final_run_id,
            repository_identity=identity,
            source=source,
        )
        health_path.write_text(json.dumps(health, ensure_ascii=False), encoding="utf-8")

    run_dir = workspace / "data" / "curated" / identity["repository_id"] / final_run_id
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(staged), str(run_dir))
    return run_dir, identity


def _selection(run_dir: Path, repo: str = "example/project") -> dict[str, object]:
    return {"repo": repo, "source_run_id": run_dir.name}


def _read_archive(archive_bytes: bytes) -> tuple[zipfile.ZipFile, BytesIO]:
    buffer = BytesIO(archive_bytes)
    archive = zipfile.ZipFile(buffer, "r")
    return archive, buffer


def test_archive_includes_only_strict_curated_files_and_round_trips_exact_bytes(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace-private-name"
    run_dir = _make_v1_run(workspace)
    (run_dir / "token.json").write_text('{"secret":"synthetic-pat-marker"}', encoding="utf-8")
    (workspace / ".env").parent.mkdir(parents=True, exist_ok=True)
    (workspace / ".env").write_text("SESSION=synthetic-session-marker\n", encoding="utf-8")
    (workspace / "config").mkdir()
    (workspace / "config" / "app.json").write_text('{"key":"synthetic-config-marker"}', encoding="utf-8")
    raw = workspace / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "records.jsonl").write_text("synthetic-raw-marker", encoding="utf-8")
    jobs = workspace / "data" / "runtime" / "jobs"
    jobs.mkdir(parents=True)
    (jobs / "job.json").write_text('{"token":"synthetic-job-marker"}', encoding="utf-8")

    result = build_curated_backup(
        workspace,
        [_selection(run_dir)],
        generated_at="2026-10-12T08:00:00Z",
    )

    archive, _ = _read_archive(result.archive)
    try:
        names = set(archive.namelist())
        expected = {
            f"example__project/{run_dir.name}/{name}"
            for name in ("summary.json", "metrics.jsonl", "health.json", "health-calibrated.json")
        }
        assert names == expected | {"manifest.json"}
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["archive_format"] == "project-health-curated-backup"
        assert manifest["schema_version"] == 1
        assert manifest["generated_at"] == "2026-10-12T08:00:00Z"
        assert manifest["run_count"] == 1
        assert manifest["payload_file_count"] == 4
        assert manifest["payload_total_uncompressed_bytes"] == sum(
            (run_dir / name).stat().st_size
            for name in ("summary.json", "metrics.jsonl", "health.json", "health-calibrated.json")
        )
        assert manifest["runs"][0]["repo"] == "example/project"
        assert len(manifest["runs"][0]["files"]) == 4
        for entry in manifest["runs"][0]["files"]:
            actual = archive.read(entry["path"])
            assert len(actual) == entry["size_bytes"]
            assert sha256(actual).hexdigest() == entry["sha256"]
            assert actual == (run_dir / Path(entry["path"]).name).read_bytes()
        infos = archive.infolist()
        assert sum(info.file_size for info in infos) / max(sum(info.compress_size for info in infos), 1) <= curated_backup.MAX_COMPRESSION_RATIO
        assert archive.testzip() is None
    finally:
        archive.close()
    for marker in (
        b"synthetic-pat-marker",
        b"synthetic-session-marker",
        b"synthetic-config-marker",
        b"synthetic-raw-marker",
        b"synthetic-job-marker",
        str(workspace).encode("utf-8"),
    ):
        assert marker not in result.archive
    with pytest.raises(TypeError):
        result.manifest["run_count"] = 99  # type: ignore[index]
    with pytest.raises(TypeError):
        result.manifest["runs"][0]["repo"] = "mutated"  # type: ignore[index]


def test_archive_keeps_same_name_v1_v2_and_cross_instance_runs_distinct(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    v1_run = _make_v1_run(workspace, repo="acme/same-name", run_id="shared-run")
    gitee_run, gitee_identity = _make_v2_run(
        workspace,
        platform="gitee",
        instance_url="https://gitee.com",
        remote_id=501,
    )
    gitlab_a_run, gitlab_a_identity = _make_v2_run(
        workspace,
        platform="gitlab",
        instance_url="https://gitlab-a.example.test",
        remote_id=502,
    )
    gitlab_b_run, gitlab_b_identity = _make_v2_run(
        workspace,
        platform="gitlab",
        instance_url="https://gitlab-b.example.test",
        remote_id=503,
    )
    selections = [
        _selection(v1_run, "acme/same-name"),
        {
            "schema_version": 2,
            "repository_identity": dict(gitee_identity),
            "repo": "acme/same-name",
            "source_run_id": gitee_run.name,
        },
        {
            "schema_version": 2,
            "repository_identity": dict(gitlab_a_identity),
            "repo": "acme/same-name",
            "source_run_id": gitlab_a_run.name,
        },
        {
            "schema_version": 2,
            "repository_identity": dict(gitlab_b_identity),
            "repo": "acme/same-name",
            "source_run_id": gitlab_b_run.name,
        },
    ]

    result = build_curated_backup(workspace, selections, generated_at="2026-10-12T08:00:00Z")
    archive, _ = _read_archive(result.archive)
    try:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["run_count"] == 4
        assert len({entry["repository_identity"]["repository_id"] for entry in manifest["runs"] if "repository_identity" in entry}) == 3
        assert len(set(archive.namelist())) == 17
        assert len(archive.namelist()) == 17
        assert f"acme__same-name/{v1_run.name}/summary.json" in archive.namelist()
        for run_dir, identity in (
            (gitee_run, gitee_identity),
            (gitlab_a_run, gitlab_a_identity),
            (gitlab_b_run, gitlab_b_identity),
        ):
            assert f"{identity['repository_id']}/{run_dir.name}/summary.json" in archive.namelist()
        assert {run.get("repository_identity", {}).get("instance_url") for run in manifest["runs"] if "repository_identity" in run} == {
            "https://gitee.com",
            "https://gitlab-a.example.test",
            "https://gitlab-b.example.test",
        }
    finally:
        archive.close()


def test_missing_optional_calibrated_file_is_preserved_and_identity_is_detached(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace, calibrated=False)
    selected = _selection(run_dir)
    result = build_curated_backup(workspace, [selected], generated_at="2026-10-12T08:00:00Z")
    selected["repo"] = "changed/repo"

    archive, _ = _read_archive(result.archive)
    try:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["payload_file_count"] == 3
        assert len(manifest["runs"][0]["files"]) == 3
        assert not any(name.endswith("health-calibrated.json") for name in archive.namelist())
        assert manifest["runs"][0]["repo"] == "example/project"
        assert archive.testzip() is None
    finally:
        archive.close()


def test_v2_identity_selection_must_match_the_strictly_validated_run(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir, identity = _make_v2_run(
        workspace,
        platform="gitlab",
        instance_url="https://gitlab.example.test",
        remote_id=91,
    )
    wrong_identity = repository_identity(
        "gitlab", "https://gitlab.example.test", 92, "acme/same-name", "private"
    )
    selection = {
        "schema_version": 2,
        "repository_identity": wrong_identity,
        "repo": "acme/same-name",
        "source_run_id": run_dir.name,
    }
    assert identity["repository_id"] != wrong_identity["repository_id"]
    with pytest.raises(CuratedBackupError):
        build_curated_backup(workspace, [selection], generated_at="2026-10-12T08:00:00Z")


def test_duplicate_selection_and_run_limit_fail_before_reading_workspace(tmp_path: Path) -> None:
    duplicate = {"repo": "example/project", "source_run_id": "run-001"}
    with pytest.raises(CuratedBackupError) as duplicate_error:
        build_curated_backup(tmp_path / "missing", [duplicate, dict(duplicate)])
    assert duplicate_error.value.code == "duplicate_selection"

    with pytest.raises(CuratedBackupError) as limit_error:
        build_curated_backup(
            tmp_path / "missing",
            [
                {"repo": f"owner/project-{index}", "source_run_id": f"run-{index}"}
                for index in range(curated_backup.MAX_RUNS + 1)
            ],
        )
    assert limit_error.value.code == "too_many_runs"


def test_v2_duplicate_uses_stable_repository_id_even_if_display_path_changes(tmp_path: Path) -> None:
    original = repository_identity(
        "gitlab", "https://gitlab.example.test", 702, "group/old-name", "private"
    )
    renamed = repository_identity(
        "gitlab", "https://gitlab.example.test", 702, "group/new-name", "public"
    )
    assert original["repository_id"] == renamed["repository_id"]
    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(
            tmp_path / "missing",
            [
                {"schema_version": 2, "repository_identity": original, "repo": original["path"], "source_run_id": "run-1"},
                {"schema_version": 2, "repository_identity": renamed, "repo": renamed["path"], "source_run_id": "run-1"},
            ],
        )
    assert error.value.code == "duplicate_selection"


def test_strict_validation_rejects_corrupt_source_without_returning_partial_archive(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    (run_dir / "metrics.jsonl").write_text("{not-json}\n", encoding="utf-8")

    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(workspace, [_selection(run_dir)])
    assert error.value.code == "invalid_curated_run"


def test_highly_compressible_but_valid_summary_uses_stored_entry_to_obey_ratio_limit(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    summary_path = run_dir / "summary.json"
    summary_path.write_bytes(summary_path.read_bytes() + b" " * (1024 * 1024))

    result = build_curated_backup(workspace, [_selection(run_dir)], generated_at="2026-10-12T08:00:00Z")
    archive, _ = _read_archive(result.archive)
    try:
        info = archive.getinfo(f"example__project/{run_dir.name}/summary.json")
        assert info.compress_type == zipfile.ZIP_STORED
        assert info.file_size / max(info.compress_size, 1) <= curated_backup.MAX_COMPRESSION_RATIO
        assert archive.read(info.filename) == summary_path.read_bytes()
    finally:
        archive.close()


def test_file_mutation_after_archive_creation_fails_final_source_recheck(tmp_path: Path, monkeypatch) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    original_write_archive = curated_backup._write_archive

    def mutate_after_write(payload_files, manifest_bytes):
        output = original_write_archive(payload_files, manifest_bytes)
        (run_dir / "metrics.jsonl").write_text("tampered after archive write", encoding="utf-8")
        return output

    monkeypatch.setattr(curated_backup, "_write_archive", mutate_after_write)
    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(workspace, [_selection(run_dir)], generated_at="2026-10-12T08:00:00Z")
    assert error.value.code == "source_changed"


def test_oversized_artifact_is_rejected_by_existing_curated_file_boundary(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    with (run_dir / "health-calibrated.json").open("wb") as handle:
        handle.write(b"x" * (curated_backup.MAX_FILE_BYTES + 1))

    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(workspace, [_selection(run_dir)])
    assert error.value.code == "file_too_large"


def test_total_uncompressed_limit_fails_without_returning_an_archive(tmp_path: Path, monkeypatch) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    monkeypatch.setattr(curated_backup, "MAX_TOTAL_UNCOMPRESSED_BYTES", 1024)

    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(workspace, [_selection(run_dir)])
    assert error.value.code == "archive_too_large"


def test_selected_run_symlink_is_rejected(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    linked_run = run_dir.parent / "linked-run"
    qa_root = tmp_path.resolve(strict=True)
    resolved_target = run_dir.resolve(strict=True)
    resolved_parent = linked_run.parent.resolve(strict=True)
    resolved_target.relative_to(qa_root)
    resolved_parent.relative_to(qa_root)
    junction = False
    try:
        linked_run.symlink_to(resolved_target, target_is_directory=True)
    except (OSError, NotImplementedError):
        result = subprocess.run(
            f'mklink /J "{linked_run.resolve(strict=False)}" "{resolved_target}"',
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            pytest.skip(f"directory symlink and junction creation are unavailable (mklink exit {result.returncode})")
        junction = True

    try:
        with pytest.raises(CuratedBackupError) as error:
            build_curated_backup(workspace, [{"repo": "example/project", "source_run_id": "linked-run"}])
        assert error.value.code == "invalid_curated_run"
    finally:
        if junction and linked_run.exists():
            linked_run.rmdir()
        elif linked_run.is_symlink():
            linked_run.unlink()
        assert resolved_target.is_dir()


def test_selected_run_directory_junction_is_rejected(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    run_dir = _make_v1_run(workspace)
    linked_run = run_dir.parent / "junction-run"
    qa_root = tmp_path.resolve(strict=True)
    resolved_target = run_dir.resolve(strict=True)
    resolved_parent = linked_run.parent.resolve(strict=True)
    resolved_target.relative_to(qa_root)
    resolved_parent.relative_to(qa_root)

    result = subprocess.run(
        f'mklink /J "{linked_run}" "{resolved_target}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        if linked_run.exists():
            linked_run.rmdir()
        pytest.skip(f"directory junction creation is unavailable (mklink exit {result.returncode})")

    try:
        assert linked_run.exists()
        assert linked_run.resolve(strict=True) == resolved_target
        with pytest.raises(CuratedBackupError) as error:
            build_curated_backup(workspace, [{"repo": "example/project", "source_run_id": "junction-run"}])
        assert error.value.code == "invalid_curated_run"
    finally:
        if linked_run.exists():
            linked_run.rmdir()
        assert resolved_target.is_dir()


def test_windows_path_conflicts_are_rejected_before_reading_sources(tmp_path: Path) -> None:
    for run_id in ("CON", "nul.json", "LPT9", "run."):
        with pytest.raises(CuratedBackupError) as error:
            build_curated_backup(tmp_path / "not-created", [{"repo": "acme/demo", "source_run_id": run_id}])
        assert error.value.code == "invalid_selection"
    with pytest.raises(CuratedBackupError) as error:
        build_curated_backup(tmp_path / "not-created", [
            {"repo": "acme/demo", "source_run_id": "Run"},
            {"repo": "acme/demo", "source_run_id": "run"},
        ])
    assert error.value.code == "duplicate_archive_path"
