"""Pure qualification and provenance helpers for complete raw-resource reuse.

This module does not read files or credentials. Callers must securely read the
source JSONL, compute its digest and record count, and verify current access to
the remote repository before asking whether a resource is reusable.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from project_health.commit_time import (
    COMMITTED_TIME, COMMITTED_TIME_FIELDS, LEGACY_COMMIT_TIME,
    validate_github_v1_raw_commit_time_basis,
)
from .platform_window import window_parameters
from project_health.platforms import (
    PLATFORMS,
    normalize_instance_url,
    normalize_platform_repository,
    validate_repository_identity,
)


CONTRACT_VERSION = 1
RESOURCE_FILENAMES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}

REQUEST_FIELDS = frozenset(
    {
        "schema_version",
        "platform",
        "instance_url",
        "repository_identity",
        "since",
        "until",
        "branch",
        "api_url",
        "per_page",
        "max_pages",
        "format_version",
    }
)
PROOF_FIELDS = frozenset(
    {"parameter_fingerprint", "sha256", "byte_count", "record_count", "snapshot_at"}
)
CONTRACT_FIELDS = frozenset({"schema_version", "request", "resources"})
OBSERVED_FILE_FIELDS = frozenset({"sha256", "byte_count", "record_count"})
_HEX_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_BRANCH = re.compile(r"^[^\x00-\x20\x7f]{1,255}$")


class ResourceReuseContractError(ValueError):
    """A fixed, non-sensitive validation error for callers building proofs."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


def build_request_descriptor(
    *,
    platform: str,
    instance_url: str,
    repository_identity: Mapping[str, Any],
    since: str | date,
    until: str | date,
    branch: str | None,
    api_url: str,
    per_page: int,
    max_pages: int,
    format_version: int,
    release_page_policy: str | None = None,
    commit_time_basis: str | None = None,
) -> dict[str, Any]:
    """Build the strict, secret-free descriptor used for a resource fingerprint.

    The repository identity must come from a current, authenticated repository
    metadata read. The descriptor stores the full source identity, while the
    fingerprint compares stable platform/instance/remote ID/repository ID and
    deliberately excludes mutable path and visibility fields.
    """

    if not isinstance(platform, str) or platform not in PLATFORMS:
        raise ResourceReuseContractError("request_parameters_invalid")
    try:
        normalized_instance = normalize_instance_url(instance_url)
    except (TypeError, ValueError) as exc:
        raise ResourceReuseContractError("request_parameters_invalid") from exc
    identity = _validate_identity(repository_identity)
    raw_since = since.isoformat() if isinstance(since, date) else since
    raw_until = until.isoformat() if isinstance(until, date) else until
    raw_api_url = _normalize_api_url(api_url, platform, normalized_instance)
    descriptor = {
        "schema_version": CONTRACT_VERSION,
        "platform": platform,
        "instance_url": normalized_instance,
        "repository_identity": identity,
        "since": raw_since,
        "until": raw_until,
        "branch": branch,
        "api_url": raw_api_url,
        "per_page": per_page,
        "max_pages": max_pages,
        "format_version": format_version,
    }
    if release_page_policy is not None:
        descriptor["release_page_policy"] = release_page_policy
    if commit_time_basis is not None:
        descriptor["commit_time_basis"] = commit_time_basis
    return validate_request_descriptor(descriptor)


