"""Strict validators for optional resource provenance.

The provenance extension is intentionally independent from the core source
schema. Historical manifests without it remain unknown and are left unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager, ExitStack
import tempfile
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any, BinaryIO, Iterator
from urllib.parse import urlsplit

from project_health.commit_time import COMMITTED_TIME, GITHUB_SEGMENTED_COMMITS, validate_commit_time_basis
from project_health.ingestion.github_commit_page_rebuild import build_public_page_request, iter_rebuilt_resource_lines
from project_health.ingestion.github_commit_segments import rebuild_commit_segments, require_segment_collection, validate_commit_segments
from project_health.ingestion.github_contributor_snapshot import (
    GITHUB_CONTRIBUTOR_SNAPSHOT, contributor_snapshot_entry, rebuild_contributor_snapshot,
    require_contributor_collection, validate_contributor_snapshot,
)
from project_health.ingestion.github_client import GitHubApiError
from project_health.ingestion.github_page_checkpoint import GitHubPageCheckpointV4, PAGE_RESUME_COPY_MARKER, PageCheckpointError
from project_health.ingestion.resource_reuse import (
    RESOURCE_FILENAMES,
    ResourceReuseContractError,
    build_resource_reuse_contract,
    parameter_fingerprint,
    validate_request_descriptor,
)
from project_health.platforms import (
    DEFAULT_URLS,
    normalize_platform_repository,
    validate_repository_identity,
)


RESOURCE_PROVENANCE_SCHEMA_VERSION = 1

_ROOT_FIELDS = frozenset({"schema_version", "resources"})
_COLLECTED_FIELDS = frozenset({"source"})
_COLLECTED_REASON_FIELDS = frozenset({"source", "reason_code"})
_REUSED_FIELDS = frozenset(
    {
        "source",
        "source_run_id",
        "source_repository_identity",
        "source_snapshot_at",
        "reused_at",
        "source_sha256",
        "parameter_fingerprint",
    }
)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_HEX_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_FINGERPRINT = re.compile(r"^sha256:[a-f0-9]{64}$")

# These values are fixed reason codes emitted by resource_reuse.py and the
# collectors. Free-form exception text, URLs, paths, and credentials are never
# copied into public provenance.
_REASON_CODES = frozenset(
    {
        "page_resumed_not_reusable",
        "current_access_denied",
        "current_access_unverified",
        "repository_identity_mismatch",
        "repository_instance_unverified",
        "repository_path_unverified",
        "request_contract_unsupported",
        "request_parameters_invalid",
        "request_parameters_mismatch",
        "request_parameters_unknown",
        "request_parameters_unsupported",
        "resource_not_complete",
        "resource_unknown",
        "reuse_timestamp_invalid",
        "source_contract_invalid",
        "source_contract_missing",
        "source_contract_unsupported",
        "source_file_digest_mismatch",
        "source_file_evidence_invalid",
        "source_manifest_invalid",
        "source_manifest_mismatch",
        "source_path_unsafe",
        "source_run_id_invalid",
        "source_run_unfinished",
    }
)
_STABLE_IDENTITY_FIELDS = ("platform", "instance_url", "remote_id", "repository_id")


class ResourceProvenanceError(ValueError):
    """Raised when an optional provenance extension fails strict validation."""


def validate_resource_provenance_extension(
    value: Any,
    *,
    repository_identity: Mapping[str, Any] | None = None,
    repo: str | None = None,
) -> dict[str, Any]:
    """Validate a source-level provenance extension and return a safe copy.

    ``repository_identity`` is the containing summary's identity when known.
    It is deliberately not duplicated inside the source extension.
    """

    if not isinstance(value, Mapping):
        raise ResourceProvenanceError("resource provenance fields are invalid")
    if set(value) - _ROOT_FIELDS:
        raise ResourceProvenanceError("resource provenance fields are unsupported")
    if set(value) != _ROOT_FIELDS:
        raise ResourceProvenanceError("resource provenance fields are invalid")
    version = value.get("schema_version")
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version not in {RESOURCE_PROVENANCE_SCHEMA_VERSION, 2}
    ):
        raise ResourceProvenanceError("resource provenance version is unsupported")
    resources = value.get("resources")
    if not isinstance(resources, Mapping):
        raise ResourceProvenanceError("resource provenance resources are invalid")
    if any(not isinstance(name, str) or name not in RESOURCE_FILENAMES for name in resources):
        raise ResourceProvenanceError("resource provenance resource is unsupported")

    if version == 2 and set(resources) != set(RESOURCE_FILENAMES):
        raise ResourceProvenanceError("resource provenance resources are invalid")

    target_identity: dict[str, str] | None = None
    if repository_identity is not None:
        try:
            target_identity = validate_repository_identity(repository_identity)
        except (TypeError, ValueError) as exc:
            raise ResourceProvenanceError("resource provenance target identity is invalid") from exc

    result: dict[str, Any] = {
        "schema_version": version,
        "resources": {},
    }
    for name, raw_entry in resources.items():
        if not isinstance(raw_entry, Mapping):
            raise ResourceProvenanceError("resource provenance entry is invalid")
        source = raw_entry.get("source")
        if version == 2 and source != "page_resumed":
            raise ResourceProvenanceError("resource provenance source is unsupported")
        if source == "collected":
            if set(raw_entry) - _COLLECTED_REASON_FIELDS:
                raise ResourceProvenanceError("collected provenance fields are unsupported")
            if frozenset(raw_entry) not in {_COLLECTED_FIELDS, _COLLECTED_REASON_FIELDS}:
                raise ResourceProvenanceError("collected provenance fields are invalid")
            entry = {"source": "collected"}
            reason_code = raw_entry.get("reason_code")
            if "reason_code" in raw_entry:
                if not isinstance(reason_code, str) or reason_code not in _REASON_CODES:
                    raise ResourceProvenanceError("collected provenance reason is unsupported")
                entry["reason_code"] = reason_code
        elif source == GITHUB_SEGMENTED_COMMITS:
            if version != 1 or name != "commits":
                raise ResourceProvenanceError("segmented provenance is only valid for Commits")
            try:
                entry = validate_commit_segments(raw_entry, identity=target_identity, repo=repo)
            except (ValueError, TypeError, OverflowError) as exc:
                raise ResourceProvenanceError("invalid segmented Commit provenance") from exc
        elif source == GITHUB_CONTRIBUTOR_SNAPSHOT:
            if version != 1 or name != "contributors":
                raise ResourceProvenanceError("contributor snapshot proof has an invalid resource or version")
            try:
                entry = validate_contributor_snapshot(raw_entry, identity=target_identity, repo=repo)
            except (ValueError, TypeError, OverflowError) as exc:
                raise ResourceProvenanceError("invalid contributor snapshot provenance") from exc
        elif source == "page_resumed":
            fields = {"source", "schema_version", "request", "request_sha256", "checkpoint_index_sha256", "output_sha256", "page_count", "first_observed_at", "last_observed_at", "origin_run_ids", "source_run_id", "limitation"}
            if (version == 1 and name != "commits") or set(raw_entry) != fields or type(raw_entry["schema_version"]) is not int or raw_entry["schema_version"] != 1:
                raise ResourceProvenanceError("invalid page provenance")
            request = raw_entry["request"]
            request_fields = {"version", "platform", "api_url", "auth", "visibility", "repository_id", "repository_path", "resource", "window_start", "window_end_exclusive", "per_page", "max_pages", "initial_url"}
            if not isinstance(request, Mapping):
                raise ResourceProvenanceError("invalid page request")
            if version == 2 and name == "commits" and request.get("commit_time_basis") == COMMITTED_TIME:
                request_fields.add("commit_time_basis")
            if set(request) != request_fields:
                raise ResourceProvenanceError("invalid page request")
            if (type(request["version"]) is not int or request["version"] != 1 or request["platform"] != "github" or request["api_url"] != "https://api.github.com" or request["auth"] != "anonymous" or request["visibility"] != "public" or request["resource"] != name):
                raise ResourceProvenanceError("unsupported page request")
            if not isinstance(request["repository_id"], str) or not re.fullmatch(r"[1-9][0-9]*", request["repository_id"]) or not isinstance(request["repository_path"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", request["repository_path"]):
                raise ResourceProvenanceError("invalid page repository")
            if repo is not None and (not isinstance(repo, str) or request["repository_path"].casefold() != repo.casefold()):
                raise ResourceProvenanceError("page repository mismatch")
            if target_identity is not None and (target_identity["platform"] != "github" or target_identity["instance_url"] != "https://github.com" or target_identity["visibility"] != "public" or target_identity["remote_id"] != request["repository_id"] or target_identity["path"].casefold() != request["repository_path"]):
                raise ResourceProvenanceError("page repository mismatch")
            if type(request["per_page"]) is not int or not 1 <= request["per_page"] <= 100 or type(request["max_pages"]) is not int or not 1 <= request["max_pages"] <= 1000000:
                raise ResourceProvenanceError("invalid page bounds")
            if version == 2:
                try:
                    if not isinstance(request["initial_url"], str):
                        raise ValueError("invalid request URL")
                    url = urlsplit(request["initial_url"])
                    url_repo = "/".join(url.path.split("/")[2:4])
                    expected = build_public_page_request(
                        name, repo_id=request["repository_id"], repo=url_repo,
                        window_start=_validate_timestamp(request["window_start"], "window start"),
                        window_end=_validate_timestamp(request["window_end_exclusive"], "window end"),
                        per_page=request["per_page"], max_pages=request["max_pages"],
                        commit_time_basis=request.get("commit_time_basis"),
                    )
                    if expected != request:
                        raise ValueError("initial resource request mismatch")
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ResourceProvenanceError("invalid page request filters or endpoint") from exc
            if type(raw_entry["page_count"]) is not int or not 1 <= raw_entry["page_count"] <= request["max_pages"]:
                raise ResourceProvenanceError("invalid page count")
            for key in ("request_sha256", "checkpoint_index_sha256", "output_sha256"):
                if not isinstance(raw_entry[key], str) or not _HEX_SHA256.fullmatch(raw_entry[key]):
                    raise ResourceProvenanceError("invalid page digest")
            try:
                request_hash = hashlib.sha256(json.dumps(dict(request), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
            except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
                raise ResourceProvenanceError("invalid page request") from exc
            if request_hash != raw_entry["request_sha256"]:
                raise ResourceProvenanceError("page request digest mismatch")
            origins = raw_entry["origin_run_ids"]
            if not isinstance(origins, list) or not origins or len(origins) > raw_entry["page_count"] or any(not isinstance(v, str) or not _HEX_SHA256.fullmatch(v) for v in origins) or len(set(origins)) != len(origins):
                raise ResourceProvenanceError("invalid page origins")
            source_id = raw_entry["source_run_id"]
            if source_id is not None and (not isinstance(source_id, str) or not _RUN_ID.fullmatch(source_id) or source_id in {".", ".."}):
                raise ResourceProvenanceError("invalid page source run")
            if raw_entry["limitation"] != "pagination_drift_unknown" or _validate_timestamp(raw_entry["first_observed_at"], "first observation") > _validate_timestamp(raw_entry["last_observed_at"], "last observation"):
                raise ResourceProvenanceError("invalid page observation")
            entry = dict(raw_entry)
            entry["request"] = dict(request)
            entry["origin_run_ids"] = list(origins)
        elif source == "reused":
            if set(raw_entry) - _REUSED_FIELDS:
                raise ResourceProvenanceError("reused provenance fields are unsupported")
            if set(raw_entry) != _REUSED_FIELDS:
                raise ResourceProvenanceError("reused provenance fields are invalid")
            source_run_id = raw_entry.get("source_run_id")
            if (
                not isinstance(source_run_id, str)
                or not _RUN_ID.fullmatch(source_run_id)
                or source_run_id in {".", ".."}
            ):
                raise ResourceProvenanceError("reused provenance run id is invalid")
            try:
                source_identity = validate_repository_identity(
                    raw_entry.get("source_repository_identity")
                )
            except (TypeError, ValueError) as exc:
                raise ResourceProvenanceError("reused provenance identity is invalid") from exc
            if target_identity is not None and any(
                source_identity[key] != target_identity[key]
                for key in _STABLE_IDENTITY_FIELDS
            ):
                raise ResourceProvenanceError("reused provenance identity does not match")
            if target_identity is None and repo is not None and (
                source_identity["platform"] != "github"
                or source_identity["instance_url"] != DEFAULT_URLS["github"]
                or source_identity["path"] != repo
            ):
                raise ResourceProvenanceError("legacy reused provenance identity does not match repo")
            source_snapshot_at = _validate_timestamp(
                raw_entry.get("source_snapshot_at"), "source snapshot"
            )
            reused_at = _validate_timestamp(raw_entry.get("reused_at"), "reuse time")
            if reused_at < source_snapshot_at:
                raise ResourceProvenanceError("reuse time precedes the source snapshot")
            source_sha256 = raw_entry.get("source_sha256")
            fingerprint = raw_entry.get("parameter_fingerprint")
            if not isinstance(source_sha256, str) or not _HEX_SHA256.fullmatch(source_sha256):
                raise ResourceProvenanceError("reused provenance digest is invalid")
            if not isinstance(fingerprint, str) or not _FINGERPRINT.fullmatch(fingerprint):
                raise ResourceProvenanceError("reused provenance fingerprint is invalid")
            entry = {
                "source": "reused",
                "source_run_id": source_run_id,
                "source_repository_identity": source_identity,
                "source_snapshot_at": raw_entry["source_snapshot_at"],
                "reused_at": raw_entry["reused_at"],
                "source_sha256": source_sha256,
                "parameter_fingerprint": fingerprint,
            }
        else:
            raise ResourceProvenanceError("resource provenance source is unsupported")
        result["resources"][name] = entry
    if (result["resources"].get("contributors", {}).get("source") == GITHUB_CONTRIBUTOR_SNAPSHOT
            and result["resources"].get("commits", {}).get("source") != GITHUB_SEGMENTED_COMMITS):
        raise ResourceProvenanceError("contributor snapshot requires a segmented Commit source")
    return result


def validate_raw_resource_provenance(
    manifest: Mapping[str, Any],
    raw_run_dir: Path,
    *,
    source_run_id: str,
    _page_output: dict[str, BinaryIO] | None = None,
    _snapshot_stack: ExitStack | None = None,
) -> dict[str, Any] | None:
    """Validate collector provenance against its request, proof, and raw files.

    Returns ``None`` only when the raw manifest has no provenance extension.
    Source-run directory validation happened at collection time; this function
    verifies the fixed claims and the resource bytes copied into this run.
    """

    marker = Path(raw_run_dir) / PAGE_RESUME_COPY_MARKER
    if marker.exists() or marker.is_symlink():
        raise ResourceProvenanceError("checkpoint copy is incomplete")
    for resource in RESOURCE_FILENAMES:
        index_path = Path(raw_run_dir) / f"{resource}.pages.index.json"
        marker = Path(raw_run_dir) / f"{resource}.pages.copy-in-progress"
        if marker.exists() or marker.is_symlink():
            raise ResourceProvenanceError("checkpoint copy is incomplete")
        if index_path.exists() or index_path.is_symlink():
            try:
                safe_index = _plain_resource_path(index_path)
                with safe_index.open("rb") as handle:
                    index_bytes = handle.read(32 * 1024 * 1024 + 1)
                if len(index_bytes) > 32 * 1024 * 1024:
                    raise ValueError("index too large")
                index = json.loads(index_bytes)
                if (not isinstance(index, dict) or set(index) != {"state", "sha256"} or not isinstance(index["state"], dict)
                        or hashlib.sha256(json.dumps(index["state"], ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest() != index["sha256"]):
                    raise ValueError("invalid checkpoint index")
                if index["state"].get("version") == 4:
                    ext = manifest.get("resource_provenance", {})
                    if not isinstance(ext, Mapping) or not isinstance(ext.get("resources"), Mapping) or ext["resources"].get(resource, {}).get("source") != "page_resumed":
                        raise ValueError("v4 requires page provenance")
            except (OSError, ValueError, TypeError, AttributeError, RecursionError) as exc:
                raise ResourceProvenanceError("checkpoint provenance cannot be verified") from exc
    if "resource_provenance" not in manifest:
        return None
    if not isinstance(source_run_id, str) or not _RUN_ID.fullmatch(source_run_id):
        raise ResourceProvenanceError("current provenance run id is invalid")
    extension = validate_resource_provenance_extension(
        manifest.get("resource_provenance")
    )

    raw_schema = manifest.get("schema_version", 1)
    if isinstance(raw_schema, bool) or not isinstance(raw_schema, int) or raw_schema not in {1, 2}:
        raise ResourceProvenanceError("raw manifest version is unsupported")
    if extension["schema_version"] == 2 and raw_schema != 2:
        raise ResourceProvenanceError("page resource provenance requires raw schema 2")
    raw_resources = manifest.get("resources")
    if not isinstance(raw_resources, Mapping):
        raise ResourceProvenanceError("raw manifest resources are invalid")

    contract_value = manifest.get("resource_reuse")
    request: dict[str, Any] | None = None
    proofs: Mapping[str, Any] = {}
    if contract_value is not None:
        if not isinstance(contract_value, Mapping) or set(contract_value) != {
            "schema_version",
            "request",
            "resources",
        }:
            raise ResourceProvenanceError("resource reuse contract fields are invalid")
        contract_resources = contract_value.get("resources")
        if not isinstance(contract_resources, Mapping):
            raise ResourceProvenanceError("resource reuse proofs are invalid")
        try:
            request = validate_request_descriptor(contract_value.get("request"))
            contract = build_resource_reuse_contract(request, contract_resources)
        except (ResourceReuseContractError, TypeError, ValueError) as exc:
            raise ResourceProvenanceError("resource reuse contract is invalid") from exc
        contract_version = contract_value.get("schema_version")
        if (
            isinstance(contract_version, bool)
            or not isinstance(contract_version, int)
            or contract_version != contract["schema_version"]
        ):
            raise ResourceProvenanceError("resource reuse contract version is invalid")
        _validate_request_matches_manifest(request, manifest, raw_schema)
        proofs = contract["resources"]

    provenance_resources = extension["resources"]
    if set(proofs) - set(provenance_resources):
        raise ResourceProvenanceError("resource proof has no provenance entry")

    completed_at = _validate_timestamp(manifest.get("completed_at"), "collection completion")
    current_identity: dict[str, str] | None = None
    if request is not None:
        current_identity = request["repository_identity"]

    for name, provenance in provenance_resources.items():
        stats = raw_resources.get(name)
        if not isinstance(stats, Mapping) or stats.get("path") != RESOURCE_FILENAMES[name]:
            raise ResourceProvenanceError("provenance resource does not match raw manifest")

        proof = proofs.get(name)
        if provenance["source"] == "reused":
            if request is None or proof is None:
                raise ResourceProvenanceError("reused resource has no request proof")
            source_identity = provenance["source_repository_identity"]
            if current_identity is None or any(
                source_identity[key] != current_identity[key]
                for key in _STABLE_IDENTITY_FIELDS
            ):
                raise ResourceProvenanceError("reused source identity does not match request")
            if provenance["source_run_id"] == source_run_id:
                raise ResourceProvenanceError("reused source run must differ from target run")
            _require_complete_resource(stats, raw_schema, name)
            if stats.get("snapshot_at") != provenance["source_snapshot_at"]:
                raise ResourceProvenanceError("reused resource snapshot does not match")
            reused_at = _validate_timestamp(provenance["reused_at"], "reuse time")
            source_snapshot_at = _validate_timestamp(
                provenance["source_snapshot_at"], "source snapshot"
            )
            if reused_at < source_snapshot_at or reused_at > completed_at:
                raise ResourceProvenanceError("reuse timestamp is outside the collection run")
            if (
                provenance["source_sha256"] != proof["sha256"]
                or provenance["parameter_fingerprint"] != proof["parameter_fingerprint"]
                or provenance["source_snapshot_at"] != proof["snapshot_at"]
                or proof["parameter_fingerprint"]
                != parameter_fingerprint(request, name)
            ):
                raise ResourceProvenanceError("reused provenance does not match proof")
        if provenance["source"] == "page_resumed":
            if proof is not None:
                raise ResourceProvenanceError("page provenance cannot use resource reuse proof")
            if _page_output is None or _snapshot_stack is None:
                raise ResourceProvenanceError("page provenance requires verified byte consumption")
            _page_output[name] = _validate_page_provenance(manifest, Path(raw_run_dir), name, provenance, stats, source_run_id, snapshot_stack=_snapshot_stack)
        if provenance["source"] == GITHUB_SEGMENTED_COMMITS:
            if proof is not None or _page_output is None or _snapshot_stack is None:
                raise ResourceProvenanceError("segmented Commit proof requires verified byte consumption")
            _page_output[name] = _validate_segmented_commits(
                manifest, Path(raw_run_dir), provenance, stats, _snapshot_stack,
            )
        if provenance["source"] == GITHUB_CONTRIBUTOR_SNAPSHOT:
            if proof is not None or _page_output is None or _snapshot_stack is None:
                raise ResourceProvenanceError("contributor snapshot proof requires verified byte consumption")
            _page_output[name] = _validate_contributor_archive(
                manifest, Path(raw_run_dir), provenance, stats, completed_at, _snapshot_stack,
            )
        if proof is not None:
            _require_complete_resource(stats, raw_schema, name)
            expected_snapshot = stats.get("snapshot_at")
            if not isinstance(expected_snapshot, str) or expected_snapshot != proof["snapshot_at"]:
                raise ResourceProvenanceError("resource proof snapshot does not match")
            evidence = _measure_resource_file(Path(raw_run_dir) / RESOURCE_FILENAMES[name])
            if (
                evidence["sha256"] != proof["sha256"]
                or evidence["byte_count"] != proof["byte_count"]
                or evidence["record_count"] != proof["record_count"]
                or evidence["record_count"] != stats.get("written")
            ):
                raise ResourceProvenanceError("resource bytes do not match proof")

    return extension


def _validate_segmented_commits(manifest, directory, proof, stats, snapshots):
    try:
        if (type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 2
                or manifest.get("status") != "partial_failure" or manifest.get("api_url") != "https://api.github.com"
                or manifest.get("resource_reuse") is not None):
            raise ValueError("segmented Commits require a partial GitHub source")
        identity = validate_repository_identity(manifest.get("repository_identity"))
        proof = validate_commit_segments(proof, identity=identity, repo=manifest["repo"], window=manifest["window"])
        detail = manifest["repository_detail"]
        if (not isinstance(detail, Mapping) or type(detail.get("id")) is not int
                or str(detail["id"]) != identity["remote_id"] or detail.get("full_name") != identity["path"]
                or detail.get("private") is not False):
            raise ValueError("segmented Commit repository evidence disagrees")
        require_segment_collection(proof, stats, page_key="pages")
        verified_resources = {"commits"}
        if contributor_snapshot_entry(manifest) is not None:
            verified_resources.add("contributors")
        for name in RESOURCE_FILENAMES.keys() - verified_resources:
            resource = manifest["resources"][name]
            if resource.get("status") not in {"unavailable", "incomplete"} or resource.get("end_reached") is not False:
                raise ValueError("unverified GitHub resource claims complete coverage")

        output = snapshots.enter_context(tempfile.TemporaryFile())
        fetched = rebuild_commit_segments(proof, _local_archive_reader(directory), output)
        _match_archived_output(directory, "commits", proof)
        if fetched != stats.get("fetched"):
            raise ValueError("segmented Commit statistics or raw bytes differ")
        return output
    except (GitHubApiError, PageCheckpointError, OSError, KeyError, ValueError, TypeError, AttributeError, RecursionError, OverflowError) as exc:
        raise ResourceProvenanceError("segmented Commit pages cannot be verified") from exc


def _validate_contributor_archive(manifest, directory, proof, stats, completed_at, snapshots):
    try:
        identity = validate_repository_identity(manifest.get("repository_identity"))
        proof = validate_contributor_snapshot(proof, identity=identity, repo=manifest["repo"])
        require_contributor_collection(proof, stats, page_key="pages")
        if _validate_timestamp(proof["snapshot_at"], "contributor snapshot") > completed_at:
            raise ValueError("contributor observation follows collection completion")
        output = snapshots.enter_context(tempfile.TemporaryFile())
        rebuild_contributor_snapshot(proof, _local_archive_reader(directory), output)
        _match_archived_output(directory, "contributors", proof)
        return output
    except (GitHubApiError, PageCheckpointError, OSError, KeyError, ValueError, TypeError, AttributeError, RecursionError, OverflowError) as exc:
        raise ResourceProvenanceError("contributor snapshot pages cannot be verified") from exc


def _local_archive_reader(directory):
    def read_evidence(relative, limit, digest):
        path = _plain_resource_path(directory / relative)
        before = _stat_signature(path.lstat())
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
            after = _stat_signature(os.fstat(handle.fileno()))
        if (before != after or after != _stat_signature(path.lstat()) or len(data) > limit
                or hashlib.sha256(data).hexdigest() != digest):
            raise ValueError("local GitHub archive changed or exceeds its bounds")
        return data
    return read_evidence


def _match_archived_output(directory, resource, proof):
    observed = _measure_resource_file(directory / RESOURCE_FILENAMES[resource], max_bytes=proof["byte_count"])
    if observed != {"sha256": proof["output_sha256"], "byte_count": proof["byte_count"], "record_count": proof["record_count"]}:
        raise ValueError(f"archived {resource} output bytes differ")


def validate_raw_resource_provenance_with_resource_pages(manifest: Mapping[str, Any], raw_run_dir: Path, *, source_run_id: str) -> tuple[dict[str, Any] | None, dict[str, bytes]]:
    """Return the exact verified bytes for each page-resumed resource."""
    with verified_resource_page_snapshots(manifest, raw_run_dir, source_run_id=source_run_id) as (extension, output):
        return extension, {name: handle.read() for name, handle in output.items()}


def validate_raw_resource_provenance_with_pages(manifest: Mapping[str, Any], raw_run_dir: Path, *, source_run_id: str) -> tuple[dict[str, Any] | None, bytes | None]:
    """Preserve the legacy commit snapshot interface."""
    extension, output = validate_raw_resource_provenance_with_resource_pages(manifest, raw_run_dir, source_run_id=source_run_id)
    return extension, output.get("commits")


@contextmanager
def verified_resource_page_snapshots(manifest: Mapping[str, Any], raw_run_dir: Path, *, source_run_id: str) -> Iterator[tuple[dict[str, Any] | None, dict[str, BinaryIO]]]:
    """Keep private verified file snapshots open until processing completes."""
    with ExitStack() as stack:
        output: dict[str, BinaryIO] = {}
        extension = validate_raw_resource_provenance(
            manifest, raw_run_dir, source_run_id=source_run_id,
            _page_output=output, _snapshot_stack=stack,
        )
        yield extension, output


def _validate_page_provenance(manifest: Mapping[str, Any], directory: Path, resource: str, entry: Mapping[str, Any], stats: Mapping[str, Any], current_run_id: str, *, snapshot_stack: ExitStack) -> BinaryIO:
    schema = manifest.get("schema_version", 1)
    if schema not in (1, 2) or type(schema) is not int:
        raise ResourceProvenanceError("unsupported page manifest")
    if schema == 2:
        validate_resource_provenance_extension(manifest["resource_provenance"], repository_identity=manifest.get("repository_identity"), repo=manifest.get("repo"))
        try:
            identity = validate_repository_identity(manifest.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise ResourceProvenanceError("invalid v2 page identity") from exc
        if (identity["platform"] != "github" or identity["instance_url"] != "https://github.com" or identity["visibility"] != "public" or identity["path"] != manifest.get("repo") or manifest.get("status") != "partial_failure"):
            raise ResourceProvenanceError("invalid v2 page identity or status")
        resources = manifest.get("resources")
        if not isinstance(resources, Mapping):
            raise ResourceProvenanceError("invalid v2 page resource statuses")
        for name in ("commits", "issues", "pull_requests", "contributors", "releases"):
            item = resources.get(name)
            reason = "pagination_drift_unknown" if manifest["resource_provenance"]["schema_version"] == 2 or name == "commits" else "pagination_completion_unverified"
            if not isinstance(item, Mapping) or item.get("status") != "incomplete" or item.get("end_reached") is not False or item.get("reason") != reason:
                raise ResourceProvenanceError("invalid v2 page resource statuses")
    detail, params, window = manifest.get("repository_detail"), manifest.get("collection_parameters"), manifest.get("window")
    if not isinstance(detail, Mapping) or set(detail) != {"id", "full_name", "private"} or detail["private"] is not False or not isinstance(detail["full_name"], str) or not isinstance(manifest.get("repo"), str) or detail["full_name"].casefold() != manifest["repo"].casefold() or type(detail["id"]) not in (int, str):
        raise ResourceProvenanceError("invalid page repository detail")
    if not isinstance(params, Mapping) or set(params) != {"per_page", "max_pages"} or not isinstance(window, Mapping) or set(window) != {"start", "end_exclusive"}:
        raise ResourceProvenanceError("invalid page request context")
    try:
        start = _validate_timestamp(window["start"], "window start")
        end = _validate_timestamp(window["end_exclusive"], "window end")
        commit_time_basis = entry["request"].get("commit_time_basis")
        if schema == 2 and resource == "commits":
            validate_commit_time_basis(manifest, stats, "github")
        expected = build_public_page_request(
            resource, repo_id=detail["id"], repo=detail["full_name"], window_start=start,
            window_end=end, per_page=params["per_page"], max_pages=params["max_pages"],
            commit_time_basis=commit_time_basis,
        )
        if schema == 2 and (identity["remote_id"] != expected["repository_id"] or identity["path"].casefold() != expected["repository_path"]):
            raise ValueError("identity mismatch")
        from datetime import timedelta
        if schema == 2 and (date.fromisoformat(manifest["since"]) != start.date() or date.fromisoformat(manifest["until"]) + timedelta(days=1) != end.date() or start.hour or start.minute or start.second or start.microsecond or end.hour or end.minute or end.second or end.microsecond):
            raise ValueError("window mismatch")
        if expected != entry["request"] or manifest.get("api_url") != "https://api.github.com":
            raise ValueError("request mismatch")
        encoded = json.dumps(expected, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        identity = hashlib.sha256(encoded).hexdigest()
        if identity != entry["request_sha256"]:
            raise ValueError("request digest mismatch")
        checkpoint = GitHubPageCheckpointV4(
            directory, resource=resource, identity=identity, initial_url=expected["initial_url"],
            repository_id=expected["repository_id"],
        )
        index_before = checkpoint._read_file(checkpoint.filename)
        state, page_iter = checkpoint.read_pages()
        page_count = len(state["pages"])
        if state["version"] != 4 or state["termination"] not in ({"exhausted", "window_boundary"} if resource in {"issues", "pull_requests"} else {"exhausted"}) or page_count != entry["page_count"]:
            raise ValueError("invalid checkpoint")
        if _validate_timestamp(entry["last_observed_at"], "last observation") > _validate_timestamp(manifest.get("completed_at"), "completion"):
            raise ValueError("observation after completion")
        snapshot = snapshot_stack.enter_context(tempfile.TemporaryFile(mode="w+b"))
        observations: list[str] = []
        origin_ids: dict[str, None] = {}

        def capture_pages() -> Iterator[dict[str, Any]]:
            for page in page_iter:
                observations.append(page["first_observed_at"])
                origin_ids[page["origin_run_id"]] = None
                yield page

        digest = hashlib.sha256()
        byte_count = written = 0
        for line in iter_rebuilt_resource_lines(state, window_start=start, window_end=end,
                                                 commit_time_basis=commit_time_basis, pages=capture_pages()):
            snapshot.write(line)
            digest.update(line)
            byte_count += len(line)
            written += 1
        snapshot.flush()
        output = {"sha256": digest.hexdigest(), "byte_count": byte_count, "record_count": written}
        origins = list(origin_ids)
        if (hashlib.sha256(index_before).hexdigest() != entry["checkpoint_index_sha256"]
                or origins != entry["origin_run_ids"] or observations[0] != entry["first_observed_at"]
                or observations[-1] != entry["last_observed_at"]):
            raise ValueError("page evidence mismatch")
        source_id = entry["source_run_id"]
        current_origin = hashlib.sha256(("github-page-origin-v1\n" + identity + "\n" + current_run_id).encode("utf-8")).hexdigest()
        if (source_id is None and origins != [current_origin]) or (source_id is not None and (source_id == current_run_id or all(x == current_origin for x in origins))):
            raise ValueError("invalid origin declaration")
        if (output["sha256"] != entry["output_sha256"]
                or written != stats.get("written") or stats.get("requests") != page_count
                or stats.get("fetched") != state["stats"]["fetched"]
                or stats.get("skipped") != state["stats"]["fetched"] - written
                or any(type(stats.get(key)) is not int for key in ("written", "requests", "fetched", "skipped"))):
            raise ValueError("page output mismatch")
        output_path = directory / RESOURCE_FILENAMES[resource]
        if _measure_resource_file(output_path, max_bytes=output["byte_count"]) != output:
            raise ValueError("page output mismatch")
        if schema == 1:
            _require_complete_resource(stats, 1, "commits")
        elif stats.get("status") != "incomplete" or stats.get("end_reached") is not False or stats.get("reason") != "pagination_drift_unknown" or stats.get("pages") != page_count:
            raise ValueError("invalid partial page status")
        second_state, second_pages = checkpoint.read_pages()
        for _ in second_pages:
            pass
        if (checkpoint._read_file(checkpoint.filename) != index_before or second_state != state
                or _measure_resource_file(output_path, max_bytes=output["byte_count"]) != output):
            raise ValueError("page evidence changed")
        snapshot.seek(0)
        return snapshot
    except (PageCheckpointError, OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise ResourceProvenanceError("page provenance cannot be verified") from exc


def _validate_request_matches_manifest(
    request: Mapping[str, Any],
    manifest: Mapping[str, Any],
    raw_schema: int,
) -> None:
    identity = request["repository_identity"]
    if (
        request["format_version"] != raw_schema
        or manifest.get("repo") != identity["path"]
        or manifest.get("since") != request["since"]
        or manifest.get("until") != request["until"]
        or manifest.get("api_url") != request["api_url"]
    ):
        raise ResourceProvenanceError("resource reuse request does not match manifest")
    try:
        start = date.fromisoformat(request["since"])
        until = date.fromisoformat(request["until"])
        end_exclusive = until + timedelta(days=1)
    except (TypeError, ValueError) as exc:
        raise ResourceProvenanceError("resource reuse window is invalid") from exc
    expected_window = {
        "start": _format_day(start),
        "end_exclusive": _format_day(end_exclusive),
    }
    if manifest.get("window") != expected_window:
        raise ResourceProvenanceError("resource reuse window does not match manifest")

    if raw_schema == 2:
        try:
            current_identity = validate_repository_identity(manifest.get("repository_identity"))
        except (TypeError, ValueError) as exc:
            raise ResourceProvenanceError("raw repository identity is invalid") from exc
        if current_identity != identity:
            raise ResourceProvenanceError("request identity does not match raw manifest")
        detail = manifest.get("repository_detail")
        if not isinstance(detail, Mapping):
            raise ResourceProvenanceError("raw repository detail is invalid")
        remote_id = detail.get("id")
        if isinstance(remote_id, bool) or not isinstance(remote_id, (str, int)):
            raise ResourceProvenanceError("raw repository detail id is invalid")
        try:
            if str(int(str(remote_id))) != identity["remote_id"]:
                raise ResourceProvenanceError("raw repository detail id does not match")
        except ValueError as exc:
            raise ResourceProvenanceError("raw repository detail id is invalid") from exc
        branch_value = detail.get("default_branch")
        branch = branch_value if isinstance(branch_value, str) and branch_value.strip() else None
        if branch != request["branch"]:
            raise ResourceProvenanceError("raw repository branch does not match request")

        path_field = "full_name" if identity["platform"] == "gitee" else "path_with_namespace"
        detail_path = detail.get(path_field)
        if isinstance(detail_path, str) and detail_path.strip():
            try:
                normalized_path = normalize_platform_repository(
                    detail_path.strip("/"), identity["platform"], identity["instance_url"]
                )
            except (TypeError, ValueError) as exc:
                raise ResourceProvenanceError("raw repository detail path is invalid") from exc
            if normalized_path != identity["path"]:
                raise ResourceProvenanceError("raw repository detail path does not match")
        detail_visibility = _visibility_from_detail(detail, identity["platform"])
        if detail_visibility != identity["visibility"]:
            raise ResourceProvenanceError("raw repository detail visibility does not match")


def _require_complete_resource(stats: Mapping[str, Any], schema_version: int, name: str) -> None:
    expected_status = "success" if schema_version == 1 else "complete"
    if stats.get("status") != expected_status or stats.get("path") != RESOURCE_FILENAMES[name]:
        raise ResourceProvenanceError("provenance resource is not complete")
    written = stats.get("written")
    if isinstance(written, bool) or not isinstance(written, int) or written < 0:
        raise ResourceProvenanceError("provenance resource count is invalid")
    if schema_version == 2 and stats.get("end_reached") is not True:
        raise ResourceProvenanceError("provenance resource did not reach the end")


def _measure_resource_file(path: Path, *, max_bytes: int | None = None) -> dict[str, Any]:
    try:
        safe_path = _plain_resource_path(path)
        before = safe_path.lstat()
        if max_bytes is not None and before.st_size > max_bytes:
            raise ResourceProvenanceError("resource exceeds verified size")
        digest = hashlib.sha256()
        byte_count = record_count = 0
        last_byte = b""
        with safe_path.open("rb") as handle:
            if _stat_signature(before) != _stat_signature(os.fstat(handle.fileno())):
                raise ResourceProvenanceError("resource changed during proof validation")
            while chunk := handle.read(1024 * 1024):
                byte_count += len(chunk)
                if max_bytes is not None and byte_count > max_bytes:
                    raise ResourceProvenanceError("resource exceeds verified size")
                digest.update(chunk)
                record_count += chunk.count(b"\n")
                last_byte = chunk[-1:]
            after_open = os.fstat(handle.fileno())
        after_path = safe_path.lstat()
    except ResourceProvenanceError:
        raise
    except OSError as exc:
        raise ResourceProvenanceError("resource proof file cannot be verified") from exc
    if (
        _stat_signature(before) != _stat_signature(after_open)
        or _stat_signature(before) != _stat_signature(after_path)
        or (byte_count > 0 and last_byte != b"\n")
    ):
        raise ResourceProvenanceError("resource changed during proof validation")
    return {"sha256": digest.hexdigest(), "byte_count": byte_count, "record_count": record_count}


def _plain_resource_path(path: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    current = Path(absolute.anchor)
    parts = absolute.parts[1:]
    for index, part in enumerate(parts):
        current = current / part
        info = current.lstat()
        attributes = getattr(info, "st_file_attributes", 0)
        reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if stat.S_ISLNK(info.st_mode) or attributes & reparse_flag:
            raise ResourceProvenanceError("resource proof path is unsafe")
        if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise ResourceProvenanceError("resource proof parent is invalid")
    leaf = current.lstat()
    if (
        not stat.S_ISREG(leaf.st_mode)
        or int(getattr(leaf, "st_nlink", 1)) != 1
    ):
        raise ResourceProvenanceError("resource proof path is not a plain file")
    return absolute


def _stat_signature(value: os.stat_result) -> tuple[int, int, int, int]:
    return (
        int(getattr(value, "st_dev", 0)),
        int(getattr(value, "st_ino", 0)),
        int(value.st_size),
        int(getattr(value, "st_mtime_ns", int(value.st_mtime * 1_000_000_000))),
    )


def _validate_timestamp(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ResourceProvenanceError(f"{field_name} timestamp is invalid")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ResourceProvenanceError(f"{field_name} timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ResourceProvenanceError(f"{field_name} timestamp is invalid")
    return parsed.astimezone(timezone.utc)


def _format_day(value: date) -> str:
    return datetime.combine(value, time.min, tzinfo=timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def _visibility_from_detail(detail: Mapping[str, Any], platform: str) -> str:
    value = detail.get("visibility")
    if isinstance(value, str) and value.casefold() in {"public", "private", "internal"}:
        return value.casefold()
    if platform == "gitee":
        private = detail.get("private")
        if private is True:
            return "private"
        if private is False:
            return "public"
    return "unknown"
