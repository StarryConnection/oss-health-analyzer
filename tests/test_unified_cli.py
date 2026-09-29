from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health import cli as cli_module
from project_health.application import AnalysisItemResult, AnalysisResult
from project_health.cli import main


def result(*, status: str = "success") -> AnalysisResult:
    failure_count = 0 if status == "success" else 1
    success_count = 1 if status == "success" else 0
    item_status = "success" if status == "success" else "failed"
    return AnalysisResult(
        batch_id="batch-001",
        report_id="batch-001",
        status=status,
        collection_status=item_status,
        repository_count=1,
        success_count=success_count,
        failure_count=failure_count,
        items=(
            AnalysisItemResult(
                repo="fastapi/fastapi",
                source_run_id="run-001" if status == "success" else None,
                status=item_status,
                stages=(("processing", item_status),),
                errors=(),
            ),
        ),
    )


def write_project_layout(root: Path) -> None:
    (root / "src" / "project_health").mkdir(parents=True)
    (root / "frontend").mkdir()
    (root / "requirements.txt").write_text("", encoding="utf-8")
    (root / "frontend" / "package.json").write_text("{}", encoding="utf-8")


@pytest.mark.parametrize("arguments", [["--help"], ["doctor", "--help"], ["analyze", "--help"], ["batch", "--help"]])
def test_unified_help_is_available(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == 0


def test_version_is_available(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--version"])
    assert error.value.code == 0
    assert "0.1.0" in capsys.readouterr().out


def test_doctor_checks_local_workspace_without_writes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_project_layout(tmp_path)
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert main(["doctor", "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    assert payload["status"] == "ok"
    assert payload["network_checked"] is False
    assert next(item for item in payload["checks"] if item["name"] == "github_token")["status"] == "warning"
    assert before == after


def test_doctor_reports_missing_project_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["doctor", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "error"


def test_online_analyze_dry_run_needs_no_token_network_or_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(
        cli_module,
        "load_dotenv",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not load env")),
    )
    monkeypatch.setattr(
        cli_module,
        "run_analysis",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not run")),
    )

    code = main(
        [
            "analyze",
            "--repo",
            "https://github.com/fastapi/fastapi",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-31",
            "--dry-run",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["status"] == "ready"
    assert payload["plan"]["repositories"] == ["fastapi/fastapi"]
    assert list(tmp_path.iterdir()) == []


def test_online_analyze_uses_shared_service_and_json_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    loaded: list[Path] = []
    plans: list[Any] = []
    monkeypatch.setattr(cli_module, "load_dotenv", lambda path, override: loaded.append(path))
    monkeypatch.setattr(
        cli_module,
        "run_analysis",
        lambda plan: plans.append(plan) or result(),
    )

    code = main(
        [
            "analyze",
            "--repo",
            "fastapi/fastapi",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-31",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert loaded == [tmp_path / ".env"]
    assert plans[0].repositories == ("fastapi/fastapi",)
    assert payload["status"] == "success"
    assert payload["items"][0]["source_run_id"] == "run-001"


def test_existing_batch_analysis_does_not_load_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    called: list[str] = []
    monkeypatch.setattr(
        cli_module,
        "load_dotenv",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not load env")),
    )
    monkeypatch.setattr(
        cli_module,
        "run_existing_batch",
        lambda batch_id: called.append(batch_id) or result(),
    )

    assert main(["analyze", "--batch-id", "batch-local", "--json"]) == 0
    assert called == ["batch-local"]
    assert json.loads(capsys.readouterr().out)["status"] == "success"


def test_analyze_requires_dates_and_rejects_local_dry_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["analyze", "--repo", "fastapi/fastapi"]) == 2
    assert "requires both" in capsys.readouterr().err
    assert main(["analyze", "--batch-id", "batch-local", "--dry-run"]) == 2
    assert "cannot be combined" in capsys.readouterr().err


def test_existing_batch_invalid_id_is_an_input_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["analyze", "--batch-id", "../escape"]) == 2
    assert "batch_id is invalid" in capsys.readouterr().err


def test_batch_dry_run_reuses_config_validation_without_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = tmp_path / "batch.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "since": "2026-01-01",
                "until": "2026-02-28",
                "per_page": 100,
                "max_pages": 20,
                "repositories": ["fastapi/fastapi", "django/django"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(
        cli_module,
        "run_analysis",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not run")),
    )

    assert main(["batch", "--config", str(config), "--dry-run", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plan"]["repository_count"] == 2
    assert not (tmp_path / "data").exists()


def test_missing_batch_config_redacts_local_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    missing = tmp_path / "private" / "batch.json"

    assert main(["batch", "--config", str(missing), "--dry-run"]) == 2

    error = capsys.readouterr().err
    assert str(tmp_path) not in error
    assert "[PATH]" in error


def test_batch_executes_shared_service(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = tmp_path / "batch.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "since": "2026-01-01",
                "until": "2026-01-31",
                "per_page": 100,
                "max_pages": 10,
                "repositories": ["fastapi/fastapi"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    plans: list[Any] = []
    monkeypatch.setattr(cli_module, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli_module, "run_analysis", lambda plan: plans.append(plan) or result())

    assert main(["batch", "--config", str(config), "--json"]) == 0
    assert plans[0].repositories == ("fastapi/fastapi",)
    assert json.loads(capsys.readouterr().out)["batch_id"] == "batch-001"


def test_runtime_error_redacts_token_url_and_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = "github_pat_" + "x" * 24
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", secret)
    monkeypatch.setattr(cli_module, "load_dotenv", lambda *args, **kwargs: None)

    def fail(_: Any) -> AnalysisResult:
        raise RuntimeError(f"{secret} https://private.example/api {tmp_path}")

    monkeypatch.setattr(cli_module, "run_analysis", fail)
    code = main(
        [
            "analyze",
            "--repo",
            "fastapi/fastapi",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-31",
        ]
    )

    error = capsys.readouterr().err
    assert code == 1
    assert secret not in error
    assert "private.example" not in error
    assert str(tmp_path) not in error
    assert "[REDACTED]" in error
    assert "[URL]" in error
