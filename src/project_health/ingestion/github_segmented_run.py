"""Validate a fixed-head plan and publish one independently verified raw run.

The reference file is an independent input, not evidence of its own origin.
Each failed collection leaves a private attempt directory for diagnosis.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import tempfile

from project_health.analytics.metrics import MetricsError, _publish_directory_without_replace
from project_health.analytics.resource_provenance import verified_resource_page_snapshots
from project_health.commit_time import COMMITTED_TIME, GITHUB_COMMITTED_TIME_FIELD, github_timestamp
from project_health.ingestion.github_commit_segments import validate_commit_segments
from project_health.ingestion.github_segmented_collector import collect_segmented_commits
from project_health.ingestion.storage import RunStorage
from project_health.platforms import repository_identity
from project_health.processing.normalizer import _platform_collection_evidence

_PLAN_LIMIT = 1024 * 1024
_PROOF_LIMIT = 4 * 1024 * 1024
_REFERENCE_LIMIT = 64 * 1024 * 1024
_HEX40 = re.compile(r"[0-9a-f]{40}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[1-9][0-9]*\Z")


@dataclass(frozen=True)
class SegmentedPlan:
    identity: dict
    window_start: str
    window_end_exclusive: str
    anchor: str
    segment_ends: tuple[str, ...]
    reference_bytes: bytes


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate plan field")
        obj[key] = value
    return obj


def _bounded_file(path: Path, limit: int) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError("plan input exceeds limit")
    return data


def _utc(value):
    parsed = github_timestamp(value)
    if parsed is None or parsed.isoformat(timespec="seconds").replace("+00:00", "Z") != value:
        raise ValueError("invalid plan timestamp")
    return parsed


def load_segmented_plan(path: Path, request) -> SegmentedPlan:
    """Load bounded inputs and bind them to the CLI request before any API call."""
    path = Path(path)
    try:
        obj = json.loads(_bounded_file(path, _PLAN_LIMIT), object_pairs_hook=_unique_object)
        fields = {"schema_version", "repository", "repository_id", "window_start",
                  "window_end_exclusive", "anchor", "segment_ends", "reference"}
        if (not isinstance(obj, dict) or set(obj) != fields or type(obj["schema_version"]) is not int
                or obj["schema_version"] != 1 or obj["repository"] != request.repo
                or not isinstance(obj["repository_id"], str) or not _ID.fullmatch(obj["repository_id"])
                or not isinstance(obj["anchor"], str) or not _HEX40.fullmatch(obj["anchor"])):
            raise ValueError("invalid segmented plan")
        start = request.window_start.isoformat(timespec="seconds").replace("+00:00", "Z")
        end = request.window_end.isoformat(timespec="seconds").replace("+00:00", "Z")
        if obj["window_start"] != start or obj["window_end_exclusive"] != end:
            raise ValueError("plan window differs from request")
        previous = _utc(start)
        end_time = _utc(end)
        if previous.year < 1970 or end_time.year >= 2100:
            raise ValueError("plan window outside supported bounds")
        ends = obj["segment_ends"]
        if not isinstance(ends, list) or not 1 <= len(ends) <= 10000:
            raise ValueError("invalid plan segments")
        for boundary in ends:
            current = _utc(boundary)
            if not previous < current <= end_time:
                raise ValueError("invalid plan boundary")
            previous = current
        if previous != end_time:
            raise ValueError("plan does not cover window")
        ref = obj["reference"]
        if (not isinstance(ref, dict) or set(ref) != {"path", "sha256"}
                or not isinstance(ref["path"], str) or not ref["path"] or "\x00" in ref["path"]
                or not isinstance(ref["sha256"], str) or not _HEX64.fullmatch(ref["sha256"])):
            raise ValueError("invalid plan reference")
        reference = _bounded_file(path.parent / ref["path"], _REFERENCE_LIMIT)
        if sha256(reference).hexdigest() != ref["sha256"]:
            raise ValueError("reference digest differs")
        identity = repository_identity("github", "https://github.com", obj["repository_id"], request.repo, "public")
        if identity["path"] != request.repo:
            raise ValueError("repository is not canonical")
        return SegmentedPlan(identity, start, end, obj["anchor"], tuple(ends), reference)
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid segmented plan") from exc


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def collect_segmented_run(client, request, plan: SegmentedPlan, *, cancel_check=None) -> Path:
    """Collect privately, replay evidence, then publish without replacement."""
    if client.base_url != "https://api.github.com" or getattr(client, "token", None):
        raise ValueError("segmented collection requires anonymous GitHub")
    if request.per_page != 100 or not 1 <= request.max_pages <= 10000:
        raise ValueError("invalid segmented collection limits")
    # Defend the library entry point as well as the CLI against a mismatched plan.
    if (plan.identity["path"] != request.repo
            or plan.window_start != request.window_start.isoformat(timespec="seconds").replace("+00:00", "Z")
            or plan.window_end_exclusive != request.window_end.isoformat(timespec="seconds").replace("+00:00", "Z")):
        raise ValueError("plan differs from request")
    repository_dir = request.output_dir / plan.identity["repository_id"]
    repository_dir.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + secrets.token_hex(4)
    staging = Path(tempfile.mkdtemp(prefix=".segmented-", dir=repository_dir))
    target = staging / "run"
    started = _now()
    result = collect_segmented_commits(
        client, target, identity=plan.identity, window_start=plan.window_start,
        window_end_exclusive=plan.window_end_exclusive, segment_ends=plan.segment_ends,
        anchor=plan.anchor, reference_bytes=plan.reference_bytes, max_pages=request.max_pages,
        cancel_check=cancel_check,
    )
    proof = validate_commit_segments(result.proof, identity=plan.identity, repo=request.repo,
                                     window={"start": plan.window_start, "end_exclusive": plan.window_end_exclusive})
    if (proof["request"]["anchor"] != plan.anchor
            or [s["end_exclusive"] for s in proof["segments"]] != list(plan.segment_ends)
            or proof["reference_sha256"] != sha256(plan.reference_bytes).hexdigest()
            or type(result.fetched) is not int or result.fetched < proof["record_count"]
            or json.loads(_bounded_file(target / "proof.json", _PROOF_LIMIT), object_pairs_hook=_unique_object) != proof):
        raise ValueError("collected result differs from plan")
    completed = _now()
    pages = sum(len(segment["page_sha256"]) for segment in proof["segments"])
    resources = {"repository": {"path": None, "requests": 1, "pages": 1, "fetched": 1,
                                 "written": 0, "skipped": 0, "status": "complete",
                                 "end_reached": True, "time_field": None, "snapshot_at": started}}
    resources["commits"] = {"path": "commits.jsonl", "requests": pages, "pages": pages,
                            "fetched": result.fetched, "written": proof["record_count"],
                            "skipped": result.fetched - proof["record_count"], "status": "complete",
                            "end_reached": True, "time_field": GITHUB_COMMITTED_TIME_FIELD,
                            "snapshot_at": completed}
    for name in ("issues", "pull_requests", "contributors", "releases"):
        resources[name] = {"path": f"{name}.jsonl", "requests": 0, "pages": 0, "fetched": 0,
                           "written": 0, "skipped": 0, "status": "unavailable",
                           "end_reached": False, "reason": "not_collected_by_segmented_mode"}
    manifest = {"schema_version": 2, "status": "partial_failure", "repo": request.repo,
                "since": request.since.isoformat(), "until": request.until.isoformat(),
                "window": {"start": plan.window_start, "end_exclusive": plan.window_end_exclusive},
                "api_url": "https://api.github.com", "started_at": started, "completed_at": completed,
                "commit_time_basis": COMMITTED_TIME, "repository_identity": plan.identity,
                "repository_detail": result.repository_detail, "resources": resources,
                "collection_parameters": {"per_page": 100, "max_pages": request.max_pages},
                "resource_provenance": {"schema_version": 1, "resources": {"commits": proof}}}
    _platform_collection_evidence(manifest)
    with verified_resource_page_snapshots(manifest, target, source_run_id=run_id) as (_, verified):
        if set(verified) != {"commits"}:
            raise ValueError("Commit proof verification failed")
    if cancel_check is not None and cancel_check():
        raise ValueError("segmented collection cancelled")
    RunStorage(target).write_manifest(manifest)
    if cancel_check is not None and cancel_check():
        raise ValueError("segmented collection cancelled")
    destination = repository_dir / run_id
    try:
        _publish_directory_without_replace(target, destination)
    except MetricsError as exc:
        raise ValueError("atomic publication unavailable") from exc
    try:
        staging.rmdir()
    except OSError:
        # Publication has already succeeded; an empty staging directory is harmless.
        pass
    return destination
