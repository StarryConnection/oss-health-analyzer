import json
from pathlib import Path

import pytest

from project_health.cli import main
from project_health.analytics import proposal_curated_trend, proposal_history_basis


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def test_monthly_selection_and_history_forwarded(tmp_path, monkeypatch, capsys):
    sources = {"2025-01": str(tmp_path / "first"), "2025-02": str(tmp_path / "second")}
    source_file = write(tmp_path / "sources.json", sources)
    config = write(tmp_path / "config.json", {"trend": "config"})
    history = write(tmp_path / "history.json", {"history": "config"})
    calls = []
    def normal(mapping, data):
        calls.append((mapping, data))
        return {"mode": "normal"}
    def historical(mapping, data, history_data, digest):
        calls.append((mapping, data, history_data, digest))
        return {"mode": "history"}
    monkeypatch.setattr(proposal_curated_trend, "evaluate_curated_trend", normal)
    monkeypatch.setattr(proposal_history_basis, "evaluate_trend_with_history", historical)
    args = ["proposal-curated-trend", "--monthly-sources", source_file, "--config", config]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == {"mode": "normal"}
    assert calls.pop() == ({key: Path(value) for key, value in sources.items()}, {"trend": "config"})
    assert main(args + ["--history-config", history, "--history-sha256", "a" * 64]) == 0
    assert json.loads(capsys.readouterr().out) == {"mode": "history"}
    assert calls.pop() == ({key: Path(value) for key, value in sources.items()}, {"trend": "config"}, {"history": "config"}, "a" * 64)
    assert main(args + ["--history-config", history]) != 0
    assert calls == []


@pytest.mark.parametrize("content", [
    '{}', '[]', 'null', '{"2025-01":null}', '{"2025-01":1}',
    '{"2025-01":"relative"}', '{"2025-13":"relative"}',
    '{"2025-01":"relative","2025-01":"relative"}', ' ' * (128 * 1024 + 1),
], ids=['empty', 'array', 'null', 'null-value', 'number', 'relative', 'bad-month', 'duplicate', 'oversize'])
def test_invalid_monthly_input_is_safe(tmp_path, capsys, content):
    path = tmp_path / "private-sources.json"
    path.write_text(content, encoding="utf-8")
    config = write(tmp_path / "config.json", {})
    assert main(["proposal-curated-trend", "--monthly-sources", str(path), "--config", config]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert str(tmp_path) not in captured.err
    assert "Traceback" not in captured.err


def test_source_arguments_are_exclusive(tmp_path):
    with pytest.raises(SystemExit):
        main(["proposal-curated-trend", "--run", str(tmp_path), "--monthly-sources", "sources.json", "--config", "config.json"])
    with pytest.raises(SystemExit):
        main(["proposal-curated-trend", "--config", "config.json"])


def test_real_monthly_sources_end_to_end(tmp_path, capsys):
    from test_curated_backup import _make_v1_run
    from test_proposal_curated import add_source
    from test_proposal_curated_trend import request
    first = _make_v1_run(tmp_path, repo="example/a", run_id="run-001")
    second = _make_v1_run(tmp_path, repo="example/a", run_id="run-002")
    add_source(first)
    add_source(second)
    config_data = request("unused")
    config_data.pop("workspace_id")
    config_data.pop("project")
    config = write(tmp_path / "config.json", config_data)
    sources = write(tmp_path / "sources.json", {"2025-01": str(first), "2025-02": str(second)})
    assert main(["proposal-curated-trend", "--monthly-sources", sources, "--config", config]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert [month["period"] for month in result["months"]] == ["2025-01", "2025-02"]
    assert "run-001" in captured.out and "run-002" in captured.out
    assert str(tmp_path) not in captured.out
