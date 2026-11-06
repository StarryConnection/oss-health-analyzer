import json
import os
import subprocess
import sys

from test_curated_backup import _make_v1_run
from test_proposal_curated import add_source, selections


def test_unified_cli_scores_explicit_curated_inputs_without_writes(tmp_path):
    a = _make_v1_run(tmp_path, repo="example/a")
    b = _make_v1_run(tmp_path, repo="example/b")
    add_source(a)
    add_source(b)
    payload = {"batch_id": "synthetic", "period": "2025-01", "allow_imputed": False,
               "dimensions": selections(), "runs": {"a": str(a), "b": str(b)}}
    config = tmp_path / "config.json"
    config.write_text(json.dumps(payload), encoding="utf-8")
    before = {p: p.read_bytes() for run in (a, b) for p in run.iterdir() if p.is_file()}
    before[config] = config.read_bytes()
    env = dict(os.environ, PYTHONUTF8="1")
    result = subprocess.run([sys.executable, "-m", "project_health", "proposal-score", "--config", str(config)],
                            cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["projects"]["a"]["score"] is None
    assert output["sources"]["a"]["period_coverage"]["status"] == "full"
    assert all(path.read_bytes() == content for path, content in before.items())
    assert str(tmp_path) not in result.stdout


def test_unified_cli_rejects_missing_policy_and_exposes_help(tmp_path):
    config = tmp_path / "config.json"
    config.write_text('{"batch_id":"x","period":"2025-01","dimensions":{},"runs":{}}', encoding="utf-8")
    command = [sys.executable, "-m", "project_health", "proposal-score"]
    result = subprocess.run([*command, "--config", str(config)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert "allow_imputed" in result.stderr
    assert str(tmp_path) not in result.stderr
    help_result = subprocess.run([*command, "--help"], capture_output=True, text=True, encoding="utf-8")
    assert help_result.returncode == 0
    assert "--config" in help_result.stdout


def test_unified_command_does_not_load_dotenv(tmp_path, monkeypatch, capsys):
    from project_health.cli import main

    key = "PROPOSAL_TEST_ONLY_ENV_SENTINEL"
    monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(f"{key}=sentinel\n", encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text('{"batch_id":"x","period":"2025-01","dimensions":{},"runs":{}}', encoding="utf-8")
    assert main(["proposal-score", "--config", str(config)]) == 1
    assert key not in os.environ
    assert "allow_imputed" in capsys.readouterr().err


def test_unified_command_does_not_echo_failed_config_or_source_paths(tmp_path):
    command = [sys.executable, "-m", "project_health", "proposal-score", "--config"]
    missing = tmp_path / "private-config.json"
    result = subprocess.run([*command, str(missing)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert str(missing) not in result.stderr
    assert "Traceback" not in result.stderr
    config_file = tmp_path / "config.json"
    payload = {"batch_id": "fixture", "period": "2025-01", "allow_imputed": False,
               "dimensions": selections(), "runs": {"a": str(tmp_path / "private-workspace")}}
    config_file.write_text(json.dumps(payload), encoding="utf-8")
    result = subprocess.run([*command, str(config_file)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert str(tmp_path) not in result.stderr
    assert "private-workspace" not in result.stderr
    assert "Traceback" not in result.stderr
