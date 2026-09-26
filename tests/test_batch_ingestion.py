from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from project_health.ingestion import batch as batch_module
from project_health.ingestion import batch_cli as batch_cli_module
from project_health.ingestion.batch import (
    BatchCollectionError,
    BatchConfigError,
    load_batch_config,
    run_batch,
)
from project_health.ingestion.collector import RepositoryCollector
from project_health.ingestion.batch_cli import main as batch_cli_main
from project_health.ingestion.github_client import GitHubApiError


def write_config(path: Path, **overrides: Any) -> Path:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "since": "2026-01-01",
        "until": "2026-02-01",
        "per_page": 100,
        "max_pages": 100,
        "repositories": ["zeta/project", "alpha/project"],
    }
    payload.update(overrides)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class FakeClient:
    def __init__(self, *, base_url: str, token: str | None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token


class FakeCollector:
    instances: list["FakeCollector"] = []
    fail_repositories: set[str] = set()

    def __init__(self, client: FakeClient) -> None:
        self.client = client
        self.calls: list[str] = []
        self.__class__.instances.append(self)

    def collect(self, request: Any) -> Path:
        self.calls.append(request.repo)
        if request.repo in self.__class__.fail_repositories:
            raise GitHubApiError(
                f"token=super-secret path={request.output_dir / 'failed.partial'}",
                status=503,
                url="https://api.github.com/test",
            )
        run_dir = request.output_dir / f"{request.owner}__{request.repository_name}" / (
            f"run-{len(self.calls)}"
        )
        run_dir.mkdir(parents=True)
        return run_dir


def patch_fake_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeCollector.instances.clear()
    FakeCollector.fail_repositories = set()
    monkeypatch.setenv("GITHUB_TOKEN", "unit-test-token")
    monkeypatch.setattr(batch_module, "GitHubClient", FakeClient)
    monkeypatch.setattr(batch_module, "RepositoryCollector", FakeCollector)


def read_manifest(batch_dir: Path) -> dict[str, Any]:
    return json.loads((batch_dir / "manifest.json").read_text(encoding="utf-8"))


def test_load_batch_config_preserves_repository_order(tmp_path: Path) -> None:
    config = load_batch_config(write_config(tmp_path / "batch.json"))

    assert config.repositories == ("zeta/project", "alpha/project")
    assert config.since.isoformat() == "2026-01-01"
    assert config.until.isoformat() == "2026-02-01"
    assert config.per_page == 100
    assert config.max_pages == 100


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("schema_version", 2, "schema_version"),
        ("since", "20260101", "YYYY-MM-DD"),
        ("until", "not-a-date", "YYYY-MM-DD"),
        ("per_page", 0, "between 1 and 100"),
        ("per_page", 101, "between 1 and 100"),
        ("max_pages", 0, "greater than 0"),
        ("repositories", [], "non-empty"),
        ("repositories", ["invalid-repository"], "owner/name"),
        (
            "repositories",
            ["zeta/project", "ZETA/PROJECT"],
            "duplicate repository",
        ),
    ],
)
def test_invalid_batch_config_is_rejected(
    tmp_path: Path,
    field: str,
    value: Any,
    message: str,
) -> None:
    config_file = write_config(tmp_path / "batch.json", **{field: value})

    with pytest.raises(BatchConfigError, match=message):
        load_batch_config(config_file)


def test_invalid_config_does_not_construct_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = write_config(tmp_path / "batch.json", repositories=[])

    def fail_if_constructed(**_: Any) -> None:
        raise AssertionError("client must not be constructed")

    monkeypatch.setattr(batch_module, "GitHubClient", fail_if_constructed)

    with pytest.raises(BatchConfigError):
        run_batch(config_file, tmp_path / "raw")


def test_run_batch_requires_token_before_client_or_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = write_config(tmp_path / "batch.json")
    output_dir = tmp_path / "raw"

    def fail_if_constructed(**_: Any) -> None:
        raise AssertionError("client must not be constructed without credentials")

    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(batch_module, "GitHubClient", fail_if_constructed)

    with pytest.raises(BatchCollectionError, match="GITHUB_TOKEN is not configured"):
        run_batch(config_file, output_dir)

    assert not output_dir.exists()


def test_run_batch_is_serial_and_writes_success_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_fake_collection(monkeypatch)
    config_file = write_config(tmp_path / "batch.json")
    output_dir = tmp_path / "raw"

    batch_dir = run_batch(config_file, output_dir)
    manifest = read_manifest(batch_dir)

    assert manifest["status"] == "success"
    assert manifest["repository_count"] == 2
    assert manifest["success_count"] == 2
    assert manifest["failure_count"] == 0
    assert [item["repo"] for item in manifest["items"]] == [
        "zeta/project",
        "alpha/project",
    ]
    assert [item["run_id"] for item in manifest["items"]] == ["run-1", "run-2"]
    assert all(not Path(item["run_directory"]).is_absolute() for item in manifest["items"])
    assert len(FakeCollector.instances) == 1
    assert FakeCollector.instances[0].calls == ["zeta/project", "alpha/project"]


