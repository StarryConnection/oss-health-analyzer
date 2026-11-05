import json
import subprocess
import sys

from project_health.analytics.proposal_ahp import DIMENSIONS
from project_health.analytics.proposal_cli import evaluate_batch


def test_standalone_batch_cli_requires_explicit_policy_and_scores_input(tmp_path):
    observations = {"a": 0, "b": 2, "c": 4, "d": 6, "e": 8}
    data = {
        "batch_id": "fixture", "period": "2026-01", "allow_imputed": False,
        "dimensions": {name: {"observations": observations, "count_metric": True, "reverse": False}
                       for name in DIMENSIONS},
    }
    source = tmp_path / "batch.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "project_health.analytics.proposal_cli",
                             "--input-file", str(source)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["model"] == "proposal-standalone-v1"
    assert output["projects"]["e"]["score"] == 100
    assert output["projects"]["a"]["score"] == 0
    assert source.read_text(encoding="utf-8") == json.dumps(data)
    assert evaluate_batch(data)["batch_id"] == "fixture"


def test_cli_rejects_duplicate_keys_without_partial_result(tmp_path):
    source = tmp_path / "duplicate.json"
    source.write_text('{"batch_id":"a","batch_id":"b"}', encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "project_health.analytics.proposal_cli",
                             "--input-file", str(source)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert not result.stdout
    assert "duplicate JSON key" in result.stderr


def test_cli_rejects_excessive_json_nesting_without_traceback(tmp_path):
    source = tmp_path / "deep.json"
    source.write_text("[" * 2000 + "0" + "]" * 2000, encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "project_health.analytics.proposal_cli",
                             "--input-file", str(source)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1
    assert not result.stdout
    assert "Proposal scoring failed:" in result.stderr
    assert "Traceback" not in result.stderr
