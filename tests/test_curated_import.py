from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.application.curated_import import (
    CuratedImportError,
    CuratedImportService,
)
from project_health.application import AnalysisPaths
from project_health.api.control import ControlRuntime
from project_health.application.jobs import (
    JobStore,
    SerialJobRunner,
    preflight_analysis,
)
from project_health.cli import main
from project_health.local_app import LocalAppError, _create_local_application
from project_health.application import curated_import


def test_contributor_structure_is_optional_but_supported() -> None:
    """贡献扩展是可选第五类文件：非必需、被支持，且不改变必需契约。"""

    assert "contributor-structure.json" in curated_import._OPTIONAL_FILES
    assert "contributor-structure.json" in curated_import._SUPPORTED_FILES
    assert "contributor-structure.json" not in curated_import._REQUIRED_FILES
    # 归档与恢复按 3..5 的文件数区间判定，而不是固定的 {3, 4} 集合
    assert len(curated_import._REQUIRED_FILES) == 3
    assert len(curated_import._SUPPORTED_FILES) == 5


_ALLOWED_FILES = {
    "summary.json",
    "metrics.jsonl",
    "health.json",
    "health-calibrated.json",
    "activity-days.json",
}


def _make_curated_source(
    root: Path,
    *,
    run_ids: tuple[str, ...] = ("run-001",),
    calibrated: bool = True,
) -> Path:
    source_root = root / "source-curated"
    processed_root = root / "processed"
    for run_id in run_ids:
        processed = processed_root / "example__project" / run_id
        processed.mkdir(parents=True)
        manifest = {
            "schema_version": 1,
            "status": "success",
            "repo": "example/project",
            "source_run_id": run_id,
            "processed_at": "2026-10-02T00:00:00Z",
            "window": {
                "start": "2025-01-01T00:00:00Z",
                "end_exclusive": "2025-03-01T00:00:00Z",
            },
        }
        (processed / "manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        for name in (
            "commits.jsonl",
            "issues.jsonl",
            "pull_requests.jsonl",
            "contributors.jsonl",
            "releases.jsonl",
        ):
            (processed / name).write_text("", encoding="utf-8")
        commits = [
            {
                "schema_version": 1,
                "resource": "commit",
                "repo": "example/project",
                "source_run_id": run_id,
                "record_id": record_id,
                "event_time": event_time,
                "collected_at": "2026-10-02T00:00:00Z",
                "actor_login": "contributor",
                "sha": record_id,
                "raw": {"record_id": record_id},
            }
            for record_id, event_time in (
                ("commit-jan", "2025-01-15T00:00:00Z"),
                ("commit-feb", "2025-02-15T00:00:00Z"),
            )
        ]
        (processed / "commits.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in commits), encoding="utf-8"
        )
        curated_run = calculate_metrics(processed, output_root=source_root)
        calculate_health(curated_run)
        if calibrated:
            calculate_health(curated_run, model_name="calibrated-v1")
    return source_root


def _source_metadata() -> dict[str, object]:
    resources: dict[str, object] = {}
    for name, count in {
        "commits": 2,
        "issues": 0,
        "pull_requests": 0,
        "contributors": 0,
        "releases": 0,
    }.items():
        resources[name] = {
            "collection": {
                "status": "success",
                "page_count": 1,
                "fetched": count,
                "written": count,
                "skipped": 0,
            },
            "processing": {
                "status": "success",
                "input_records": count,
                "written": count,
                "invalid": 0,
                "duplicates": 0,
                "skipped": 0,
                "invalid_reasons": {},
            },
        }
    return {
        "schema_version": 1,
        "requested_window": {
            "start": "2025-01-01T00:00:00Z",
            "end_exclusive": "2025-03-01T00:00:00Z",
        },
        "resources": resources,
    }


