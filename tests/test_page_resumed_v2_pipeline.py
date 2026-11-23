"""Consumer boundaries for page-resumed v2 source data."""

import json
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest

from project_health.processing import normalizer
from project_health.platforms import repository_identity
from project_health.analytics.metrics import calculate_metrics, MetricsError
from project_health.ingestion.collector import RepositoryCollector
from project_health.ingestion.github_client import GitHubApiError
from test_public_commit_resume_v4 import commit, req
from test_page_resumed_v2_producer import V2Client as Client


def _metadata(**overrides):
    values = dict(
        repo="owner/repo", source_run_id="run-1",
        window_start=datetime(2024, 1, 1, tzinfo=timezone.utc),
        window_end=datetime(2024, 2, 1, tzinfo=timezone.utc),
        collected_at="2024-02-01T00:00:00Z", schema_version=2,
        repository_identity=repository_identity("github", "https://github.com", 42, "owner/repo", "public"),
        source_status="partial_failure",
        collection_evidence={name: {"status": "incomplete", "end_reached": False,
                                    "reason": "pagination_drift_unknown" if name == "commits" else "pagination_completion_unverified"}
                             for name in normalizer.RESOURCE_FILES},
        resource_provenance={"resources": {"commits": {"source": "page_resumed"}}},
        verified_commits_bytes=(json.dumps({"sha": "verified", "commit": {"author": {"date": "2024-01-02T00:00:00Z"}}}) + "\n").encode(),
    )
    values.update(overrides)
    return normalizer.SourceMetadata(**values)


@pytest.mark.parametrize("overrides", [
    {"schema_version": 1}, {"source_status": "success"},
    {"verified_commits_bytes": None},
    {"collection_evidence": {"commits": {"status": "complete"}}},
])
def test_page_consumer_rejects_unsafe_metadata(tmp_path, monkeypatch, overrides):
    source = tmp_path / "raw"
    source.mkdir()
    monkeypatch.setattr(normalizer, "_read_source_metadata", lambda _source, _snapshots: _metadata(**overrides))
    with pytest.raises(normalizer.ProcessingError, match="pending partial-metrics"):
        normalizer.process_run(source, tmp_path / "processed")


