from hashlib import sha256
import json

from project_health.cli import main
from test_curated_archive_workflow import archive_fixture, curated_hashes


def test_cli_create_preview_restore_and_existing_target_preservation(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("API_DATA_BACKEND", "files")
    source, selections, _, payload = archive_fixture(tmp_path)
    selection_file = tmp_path / "selection.json"
    selection_file.write_text(json.dumps({"selections": selections}), encoding="utf-8")
    archive = tmp_path / "cli.zip"
    create = ["backup", "create", "--project-root", str(source), "--selection-file", str(selection_file), "--output", str(archive), "--json"]
    assert main(create) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["status"] == "saved" and created["archive_sha256"] == sha256(archive.read_bytes()).hexdigest()
    before = archive.read_bytes()
    assert main(create) == 1 and json.loads(capsys.readouterr().out)["code"] == "archive_save_failed"
    assert archive.read_bytes() == before
    target = tmp_path / "target"
    common = ["--project-root", str(target), "--archive", str(archive), "--json"]
    assert main(["backup", "preview", *common]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["can_restore"] is True and preview["summary"]["copy_count"] == 1
    assert not (target / "data" / "curated").exists()
    assert main(["backup", "restore", *common, "--expected-sha256", "0" * 64]) == 1
    assert json.loads(capsys.readouterr().out)["code"] == "archive_changed"
    assert main(["backup", "restore", *common, "--expected-sha256", preview["archive_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "imported"
    assert curated_hashes(source) == curated_hashes(target)
    assert main(["backup", "restore", *common, "--expected-sha256", preview["archive_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "unchanged"


def test_cli_strict_selections_and_non_json_output(tmp_path, capsys):
    source, selections, _, _ = archive_fixture(tmp_path)
    selection_file = tmp_path / "selection.json"
    output = tmp_path / "never.zip"
    base = ["backup", "create", "--project-root", str(source), "--selection-file", str(selection_file), "--output", str(output)]
    for text in ('{"selections": [], "source_path": "private"}', '{"selections": [], "selections": []}',
                 json.dumps({"selections": [{**selections[0], "credential": "forbidden"}]})):
        selection_file.write_text(text, encoding="utf-8")
        assert main(base) == 1
        assert json.loads(capsys.readouterr().out)["code"] == "invalid_selection"
        assert not output.exists()
    selection_file.write_text(json.dumps({"selections": selections}), encoding="utf-8")
    assert main(base) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "saved"
