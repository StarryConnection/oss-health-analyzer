import json
import hashlib
import pytest
from datetime import datetime, timezone
from pathlib import Path

from project_health.processing import normalizer
from project_health.analytics.metrics import calculate_metrics, MetricsError
from project_health.ingestion.github_commit_page_rebuild import build_public_commit_request
from test_metrics import add_complete_source_evidence, make_processed_run


def test_normalizer_consumes_verified_page_snapshot_even_if_path_changes(tmp_path: Path, monkeypatch):
    source = tmp_path / "raw"
    source.mkdir()
    for filename in normalizer.RESOURCE_FILES.values():
        (source / filename).write_text("", encoding="utf-8")
    original = {"sha": "verified", "commit": {"author": {"date": "2025-01-10T00:00:00Z"}}}
    replacement = {"sha": "different", "commit": {"author": {"date": "2025-01-10T00:00:00Z"}}}
    snapshot = (json.dumps(original) + "\n").encode()
    metadata = normalizer.SourceMetadata(repo="owner/repo", source_run_id="run-1",
        window_start=datetime(2025, 1, 1, tzinfo=timezone.utc), window_end=datetime(2025, 2, 1, tzinfo=timezone.utc),
        collected_at="2025-02-01T00:00:00Z", verified_commits_bytes=snapshot)
    def validated_then_mutated(path, _snapshots):
        (path / "commits.jsonl").write_text(json.dumps(replacement) + "\n", encoding="utf-8")
        return metadata
    monkeypatch.setattr(normalizer, "_read_source_metadata", validated_then_mutated)
    result = normalizer.process_run(source, tmp_path / "processed")
    rows = [json.loads(line) for line in (result / "commits.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["sha"] for row in rows] == ["verified"]
    assert json.loads((source / "commits.jsonl").read_text(encoding="utf-8"))["sha"] == "different"


def test_verified_page_source_fails_closed_until_metrics_can_represent_partial(tmp_path, monkeypatch):
    source = tmp_path / "raw"
    source.mkdir()
    metadata = normalizer.SourceMetadata(repo="owner/repo", source_run_id="run-1",
        window_start=datetime(2025, 1, 1, tzinfo=timezone.utc), window_end=datetime(2025, 2, 1, tzinfo=timezone.utc),
        collected_at="2025-02-01T00:00:00Z", verified_commits_bytes=b"",
        resource_provenance={"resources": {"commits": {"source": "page_resumed"}}})
    monkeypatch.setattr(normalizer, "_read_source_metadata", lambda _source, _snapshots: metadata)
    with pytest.raises(normalizer.ProcessingError, match="pending partial-metrics"):
        normalizer.process_run(source, tmp_path / "processed")
    assert not (tmp_path / "processed").exists()


def test_metrics_refuses_page_source_even_if_processed_manifest_claims_success(tmp_path):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    end = datetime(2025, 2, 1, tzinfo=timezone.utc)
    source, _ = make_processed_run(tmp_path, window=("2025-01-01T00:00:00Z", "2025-02-01T00:00:00Z"))
    add_complete_source_evidence(source)
    path = source / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    request = build_public_commit_request(repo_id=42, repo="example/project", window_start=start, window_end=end, per_page=100, max_pages=5)
    request_digest = hashlib.sha256(json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    manifest["resource_provenance"] = {"schema_version": 1, "resources": {"commits": {
        "source": "page_resumed", "schema_version": 1, "request": request,
        "request_sha256": request_digest, "checkpoint_index_sha256": "b" * 64, "output_sha256": "c" * 64,
        "page_count": 1, "first_observed_at": "2025-02-01T00:00:00Z", "last_observed_at": "2025-02-01T00:00:00Z",
        "origin_run_ids": ["d" * 64], "source_run_id": None, "limitation": "pagination_drift_unknown"}}}
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MetricsError, match="pending partial-metrics"):
        calculate_metrics(source, tmp_path / "curated")
    assert not (tmp_path / "curated").exists()
    without_window = dict(manifest)
    without_window.pop("window")
    path.write_text(json.dumps(without_window), encoding="utf-8")
    with pytest.raises(MetricsError, match="pending partial-metrics"):
        calculate_metrics(source, tmp_path / "curated")
    manifest["source_collection"]["issues"] = None
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MetricsError, match="pending partial-metrics"):
        calculate_metrics(source, tmp_path / "curated")
    assert not (tmp_path / "curated").exists()