def test_page_consumer_uses_verified_bytes(tmp_path, monkeypatch):
    source = tmp_path / "raw"
    source.mkdir()
    for filename in normalizer.RESOURCE_FILES.values():
        (source / filename).write_text("", encoding="utf-8")
    (source / "commits.jsonl").write_text('{"sha":"unverified"}\n', encoding="utf-8")
    monkeypatch.setattr(normalizer, "_read_source_metadata", lambda _source, _snapshots: _metadata())
    output = normalizer.process_run(source, tmp_path / "processed")
    rows = [json.loads(line) for line in (output / "commits.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["sha"] for row in rows] == ["verified"]


def test_page_layout_requires_page_provenance_before_writing(tmp_path, monkeypatch):
    source = tmp_path / 'raw'
    source.mkdir()
    metadata = _metadata(resource_provenance=None, verified_commits_bytes=None)
    monkeypatch.setattr(normalizer, '_read_source_metadata', lambda _source, _snapshots: metadata)
    with pytest.raises(normalizer.ProcessingError, match='not a verified page-resumed'):
        normalizer.process_run(source, tmp_path / 'processed',
                               expected_identity=metadata.repository_identity,
                               expected_source_status='partial_failure', require_page_resumed=True)
    assert not (tmp_path / 'processed').exists()


def _real_resumed_run(tmp_path):
    first = RepositoryCollector(Client([([commit(1)], True), GitHubApiError("offline")]))
    with pytest.raises(GitHubApiError):
        first.collect(req(tmp_path), public_commit_pages=True, page_resume_v2=True)
    return RepositoryCollector(Client([([commit(2)], False)])).collect(
        req(tmp_path), public_commit_pages=True, page_resume_v2=True,
        resume_commit_run=first.last_run_dir,
    )


def test_real_page_evidence_reaches_v2_partial_metrics(tmp_path):
    raw = _real_resumed_run(tmp_path)
    raw_manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    processed = normalizer.process_run(raw, tmp_path / "processed")
    normalized = [json.loads(line) for line in (processed / "commits.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["sha"] for row in normalized] == [commit(1)["sha"], commit(2)["sha"]]
    curated = calculate_metrics(processed, tmp_path / "curated")
    rows = [json.loads(line) for line in (curated / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    summary = json.loads((curated / "summary.json").read_text(encoding="utf-8"))
    assert rows and all(row["commit_count"] is None and row["active_contributor_count"] is None for row in rows)
    assert summary["totals"]["commit_count"] is None
    assert summary["totals"]["active_contributor_peak"] is None
    assert summary["source"]["resources"]["commits"]["collection"]["status"] == "incomplete"
    assert summary["source"]["resource_provenance"]["resources"]["commits"] == raw_manifest["resource_provenance"]["resources"]["commits"]
    assert summary["repository_identity"] == raw_manifest["repository_identity"]


def test_page_resumed_raw_layout_runs_through_batch_pipeline(tmp_path):
    from project_health.pipeline import PipelineError, _load_batch_manifest, run_batch_pipeline

    raw_root = tmp_path / 'raw'
    raw = _real_resumed_run(raw_root)
    source = json.loads((raw / 'manifest.json').read_text(encoding='utf-8'))
    identity = source['repository_identity']
    batch = raw_root / 'batches' / 'batch-1' / 'manifest.json'
    batch.parent.mkdir(parents=True)
    batch.write_text(json.dumps({
        'schema_version': 2, 'batch_id': 'batch-1', 'status': 'partial_failure',
        'platform': 'github', 'instance_url': identity['instance_url'],
        'items': [{'repo': identity['path'], 'status': 'partial_failure',
                   'repository_identity': identity, 'run_id': raw.name,
                   'run_directory': f'{raw.parent.name}/{raw.name}'}],
    }), encoding='utf-8')
    report = run_batch_pipeline(batch, raw_root, tmp_path / 'processed', tmp_path / 'curated', tmp_path / 'report.json')
    item = json.loads(report.read_text(encoding='utf-8'))['items'][0]
    assert item['status'] == 'partial_failure', item['errors']
    assert item['stages']['processing'] == item['stages']['metrics'] == 'success'
    assert item['processed_directory'] == f"{identity['repository_id']}/{raw.name}"
    assert item['curated_directory'] == item['processed_directory']
    summary = json.loads((tmp_path / 'curated' / item['curated_directory'] / 'summary.json').read_text(encoding='utf-8'))
    assert summary['totals']['commit_count'] is None
    assert summary['source']['resources']['commits']['collection']['status'] == 'incomplete'
    invalid = json.loads(batch.read_text(encoding='utf-8'))
    invalid['items'][0]['status'] = 'success'
    batch.write_text(json.dumps(invalid), encoding='utf-8')
    with pytest.raises(PipelineError, match='run_directory'):
        _load_batch_manifest(batch, raw_root)


def test_real_verified_snapshot_is_consumed_if_raw_file_changes(tmp_path, monkeypatch):
    raw = _real_resumed_run(tmp_path)
    validate = normalizer.verified_resource_page_snapshots

    @contextmanager
    def validate_then_replace(manifest, directory, *, source_run_id):
        with validate(manifest, directory, source_run_id=source_run_id) as result:
            (directory / "commits.jsonl").write_text('{}\n', encoding="utf-8")
            yield result

    monkeypatch.setattr(normalizer, "verified_resource_page_snapshots", validate_then_replace)
    processed = normalizer.process_run(raw, tmp_path / "processed")
    rows = [json.loads(line) for line in (processed / "commits.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["sha"] for row in rows] == [commit(1)["sha"], commit(2)["sha"]]


@pytest.mark.parametrize("change", ["success", "complete", "tampered", "missing"])
def test_real_page_evidence_rejects_false_or_changed_source(tmp_path, change):
    raw = _real_resumed_run(tmp_path)
    path = raw / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if change == "success":
        manifest["status"] = "success"
    elif change == "complete":
        manifest["resources"]["commits"]["status"] = "complete"
    elif change == "tampered":
        (raw / "commits.jsonl").write_text("{}\n", encoding="utf-8")
    else:
        (raw / "commits.jsonl").unlink()
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(normalizer.ProcessingError):
        normalizer.process_run(raw, tmp_path / "processed")


@pytest.mark.parametrize("field,value", [("source_status", "success"), ("commit_status", "complete"), ("schema_version", 1)])
def test_metrics_rejects_falsified_page_status(tmp_path, field, value):
    processed = normalizer.process_run(_real_resumed_run(tmp_path), tmp_path / "processed")
    path = processed / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if field == "commit_status":
        manifest["source_collection"]["commits"]["status"] = value
    else:
        manifest[field] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MetricsError):
        calculate_metrics(processed, tmp_path / "curated")


@pytest.mark.parametrize("resource", list(normalizer.RESOURCE_FILES))
@pytest.mark.parametrize("field,value", [("status", "complete"), ("end_reached", True), ("reason", "other")])
@pytest.mark.parametrize("stage", ["raw", "processed"])
def test_all_page_resources_reject_inconsistent_evidence(tmp_path, resource, field, value, stage):
    raw = _real_resumed_run(tmp_path)
    target = raw if stage == "raw" else normalizer.process_run(raw, tmp_path / "processed")
    path = target / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    entry = manifest["resources" if stage == "raw" else "source_collection"][resource]
    entry[field] = value
    if field == "status":
        entry["end_reached"] = True
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(normalizer.ProcessingError if stage == "raw" else MetricsError):
        if stage == "raw":
            normalizer.process_run(raw, tmp_path / "processed")
        else:
            calculate_metrics(target, tmp_path / "curated")


def test_metrics_rejects_missing_page_provenance_with_pending_markers(tmp_path):
    processed = normalizer.process_run(_real_resumed_run(tmp_path), tmp_path / "processed")
    path = processed / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    del manifest["resource_provenance"]["resources"]["commits"]
    manifest["source_collection"]["commits"].update(status="complete", end_reached=True)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MetricsError):
        calculate_metrics(processed, tmp_path / "curated")
