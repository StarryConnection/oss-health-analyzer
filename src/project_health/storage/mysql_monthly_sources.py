"""Prepare a verified, disposable source bundle for monthly storage."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime
from pathlib import Path

from project_health.analytics.active_development_days import validate_active_days
from project_health.analytics.commit_activity import CommitActivity, validate_commit_activity
from project_health.analytics.coverage import build_coverage
from project_health.analytics.issue_maintenance import build_issue_maintenance, validate_issue_maintenance
from project_health.analytics.metrics import _build_source_metadata
from project_health.commit_time import GITHUB_COMMITTED_TIME_FIELD, LEGACY_COMMIT_TIME, github_committer_timestamp, github_timestamp, segmented_commit_entry, validate_github_v1_commit_time_basis, validate_github_v1_raw_commit_time_basis
from project_health.analytics.release_timing import build_release_timing, validate_release_timing
from project_health.ingestion.release_history import validate_release_history
from project_health.ingestion.github_contributor_snapshot import contributor_snapshot_entry
from project_health.platforms import validate_repository_identity
from project_health.processing.normalizer import (
    ProcessingError, complete_github_month_window, validate_raw_issue_history, validate_raw_pr_merge_history,
)
from project_health.storage.monthly_partitions import (
    PartitionError, _check_path, _read_index, _read_partition, create_monthly_projection,
)
from project_health.storage.raw_monthly_partitions import (
    _loads, _read, create_raw_monthly_projection, reconstruct_raw_from_reader, verify_raw_from_reader,
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare_bundle(raw_run: Path, processed_run: Path, curated_run: Path, staging: Path) -> dict:
    """Rebuild and verify projections in an already-created empty private directory.

    Integrity checks bind local bytes; they do not authenticate their origin.
    """
    raw_run, processed_run, curated_run, staging = map(Path, (raw_run, processed_run, curated_run, staging))
    for path in (raw_run, processed_run, curated_run, staging):
        _check_path(path)
        if not path.is_dir():
            raise PartitionError("run and staging paths must be directories")
    if any(staging.iterdir()):
        raise PartitionError("staging directory must be empty")
    resolved = [path.resolve() for path in (raw_run, processed_run, curated_run, staging)]
    for i, left in enumerate(resolved):
        for right in resolved[i + 1:]:
            if left == right or left in right.parents or right in left.parents:
                raise PartitionError("run and staging paths must not overlap")
    run_id = raw_run.name
    if not run_id or processed_run.name != run_id or curated_run.name != run_id:
        raise PartitionError("run directory identity mismatch")
    raw_manifest_bytes = _read(raw_run / "manifest.json")
    manifest = _loads(raw_manifest_bytes)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("repo"), str) or not manifest["repo"]:
        raise PartitionError("invalid raw identity")
    repo = manifest["repo"]
    version = manifest.get("schema_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise PartitionError("invalid raw schema")
    identity = validate_repository_identity(manifest.get("repository_identity")) if version == 2 else None
    if identity is not None and identity["path"] != repo:
        raise PartitionError("raw repository identity mismatch")
    if version == 1 and "repository_identity" in manifest:
        raise PartitionError("unexpected repository identity")
    api_url = manifest.get("api_url", "")
    if not isinstance(api_url, str):
        raise PartitionError("invalid raw api_url")
    repository_key = identity["repository_id"] if identity else "github-legacy-" + _sha((api_url + "\n" + repo.casefold()).encode("utf-8"))
    expected = dict(expected_repo=repo, expected_run_id=run_id, expected_repository_identity=identity)
    create_raw_monthly_projection(raw_run, staging / "raw", **expected)
    create_monthly_projection(processed_run, staging / "processed", kind="processed", **expected)
    create_monthly_projection(curated_run, staging / "metrics", kind="metrics", **expected)

    raw = staging / "raw"
    raw_index_bytes = _read(raw / "projection.json", 32 * 1024 * 1024)
    raw_index = _loads(raw_index_bytes)
    raw_manifest = _read(raw / "manifest.json")
    def raw_reader(name, limit):
        if name == "projection.json":
            return raw_index_bytes
        if name == "manifest.json":
            return raw_manifest
        return _read(raw.joinpath(*name.split("/")), limit)
    if reconstruct_raw_from_reader(raw_reader, "manifest") != raw_manifest_bytes:
        raise PartitionError("raw manifest changed")
    if not isinstance(raw_index, dict) or not isinstance(raw_index.get("resources"), dict):
        raise PartitionError("invalid raw projection index")
    expected_hashes = {"raw/manifest.json": _sha(raw_manifest), "raw/projection.json": _sha(raw_index_bytes)}
    expected_sizes = {"raw/manifest.json": len(raw_manifest), "raw/projection.json": len(raw_index_bytes)}
    for resource, entry in raw_index["resources"].items():
        verify_raw_from_reader(raw_reader, resource)
        for bucket, evidence in entry["files"].items():
            name = f"raw/{bucket}/{resource}.jsonl"
            expected_hashes[name] = evidence["sha256"]
            expected_sizes[name] = evidence["bytes"]

    indexes = {}
    for kind in ("processed", "metrics"):
        projection = staging / kind
        index_bytes = _read(projection / "projection.json")
        index = _read_index(projection)
        if _loads(index_bytes) != index or _read(projection / "projection.json") != index_bytes:
            raise PartitionError("projection index changed")
        indexes[kind] = index
        expected_hashes[f"{kind}/projection.json"] = _sha(index_bytes)
        expected_sizes[f"{kind}/projection.json"] = len(index_bytes)
    summary_bytes = _read(curated_run / "summary.json")
    metrics_bytes = _read(curated_run / "metrics.jsonl")
    index = indexes["metrics"]
    if _sha(summary_bytes) != index["source_sha256"]["summary.json"] or _sha(metrics_bytes) != index["source_sha256"]["metrics.jsonl"]:
        raise PartitionError("curated source changed")
    summary = _loads(summary_bytes)
    if summary != index["source_metadata"]:
        raise PartitionError("curated metadata changed")
    rows = [_loads(line) for line in metrics_bytes.splitlines()]
    coverage = build_coverage(summary, rows)
    processed_index = indexes["processed"]
    segment_entries = tuple(map(segmented_commit_entry, (manifest, processed_index["source_metadata"], summary.get("source") or {})))
    if any(entry is not None for entry in segment_entries):
        if segment_entries[0] is None or not (segment_entries[0] == segment_entries[1] == segment_entries[2]):
            raise PartitionError("segmented Commit proof differs across stored layers")
        _check_segmented_commit_dates(staging, raw_index, processed_index)
    snapshot_entries = tuple(map(contributor_snapshot_entry, (manifest, processed_index["source_metadata"], summary.get("source") or {})))
    if any(entry is not None for entry in snapshot_entries):
        if snapshot_entries[0] is None or not (snapshot_entries[0] == snapshot_entries[1] == snapshot_entries[2]):
            raise PartitionError("contributor snapshot proof differs across stored layers")
        _check_contributor_snapshot(staging, processed_index, snapshot_entries[0])
    if version == 1:
        metadata = processed_index["source_metadata"]
        source = summary.get("source") or {}
        try:
            raw_basis = validate_github_v1_raw_commit_time_basis(manifest)
            processed_basis = validate_github_v1_commit_time_basis(
                metadata, (metadata.get("source_collection") or {}).get("commits", {}),
            )
        except (TypeError, ValueError, AttributeError) as exc:
            raise PartitionError("commit time evidence is invalid") from exc
        if raw_basis != processed_basis or raw_basis != source.get("commit_time_basis", LEGACY_COMMIT_TIME):
            raise PartitionError("commit time basis differs across stored layers")
        complete = source.get("complete_month_window")
        if (complete != metadata.get("complete_month_window")
                or (complete is not None and complete != complete_github_month_window(manifest))):
            raise PartitionError("complete month window differs across stored layers")
    accumulator = _commit_activity_accumulator(processed_index, summary, rows)
    for kind, index in indexes.items():
        for name, evidence in index["files"].items():
            relative = Path(name)
            records = _read_partition(staging / kind, index, relative)
            if accumulator is not None and kind == "processed" and relative.name == "commits.jsonl":
                for record in records:
                    accumulator.observe(record)
            expected_hashes[f"{kind}/{name}"] = evidence["sha256"]
    if accumulator is not None:
        digest = processed_index["source_sha256"]["commits.jsonl"]
        if accumulator.build(summary, rows, digest) != summary["commit_activity"]:
            raise PartitionError("commit activity differs from the stored source")
    if validate_release_timing(summary, rows) is not None:
        processed_meta = processed_index["source_metadata"]
        history = validate_release_history(
            manifest.get("release_history"), repo=repo, run_id=run_id, repository_identity=identity,
        )
        if (raw_index["resources"].get("releases", {}).get("sha256") != history["releases_sha256"]
                or processed_meta.get("release_history") != history
                or processed_meta.get("release_history_processed_sha256") != processed_index["source_sha256"]["releases.jsonl"]
                or build_release_timing(rows, history) != summary["release_timing"]):
            raise PartitionError("release timing differs from the stored source")
    processed_meta = processed_index["source_metadata"]
    if "issue_history" in manifest or "issue_history" in processed_meta or "issue_maintenance" in summary:
        try:
            window = manifest["window"]
            start = datetime.fromisoformat(window["start"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(window["end_exclusive"].replace("Z", "+00:00"))
            history, remote_id = validate_raw_issue_history(
                manifest, repo=repo, source_run_id=run_id, window_start=start, window_end=end,
                collected_at=manifest.get("completed_at") or manifest.get("started_at"), schema_version=version,
            )
            if (history is None or processed_meta.get("issue_history") != history
                    or processed_meta.get("issue_history_repository_id") != remote_id
                    or validate_issue_maintenance(summary, rows) is None
                    or build_issue_maintenance(rows, history, window_start=start, window_end=end) != summary["issue_maintenance"]):
                raise ValueError("inconsistent issue evidence")
        except (KeyError, TypeError, ValueError, OverflowError, ProcessingError) as exc:
            raise PartitionError("issue maintenance differs from the stored source") from exc
    if ("pr_merge_history" in manifest or "pr_merge_history" in processed_meta
            or "pr_merge_history_repository_id" in processed_meta or "pr_merge_history" in summary):
        from project_health.analytics.pr_merge_history import build_pr_merge_summary, validate_pr_merge_summary

        try:
            window = manifest["window"]
            start = datetime.fromisoformat(window["start"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(window["end_exclusive"].replace("Z", "+00:00"))
            history = validate_raw_pr_merge_history(
                manifest, repo=repo, source_run_id=run_id, window_start=start, window_end=end,
                collected_at=manifest.get("completed_at") or manifest.get("started_at"), schema_version=version,
            )
            if (history is None or processed_meta.get("pr_merge_history") != history
                    or processed_meta.get("pr_merge_history_repository_id") != history["repository_id"]
                    or validate_pr_merge_summary(summary, rows) is None
                    or build_pr_merge_summary(history) != summary["pr_merge_history"]):
                raise ValueError("inconsistent PR merge history")
        except (KeyError, TypeError, ValueError, OverflowError, ProcessingError) as exc:
            raise PartitionError("PR merge history differs from the stored source") from exc
    for name, data in (("summary.json", summary_bytes), ("metrics.jsonl", metrics_bytes)):
        (staging / "metrics" / name).write_bytes(data)
        expected_hashes[f"metrics/{name}"] = _sha(data)
        expected_sizes[f"metrics/{name}"] = len(data)
    activity = curated_run / "activity-days.json"
    _check_path(activity)
    if os.path.lexists(activity):
        activity_bytes = _read(activity, 16 * 1024 * 1024)
        try:
            extension = validate_active_days(activity_bytes, summary_bytes, metrics_bytes, summary, rows)
        except ValueError as exc:
            raise PartitionError("active-day evidence does not match the stored source or processed commits") from exc
        if extension["processed_commits_sha256"] != processed_index["source_sha256"]["commits.jsonl"]:
            raise PartitionError("active-day processed commits mismatch")
        (staging / "metrics" / "activity-days.json").write_bytes(activity_bytes)
        expected_hashes["metrics/activity-days.json"] = _sha(activity_bytes)
        expected_sizes["metrics/activity-days.json"] = len(activity_bytes)

    files = {}
    allowed = set(expected_hashes)
    for name in sorted(allowed):
        path = staging.joinpath(*name.split("/"))
        data = _read(path)
        digest = _sha(data)
        if digest != expected_hashes[name] or (name in expected_sizes and len(data) != expected_sizes[name]):
            raise PartitionError("bundle file changed after validation")
        files[name] = {"size": len(data), "sha256": digest}
    found, found_dirs = set(), set()
    expected_dirs = {parent.as_posix() for name in allowed for parent in Path(name).parents if parent != Path(".")}
    for root, dirs, filenames in os.walk(staging, followlinks=False):
        for name in dirs + filenames:
            _check_path(Path(root) / name)
        for name in dirs:
            found_dirs.add((Path(root) / name).relative_to(staging).as_posix())
        for name in filenames:
            found.add((Path(root) / name).relative_to(staging).as_posix())
    if found != allowed or found_dirs != expected_dirs:
        raise PartitionError("unexpected or missing bundle file")
    return {"schema_version": 1, "repository_key": repository_key, "repo": repo,
            "source_run_id": run_id, "repository_identity": identity, "coverage": coverage, "files": files}


def _check_segmented_commit_dates(staging: Path, raw_index: dict, processed_index: dict) -> None:
    raw_files = {bucket + "/commits.jsonl" for bucket in raw_index["resources"]["commits"]["files"]}
    processed_files = {name for name in processed_index["files"] if name.endswith("/commits.jsonl")}
    if processed_files != raw_files:
        raise PartitionError("segmented raw and processed Commit months differ")
    for name in raw_files:
        relative = Path(name)
        raw = _read(staging / "raw" / relative)
        expected = {row["sha"]: github_committer_timestamp(row) for row in map(_loads, raw.splitlines())}
        records = _read_partition(staging / "processed", processed_index, relative)
        if len(expected) != len(records) or any(
            row.get("event_time_basis") != GITHUB_COMMITTED_TIME_FIELD
            or github_timestamp(row.get("event_time")) != expected.pop(row.get("sha"), None)
            for row in records
        ) or expected:
            raise PartitionError("segmented Commit timestamps differ across stored layers")


def _commit_activity_accumulator(index: dict, summary: dict, rows: list[dict]) -> CommitActivity | None:
    try:
        if validate_commit_activity(summary, rows) is None:
            return None
        metadata = index["source_metadata"]
        window = metadata["window"]
        start = datetime.fromisoformat(window["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(window["end_exclusive"].replace("Z", "+00:00"))
        source = _build_source_metadata(metadata, window_start=start, window_end=end,
                                        schema_version=summary["schema_version"])
        if source != summary["source"]:
            raise ValueError("commit coverage differs from the processed manifest")
        return CommitActivity(summary.get("repository_identity"), start, end)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise PartitionError("commit activity differs from the stored source") from exc


def _check_contributor_snapshot(staging: Path, processed_index: dict, proof: dict) -> None:
    raw_path = staging / "raw" / "snapshot" / "contributors.jsonl"
    raw_rows = list(map(_loads, _read(raw_path).splitlines())) if proof["record_count"] else []
    cooked = _read_partition(staging / "processed", processed_index, Path("snapshots") / "contributors.jsonl")
    expected = {row["id"]: row for row in raw_rows}
    if len(expected) != len(cooked) or any(
        row.get("event_time") is not None
        or row.get("collected_at") != proof["snapshot_at"]
        or row.get("raw") != expected.pop(row.get("user_id"), None)
        or row.get("login") != row["raw"].get("login")
        or row.get("contributions") != row["raw"].get("contributions")
        for row in cooked
    ) or expected:
        raise PartitionError("contributor snapshot rows differ across stored layers")
