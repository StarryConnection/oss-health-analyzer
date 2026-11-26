"""Validate fixed-head Commit segments from local public REST evidence.

The independent Git reference and archived HTTP bodies are local evidence.
Their hashes bind the dataset to those files without authenticating the origin.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

from project_health.commit_time import COMMITTED_TIME, GITHUB_SEGMENTED_COMMITS, github_committer_timestamp, github_timestamp
from project_health.ingestion.github_archived_pages import ArchivedGithubPageClient
from project_health.platforms import validate_repository_identity


REFERENCE_FILE = "commit-reference.tsv"
PAGE_DIRECTORY = "commit-pages"
_MAX_RECORDS = 500_000
_MAX_PAGES = 10_000
_MAX_OUTPUT_BYTES = 1024 * 1024 * 1024
_SHA = re.compile(r"[0-9a-f]{40}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_REPO_ID = re.compile(r"[1-9][0-9]*\Z")


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _stamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _utc(value):
    parsed = github_timestamp(value)
    if parsed is None or _stamp(parsed) != value:
        raise ValueError("invalid UTC timestamp in Commit segment proof")
    return parsed


def validate_commit_segments(value, *, identity=None, repo=None, window=None):
    """Validate the inline descriptor, which also travels with derived results."""
    fields = {"source", "schema_version", "request", "segments", "reference_sha256", "output_sha256", "byte_count", "record_count"}
    if (not isinstance(value, Mapping) or set(value) != fields or value["source"] != GITHUB_SEGMENTED_COMMITS
            or type(value["schema_version"]) is not int or value["schema_version"] != 1):
        raise ValueError("invalid segmented Commit proof")
    request = value["request"]
    request_fields = {"repository_id", "repository_path", "commit_time_basis", "anchor", "window_start", "window_end_exclusive"}
    if (not isinstance(request, Mapping) or set(request) != request_fields
            or not _matches(_REPO, request["repository_path"])
            or not _matches(_REPO_ID, request["repository_id"])
            or not _matches(_SHA, request["anchor"]) or request["commit_time_basis"] != COMMITTED_TIME):
        raise ValueError("invalid segmented Commit request")
    if repo is not None and request["repository_path"] != repo:
        raise ValueError("segmented Commit repository mismatch")
    if identity is not None:
        source = validate_repository_identity(identity)
        if (source["platform"], source["instance_url"], source["visibility"], source["remote_id"], source["path"]) != (
            "github", "https://github.com", "public", request["repository_id"], request["repository_path"],
        ):
            raise ValueError("segmented Commit repository identity mismatch")
    declared = {"start": request["window_start"], "end_exclusive": request["window_end_exclusive"]}
    if window is not None and declared != window:
        raise ValueError("segmented Commit request window mismatch")
    start, end = map(_utc, declared.values())
    if start >= end or start.year < 1970 or end.year >= 2100:
        raise ValueError("invalid segmented Commit window")
    for field, limit in (("byte_count", _MAX_OUTPUT_BYTES), ("record_count", _MAX_RECORDS)):
        if type(value[field]) is not int or not 0 <= value[field] <= limit:
            raise ValueError("invalid segmented Commit file bounds")
    if any(not _matches(_DIGEST, value[field]) for field in ("reference_sha256", "output_sha256")):
        raise ValueError("invalid segmented Commit digest")
    segments = value["segments"]
    if not isinstance(segments, list) or not segments or len(segments) > _MAX_PAGES:
        raise ValueError("missing Commit segments")
    page_count = 0
    checked_segments = []
    for segment in segments:
        if not isinstance(segment, Mapping) or set(segment) != {"end_exclusive", "page_sha256"}:
            raise ValueError("invalid Commit segment")
        stop = _utc(segment["end_exclusive"])
        digests = segment["page_sha256"]
        if (not start < stop <= end or not isinstance(digests, list) or not digests
                or len(digests) > _MAX_PAGES - page_count or any(not _matches(_DIGEST, digest) for digest in digests)):
            raise ValueError("invalid Commit segment boundary or pages")
        page_count += len(digests)
        start = stop
        checked_segments.append({"end_exclusive": segment["end_exclusive"], "page_sha256": list(digests)})
    if start != end:
        raise ValueError("Commit segments do not cover the requested window")
    return {**value, "request": dict(request), "segments": checked_segments}


def require_segment_collection(proof, stats, *, page_key="page_count"):
    count = sum(len(segment["page_sha256"]) for segment in proof["segments"])
    if (stats.get("status") != "complete" or stats.get("end_reached") is not True
            or type(stats.get(page_key)) is not int or stats[page_key] != count
            or type(stats.get("written")) is not int or stats["written"] != proof["record_count"]):
        raise ValueError("segmented Commit collection counts disagree")


def rebuild_commit_segments(proof, read_evidence, target):
    """Write the verified Commit bytes in original response order to a private file."""
    request = proof["request"]
    start, end = _utc(request["window_start"]), _utc(request["window_end_exclusive"])
    reference = read_evidence(Path(REFERENCE_FILE), 64 * 1024 * 1024, proof["reference_sha256"])
    expected = {}
    for line in reference.decode("utf-8").splitlines():
        identity, time = line.split("\t")
        moment = _utc(time)
        if (not _matches(_SHA, identity) or identity in expected or not start <= moment < end
                or len(expected) >= _MAX_RECORDS):
            raise ValueError("invalid fixed-head Commit reference")
        expected[identity] = moment
    if len(expected) != proof["record_count"]:
        raise ValueError("fixed-head Commit reference count differs")
    fetched = byte_count = 0
    digest = sha256()
    for index, segment in enumerate(proof["segments"], 1):
        stop = _utc(segment["end_exclusive"])
        digests = segment["page_sha256"]
        client = ArchivedGithubPageClient(read_evidence, PAGE_DIRECTORY, digests, prefix=f"{index:04d}-")
        pages = client.stream_pages(
            f"/repos/{request['repository_path']}/commits",
            params={"sha": request["anchor"], "per_page": 100, "since": _stamp(start - timedelta(seconds=1)), "until": _stamp(stop)},
            max_pages=len(digests), pagination_alias=f"/repositories/{request['repository_id']}/commits",
        )
        for page in pages:
            fetched += len(page["records"])
            for record in page["records"]:
                moment = github_committer_timestamp(record)
                if moment is None or not _matches(_SHA, record.get("sha")):
                    raise ValueError("archived Commit identity or date is invalid")
                if not start <= moment < stop:
                    continue
                if expected.pop(record["sha"], None) != moment:
                    raise ValueError("archived Commit differs from the fixed-head reference")
                line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
                byte_count += len(line)
                if byte_count > proof["byte_count"]:
                    raise ValueError("segmented Commit output exceeds its proof")
                target.write(line)
                digest.update(line)
        if client.page != len(digests):
            raise ValueError("extra Commit archives after the terminal page")
        start = stop
    if expected or byte_count != proof["byte_count"] or digest.hexdigest() != proof["output_sha256"]:
        raise ValueError("segmented Commit output does not match the proof")
    target.seek(0)
    return fetched