def test_failed_repository_does_not_stop_remaining_repositories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_fake_collection(monkeypatch)
    FakeCollector.fail_repositories = {"zeta/project"}
    monkeypatch.setenv("GITHUB_TOKEN", "super-secret")
    config_file = write_config(tmp_path / "batch.json")
    output_dir = tmp_path / "raw"

    batch_dir = run_batch(config_file, output_dir)
    manifest_path = batch_dir / "manifest.json"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    manifest = json.loads(manifest_text)

    assert manifest["status"] == "failed"
    assert manifest["success_count"] == 1
    assert manifest["failure_count"] == 1
    assert [item["repo"] for item in manifest["items"]] == [
        "zeta/project",
        "alpha/project",
    ]
    assert manifest["items"][0]["error_type"] == "GitHubApiError"
    assert "super-secret" not in manifest_text
    assert str(output_dir) not in manifest_text
    assert manifest["items"][1]["status"] == "success"
    assert FakeCollector.instances[0].calls == ["zeta/project", "alpha/project"]


def test_failed_batch_manifest_points_to_partial_collection_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FailingClient(FakeClient):
        def paginate(
            self,
            path: str,
            *,
            params: dict[str, str | int],
            max_pages: int,
            on_page: Any,
        ) -> Any:
            raise GitHubApiError(
                "temporary API failure", status=503, url="https://api.github.com/repos/zeta/project"
            )

    monkeypatch.setenv("GITHUB_TOKEN", "unit-test-token")
    monkeypatch.setattr(batch_module, "GitHubClient", FailingClient)
    monkeypatch.setattr(batch_module, "RepositoryCollector", RepositoryCollector)
    config_file = write_config(tmp_path / "batch.json", repositories=["zeta/project"])
    output_dir = tmp_path / "raw"

    batch_dir = run_batch(config_file, output_dir)
    manifest = read_manifest(batch_dir)
    item = manifest["items"][0]
    run_dir = output_dir / item["run_directory"]

    assert manifest["status"] == "failed"
    assert item["status"] == "failed"
    assert item["run_id"] == run_dir.name
    assert item["run_directory"].startswith("zeta__project/")
    assert run_dir.is_dir()
    assert json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))["status"] == "failed"


def test_batch_cli_dry_run_validates_without_loading_credentials_or_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = write_config(tmp_path / "batch.json")
    output_dir = tmp_path / "raw"

    def fail_if_called(**_: Any) -> None:
        raise AssertionError("dry-run must not construct a client")

    monkeypatch.setattr(batch_module, "GitHubClient", fail_if_called)
    result = batch_cli_main(
        ["--config", str(config_file), "--output-dir", str(output_dir), "--dry-run"]
    )

    assert result == 0
    assert "2 repositories" in capsys.readouterr().out
    assert not output_dir.exists()


def test_batch_cli_returns_nonzero_for_partial_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = write_config(tmp_path / "batch.json")
    batch_dir = tmp_path / "batches" / "batch-001"
    batch_dir.mkdir(parents=True)
    (batch_dir / "manifest.json").write_text(
        json.dumps({"status": "failed", "failure_count": 1}), encoding="utf-8"
    )
    monkeypatch.setattr(batch_cli_module, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(batch_cli_module, "run_batch", lambda *args, **kwargs: batch_dir)

    result = batch_cli_main(["--config", str(config_file)])

    assert result == 1
    assert "1 failed" in capsys.readouterr().err


def test_batch_cli_redacts_secret_url_and_path_from_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_file = write_config(tmp_path / "batch.json")
    output_dir = tmp_path / "raw"
    secret = "test-secret-token"
    monkeypatch.setenv("GITHUB_TOKEN", secret)
    monkeypatch.setattr(batch_cli_module, "load_dotenv", lambda *args, **kwargs: None)

    def fail_batch(*_: Any, **__: Any) -> Path:
        raise BatchCollectionError(
            f"request failed with {secret} at https://private.example/api and {output_dir}"
        )

    monkeypatch.setattr(batch_cli_module, "run_batch", fail_batch)

    result = batch_cli_main(
        ["--config", str(config_file), "--output-dir", str(output_dir)]
    )

    error_text = capsys.readouterr().err
    assert result == 1
    assert secret not in error_text
    assert "private.example" not in error_text
    assert str(output_dir) not in error_text


def test_batch_cli_help_is_available() -> None:
    with pytest.raises(SystemExit) as error:
        batch_cli_main(["--help"])

    assert error.value.code == 0
