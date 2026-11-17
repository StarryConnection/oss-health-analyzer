import hashlib
import json
from pathlib import Path

import pytest

from project_health.analytics import metrics
from project_health.analytics.active_development_days import validate_active_days
from test_metrics import add_complete_source_evidence, make_processed_run, record


def test_same_stream_utc_days_and_binding(tmp_path):
    commits = [
        record("commit", "1", "2026-02-02T01:00:00+02:00", sha="1"),
        record("commit", "2", "2026-02-01T23:30:00Z", sha="2"),
        record("commit", "3", "2026-02-02T00:00:00Z", sha="3"),
        record("commit", "4", "2026-04-01T00:00:00Z", sha="4"),
    ]
    source, original = make_processed_run(tmp_path, {"commits": commits},
        window=("2026-02-01T00:00:00Z", "2026-04-15T00:00:00Z"))
    add_complete_source_evidence(source)
    output = metrics.calculate_metrics(source, tmp_path / "curated")
    raw_summary = (output / "summary.json").read_bytes()
    raw_metrics = (output / "metrics.jsonl").read_bytes()
    summary = json.loads(raw_summary)
    rows = [json.loads(line) for line in raw_metrics.splitlines()]
    extension = validate_active_days((output / "activity-days.json").read_bytes(), raw_summary, raw_metrics, summary, rows)
    content_hash = extension.pop("content_sha256")
    canonical = json.dumps(extension, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    assert content_hash == hashlib.sha256(canonical).hexdigest()
    assert extension["processed_commits_sha256"] == hashlib.sha256(original["commits.jsonl"]).hexdigest()
    assert [(p["period"], p["active_days"]) for p in extension["periods"]] == [
        ("2026-02", 2), ("2026-03", 0), ("2026-04", None)]
    with pytest.raises(metrics.MetricsError):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert (output / "summary.json").read_bytes() == raw_summary


def test_incomplete_output_keeps_sidecar_and_never_publishes_summary(tmp_path, monkeypatch):
    source, _ = make_processed_run(tmp_path)
    def fail(*args):
        raise OSError("synthetic write failure")
    monkeypatch.setattr(metrics, "_write_jsonl_atomic", fail)
    with pytest.raises(OSError, match="synthetic"):
        metrics.calculate_metrics(source, tmp_path / "curated")
    output = tmp_path / "curated" / "example__project" / "run-001"
    assert (output / "activity-days.json").is_file()
    assert not (output / "summary.json").exists()


def test_missing_source_evidence_is_unknown(tmp_path):
    commits = [record("commit", "1", "2026-02-01T00:00:00Z", sha="1")]
    source, _ = make_processed_run(tmp_path, {"commits": commits})
    output = metrics.calculate_metrics(source, tmp_path / "curated")
    period = json.loads((output / "activity-days.json").read_bytes())["periods"][0]
    assert period["active_days"] is None
    assert period["reason"] == "source_metadata_unavailable"


@pytest.mark.parametrize("filename", ["manifest.json", "commits.jsonl"])
@pytest.mark.parametrize("change", ["modify", "replace"])
def test_input_change_while_reading_prevents_publication(tmp_path, monkeypatch, filename, change):
    source, _ = make_processed_run(tmp_path, {"commits": [
        record("commit", "1", "2026-02-01T00:00:00Z", sha="1")
    ]})
    original_check = metrics._check_finished_file
    original_open = Path.open

    if change == "replace":
        old_bytes = (source / filename).read_bytes()
        def replace_before_open(path, *args, **kwargs):
            if path == source / filename:
                replacement = path.with_suffix(".replacement")
                replacement.write_bytes(old_bytes + b" ")
                replacement.replace(path)
            return original_open(path, *args, **kwargs)
        monkeypatch.setattr(Path, "open", replace_before_open)

    def change_before_final_check(path, handle, initial):
        if path.name == filename:
            if change == "modify":
                with path.open("ab") as writer:
                    writer.write(b" ")
        return original_check(path, handle, initial)

    monkeypatch.setattr(metrics, "_check_finished_file", change_before_final_check)
    with pytest.raises(metrics.MetricsError, match="changed while (reading|opening)"):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert not (tmp_path / "curated" / "example__project" / "run-001" / "summary.json").exists()


@pytest.mark.parametrize("filename", ["manifest.json", "commits.jsonl"])
def test_earlier_input_changed_before_publication_is_rejected(tmp_path, monkeypatch, filename):
    source, _ = make_processed_run(tmp_path)
    original_check = metrics._check_finished_file

    def change_earlier_input(path, handle, initial):
        original_check(path, handle, initial)
        if path.name == "releases.jsonl":
            with (source / filename).open("ab") as writer:
                writer.write(b" ")

    monkeypatch.setattr(metrics, "_check_finished_file", change_earlier_input)
    with pytest.raises(metrics.MetricsError, match="changed before publication"):
        metrics.calculate_metrics(source, tmp_path / "curated")
    assert not (tmp_path / "curated" / "example__project" / "run-001" / "summary.json").exists()
