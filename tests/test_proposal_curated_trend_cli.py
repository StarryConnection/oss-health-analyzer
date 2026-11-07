import json
import os
import subprocess
import sys

from test_curated_backup import _make_v1_run
from test_proposal_curated import add_source
from test_proposal_curated_trend import request


def invoke(tmp_path, run, config):
    return subprocess.run(
        [sys.executable, "-m", "project_health", "proposal-curated-trend", "--run", str(run), "--config", str(config)],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"),
    )


def test_export_preserves_source_and_all_reproducibility_details(tmp_path):
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    data = request("unused")
    data.pop("workspace_id")
    data.pop("project")
    config = tmp_path / "config.json"
    config.write_text(json.dumps(data), encoding="utf-8")
    before = {path: path.read_bytes() for path in run.iterdir() if path.is_file()}
    result = invoke(tmp_path, run, config)
    assert result.returncode == 0, result.stderr
    exported = json.loads(result.stdout)
    assert [month["period"] for month in exported["months"]] == ["2025-01", "2025-02"]
    assert exported["basis"]["baseline_source"] == "synthetic"
    assert exported["thresholds"]["status"] == "exploratory"
    assert exported["source"]["source_run_id"] == run.name
    assert len(exported["source"]["metrics_sha256"]) == 64
    assert exported["months"][0]["metrics"]["DA"][0]["normalization"]["quality"] == "observed"
    assert str(tmp_path) not in result.stdout
    assert all(path.read_bytes() == content for path, content in before.items())


def test_export_rejects_bad_inputs_without_paths_or_partial_json(tmp_path):
    run = _make_v1_run(tmp_path, repo="example/a")
    add_source(run)
    data = request("unused")
    data.pop("workspace_id")
    data.pop("project")
    data["end_period"] = "2025-03"
    config = tmp_path / "private-config.json"
    config.write_text(json.dumps(data), encoding="utf-8")
    for selected_run in (run, tmp_path / "private-missing-run"):
        result = invoke(tmp_path, selected_run, config)
        assert result.returncode == 1
        assert result.stdout == ""
        assert str(tmp_path) not in result.stderr
        assert "Traceback" not in result.stderr
    config.write_text('{"start_period":"2025-01","start_period":"2025-02"}', encoding="utf-8")
    assert invoke(tmp_path, run, config).returncode == 1
    assert invoke(tmp_path, "relative", config).returncode == 1