def _create_junction(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        f'mklink /J "{link}" "{target}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert link.is_junction()


def _remove_junction(link: Path) -> None:
    if link.is_junction():
        link.rmdir()


def _tree_snapshot(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            result[relative + "/"] = "directory"
        elif path.is_file():
            result[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _minimal_frontend_dist(root: Path) -> Path:
    dist = root / "frontend-dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<html><head><meta name="project-health-session" content="placeholder">'
        '<meta name="project-health-commit-time-basis" content="1"></head></html>',
        encoding="utf-8",
    )
    return dist


def test_local_app_passes_configured_workspace_root_to_control_runtime(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "configured-workspace"
    application = _create_local_application(
        _minimal_frontend_dist(tmp_path),
        host="127.0.0.1",
        port=8765,
        project_root=workspace,
    )
    runtime = application.state.control_runtime

    assert runtime.workspace_root == workspace.resolve()
    assert runtime.runner.store.root == workspace / "data" / "runtime" / "jobs"


def _wait_for(path: Path, process: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if path.exists():
            return
        if process.poll() is not None:
            raise AssertionError(f"child exited early: {process.returncode}")
        time.sleep(0.01)
    raise AssertionError("child did not reach its synchronization point")


def _child_env() -> dict[str, str]:
    env = os.environ.copy()
    source = str(Path(__file__).resolve().parents[1] / "src")
    env["PYTHONPATH"] = source + os.pathsep + env.get("PYTHONPATH", "")
    return env


def test_preview_commit_copies_only_curated_allowlist_and_is_idempotent(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    run = source / "example__project" / "run-001"
    (run / "private-token.json").write_text(
        '{"token":"must-not-be-copied"}', encoding="utf-8"
    )
    (source / ".env").write_text("GITHUB_TOKEN=must-not-be-copied\n", encoding="utf-8")
    workspace = tmp_path / "target-workspace"
    service = CuratedImportService(workspace)

    preview = service.preview(source)
    serialized_preview = json.dumps(preview)
    assert preview["status"] == "ready"
    assert preview["can_import"] is True
    assert preview["summary"]["run_count"] == 1
    assert preview["items"][0]["models"] == ["baseline-v1", "calibrated-v1"]
    assert preview["items"][0]["period_start"] == "2025-01"
    assert preview["items"][0]["period_end"] == "2025-02"
    assert "private-token.json" not in serialized_preview
    assert "must-not-be-copied" not in serialized_preview
    assert str(source) not in serialized_preview
    assert not (workspace / "data").exists()

    imported = service.commit(preview["preview_id"])
    destination = workspace / "data" / "curated" / "example__project" / "run-001"
    assert imported["status"] == "imported"
    assert imported["summary"]["imported_run_count"] == 1
    assert {path.name for path in destination.iterdir()} == _ALLOWED_FILES
    manifest_path = workspace / "data" / "runtime" / "curated-imports.json"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    manifest = json.loads(manifest_text)
    assert "must-not-be-copied" not in manifest_text
    assert str(source) not in manifest_text
    assert manifest["imports"][0]["files"]
    assert all(
        not Path(item["source_relative_path"]).is_absolute()
        for item in manifest["imports"][0]["files"]
    )

    unchanged = service.preview(source)
    assert unchanged["can_import"] is True
    assert unchanged["summary"]["unchanged_count"] == 1
    second_commit = service.commit(unchanged["preview_id"])
    assert second_commit["status"] == "unchanged"
    assert second_commit["summary"]["imported_run_count"] == 0


def test_optional_calibrated_model_is_reported_without_blocking_import(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path, calibrated=False)
    preview = CuratedImportService(tmp_path / "workspace").preview(source)

    assert preview["can_import"] is True
    assert preview["items"][0]["models"] == ["baseline-v1"]
    assert preview["items"][0]["missing_files"] == ["health-calibrated.json"]


def test_source_v1_metadata_is_imported_while_legacy_summary_remains_valid(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    run = source / "example__project" / "run-001"
    summary_path = run / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    evidence = _source_metadata()
    # This fixture represents historical metadata predating the extension.
    (run / "activity-days.json").unlink()
    summary["source"] = evidence
    summary_path.write_text(json.dumps(summary), encoding="utf-8")

    workspace = tmp_path / "target-workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    assert preview["can_import"] is True
    imported = service.commit(preview["preview_id"])

    destination = workspace / "data" / "curated" / "example__project" / "run-001"
    stored = json.loads((destination / "summary.json").read_text(encoding="utf-8"))
    assert imported["status"] == "imported"
    assert stored["source"] == evidence


@pytest.mark.parametrize(
    "damage", ("unknown_source_field", "bad_page_count", "unknown_invalid_reason")
)
def test_invalid_source_v1_metadata_blocks_curated_import(
    tmp_path: Path,
    damage: str,
) -> None:
    source = _make_curated_source(tmp_path)
    summary_path = source / "example__project" / "run-001" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    evidence = _source_metadata()
    if damage == "unknown_source_field":
        evidence["token"] = "must-not-escape"
    elif damage == "bad_page_count":
        evidence["resources"]["commits"]["collection"]["page_count"] = 0
    else:
        evidence["resources"]["commits"]["processing"]["invalid_reasons"] = {
            "private_text": 1
        }
    summary["source"] = evidence
    summary_path.write_text(json.dumps(summary), encoding="utf-8")

    preview = CuratedImportService(tmp_path / "workspace").preview(source)

    assert preview["can_import"] is False
    assert preview["items"][0]["state"] == "invalid"
    assert "must-not-escape" not in json.dumps(preview)


def test_unknown_curated_fields_block_import_without_echoing_sensitive_values(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    summary_path = source / "example__project" / "run-001" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["token"] = "credential-value-must-not-escape"
    summary_path.write_text(json.dumps(summary), encoding="utf-8")

    preview = CuratedImportService(tmp_path / "workspace").preview(source)

    assert preview["status"] == "blocked"
    assert preview["can_import"] is False
    assert preview["items"][0]["state"] == "invalid"
    assert "credential-value-must-not-escape" not in json.dumps(preview)
    assert not (tmp_path / "workspace" / "data").exists()


def test_conflicting_identity_blocks_the_entire_batch_without_overwrite(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    destination = workspace / "data" / "curated" / "example__project" / "run-001"
    destination.mkdir(parents=True)
    (destination / "summary.json").write_text('{"different":true}', encoding="utf-8")

    service = CuratedImportService(workspace)
    preview = service.preview(source)

    assert preview["status"] == "blocked"
    assert preview["can_import"] is False
    assert preview["summary"]["conflict_count"] == 1
    assert preview["items"][0]["state"] == "conflict"
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])
    assert error.value.code == "identity_conflict"
    assert (destination / "summary.json").read_text(encoding="utf-8") == '{"different":true}'


def test_source_change_after_preview_is_rejected_before_publication(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    health = source / "example__project" / "run-001" / "health.json"
    health.write_text(health.read_text(encoding="utf-8") + " ", encoding="utf-8")

    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "source_changed"
    assert not (workspace / "data" / "curated" / "example__project" / "run-001").exists()
    assert not (workspace / "data" / "runtime" / "curated-imports.json").exists()


def test_source_change_during_copy_rolls_back_staging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import project_health.application.curated_import as curated_import_module

    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    health = source / "example__project" / "run-001" / "health.json"
    original_reader = curated_import_module._read_source_file
    changed = False

    def mutate_source_after_first_staged_file(
        path: Path,
    ) -> tuple[bytes, tuple[int, int, int, int]]:
        nonlocal changed
        result = original_reader(path)
        if path.name == "summary.json" and not changed:
            changed = True
            health.write_text(
                health.read_text(encoding="utf-8") + " ", encoding="utf-8"
            )
        return result

    monkeypatch.setattr(
        curated_import_module, "_read_source_file", mutate_source_after_first_staged_file
    )
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "source_changed"
    assert changed
    assert not (workspace / "data" / "curated" / "example__project" / "run-001").exists()
    assert not list((workspace / "data" / "curated").parent.glob(".curated-import-*.tmp"))
    assert not (workspace / "data" / "runtime" / "curated-import-recovery.json").exists()


def test_target_added_after_preview_is_not_overwritten(tmp_path: Path) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    destination = workspace / "data" / "curated" / "example__project" / "run-001"
    destination.mkdir(parents=True)
    (destination / "marker.txt").write_text("keep", encoding="utf-8")

    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "target_changed"
    assert (destination / "marker.txt").read_text(encoding="utf-8") == "keep"
    assert not (workspace / "data" / "runtime" / "curated-imports.json").exists()


@pytest.mark.parametrize(
    "damage",
    [
        "malformed_metrics",
        "missing_metrics",
        "month_mismatch",
        "model_mismatch",
        "overflow_overall_score",
        "overflow_latest_score",
    ],
)
def test_malformed_or_mismatched_curated_contracts_block_whole_batch(
    tmp_path: Path,
    damage: str,
) -> None:
    source = _make_curated_source(tmp_path)
    run = source / "example__project" / "run-001"
    if damage == "malformed_metrics":
        (run / "metrics.jsonl").write_text("{broken\n", encoding="utf-8")
    elif damage == "missing_metrics":
        (run / "metrics.jsonl").unlink()
    elif damage == "month_mismatch":
        metrics = json.loads(
            (run / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[0]
        )
        metrics["period"] = "2025-03"
        metrics["period_start"] = "2025-03-01T00:00:00Z"
        metrics["period_end"] = "2025-04-01T00:00:00Z"
        (run / "metrics.jsonl").write_text(
            json.dumps(metrics) + "\n", encoding="utf-8"
        )
    elif damage == "model_mismatch":
        health_path = run / "health.json"
        health = json.loads(health_path.read_text(encoding="utf-8"))
        health["model"]["name"] = "calibrated-v1"
        health_path.write_text(json.dumps(health), encoding="utf-8")
    else:
        health_path = run / "health.json"
        health = json.loads(health_path.read_text(encoding="utf-8"))
        field = "overall_score" if damage == "overflow_overall_score" else "latest_score"
        health[field] = 10**400
        health_path.write_text(json.dumps(health), encoding="utf-8")

    preview = CuratedImportService(tmp_path / "workspace").preview(source)

    assert preview["status"] == "blocked"
    assert preview["can_import"] is False
    assert preview["items"][0]["state"] == "invalid"
    assert not (tmp_path / "workspace" / "data").exists()


def test_empty_source_is_an_explicit_non_importable_preview(tmp_path: Path) -> None:
    source = tmp_path / "empty-source"
    source.mkdir()

    preview = CuratedImportService(tmp_path / "workspace").preview(source)

    assert preview["status"] == "empty"
    assert preview["can_import"] is False
    assert preview["summary"]["run_count"] == 0
    assert preview["errors"][0]["code"] == "no_runs"
    assert not (tmp_path / "workspace" / "data").exists()


def test_cancel_during_publication_rolls_back_the_whole_batch(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path, run_ids=("run-001", "run-002"))
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    checks = 0

    def cancel_before_second_publication() -> bool:
        nonlocal checks
        checks += 1
        return checks == 6

    with pytest.raises(CuratedImportError) as error:
        service.commit(
            preview["preview_id"],
            cancel_check=cancel_before_second_publication,
        )

    assert error.value.code == "cancelled"
    curated_root = workspace / "data" / "curated"
    assert not any(curated_root.glob("*/*"))
    assert not (workspace / "data" / "runtime" / "curated-imports.json").exists()
    assert not list(curated_root.parent.glob(".curated-import-*.tmp"))


def test_stage_directory_creation_failure_does_not_create_false_recovery_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    original_mkdir = Path.mkdir

    def fail_stage_directory(path: Path, *args: object, **kwargs: object) -> None:
        if path.name.startswith(".curated-import-"):
            raise OSError("isolated stage failure")
        original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_stage_directory)
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "import_failed"
    assert not (workspace / "data" / "runtime" / "curated-import-recovery.json").exists()


def test_manifest_failure_after_publication_removes_all_new_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _make_curated_source(tmp_path, run_ids=("run-001", "run-002"))
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)

    def fail_manifest(*_args: object, **_kwargs: object) -> None:
        raise OSError("isolated manifest failure")

    monkeypatch.setattr(service, "_write_manifest", fail_manifest)
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "import_failed"
    curated_root = workspace / "data" / "curated"
    assert not any(curated_root.glob("*/*"))
    assert not (workspace / "data" / "runtime" / "curated-imports.json").exists()
    assert not (workspace / "data" / "runtime" / "curated-import-recovery.json").exists()


def test_rollback_cleanup_failure_is_reported_and_marks_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import project_health.application.curated_import as curated_import_module

    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    destination = workspace / "data" / "curated" / "example__project" / "run-001"
    original_rmtree = curated_import_module.shutil.rmtree

    def fail_published_run_cleanup(path: Path, *args: object, **kwargs: object) -> None:
        if Path(path) == destination:
            raise OSError("isolated rollback failure")
        original_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(curated_import_module.shutil, "rmtree", fail_published_run_cleanup)
    monkeypatch.setattr(
        service,
        "_write_manifest",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("manifest failed")),
    )
    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])

    assert error.value.code == "rollback_incomplete"
    marker = workspace / "data" / "runtime" / "curated-import-recovery.json"
    assert marker.is_file()
    marker_payload = json.loads(marker.read_text(encoding="utf-8"))
    assert marker_payload["code"] == "rollback_incomplete"
    assert marker_payload["remaining_relative_paths"] == ["example__project/run-001"]
    assert destination.is_dir()


def test_workspace_operation_lock_blocks_cross_process_enqueue_and_claim(
    tmp_path: Path,
) -> None:
    root = tmp_path / "data" / "runtime" / "jobs"
    store = JobStore(root)
    plan = preflight_analysis("example/project", "2025-01-01", "2025-01-31")
    queued = store.create(plan)
    started = tmp_path / "claim-started"
    done = tmp_path / "claim-done"
    script = """
import sys
from pathlib import Path
from project_health.application.jobs import JobStore
root, started, done = map(Path, sys.argv[1:4])
started.write_text('ready', encoding='utf-8')
record = JobStore(root).claim_next()
done.write_text(record.job_id if record else 'none', encoding='utf-8')
"""
    lock = store.workspace_operation_lock()
    try:
        lock.acquire()
        process = subprocess.Popen(
            [sys.executable, "-c", script, str(root), str(started), str(done)],
            cwd=Path(__file__).resolve().parents[1],
            env=_child_env(),
            text=True,
        )
        _wait_for(started, process)
        time.sleep(0.15)
        assert not done.exists()
    finally:
        lock.release()

    assert process.wait(timeout=10) == 0
    assert done.read_text(encoding="utf-8") == queued.job_id
    assert store.get(queued.job_id).status == "running"


def test_import_lock_blocks_real_cross_process_enqueue_until_commit_finishes(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    job_root = workspace / "data" / "runtime" / "jobs"
    started = tmp_path / "enqueue-started"
    done = tmp_path / "enqueue-done"
    script = """
import sys
from pathlib import Path
from project_health.application.jobs import JobStore, preflight_analysis
root, started, done = map(Path, sys.argv[1:4])
started.write_text('ready', encoding='utf-8')
record = JobStore(root).create(preflight_analysis('example/project', '2025-01-01', '2025-01-31'))
done.write_text(record.job_id, encoding='utf-8')
"""
    process: subprocess.Popen[str] | None = None
    waited = False

    def start_child_while_import_owns_lock() -> bool:
        nonlocal process, waited
        if process is None:
            process = subprocess.Popen(
                [sys.executable, "-c", script, str(job_root), str(started), str(done)],
                cwd=Path(__file__).resolve().parents[1],
                env=_child_env(),
                text=True,
            )
            _wait_for(started, process)
            time.sleep(0.15)
            assert not done.exists()
            waited = True
        return False

    imported = service.commit(
        preview["preview_id"],
        cancel_check=start_child_while_import_owns_lock,
    )
    assert imported["status"] == "imported"
    assert waited
    assert process is not None and process.wait(timeout=10) == 0
    assert done.exists()
    assert JobStore(job_root).list()[0].status == "queued"


def test_runtime_serializes_import_and_workspace_activation_without_deadlock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import threading

    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    store = JobStore(workspace / "data" / "runtime" / "jobs")

    class IdleRunner:
        def __init__(self) -> None:
            self.store = store
            self.paths = AnalysisPaths(
                raw_root=workspace / "data" / "raw",
                processed_root=workspace / "data" / "processed",
                curated_root=workspace / "data" / "curated",
                reports_root=workspace / "data" / "reports" / "batch_pipeline",
            )
            self.running = False

        @property
        def is_running(self) -> bool:
            return self.running

        def start(self) -> None:
            self.running = True

        def stop(self, *, wait: bool = True, timeout: float | None = None) -> None:
            del wait, timeout
            self.running = False

    runtime = ControlRuntime(
        runner=IdleRunner(),  # type: ignore[arg-type]
        session_token="test-session-token-0123456789abcdef",
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({"http://127.0.0.1:8765"}),
    )
    service = runtime._curated_import_service()
    preview = service.preview(source)
    selected_workspace = tmp_path / "next-workspace"
    selected_workspace.mkdir()
    selection_id = runtime.register_workspace_selection(selected_workspace, "window-1")
    real_commit = service.commit
    commit_entered = threading.Event()
    release_commit = threading.Event()
    activation_finished = threading.Event()
    outcomes: list[object] = []

    def wait_inside_commit(preview_id: str, **kwargs: object) -> dict[str, object]:
        commit_entered.set()
        if not release_commit.wait(5):
            raise TimeoutError("test did not release the importer")
        return real_commit(preview_id, **kwargs)  # type: ignore[arg-type,return-value]

    monkeypatch.setattr(service, "commit", wait_inside_commit)

    def import_batch() -> None:
        try:
            outcomes.append(runtime.commit_curated_import(preview["preview_id"]))
        except BaseException as exc:
            outcomes.append(exc)

    def activate_workspace() -> None:
        try:
            outcomes.append(runtime.activate_workspace_if_idle(selection_id, "window-1"))
        except BaseException as exc:
            outcomes.append(exc)
        finally:
            activation_finished.set()

    importer = threading.Thread(target=import_batch, daemon=True)
    importer.start()
    assert commit_entered.wait(5)
    activation = threading.Thread(target=activate_workspace, daemon=True)
    activation.start()
    time.sleep(0.1)
    assert not activation_finished.is_set()
    release_commit.set()
    importer.join(timeout=5)
    activation.join(timeout=5)
    runtime.stop()

    assert not importer.is_alive()
    assert not activation.is_alive()
    assert len(outcomes) == 2
    assert not any(isinstance(value, BaseException) for value in outcomes)
    assert any(isinstance(value, dict) and value.get("status") == "imported" for value in outcomes)
    assert selected_workspace in outcomes


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
@pytest.mark.parametrize("linked_child", ["data", "data/curated"])
def test_local_app_rejects_workspace_junction_before_job_store_initialization(
    tmp_path: Path,
    linked_child: str,
) -> None:
    workspace = tmp_path / "workspace"
    external = tmp_path / "outside-workspace"
    external.mkdir()
    (external / "sentinel.txt").write_text("unchanged", encoding="utf-8")
    link = workspace.joinpath(*linked_child.split("/"))
    _create_junction(link, external)
    before = _tree_snapshot(external)
    frontend_dist = _minimal_frontend_dist(tmp_path)

    try:
        with pytest.raises(LocalAppError) as error:
            _create_local_application(
                frontend_dist,
                host="127.0.0.1",
                port=8765,
                project_root=workspace,
            )
        assert error.value.code == "runtime_init_failed"
        assert _tree_snapshot(external) == before
        if linked_child == "data":
            assert not (external / "runtime").exists()
        else:
            assert not (workspace / "data" / "runtime").exists()
    finally:
        _remove_junction(link)


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
@pytest.mark.parametrize("linked_child", ["data", "data/curated"])
def test_preview_rejects_workspace_junction_without_changing_source_or_target(
    tmp_path: Path,
    linked_child: str,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    external = tmp_path / "outside-workspace"
    external.mkdir()
    (external / "sentinel.txt").write_text("unchanged", encoding="utf-8")
    link = workspace.joinpath(*linked_child.split("/"))
    _create_junction(link, external)
    source_before = _tree_snapshot(source)
    external_before = _tree_snapshot(external)

    try:
        with pytest.raises(CuratedImportError) as error:
            CuratedImportService(workspace).preview(source)
        assert error.value.code == "target_changed"
        assert _tree_snapshot(source) == source_before
        assert _tree_snapshot(external) == external_before
    finally:
        _remove_junction(link)


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
@pytest.mark.parametrize(
    "linked_child",
    [
        "data",
        "data/curated",
        "data/runtime",
        "data/runtime/jobs",
        "data/runtime/.workspace-operation.lock",
        "data/runtime/jobs/.state.lock",
    ],
)
def test_commit_rejects_replaced_workspace_junction_before_external_writes(
    tmp_path: Path,
    linked_child: str,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    external = tmp_path / "outside-workspace"
    external.mkdir()
    (external / "sentinel.txt").write_text("unchanged", encoding="utf-8")
    link = workspace.joinpath(*linked_child.split("/"))
    _create_junction(link, external)
    source_before = _tree_snapshot(source)
    external_before = _tree_snapshot(external)

    try:
        with pytest.raises(CuratedImportError) as error:
            service.commit(preview["preview_id"])
        assert error.value.code == "target_changed"
        assert _tree_snapshot(source) == source_before
        assert _tree_snapshot(external) == external_before
    finally:
        _remove_junction(link)


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_runtime_junction_added_after_preview_is_rejected_before_external_writes(
    tmp_path: Path,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    (workspace / "data").mkdir(parents=True)
    external = tmp_path / "outside-workspace"
    external.mkdir()
    junction = workspace / "data" / "runtime"
    result = subprocess.run(
        f'mklink /J "{junction}" "{external}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        pytest.skip("Windows could not create an isolated junction in the temp directory")

    with pytest.raises(CuratedImportError) as error:
        service.commit(preview["preview_id"])
    assert error.value.code == "target_changed"
    service._write_recovery_marker(["curated/run-001"])
    assert list(external.iterdir()) == []


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_commit_maps_lock_acquire_junction_change_to_target_changed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _make_curated_source(tmp_path)
    workspace = tmp_path / "workspace"
    service = CuratedImportService(workspace)
    preview = service.preview(source)
    external = tmp_path / "outside-runtime"
    external.mkdir()
    (external / "sentinel.txt").write_text("unchanged", encoding="utf-8")

    runtime = workspace / "data" / "runtime"
    saved_runtime = tmp_path / "runtime-before-link"
    source_before = _tree_snapshot(source)
    external_before = _tree_snapshot(external)
    target_before_lock: dict[str, str] | None = None
    injected = False

    original_operation_lock = JobStore.workspace_operation_lock

    def replace_runtime_after_store_init(
        store: JobStore,
        *,
        blocking: bool = True,
    ) -> object:
        nonlocal injected, target_before_lock
        operation_lock = original_operation_lock(store, blocking=blocking)
        target_before_lock = _tree_snapshot(workspace)
        runtime.rename(saved_runtime)
        try:
            _create_junction(runtime, external)
        except BaseException:
            if saved_runtime.exists() and not runtime.exists():
                saved_runtime.rename(runtime)
            raise
        injected = True
        return operation_lock

    monkeypatch.setattr(
        JobStore,
        "workspace_operation_lock",
        replace_runtime_after_store_init,
    )
    observed_error: Exception | None = None
    try:
        try:
            service.commit(preview["preview_id"])
        except Exception as exc:
            observed_error = exc
    finally:
        _remove_junction(runtime)
        if saved_runtime.exists():
            saved_runtime.rename(runtime)

    assert injected
    assert target_before_lock is not None
    assert _tree_snapshot(source) == source_before
    assert _tree_snapshot(external) == external_before
    assert _tree_snapshot(workspace) == target_before_lock
    assert isinstance(observed_error, CuratedImportError), (
        type(observed_error).__name__ if observed_error is not None else None
    )
    assert observed_error.code == "target_changed"
    assert observed_error.status_code == 409


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_source_repository_junction_is_skipped_without_reading_outside_tree(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source-curated"
    source.mkdir()
    outside = _make_curated_source(tmp_path / "outside") / "example__project"
    junction = source / "example__project"
    result = subprocess.run(
        f'mklink /J "{junction}" "{outside}"',
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        pytest.skip("Windows could not create an isolated junction in the temp directory")

    preview = CuratedImportService(tmp_path / "workspace").preview(source)

    assert preview["status"] == "empty"
    assert preview["can_import"] is False
    assert any(error["code"] == "unsafe_entry" for error in preview["errors"])


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows directory junction")
def test_workspace_activation_rejects_replaced_jobs_junction_before_lock_write(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    paths = AnalysisPaths(
        raw_root=workspace / "data" / "raw",
        processed_root=workspace / "data" / "processed",
        curated_root=workspace / "data" / "curated",
        reports_root=workspace / "data" / "reports" / "batch_pipeline",
    )
    job_root = workspace / "data" / "runtime" / "jobs"
    store = JobStore(job_root)
    runtime = ControlRuntime(
        runner=SerialJobRunner(store, paths=paths),
        session_token="test-session-token-0123456789abcdef",
        allowed_hosts=frozenset({"127.0.0.1:8765"}),
        allowed_origins=frozenset({"http://127.0.0.1:8765"}),
        workspace_root=workspace,
    )
    selected_workspace = tmp_path / "next-workspace"
    selected_workspace.mkdir()
    selection_id = runtime.register_workspace_selection(selected_workspace, "window-1")
    shutil.rmtree(job_root)
    external = tmp_path / "outside-workspace"
    external.mkdir()
    (external / "sentinel.txt").write_text("unchanged", encoding="utf-8")
    _create_junction(job_root, external)
    external_before = _tree_snapshot(external)

    try:
        with pytest.raises(CuratedImportError) as error:
            runtime.activate_workspace_if_idle(selection_id, "window-1")
        assert error.value.code == "target_changed"
        assert runtime._stopping is False
        assert selection_id in runtime._workspace_selections
        assert not (workspace / "data" / "runtime" / ".workspace-operation.lock").exists()
        assert _tree_snapshot(external) == external_before
    finally:
        _remove_junction(job_root)


def test_cli_import_requires_target_root_and_does_not_load_cwd_dotenv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = _make_curated_source(tmp_path)
    target = tmp_path / "target-workspace"
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    (cwd / ".env").write_text("API_DATA_BACKEND=mysql\n", encoding="utf-8")
    monkeypatch.chdir(cwd)
    monkeypatch.delenv("API_DATA_BACKEND", raising=False)
    monkeypatch.setattr(
        "project_health.cli.load_dotenv",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("curated import must not load .env")
        ),
    )

    with pytest.raises(SystemExit) as missing_root:
        main(["curated-import", "--source", str(source)])
    assert missing_root.value.code == 2
    code = main(
        [
            "curated-import",
            "--source",
            str(source),
            "--project-root",
            str(target),
            "--confirm",
        ]
    )

    output = capsys.readouterr().out
    assert code == 0
    assert "Curated import complete" in output
    assert (target / "data" / "curated" / "example__project" / "run-001").is_dir()


def test_mysql_status_explains_import_visibility_without_opening_database() -> None:
    service = CuratedImportService(Path("C:/workspace"), query_backend=lambda: "mysql")

    status = service.workspace_status(
        [{"period_count": 2, "period_start": "2025-01-01T00:00:00Z", "period_end": "2025-03-01T00:00:00Z"}]
    )

    assert status["query"] == {
        "backend": "mysql",
        "source_label": "MySQL",
        "imports_visible": False,
        "message": "本地文件导入不会写入 MySQL",
    }
    assert status["runs"]["start_month"] == "2025-01"
    assert status["runs"]["end_month"] == "2025-02"
    assert status["runs"]["monthly_rows"] == 2
