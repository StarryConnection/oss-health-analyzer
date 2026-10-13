"""Isolated subprocess checks for the new explicit offline CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

from test_platform_validation import _create_curated_run, _sample, _write_references, _write_study


def _isolated_environment() -> dict[str, str]:
    repository = Path(__file__).resolve().parents[1]
    environment = {
        "PYTHONPATH": str(repository / "src"),
        "PYTHON_DOTENV_DISABLED": "1",
    }
    for name in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
        value = os.environ.get(name)
        if value:
            environment[name] = value
    return environment


def test_cli_writes_synthetic_draft_and_refuses_overwrite(tmp_path: Path) -> None:
    curated, summary = _create_curated_run(tmp_path / "synthetic")
    health = json.loads((curated / "health.json").read_text(encoding="utf-8"))
    level = health["periods"][0]["level"]
    sample = _sample(
        sample_id="cli-sample",
        repo=summary["repo"],
        run_id=summary["source_run_id"],
        identity=summary["repository_identity"],
    )
    study = _write_study(tmp_path / "study-manifest.json", [sample])
    references = _write_references(
        tmp_path / "references.csv", [("cli-sample", level, "0000000000000001")]
    )
    output = tmp_path / "report.json"
    empty_cwd = tmp_path / "empty-cwd"
    empty_cwd.mkdir()
    command = [
        sys.executable,
        "-m",
        "project_health.analytics.platform_validation_cli",
        "--study-manifest",
        str(study),
        "--curated-root",
        str(tmp_path / "synthetic" / "curated"),
        "--references",
        str(references),
        "--output-file",
        str(output),
    ]
    first = subprocess.run(
        command,
        cwd=empty_cwd,
        env=_isolated_environment(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert first.returncode == 0, first.stderr
    message = json.loads(first.stdout)
    assert message == {
        "report_written": True,
        "status": "draft",
        "decision": "not_assessed",
        "calibration_status": "unvalidated",
    }
    original = output.read_bytes()
    persisted = json.loads(original)
    assert persisted["synthetic_fixture"] is True
    assert persisted["decision"] == "not_assessed"
    assert persisted["calibration_status"] == "unvalidated"

    second = subprocess.run(
        command,
        cwd=empty_cwd,
        env=_isolated_environment(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert second.returncode == 2
    assert "output_already_exists" in second.stderr
    assert output.read_bytes() == original


def test_cli_invalid_manifest_returns_nonzero_without_report(tmp_path: Path) -> None:
    study = tmp_path / "study-manifest.json"
    study.write_text(json.dumps({"schema_version": 99, "unknown": True}), encoding="utf-8")
    output = tmp_path / "must-not-exist.json"
    empty_cwd = tmp_path / "empty-cwd"
    empty_cwd.mkdir()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.platform_validation_cli",
            "--study-manifest",
            str(study),
            "--curated-root",
            str(tmp_path),
            "--output-file",
            str(output),
        ],
        cwd=empty_cwd,
        env=_isolated_environment(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 2
    assert "study_fields_invalid" in result.stderr
    assert not output.exists()
    assert str(tmp_path) not in result.stderr

    study.write_text('{"schema_version":2,"schema_version":2}', encoding="utf-8")
    duplicate_key = subprocess.run(
        [
            sys.executable,
            "-m",
            "project_health.analytics.platform_validation_cli",
            "--study-manifest",
            str(study),
            "--curated-root",
            str(tmp_path),
            "--output-file",
            str(output),
        ],
        cwd=empty_cwd,
        env=_isolated_environment(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert duplicate_key.returncode == 2
    assert "study_invalid" in duplicate_key.stderr
    assert not output.exists()


def test_cli_help_runs_from_empty_directory(tmp_path: Path) -> None:
    empty_cwd = tmp_path / "empty-cwd"
    empty_cwd.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sys.executable, "-m", "project_health.analytics.platform_validation_cli", "--help"],
        cwd=empty_cwd,
        env=_isolated_environment(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0
    assert "--study-manifest" in result.stdout
    assert "--curated-root" in result.stdout
    assert "--output-file" in result.stdout
