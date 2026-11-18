import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from project_health.analytics import metrics
from project_health.analytics.active_development_days import validate_active_days
from test_metrics import add_complete_source_evidence, make_processed_run, record


def test_same_stream_utc_days_and_binding(tmp_path):
    commits = [
        record("commit", "1", "2026-02-02T01:00:00+02:00", sha="1"),
        record("commit", "2", "2026-02-01T23:30:00Z", sha="2"),
        record("commit", "3", "2026-02-02T00:00:00Z", sha="3"),
        record("commit", "4", "2026-04-01T00:00:00Z", sha="4"),
    ]
    source, original = make_processed_run(tmp_path, {"commits": commits},
        window=("2026-02-01T00:00:00Z", "2026-04-15T00:00:00Z"))
    add_complete_source_evidence(source)
    output = metrics.calculate_metrics(source, tmp_path / "curated")
    raw_summary = (output / "summary.json").read_bytes()
    raw_metrics = (output / "metrics.jsonl").read_bytes()
    summary = json.loads(raw_summary)
    rows = [json.loads(line) for line in raw_metrics.splitlines()]
    extension = validate_active_days((output / "activity-days.json").read_bytes(), raw_summary, raw_metrics, summary, rows)
    content_hash = extension.pop("content_sha256")
    canonical = json.dumps(extension, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    assert content_hash == hashlib.sha256(canonical).hexdigest()
    assert extension["processed_commits_sha256"] == hashlib.sha256(original["commits.jsonl"]).hexdigest()
    assert [(p["period"], p["active_days"]) for p in extension["periods"]] == [
        ("2026-02", 2), ("2026-03", 0), ("2026-04", None)]
    with pytest.raises(metrics.MetricsError):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert (output / "summary.json").read_bytes() == raw_summary


@pytest.mark.parametrize("failure_point", [
    "activity-days.json", "metrics.jsonl", "summary.json", "publish",
])
def test_failed_write_leaves_no_output_and_same_run_can_retry(tmp_path, monkeypatch, failure_point):
    source, _ = make_processed_run(tmp_path)
    output = tmp_path / "curated" / "example__project" / "run-001"
    original_json = metrics._write_json_atomic
    original_jsonl = metrics._write_jsonl_atomic

    def write_json(path, value):
        if path.name == failure_point:
            raise OSError("synthetic failure")
        return original_json(path, value)

    def write_jsonl(path, value):
        if path.name == failure_point:
            raise OSError("synthetic failure")
        return original_jsonl(path, value)

    def fail_publish(*args):
        raise OSError("synthetic failure")

    with monkeypatch.context() as patch:
        patch.setattr(metrics, "_write_json_atomic", write_json)
        patch.setattr(metrics, "_write_jsonl_atomic", write_jsonl)
        if failure_point == "publish":
            patch.setattr(metrics, "_publish_directory_without_replace", fail_publish)
        with pytest.raises(OSError, match="synthetic failure"):
            metrics.calculate_metrics(source, tmp_path / "curated")

    assert not output.exists()
    stages = list(output.parent.glob("!metrics-stage-*"))
    assert len(stages) == 1
    stage = stages[0]
    before = {p.relative_to(stage): p.read_bytes() for p in stage.rglob("*") if p.is_file()}
    assert metrics.calculate_metrics(source, tmp_path / "curated") == output
    assert stage.is_dir()
    assert {p.relative_to(stage): p.read_bytes() for p in stage.rglob("*") if p.is_file()} == before
    assert {p.name for p in output.iterdir()} == {"activity-days.json", "metrics.jsonl", "summary.json"}



def test_staging_name_collision_preserves_existing_directory(tmp_path, monkeypatch):
    source, _ = make_processed_run(tmp_path)
    curated = tmp_path / "curated"
    repository = curated / "example__project"
    occupied = repository / "!metrics-stage-abcdef12"
    occupied.mkdir(parents=True)
    sentinel = occupied / "sentinel"
    sentinel.write_bytes(b"preserve existing stage\x00")
    names = iter(["abcdef12", "12345678"])
    monkeypatch.setattr(metrics.secrets, "token_hex", lambda count: next(names))

    output = metrics.calculate_metrics(source, curated)

    assert output == repository / "run-001"
    assert {p.name for p in output.iterdir()} == {"activity-days.json", "metrics.jsonl", "summary.json"}
    assert list(occupied.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"preserve existing stage\x00"


@pytest.mark.parametrize("kind", ["empty", "nonempty", "symlink"])
def test_existing_destination_is_never_overwritten(tmp_path, kind):
    source, _ = make_processed_run(tmp_path)
    output = tmp_path / "curated" / "example__project" / "run-001"
    output.parent.mkdir(parents=True)
    if kind == "symlink":
        target = tmp_path / "existing"
        target.mkdir()
        (target / "sentinel").write_bytes(b"preserve")
        try:
            output.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314 or exc.errno in (1, 13):
                pytest.skip(f"directory symlink creation unavailable: {exc}")
            raise
    else:
        output.mkdir()
        if kind == "nonempty":
            (output / "sentinel").write_bytes(b"preserve")
    with pytest.raises(metrics.MetricsError):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert output.is_symlink() if kind == "symlink" else output.is_dir()
    assert {p.name for p in output.iterdir()} == (set() if kind == "empty" else {"sentinel"})
    if kind != "empty":
        assert (output / "sentinel").read_bytes() == b"preserve"


def _child_environment():
    env = os.environ.copy()
    source_root = str(Path(metrics.__file__).resolve().parents[2])
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [source_root, env.get("PYTHONPATH", "")]))
    return env


