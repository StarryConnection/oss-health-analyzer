"""Strict validators for optional collected/reused resource provenance.

The provenance extension is intentionally independent from the core source
schema. Historical manifests without it remain unknown and are left unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import os
from pathlib import Path
import re
import stat
from typing import Any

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
        or version != RESOURCE_PROVENANCE_SCHEMA_VERSION
    ):
        raise ResourceProvenanceError("resource provenance version is unsupported")
    resources = value.get("resources")
    if not isinstance(resources, Mapping):
        raise ResourceProvenanceError("resource provenance resources are invalid")
    if any(not isinstance(name, str) or name not in RESOURCE_FILENAMES for name in resources):
        raise ResourceProvenanceError("resource provenance resource is unsupported")

    target_identity: dict[str, str] | None = None
    if repository_identity is not None:
        try:
            target_identity = validate_repository_identity(repository_identity)
        except (TypeError, ValueError) as exc:
            raise ResourceProvenanceError("resource provenance target identity is invalid") from exc

    result: dict[str, Any] = {
        "schema_version": RESOURCE_PROVENANCE_SCHEMA_VERSION,
        "resources": {},
    }
    for name, raw_entry in resources.items():
        if not isinstance(raw_entry, Mapping):
            raise ResourceProvenanceError("resource provenance entry is invalid")
        source = raw_entry.get("source")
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
    return result


def validate_raw_resource_provenance(
    manifest: Mapping[str, Any],
    raw_run_dir: Path,
    *,
    source_run_id: str,
) -> dict[str, Any] | None:
    """Validate collector provenance against its request, proof, and raw files.

    Returns ``None`` only when the raw manifest has no provenance extension.
    Source-run directory validation happened at collection time; this function
    verifies the fixed claims and the resource bytes copied into this run.
    """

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


def _measure_resource_file(path: Path) -> dict[str, Any]:
    try:
        safe_path = _plain_resource_path(path)
        before = safe_path.lstat()
        digest = hashlib.sha256()
        byte_count = record_count = 0
        last_byte = b""
        with safe_path.open("rb") as handle:
            if _stat_signature(before) != _stat_signature(os.fstat(handle.fileno())):
                raise ResourceProvenanceError("resource changed during proof validation")
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
                byte_count += len(chunk)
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
