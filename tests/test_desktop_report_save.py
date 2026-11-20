from pathlib import Path
from types import SimpleNamespace

import pytest

from project_health import desktop_app


def bridge_for(tmp_path, selection, *, url="http://127.0.0.1:8766/"):
    calls = []
    window = SimpleNamespace(
        get_current_url=lambda: url,
        create_file_dialog=lambda *args, **kwargs: calls.append((args, kwargs)) or selection,
    )
    bridge = desktop_app.DesktopBridge(
        SimpleNamespace(FileDialog=SimpleNamespace(SAVE=30)), None, 8766, tmp_path,
        desktop_app._DesktopSession(original_environment={}),
    )
    bridge._bind_window(window)
    return bridge, calls


@pytest.mark.parametrize("format", ["csv", "html"])
def test_save_report_uses_native_selection_and_utf8(tmp_path, format):
    target = tmp_path / ("中文报告." + format)
    bridge, calls = bridge_for(tmp_path, [str(target)])
    content = "\ufeff仓库,值\r\n中文,0\r\n" if format == "csv" else "<html>中文</html>"
    assert bridge.save_report(format, "dashboard." + format, content)["status"] == "saved"
    assert target.read_bytes() == content.encode("utf-8")
    assert calls[0][1]["save_filename"] == "dashboard." + format
    assert calls[0][1]["allow_multiple"] is False
    assert not list(tmp_path.glob(".project-health-report-*"))


def test_cancel_and_invalid_origin_do_not_write(tmp_path):
    bridge, calls = bridge_for(tmp_path, None)
    assert bridge.save_report("csv", "result.csv", "a,b")["status"] == "cancelled"
    assert not list(tmp_path.iterdir())
    foreign, calls = bridge_for(tmp_path, [str(tmp_path / "x.csv")], url="https://example.org")
    assert foreign.save_report("csv", "result.csv", "a,b")["code"] == "unauthorized_origin"
    assert not calls


def test_native_save_preserves_valid_snapshot_bytes(tmp_path):
    from project_health.application.proposal_trend_snapshots import save_snapshot

    snapshot_id = save_snapshot(tmp_path, {"name": "趋势快照"}, {"score": 0.125})
    filename = f"project-health-trend-{snapshot_id}.json"
    source = tmp_path / "data" / "reports" / "proposal_fixed_trend" / (snapshot_id + ".json")
    target = tmp_path / "中文快照.json"
    bridge, calls = bridge_for(tmp_path, [str(target)])
    payload = source.read_bytes()
    assert bridge.save_report("json", filename, payload.decode("utf-8"))["status"] == "saved"
    assert calls[0][1]["file_types"] == ("趋势快照 (*.json)",)
    assert target.read_bytes() == payload


@pytest.mark.parametrize("format,filename,content", [
    ("exe", "report.exe", "data"), ("csv", "../outside.csv", "data"),
    ("csv", r"C:\outside.csv", "data"), ("csv", "report.html", "data"),
    ("csv", "report.csv", ""), ("html", "report.html", "x" * (8 * 1024 * 1024 + 1)),
    ("json", "report.json", "{}"), ("json", "project-health-trend-" + "a" * 32 + ".json", "{}"),
], ids=["invalid-format", "traversal", "absolute-path", "wrong-extension", "empty", "too-large", "json-name", "json-content"])
def test_invalid_payload_is_rejected_before_dialog(tmp_path, format, filename, content):
    bridge, calls = bridge_for(tmp_path, [str(tmp_path / "result.csv")])
    assert bridge.save_report(format, filename, content)["code"] == "invalid_report"
    assert not calls


def test_failure_is_safe_and_preserves_existing_output(tmp_path, monkeypatch):
    target = tmp_path / "report.csv"
    target.write_text("old", encoding="utf-8")
    bridge, _ = bridge_for(tmp_path, [str(target)])
    def fail_replace(*_args):
        raise PermissionError("private path and user information")
    monkeypatch.setattr(desktop_app.os, "replace", fail_replace)
    result = bridge.save_report("csv", "report.csv", "new")
    assert result["code"] == "report_save_failed"
    assert "private" not in str(result)
    assert target.read_text(encoding="utf-8") == "old"
    assert not list(tmp_path.glob(".project-health-report-*"))


def test_dialog_failure_busy_and_wrong_extension_are_distinct(tmp_path):
    bridge, _ = bridge_for(tmp_path, [str(tmp_path / "report.exe")])
    assert bridge.save_report("csv", "report.csv", "data")["code"] == "invalid_report_target"
    bridge._report_save_lock.acquire()
    try:
        assert bridge.save_report("csv", "report.csv", "data")["code"] == "report_save_busy"
    finally:
        bridge._report_save_lock.release()
    def fail_dialog(*args, **kwargs):
        raise RuntimeError("native failure")
    bridge._window.create_file_dialog = fail_dialog
    assert bridge.save_report("html", "report.html", "data")["code"] == "native_dialog_failed"