def test_interrupted_process_leaves_only_staging_and_retry_preserves_it(tmp_path):
    source, _ = make_processed_run(tmp_path)
    curated = tmp_path / "curated"
    script = """
import os, sys
from pathlib import Path
from project_health.analytics import metrics
def abort(*args):
    os._exit(73)
metrics._write_jsonl_atomic = abort
metrics.calculate_metrics(Path(sys.argv[1]), Path(sys.argv[2]))
"""
    result = subprocess.run([sys.executable, "-c", script, str(source), str(curated)],
                            cwd=tmp_path, env=_child_environment(), timeout=30)
    assert result.returncode == 73
    output = curated / "example__project" / "run-001"
    assert not output.exists()
    stages = list(output.parent.glob("!metrics-stage-*"))
    assert len(stages) == 1
    before = {p.relative_to(stages[0]): p.read_bytes() for p in stages[0].rglob("*") if p.is_file()}
    assert before
    assert metrics.calculate_metrics(source, curated) == output
    assert stages[0].is_dir()
    assert {p.relative_to(stages[0]): p.read_bytes() for p in stages[0].rglob("*") if p.is_file()} == before
    assert {p.name for p in output.iterdir()} == {"activity-days.json", "metrics.jsonl", "summary.json"}


def test_complete_staging_directory_is_ignored_by_result_scanners(tmp_path, monkeypatch):
    from project_health.api import curated as curated_api, data_access, platform_curated
    from project_health.application.curated_import import CuratedImportService
    from project_health.storage.importer import _run_directories
    from test_curated_backup import _make_v2_run

    source, _ = make_processed_run(tmp_path)
    root = tmp_path / "data" / "curated"
    output = metrics.calculate_metrics(source, root)
    platform_output, _ = _make_v2_run(tmp_path, platform="gitee",
                                      instance_url="https://gitee.com", remote_id=123)
    monkeypatch.setattr(curated_api, "_curated_root", lambda: root)
    service = CuratedImportService(tmp_path / "workspace")
    errors = []
    baseline = service._scan_source(root, errors)
    assert len(baseline) == 2
    baseline_errors = errors.copy()
    listed = curated_api.list_runs()
    assert len(listed) == 1
    monkeypatch.setattr(data_access, "get_backend", lambda: "files")
    platform_listed = platform_curated.list_platform_runs()
    assert len(platform_listed) == 1
    before = list(_run_directories(root))
    shutil.copytree(output, output.parent / "!metrics-stage-abc12345")
    shutil.copytree(platform_output, platform_output.parent / "!metrics-stage-abc12345")
    assert platform_curated.list_platform_runs() == platform_listed
    errors = []
    scanned = service._scan_source(root, errors)
    assert errors == baseline_errors
    assert [item.public for item in scanned] == [item.public for item in baseline]
    assert curated_api.list_runs() == listed
    assert list(_run_directories(root)) == before