def validate_request_descriptor(value: object) -> dict[str, Any]:
    """Validate and return a canonical request descriptor or raise a safe error."""

    if not isinstance(value, Mapping):
        raise ResourceReuseContractError("request_parameters_invalid")
    keys = set(value)
    if keys - (REQUEST_FIELDS | {"release_page_policy", "commit_time_basis"}):
        raise ResourceReuseContractError("request_parameters_unknown")
    if not REQUEST_FIELDS <= keys:
        raise ResourceReuseContractError("request_parameters_invalid")
    if not _exact_integer(value.get("schema_version"), CONTRACT_VERSION):
        raise ResourceReuseContractError("request_contract_unsupported")

    platform = value.get("platform")
    if platform not in PLATFORMS:
        raise ResourceReuseContractError("request_parameters_invalid")
    if "release_page_policy" in value and (platform != "github" or value["release_page_policy"] != "exhaust"):
        raise ResourceReuseContractError("request_parameters_unsupported")
    if "commit_time_basis" in value and (platform != "github" or value["commit_time_basis"] != COMMITTED_TIME):
        raise ResourceReuseContractError("request_parameters_unsupported")
    try:
        instance_url = normalize_instance_url(value.get("instance_url"))
    except (TypeError, ValueError) as exc:
        raise ResourceReuseContractError("request_parameters_invalid") from exc
    if value.get("instance_url") != instance_url:
        raise ResourceReuseContractError("request_parameters_invalid")

    identity = _validate_identity(value.get("repository_identity"))
    if "commit_time_basis" in value and identity["visibility"] != "public":
        raise ResourceReuseContractError("request_parameters_unsupported")
    if identity["platform"] != platform or identity["instance_url"] != instance_url:
        raise ResourceReuseContractError("request_parameters_invalid")
    try:
        repo = normalize_platform_repository(identity["path"], platform, instance_url)
    except (TypeError, ValueError) as exc:
        raise ResourceReuseContractError("request_parameters_invalid") from exc
    if repo != identity["path"]:
        raise ResourceReuseContractError("request_parameters_invalid")

    since = _date_string(value.get("since"))
    until = _date_string(value.get("until"))
    if since is None or until is None or since > until or until == date.max:
        raise ResourceReuseContractError("request_parameters_invalid")

    branch = value.get("branch")
    if branch is not None and (not isinstance(branch, str) or not _BRANCH.fullmatch(branch)):
        raise ResourceReuseContractError("request_parameters_invalid")
    # The current GitHub collector has no branch selector. Do not let a caller
    # claim a branch-filtered snapshot for the existing raw format.
    if platform == "github" and branch is not None:
        raise ResourceReuseContractError("request_parameters_unsupported")

    expected_format = 1 if platform == "github" else 2
    if not _exact_integer(value.get("format_version"), expected_format):
        raise ResourceReuseContractError("request_parameters_unsupported")
    per_page = value.get("per_page")
    max_pages = value.get("max_pages")
    if (
        isinstance(per_page, bool)
        or not isinstance(per_page, int)
        or not 1 <= per_page <= 100
        or isinstance(max_pages, bool)
        or not isinstance(max_pages, int)
        or not 1 <= max_pages <= 1_000_000
    ):
        raise ResourceReuseContractError("request_parameters_invalid")

    api_url = _normalize_api_url(value.get("api_url"), platform, instance_url)
    if value.get("api_url") != api_url:
        raise ResourceReuseContractError("request_parameters_invalid")

    # The present collectors have no user-defined filters. Their fixed query,
    # local-window, timestamp, and deduplication rules are fingerprinted below.
    # Rejecting extra descriptor fields prevents future filters being ignored.
    return {
        "schema_version": CONTRACT_VERSION,
        "platform": platform,
        "instance_url": instance_url,
        "repository_identity": identity,
        "since": since.isoformat(),
        "until": until.isoformat(),
        "branch": branch,
        "api_url": api_url,
        "per_page": per_page,
        "max_pages": max_pages,
        "format_version": expected_format,
        **({"release_page_policy": "exhaust"} if "release_page_policy" in value else {}),
        **({"commit_time_basis": COMMITTED_TIME} if "commit_time_basis" in value else {}),
    }


