import json
import subprocess
import sys

import pytest

from project_health.analytics.proposal_curated_cli import evaluate_curated_config
from test_curated_backup import _make_v1_run
from test_proposal_curated import add_source, selections


def config(runs):
    return {"batch_id": "synthetic", "period": "2025-01", "allow_imputed": False,
            "dimensions": selections(), "runs": {key: str(value) for key, value in runs.items()}}


def test_curated_cli_reads_explicit_runs_preserves_evidence(tmp_path):
    a = _make_v1_run(tmp_path, repo="example/a")
    b = _make_v1_run(tmp_path, repo="example/b")
    for run in (a, b):
        add_source(run)
    cfg = config({"a": a, "b": b})
    input_file = tmp_path / "config.json"
    input_file.write_text(json.dumps(cfg), encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "project_health.analytics.proposal_curated_cli",
                             "--config", str(input_file)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["projects"]["a"]["score"] is None
    assert output["sources"]["a"]["period_coverage"]["status"] == "full"
    assert len(output["sources"]["a"]["summary_sha256"]) == 64
    assert output["metric_selections"]["IM"]["metric"] == "issue_closed_median_days"
    assert str(tmp_path) not in result.stdout
    assert json.loads(input_file.read_text(encoding="utf-8")) == cfg


def test_curated_config_requires_explicit_absolute_paths_and_policy(tmp_path):
    data = config({"a": "relative/path"})
    with pytest.raises(ValueError, match="absolute path"):
        evaluate_curated_config(data)
    data = config({"a": tmp_path})
    data.pop("allow_imputed")
    with pytest.raises(ValueError, match="allow_imputed"):
        evaluate_curated_config(data)


def test_cli_errors_do_not_expose_config_or_source_paths(tmp_path):
    missing = tmp_path / "private-config.json"
    args = [sys.executable, "-m", "project_health.analytics.proposal_curated_cli", "--config"]
    result = subprocess.run([*args, str(missing)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert str(missing) not in result.stderr
    assert "Traceback" not in result.stderr
    bad_config = config({"a": tmp_path / "secret-workspace"})
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(bad_config), encoding="utf-8")
    result = subprocess.run([*args, str(config_file)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert str(tmp_path) not in result.stderr
    assert "Traceback" not in result.stderr