def test_old_staging_like_run_remains_visible(tmp_path, monkeypatch):
    from project_health.api import curated as curated_api
    from project_health.storage.importer import _read_run, _run_directories
    from test_curated_backup import _make_v1_run

    old_run = _make_v1_run(tmp_path, run_id="..metrics-stage-abc12345")
    root = tmp_path / "data" / "curated"
    monkeypatch.setattr(curated_api, "_curated_root", lambda: root)
    assert [item["source_run_id"] for item in curated_api.list_runs()] == [old_run.name]
    runs = list(_run_directories(root))
    assert runs == [(old_run, old_run.parent)]
    assert _read_run(*runs[0]) is not None


@pytest.mark.skipif(os.name == "nt", reason="POSIX directory permissions")
def test_published_directory_permissions_match_default_mkdir(tmp_path):
    import stat

    source, _ = make_processed_run(tmp_path)
    output = metrics.calculate_metrics(source, tmp_path / "curated")
    control = output.parent / "permissions-control"
    control.mkdir()
    assert stat.S_IMODE(output.stat().st_mode) == stat.S_IMODE(control.stat().st_mode)


def test_staging_and_destination_share_repository_device(tmp_path, monkeypatch):
    source, _ = make_processed_run(tmp_path)
    curated = tmp_path / "curated"
    original_publish = metrics._publish_directory_without_replace
    seen = []

    def publish(stage, destination):
        # Model the curated root as a different device from the repository.
        def device(path):
            return "repository-device" if path.parent == destination.parent else "root-device"
        assert device(stage) == device(destination)
        assert stage.parent == destination.parent
        assert stage.name.startswith("!metrics-stage-")
        assert len(stage.name.removeprefix("!metrics-stage-")) == 8
        seen.append(stage)
        return original_publish(stage, destination)

    monkeypatch.setattr(metrics, "_publish_directory_without_replace", publish)
    metrics.calculate_metrics(source, curated)
    assert len(seen) == 1


@pytest.mark.skipif(os.name != "nt", reason="Windows directory rename semantics")
def test_windows_empty_destination_created_during_publish_is_preserved(tmp_path, monkeypatch):
    source, _ = make_processed_run(tmp_path)
    curated = tmp_path / "curated"
    original_publish = metrics._publish_directory_without_replace
    created = []

    def competing_publish(stage, destination):
        destination.mkdir()
        created.append(destination.stat().st_ino)
        return original_publish(stage, destination)

    monkeypatch.setattr(metrics, "_publish_directory_without_replace", competing_publish)
    with pytest.raises(metrics.MetricsError, match="already exists"):
        metrics.calculate_metrics(source, curated)
    destination = curated / "example__project" / "run-001"
    assert destination.is_dir()
    assert destination.stat().st_ino == created[0]
    assert list(destination.iterdir()) == []


