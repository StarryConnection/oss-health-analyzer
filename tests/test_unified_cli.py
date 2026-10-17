from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health import __version__
from project_health import cli as cli_module
from project_health.application import (
    AnalysisItemResult,
    AnalysisResult,
    JobStore,
    preflight_analysis,
)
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


@pytest.mark.parametrize(
    "arguments",
    [
        ["--help"],
        ["doctor", "--help"],
        ["analyze", "--help"],
        ["batch", "--help"],
        ["jobs", "--help"],
        ["jobs", "list", "--help"],
        ["jobs", "show", "--help"],
        ["jobs", "run-next", "--help"],
        ["jobs", "cancel", "--help"],
        ["retry", "--help"],
        ["curated-import", "--help"],
        ["app", "--help"],
    ],
)
def test_unified_help_is_available(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == 0


def test_version_is_available(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--version"])
    assert error.value.code == 0
    assert __version__ in capsys.readouterr().out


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


def test_analyze_enqueue_persists_job_without_env_network_or_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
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
            "--enqueue",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["status"] == "queued"
    assert payload["request"]["repositories"] == ["fastapi/fastapi"]
    assert len(list((tmp_path / "data" / "runtime" / "jobs").glob("*.json"))) == 1
    assert not (tmp_path / "data" / "raw").exists()


def test_batch_enqueue_preserves_config_without_running_analysis(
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
                "per_page": 50,
                "max_pages": 20,
                "repositories": ["one/repo", "two/repo"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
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

    assert main(["batch", "--config", str(config), "--enqueue", "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "queued"
    assert payload["request"] == {
        "repositories": ["one/repo", "two/repo"],
        "repository_count": 2,
        "since": "2026-01-01",
        "until": "2026-02-28",
        "per_page": 50,
        "max_pages": 20,
    }
    assert not (tmp_path / "data" / "raw").exists()


def test_jobs_list_show_and_cancel_are_local_operations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    plan = preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-01-31")
    created = JobStore().create(plan)

    assert main(["jobs", "list", "--status", "queued", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] == 1
    assert listed["jobs"][0]["job_id"] == created.job_id

    assert main(["jobs", "show", created.job_id, "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["status"] == "queued"

    assert main(["jobs", "cancel", created.job_id, "--json"]) == 0
    cancelled = json.loads(capsys.readouterr().out)
    assert cancelled["status"] == "cancelled"


@pytest.mark.parametrize(
    "arguments",
    [
        ["jobs", "show", "../escape"],
        ["jobs", "cancel", "../escape"],
        ["retry", "../escape"],
    ],
)
def test_job_commands_treat_unsafe_identity_as_input_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    assert main(arguments) == 2
    assert "job ID is invalid" in capsys.readouterr().err


def test_jobs_run_next_loads_env_only_for_a_claimed_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    loaded: list[Path] = []
    monkeypatch.setattr(
        cli_module,
        "load_dotenv",
        lambda path, override: loaded.append(path),
    )
    monkeypatch.setattr(cli_module, "run_analysis", lambda *args, **kwargs: result())

    assert main(["jobs", "run-next", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "idle", "job": None}
    assert loaded == []

    JobStore().create(
        preflight_analysis("fastapi/fastapi", "2026-01-01", "2026-01-31")
    )
    assert main(["jobs", "run-next", "--json"]) == 0
    completed = json.loads(capsys.readouterr().out)
    assert completed["status"] == "success"
    assert loaded == [tmp_path / ".env"]


def test_retry_command_queues_only_failed_repositories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    store = JobStore()
    original = store.create(
        preflight_analysis(
            ["one/repo", "two/repo"], "2026-01-01", "2026-01-31"
        )
    )
    store.claim_next()
    partial = AnalysisResult(
        batch_id="batch-001",
        report_id="batch-001",
        status="partial_failure",
        collection_status="failed",
        repository_count=2,
        success_count=1,
        failure_count=1,
        items=(
            AnalysisItemResult(
                repo="one/repo",
                source_run_id="run-001",
                status="success",
                stages=(("processing", "success"),),
                errors=(),
            ),
            AnalysisItemResult(
                repo="two/repo",
                source_run_id=None,
                status="failed",
                stages=(("processing", "skipped"),),
                errors=(),
            ),
        ),
    )
    store.complete(original.job_id, partial)

    assert main(["retry", original.job_id, "--json"]) == 0

    retry = json.loads(capsys.readouterr().out)
    assert retry["status"] == "queued"
    assert retry["retry_of"] == original.job_id
    assert retry["request"]["repositories"] == ["two/repo"]
    assert store.get(original.job_id).status == "partial_failure"


def test_enqueue_rejects_dry_run_combination(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        [
            "analyze",
            "--repo",
            "fastapi/fastapi",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-31",
            "--dry-run",
            "--enqueue",
        ]
    )
    assert code == 2
    assert "cannot be combined" in capsys.readouterr().err


def test_app_accepts_explicit_frontend_dist_without_changing_workspace(tmp_path, monkeypatch):
    calls = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "run_local_application", lambda **kwargs: calls.append(kwargs))
    build = tmp_path / "new-frontend"
    assert main(["app", "--frontend-dist", str(build), "--no-open"]) == 0
    assert calls == [{"host": "127.0.0.1", "port": 8765, "open_browser": False,
                      "project_root": tmp_path, "frontend_dist": build}]


def test_app_uses_loopback_defaults_and_opens_browser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, int, bool, Path]] = []
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda *, host, port, open_browser, project_root: calls.append(
            (host, port, open_browser, project_root)
        ),
    )

    assert main(["app"]) == 0
    assert calls == [
        (cli_module.DEFAULT_APP_HOST, cli_module.DEFAULT_APP_PORT, True, Path.cwd())
    ]


def test_app_accepts_explicit_loopback_port_and_no_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, int, bool, Path]] = []
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda *, host, port, open_browser, project_root: calls.append(
            (host, port, open_browser, project_root)
        ),
    )

    assert main(["app", "--host", "127.0.0.1", "--port", "43123", "--no-open"]) == 0
    assert calls == [("127.0.0.1", 43123, False, Path.cwd())]


@pytest.mark.parametrize("host", ["localhost", "0.0.0.0", "https://private.example"])
def test_app_rejects_non_loopback_hosts_without_echoing_input(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    host: str,
) -> None:
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")),
    )

    with pytest.raises(SystemExit) as error:
        main(["app", "--host", host])

    assert error.value.code == 2
    assert host not in capsys.readouterr().err


@pytest.mark.parametrize("port", ["1", "1023", "65536"])
def test_app_rejects_invalid_ports_without_echoing_input(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    port: str,
) -> None:
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")),
    )

    with pytest.raises(SystemExit) as error:
        main(["app", "--port", port])

    assert error.value.code == 2
    assert "port must be an integer from 1024 to 65535" in capsys.readouterr().err


def test_app_does_not_echo_malformed_port_input(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    value = "C:\\private\\token-value"
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")),
    )

    with pytest.raises(SystemExit) as error:
        main(["app", "--port", value])

    assert error.value.code == 2
    assert value not in capsys.readouterr().err


@pytest.mark.parametrize(
    ("code", "exit_code", "safe_message"),
    [
        ("frontend_resources_missing", 2, "Frontend resources are missing."),
        ("port_in_use", 1, "The local application port is already in use."),
        ("server_start_failed", 1, "The local application failed to start."),
    ],
)
def test_app_reports_local_app_safe_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    code: str,
    exit_code: int,
    safe_message: str,
) -> None:
    secret = "token-private"
    error = cli_module.LocalAppError(safe_message, exit_code=exit_code, code=code)
    error.__cause__ = RuntimeError(f"{secret} {tmp_path}")
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda **kwargs: (_ for _ in ()).throw(error),
    )

    assert main(["app"]) == exit_code
    stderr = capsys.readouterr().err
    assert stderr == f"{safe_message}\n"
    assert secret not in stderr
    assert str(tmp_path) not in stderr


@pytest.mark.parametrize("error_type", [OSError, RuntimeError, ValueError])
def test_app_hides_unclassified_startup_error_details(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error_type: type[Exception],
) -> None:
    secret = "token-private"
    error = error_type(f"{secret} {tmp_path}")
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda **kwargs: (_ for _ in ()).throw(error),
    )

    assert main(["app"]) == 1
    stderr = capsys.readouterr().err
    assert stderr == "Local application failed to start.\n"
    assert secret not in stderr
    assert str(tmp_path) not in stderr


def test_app_reports_keyboard_interrupt_safely(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = "token-private"
    error = KeyboardInterrupt(f"{secret} {tmp_path}")
    monkeypatch.setattr(
        cli_module,
        "run_local_application",
        lambda **kwargs: (_ for _ in ()).throw(error),
    )

    assert main(["app"]) == 130
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Local application stopped by Ctrl+C.\n"
    assert "Traceback" not in captured.err
    assert secret not in captured.err
    assert str(tmp_path) not in captured.err