def parameter_fingerprint(request: Mapping[str, Any], resource: str) -> str:
    """Return a deterministic fingerprint for one supported resource request."""

    descriptor = validate_request_descriptor(request)
    if not isinstance(resource, str) or resource not in RESOURCE_FILENAMES:
        raise ResourceReuseContractError("resource_unknown")
    payload = {
        "contract_version": CONTRACT_VERSION,
        "request": _stable_request_projection(descriptor),
        "resource": resource,
        "semantics": _resource_semantics(descriptor, resource),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def build_resource_proof(
    request: Mapping[str, Any],
    resource: str,
    *,
    sha256: str,
    byte_count: int,
    record_count: int,
    snapshot_at: str,
) -> dict[str, Any]:
    """Create a proof entry for a resource after a complete atomic write."""

    descriptor = validate_request_descriptor(request)
    if not isinstance(resource, str) or resource not in RESOURCE_FILENAMES:
        raise ResourceReuseContractError("resource_unknown")
    if not isinstance(sha256, str) or not _HEX_SHA256.fullmatch(sha256):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not _valid_count(byte_count) or not _valid_count(record_count):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not _valid_utc_timestamp(snapshot_at):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    return {
        "parameter_fingerprint": parameter_fingerprint(descriptor, resource),
        "sha256": sha256,
        "byte_count": byte_count,
        "record_count": record_count,
        "snapshot_at": snapshot_at,
    }


def build_resource_reuse_contract(
    request: Mapping[str, Any], resources: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Build the manifest extension containing only complete-resource proofs."""

    descriptor = validate_request_descriptor(request)
    if not isinstance(resources, Mapping):
        raise ResourceReuseContractError("source_contract_invalid")
    proofs: dict[str, dict[str, Any]] = {}
    for resource, proof in resources.items():
        if resource not in RESOURCE_FILENAMES:
            raise ResourceReuseContractError("resource_unknown")
        proofs[resource] = _validate_proof(descriptor, resource, proof)
    return {"schema_version": CONTRACT_VERSION, "request": descriptor, "resources": proofs}


def evaluate_resource_reuse(
    source_manifest: object,
    *,
    source_run_id: str,
    resource: str,
    target_request: object,
    observed_file: object,
    current_access: str,
    reused_at: str,
) -> dict[str, Any]:
    """Return a fixed eligibility decision and, when eligible, provenance.

    `observed_file` is computed by the caller from a bounded, secure read of the
    fixed resource file. This function does not access a path or trust a token.
    `current_access` is an ephemeral result of the normal current-task metadata
    request: only ``confirmed`` can permit reuse.
    """

    if not isinstance(resource, str) or resource not in RESOURCE_FILENAMES:
        return _decision(False, "resource_unknown")
    if not isinstance(source_run_id, str) or not _RUN_ID.fullmatch(source_run_id) or source_run_id in {".", ".."}:
        return _decision(False, "source_run_id_invalid")
    if current_access != "confirmed":
        return _decision(False, "current_access_denied" if current_access == "denied" else "current_access_unverified")
    if not _valid_utc_timestamp(reused_at):
        return _decision(False, "reuse_timestamp_invalid")

    try:
        target = validate_request_descriptor(target_request)
    except ResourceReuseContractError as exc:
        return _decision(False, exc.reason_code)

    if not isinstance(source_manifest, Mapping):
        return _decision(False, "source_manifest_invalid")
    provenance = source_manifest.get("resource_provenance")
    if isinstance(provenance, Mapping):
        entries = provenance.get("resources")
        entry = entries.get(resource) if isinstance(entries, Mapping) else None
        if isinstance(entry, Mapping) and entry.get("source") == "page_resumed":
            return _decision(False, "page_resumed_not_reusable")
    source_contract = source_manifest.get("resource_reuse")
    if source_contract is None:
        return _decision(False, "source_contract_missing")
    if not isinstance(source_contract, Mapping):
        return _decision(False, "source_contract_invalid")
    if set(source_contract) != CONTRACT_FIELDS:
        return _decision(False, "source_contract_invalid")
    source_contract_version = source_contract.get("schema_version")
    if not _exact_integer(source_contract_version, CONTRACT_VERSION):
        return _decision(False, "source_contract_unsupported")
    try:
        source_request = validate_request_descriptor(source_contract.get("request"))
    except ResourceReuseContractError:
        return _decision(False, "source_contract_invalid")

    if not _same_stable_repository(source_request, target):
        return _decision(False, "repository_identity_mismatch")
    if parameter_fingerprint(source_request, resource) != parameter_fingerprint(target, resource):
        return _decision(False, "request_parameters_mismatch")
    if not _source_manifest_matches_request(source_manifest, source_request):
        return _decision(False, "source_manifest_mismatch")

    status = source_manifest.get("status")
    if status not in ("success", "partial_failure", "failed"):
        return _decision(False, "source_run_unfinished")
    if not _valid_utc_timestamp(source_manifest.get("started_at")) or not _valid_utc_timestamp(
        source_manifest.get("completed_at")
    ):
        return _decision(False, "source_run_unfinished")

    source_resources = source_manifest.get("resources")
    if not isinstance(source_resources, Mapping):
        return _decision(False, "source_manifest_invalid")
    resource_entry = source_resources.get(resource)
    if not isinstance(resource_entry, Mapping):
        return _decision(False, "resource_not_complete")
    if resource == "commits" and target["platform"] == "github":
        try:
            source_basis = validate_github_v1_raw_commit_time_basis(source_manifest)
        except (ValueError, ResourceReuseContractError):
            return _decision(False, "request_parameters_mismatch")
        expected_basis = (COMMITTED_TIME if source_request.get("commit_time_basis") == COMMITTED_TIME
                          else LEGACY_COMMIT_TIME)
        if source_basis != expected_basis:
            return _decision(False, "request_parameters_mismatch")
    if target["format_version"] == 2 and resource == "commits" and (
        source_manifest.get("commit_time_basis") != COMMITTED_TIME
        or resource_entry.get("time_field") != COMMITTED_TIME_FIELDS.get(target["platform"])
    ):
        return _decision(False, "request_parameters_mismatch")
    required_status = "success" if source_request["platform"] == "github" else "complete"
    if resource_entry.get("status") != required_status:
        return _decision(False, "resource_not_complete")
    if resource_entry.get("path") != RESOURCE_FILENAMES[resource]:
        return _decision(False, "source_manifest_mismatch")
    if source_request["platform"] != "github" and resource_entry.get("end_reached") is not True:
        return _decision(False, "resource_not_complete")
    written = resource_entry.get("written")
    if not _valid_count(written):
        return _decision(False, "source_manifest_invalid")

    proofs = source_contract.get("resources")
    if not isinstance(proofs, Mapping):
        return _decision(False, "source_contract_invalid")
    if any(not isinstance(name, str) or name not in RESOURCE_FILENAMES for name in proofs):
        return _decision(False, "source_contract_invalid")
    for proof_name, proof_value in proofs.items():
        try:
            _validate_proof(source_request, proof_name, proof_value)
        except ResourceReuseContractError:
            return _decision(False, "source_contract_invalid")
    proof = proofs.get(resource)
    try:
        validated_proof = _validate_proof(source_request, resource, proof)
    except ResourceReuseContractError:
        return _decision(False, "source_file_evidence_invalid")
    if validated_proof["record_count"] != written:
        return _decision(False, "source_file_evidence_invalid")

    try:
        observed = _validate_observed_file(observed_file)
    except ResourceReuseContractError as exc:
        return _decision(False, exc.reason_code)
    if any(observed[key] != validated_proof[proof_key] for key, proof_key in (
        ("sha256", "sha256"), ("byte_count", "byte_count"), ("record_count", "record_count")
    )):
        return _decision(False, "source_file_digest_mismatch")

    reuse_record = {
        "status": "reused",
        "source_run_id": source_run_id,
        "source_resource": resource,
        "source_repository_identity": source_request["repository_identity"],
        "source_started_at": source_manifest["started_at"],
        "source_completed_at": source_manifest["completed_at"],
        "source_snapshot_at": validated_proof["snapshot_at"],
        "source_sha256": validated_proof["sha256"],
        "parameter_fingerprint": validated_proof["parameter_fingerprint"],
        "record_count": validated_proof["record_count"],
        "reused_at": reused_at,
    }
    return {"eligible": True, "reason_code": "eligible", "reuse_record": reuse_record}


def _validate_identity(value: object) -> dict[str, str]:
    try:
        identity = validate_repository_identity(value)
    except (TypeError, ValueError) as exc:
        raise ResourceReuseContractError("request_parameters_invalid") from exc
    return identity


def _normalize_api_url(value: object, platform: str, instance_url: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip() or "\\" in value:
        raise ResourceReuseContractError("request_parameters_invalid")
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError as exc:
        raise ResourceReuseContractError("request_parameters_invalid") from exc
    if (
        parsed.scheme.casefold() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or "?" in value
        or "#" in value
        or any(ord(char) < 33 for char in value)
        or "%" in parsed.path
        or "//" in parsed.path
        or any(part in {".", ".."} for part in parsed.path.split("/"))
    ):
        raise ResourceReuseContractError("request_parameters_invalid")
    host = parsed.hostname.casefold()
    authority = f"[{host}]" if ":" in host else host
    if parsed.port is not None and parsed.port != 443:
        authority += f":{parsed.port}"
    path = parsed.path.rstrip("/")
    normalized = urlunsplit(("https", authority, path, "", ""))
    expected = {
        "github": "https://api.github.com",
        "gitee": instance_url + "/api/v5",
        "gitlab": instance_url + "/api/v4",
    }.get(platform)
    if normalized != expected:
        raise ResourceReuseContractError("request_parameters_invalid")
    return normalized


def _date_string(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _valid_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _exact_integer(value: object, expected: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == expected


def _valid_utc_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0)


def _stable_request_projection(request: Mapping[str, Any]) -> dict[str, Any]:
    identity = request["repository_identity"]
    return {
        "platform": request["platform"],
        "instance_url": request["instance_url"],
        "repository": {
            "platform": identity["platform"],
            "instance_url": identity["instance_url"],
            "remote_id": identity["remote_id"],
            "repository_id": identity["repository_id"],
        },
        "since": request["since"],
        "until": request["until"],
        "branch": request["branch"],
        "api_url": request["api_url"],
        "per_page": request["per_page"],
        "max_pages": request["max_pages"],
        "format_version": request["format_version"],
    }


def _window(request: Mapping[str, Any]) -> dict[str, str]:
    since = date.fromisoformat(request["since"])
    until = date.fromisoformat(request["until"])
    start = datetime.combine(since, time.min, tzinfo=timezone.utc)
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return {
        "start": _format_timestamp(start),
        "end_exclusive": _format_timestamp(end),
    }


def _resource_semantics(request: Mapping[str, Any], resource: str) -> dict[str, Any]:
    platform = request["platform"]
    per_page = request["per_page"]
    page = {"per_page": per_page, "page": 1}
    window = _window(request)
    start, end = window["start"], window["end_exclusive"]

    if platform == "github":
        endpoint = {
            "commits": "repos/{repository}/commits",
            "issues": "repos/{repository}/issues",
            "pull_requests": "repos/{repository}/pulls",
            "contributors": "repos/{repository}/contributors",
            "releases": "repos/{repository}/releases",
        }[resource]
        params: dict[str, Any] = dict(page)
        if resource == "commits":
            params.update(since=start, until=end)
        elif resource == "issues":
            params.update(since=start, state="all", sort="created", direction="asc")
        elif resource == "pull_requests":
            params.update(state="all", sort="created", direction="asc")
        if resource == "commits":
            timestamps = (["commit.committer.date"] if request.get("commit_time_basis") == COMMITTED_TIME
                          else ["commit.author.date", "commit.committer.date"])
            early_stop = None
        elif resource in {"issues", "pull_requests"}:
            timestamps = ["created_at"]
            early_stop = "created_at>=end_exclusive"
        elif resource == "releases":
            timestamps = ["published_at", "created_at"]
            early_stop = None if request.get("release_page_policy") == "exhaust" else "timestamp<start"
        else:
            timestamps, early_stop = [], None
        return {
            "endpoint": endpoint,
            "requests": [{"label": "all", "params": params}],
            "window": {"start": start, "end_exclusive": end, "timezone": "UTC"},
            "timestamps": timestamps,
            "exclude_pull_request_issues": resource == "issues",
            "early_stop": early_stop,
            "deduplication": "none",
        }

    if resource == "commits":
        params = dict(page)
        if request["branch"] is not None:
            params["sha" if platform == "gitee" else "ref_name"] = request["branch"]
        endpoint = "repos/{repository}/commits" if platform == "gitee" else "projects/{remote_id}/repository/commits"
        requests = [{"label": "default_branch", "params": params}]
    elif resource == "issues" and platform == "gitee":
        endpoint = "repos/{repository}/issues"
        requests = [
            {"label": state, "params": {**page, "state": state}}
            for state in ("open", "progressing", "closed", "rejected")
        ]
    elif resource == "pull_requests" and platform == "gitee":
        endpoint = "repos/{repository}/pulls"
        requests = [
            {"label": state, "params": {**page, "state": state}}
            for state in ("open", "closed", "merged")
        ]
    else:
        if platform == "gitee":
            endpoint = f"repos/{{repository}}/{'contributors' if resource == 'contributors' else 'releases'}"
        else:
            endpoint = {
                "issues": "projects/{remote_id}/issues",
                "pull_requests": "projects/{remote_id}/merge_requests",
                "contributors": "projects/{remote_id}/repository/contributors",
                "releases": "projects/{remote_id}/releases",
            }[resource]
        params = dict(page)
        if platform == "gitlab" and resource in {"issues", "pull_requests"}:
            params.update(scope="all", state="all")
        requests = [{"label": "all", "params": params}]

    if resource == "commits":
        timestamps = [COMMITTED_TIME_FIELDS[platform]]
        dedupe = "sha-or-id"
    elif resource in {"issues", "pull_requests"}:
        timestamps = ["created_at"]
        dedupe = "id"
    elif resource == "releases":
        timestamps = ["published_at", "released_at", "created_at"]
        dedupe = "id-or-gitlab-tag" if platform == "gitlab" else "id"
    elif resource == "contributors":
        timestamps = []
        dedupe = "id-or-gitlab-name-email-snapshot" if platform == "gitlab" else "id-or-gitee-name-email-or-unmerged-row"
        if platform == "gitee":
            requests = [{"label": "all", "params": {}}]
    else:  # guarded by RESOURCE_FILENAMES, retained as a defensive invariant
        raise ResourceReuseContractError("resource_unknown")
    query = window_parameters(platform, resource, date.fromisoformat(request["since"]), date.fromisoformat(request["until"]))
    for item in requests:
        item["params"].update(query)
    return {
        "endpoint": endpoint,
        "requests": requests,
        "window": {"start": start, "end_exclusive": end, "timezone": "UTC"},
        "timestamps": timestamps,
        "early_stop": "created_at<start;descending-created-order" if platform == "gitee" and resource in {"issues", "pull_requests"} else None,
        "deduplication": dedupe,
        **({"commit_time_basis": COMMITTED_TIME} if resource == "commits" else {}),
        **({"pagination": "single_response_snapshot"} if platform == "gitee" and resource == "contributors" else
           {"pagination": "window_query_preserved_v1"} if query else {}),
    }


def _same_stable_repository(source: Mapping[str, Any], target: Mapping[str, Any]) -> bool:
    left = source["repository_identity"]
    right = target["repository_identity"]
    return all(left[key] == right[key] for key in ("platform", "instance_url", "remote_id", "repository_id"))


def _source_manifest_matches_request(manifest: Mapping[str, Any], request: Mapping[str, Any]) -> bool:
    source_format = manifest.get("schema_version", 1)
    if not _exact_integer(source_format, request["format_version"]):
        return False
    identity = request["repository_identity"]
    if (
        manifest.get("repo") != identity["path"]
        or manifest.get("since") != request["since"]
        or manifest.get("until") != request["until"]
        or manifest.get("api_url") != request["api_url"]
    ):
        return False
    expected_window = _window(request)
    if manifest.get("window") != expected_window:
        return False
    if request["format_version"] == 2:
        try:
            manifest_identity = validate_repository_identity(manifest.get("repository_identity"))
        except (TypeError, ValueError):
            return False
        if manifest_identity != identity:
            return False
        detail = manifest.get("repository_detail")
        if not isinstance(detail, Mapping):
            return False
        remote_id = detail.get("id")
        if isinstance(remote_id, bool) or not isinstance(remote_id, (str, int)):
            return False
        try:
            numeric_remote_id = int(str(remote_id))
        except ValueError:
            return False
        if numeric_remote_id <= 0 or str(numeric_remote_id) != identity["remote_id"]:
            return False
        branch_value = detail.get("default_branch")
        source_branch = branch_value if isinstance(branch_value, str) and branch_value.strip() else None
        if source_branch != request["branch"]:
            return False
        path_key = "full_name" if request["platform"] == "gitee" else "path_with_namespace"
        detail_path = detail.get(path_key)
        if isinstance(detail_path, str) and detail_path.strip():
            try:
                normalized_detail_path = normalize_platform_repository(
                    detail_path.strip("/"), request["platform"], request["instance_url"]
                )
            except (TypeError, ValueError):
                return False
            if normalized_detail_path != identity["path"]:
                return False
        if _visibility_from_detail(detail, request["platform"]) != identity["visibility"]:
            return False
    return True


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


def _validate_proof(request: Mapping[str, Any], resource: str, proof: object) -> dict[str, Any]:
    if not isinstance(proof, Mapping):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if set(proof) != PROOF_FIELDS:
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if proof.get("parameter_fingerprint") != parameter_fingerprint(request, resource):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not isinstance(proof.get("sha256"), str) or not _HEX_SHA256.fullmatch(proof["sha256"]):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not _valid_count(proof.get("byte_count")) or not _valid_count(proof.get("record_count")):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not _valid_utc_timestamp(proof.get("snapshot_at")):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    return dict(proof)


def _validate_observed_file(value: object) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != OBSERVED_FILE_FIELDS:
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not isinstance(value.get("sha256"), str) or not _HEX_SHA256.fullmatch(value["sha256"]):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    if not _valid_count(value.get("byte_count")) or not _valid_count(value.get("record_count")):
        raise ResourceReuseContractError("source_file_evidence_invalid")
    return dict(value)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _decision(eligible: bool, reason_code: str) -> dict[str, Any]:
    return {"eligible": eligible, "reason_code": reason_code, "reuse_record": None}
