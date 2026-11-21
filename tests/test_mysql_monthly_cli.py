import base64
import json

import pytest

from project_health.storage import mysql_monthly, mysql_monthly_cli, mysql_monthly_store
from project_health.storage.raw_monthly_partitions import create_raw_monthly_projection
from test_raw_monthly_partitions import make_source


KEY = "github-legacy-" + "a" * 64
RUN = "test-run"


def test_month_command_distinguishes_empty_unknown_and_unimported(monkeypatch, capsys):
    catalog = {
        "coverage": {
            "periods": [
                {"period": "2026-01", "status": "full", "window_status": "full"},
                {"period": "2026-02", "status": "partial", "window_status": "full"},
            ],
            "resources": {"issues": {"status": "full"}},
        },
    }
    monkeypatch.setattr(
        mysql_monthly_store, "get_catalog",
        lambda key, run: catalog if run == RUN else None,
    )
    monkeypatch.setattr(
        mysql_monthly_store, "get_file",
        lambda key, run, path: {
            "metrics/months/2026-02/metrics.jsonl": b'{"commit_count":null}\n',
            "metrics/summary.json": b'{"period_count":1}',
        }.get(path),
    )

    def read(layer, month, resource, run=RUN):
        assert mysql_monthly_cli.main([
            "read-month", "--repository-key", KEY, "--run-id", run,
            "--layer", layer, "--month", month, "--resource", resource,
        ]) == 0
        return json.loads(capsys.readouterr().out)

    assert read("processed", "2026-01", "issues")["status"] == "empty"
    assert read("processed", "2026-02", "issues")["status"] == "unknown"
    assert read("raw", "2026-01", "issues")["coverage"] == "unknown"
    assert read("metrics", "2026-03", "metrics", "absent")["status"] == "not_imported"
    result = read("metrics", "2026-02", "metrics")
    assert result["coverage"] == "partial" and result["records"] == [{"commit_count": None}]


def test_raw_reconstruction_uses_qualified_file_bytes(tmp_path, monkeypatch, capsys):
    original = b'{"created_at":"2026-02-01T01:00:00+02:00"}\r\n\n'
    source, _ = make_source(tmp_path, original)
    projection = create_raw_monthly_projection(source, tmp_path / "projection")
    monkeypatch.setattr(mysql_monthly_store, "get_catalog", lambda *args: {})

    def file_bytes(key, run, name, *, max_bytes):
        assert key == KEY and run == RUN and name.startswith("raw/")
        content = (projection / name.removeprefix("raw/")).read_bytes()
        assert len(content) <= max_bytes
        return content

    monkeypatch.setattr(mysql_monthly_store, "get_file", file_bytes)
    assert mysql_monthly_cli.main([
        "reconstruct-raw", "--repository-key", KEY, "--run-id", RUN, "--resource", "issues",
    ]) == 0
    assert base64.b64decode(json.loads(capsys.readouterr().out)["bytes_base64"]) == original


def test_workspace_writer_config_is_self_contained(tmp_path, monkeypatch):
    monkeypatch.setenv("MYSQL_PASSWORD", "unrelated-synthetic-password")
    config = tmp_path / "monthly-mysql.env"
    body = "MYSQL_HOST=127.0.0.1\nMYSQL_PORT=3307\nMYSQL_DATABASE=lab\nMYSQL_USER=writer\n"
    config.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete"):
        mysql_monthly.read_writer_settings(config)
    config.write_text(body + "MYSQL_PASSWORD=local-synthetic-value\n", encoding="utf-8")
    assert mysql_monthly.read_writer_settings(config)["MYSQL_PASSWORD"] == "local-synthetic-value"
    config.write_text(body + "MYSQL_PASSWORD=local-synthetic-value\nMYSQL_API_USER=reader\n", encoding="utf-8")
    monkeypatch.setenv("MYSQL_API_PASSWORD", "ignored-process-reader")
    with pytest.raises(ValueError, match="incomplete"):
        mysql_monthly.read_workspace_settings(config)
    with config.open("a", encoding="utf-8") as stream:
        stream.write("MYSQL_API_PASSWORD=workspace-synthetic-reader\n")
    assert mysql_monthly.read_workspace_settings(config)["MYSQL_API_PASSWORD"] == "workspace-synthetic-reader"
    assert "MYSQL_API_PASSWORD" not in mysql_monthly.read_writer_settings(config)