def test_concurrent_processes_publish_exactly_once(tmp_path):
    source, _ = make_processed_run(tmp_path)
    curated = tmp_path / "curated"
    script = """
import sys, time
from pathlib import Path
from project_health.analytics import metrics
source, curated, ready, go = map(Path, sys.argv[1:])
original = metrics._write_jsonl_atomic
def rendezvous(*args):
    ready.touch()
    deadline = time.monotonic() + 20
    while not go.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("waiting for competing producer")
        time.sleep(0.01)
    return original(*args)
metrics._write_jsonl_atomic = rendezvous
try:
    metrics.calculate_metrics(source, curated)
except metrics.MetricsError:
    sys.exit(2)
"""
    go = tmp_path / "go"
    ready = [tmp_path / f"ready-{i}" for i in range(2)]
    children = [subprocess.Popen([sys.executable, "-c", script, str(source), str(curated), str(marker), str(go)],
                                 cwd=tmp_path, env=_child_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                for marker in ready]
    try:
        deadline = time.monotonic() + 25
        while not all(marker.exists() for marker in ready) and time.monotonic() < deadline:
            if any(child.poll() is not None for child in children):
                break
            time.sleep(0.01)
        assert all(marker.exists() for marker in ready), "both producers must reach staging before release"
        go.touch()
        results = [child.communicate(timeout=30) for child in children]
        assert sorted(child.returncode for child in children) == [0, 2], results
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()
    output = curated / "example__project" / "run-001"
    assert {p.name for p in output.iterdir()} == {"activity-days.json", "metrics.jsonl", "summary.json"}
    raw_summary = (output / "summary.json").read_bytes()
    raw_metrics = (output / "metrics.jsonl").read_bytes()
    validate_active_days((output / "activity-days.json").read_bytes(), raw_summary, raw_metrics,
                         json.loads(raw_summary), [json.loads(line) for line in raw_metrics.splitlines()])


def test_missing_source_evidence_is_unknown(tmp_path):
    commits = [record("commit", "1", "2026-02-01T00:00:00Z", sha="1")]
    source, _ = make_processed_run(tmp_path, {"commits": commits})
    output = metrics.calculate_metrics(source, tmp_path / "curated")
    period = json.loads((output / "activity-days.json").read_bytes())["periods"][0]
    assert period["active_days"] is None
    assert period["reason"] == "source_metadata_unavailable"


@pytest.mark.parametrize("filename", ["manifest.json", "commits.jsonl"])
@pytest.mark.parametrize("change", ["modify", "replace"])
def test_input_change_while_reading_prevents_publication(tmp_path, monkeypatch, filename, change):
    source, _ = make_processed_run(tmp_path, {"commits": [
        record("commit", "1", "2026-02-01T00:00:00Z", sha="1")
    ]})
    original_check = metrics._check_finished_file
    original_open = Path.open

    if change == "replace":
        old_bytes = (source / filename).read_bytes()
        def replace_before_open(path, *args, **kwargs):
            if path == source / filename:
                replacement = path.with_suffix(".replacement")
                replacement.write_bytes(old_bytes + b" ")
                replacement.replace(path)
            return original_open(path, *args, **kwargs)
        monkeypatch.setattr(Path, "open", replace_before_open)

    def change_before_final_check(path, handle, initial):
        if path.name == filename:
            if change == "modify":
                with path.open("ab") as writer:
                    writer.write(b" ")
        return original_check(path, handle, initial)

    monkeypatch.setattr(metrics, "_check_finished_file", change_before_final_check)
    with pytest.raises(metrics.MetricsError, match="changed while (reading|opening)"):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert not (tmp_path / "curated" / "example__project" / "run-001" / "summary.json").exists()


@pytest.mark.parametrize("filename", ["manifest.json", "commits.jsonl"])
def test_earlier_input_changed_before_publication_is_rejected(tmp_path, monkeypatch, filename):
    source, _ = make_processed_run(tmp_path)
    original_check = metrics._check_finished_file

    def change_earlier_input(path, handle, initial):
        original_check(path, handle, initial)
        if path.name == "releases.jsonl":
            with (source / filename).open("ab") as writer:
                writer.write(b" ")

    monkeypatch.setattr(metrics, "_check_finished_file", change_earlier_input)
    with pytest.raises(metrics.MetricsError, match="changed before publication"):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert not (tmp_path / "curated" / "example__project" / "run-001" / "summary.json").exists()
