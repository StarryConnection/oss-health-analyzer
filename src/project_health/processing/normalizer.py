"""Normalize one successful GitHub collection run into local JSONL files."""

from __future__ import annotations

import json
import hashlib
import io
import re
from contextlib import ExitStack
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from project_health.analytics.resource_provenance import (
    ResourceProvenanceError,
    validate_raw_resource_provenance_with_pages,
    validate_raw_resource_provenance_with_resource_pages,
    verified_resource_page_snapshots,
)
from project_health.platforms import validate_repository_identity
from project_health.ingestion.release_history import validate_release_history
from project_health.ingestion.github_contributor_snapshot import GITHUB_CONTRIBUTOR_SNAPSHOT
from project_health.ingestion.platform_collector import _read_small_file, _safe_existing_child
from project_health.ingestion.resource_reuse import build_resource_reuse_contract
from project_health.commit_time import (
    COMMITTED_TIME, GITHUB_COMMITTED_TIME_FIELD, GITHUB_SEGMENTED_COMMITS, github_committer_timestamp,
    github_timestamp, validate_commit_time_basis, validate_github_v1_raw_commit_time_basis,
)


RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}

_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class ProcessingError(RuntimeError):
    """Raised when a collection run cannot be processed as a whole."""


class RecordInvalid(ValueError):
    """Raised internally when one input record should be skipped."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SourceMetadata:
    """Metadata copied from the successful collection manifest."""

    repo: str
    source_run_id: str
    window_start: datetime
    window_end: datetime
    collected_at: str
    collection_evidence: dict[str, dict[str, Any]] | None = None
    schema_version: int = 1
    repository_identity: dict[str, str] | None = None
    source_status: str = "success"
    resource_provenance: dict[str, Any] | None = None
    commit_time_basis: str | None = None
    verified_commits_bytes: Any = None
    verified_resource_pages: dict[str, Any] | None = None
    release_history: dict[str, Any] | None = None
    verified_releases_bytes: bytes | None = None
    issue_history: dict[str, Any] | None = None
    issue_history_repository_id: str | None = None
    pr_merge_history: dict[str, Any] | None = None
    complete_month_window: dict[str, str] | None = None


def process_run(
    input_dir: Path,
    output_root: Path = Path("data/processed"),
    *,
    expected_identity: Mapping[str, str] | None = None,
    expected_source_status: str | None = None,
    require_page_resumed: bool = False,
) -> Path:
    """Normalize one successful raw collection run and return its output path."""
    with ExitStack() as snapshots:
        return _process_run(input_dir, output_root, expected_identity=expected_identity,
                            expected_source_status=expected_source_status,
                            require_page_resumed=require_page_resumed, snapshots=snapshots)


def _process_run(input_dir: Path, output_root: Path, *, expected_identity: Mapping[str, str] | None,
                 expected_source_status: str | None, require_page_resumed: bool, snapshots: ExitStack) -> Path:
    source_dir = Path(input_dir)
    destination_root = Path(output_root)
    metadata = _read_source_metadata(source_dir, snapshots)

    # Bind batch claims to the same metadata snapshot that drives output paths.
    if expected_identity is not None and metadata.repository_identity != expected_identity:
        raise ProcessingError("source repository identity does not match batch")
    if expected_source_status is not None and metadata.source_status != expected_source_status:
        raise ProcessingError("source status does not match batch")
    if require_page_resumed and (metadata.resource_provenance or {}).get("resources", {}).get("commits", {}).get("source") != "page_resumed":
        raise ProcessingError("source is not a verified page-resumed run")

    if (metadata.resource_provenance or {}).get("resources", {}).get("commits", {}).get("source") == "page_resumed":
        if not (
            metadata.schema_version == 2
            and metadata.source_status == "partial_failure"
            and metadata.collection_evidence is not None
            and all(
                isinstance(metadata.collection_evidence.get(name), Mapping)
                and metadata.collection_evidence[name].get("status") == "incomplete"
                and metadata.collection_evidence[name].get("end_reached") is False
                and metadata.collection_evidence[name].get("reason") == (
                    "pagination_drift_unknown" if (metadata.resource_provenance or {}).get("schema_version") == 2 or name == "commits" else "pagination_completion_unverified"
                )
                for name in RESOURCE_FILES
            )
            and metadata.verified_commits_bytes is not None
        ):
            raise ProcessingError("page-resumed commits are pending partial-metrics support")

    missing_files = [
        filename
        for resource, filename in RESOURCE_FILES.items()
        if not (source_dir / filename).is_file()
        and not (resource == "commits" and metadata.verified_commits_bytes is not None)
        and resource not in (metadata.verified_resource_pages or {})
        and not (
            metadata.schema_version == 2
            and metadata.collection_evidence is not None
            and metadata.collection_evidence[resource]["status"] == "unavailable"
        )
    ]
    if missing_files:
        raise ProcessingError(
            "source run is missing resource files: " + ", ".join(missing_files)
        )

    repository_slug = (
        metadata.repository_identity["repository_id"]
        if metadata.repository_identity is not None
        else _repository_slug(metadata.repo)
    )
    destination_dir = destination_root / repository_slug / metadata.source_run_id
    if destination_dir.exists():
        raise ProcessingError(f"output directory already exists: {destination_dir}")
    destination_dir.mkdir(parents=True)

    manifest: dict[str, Any] = {
        "status": "running",
        "repo": metadata.repo,
        "source_run_id": metadata.source_run_id,
        "schema_version": metadata.schema_version,
        "processed_at": _format_timestamp(datetime.now(timezone.utc)),
        "window": {
            "start": _format_timestamp(metadata.window_start),
            "end_exclusive": _format_timestamp(metadata.window_end),
        },
        "resources": {},
    }
    if metadata.repository_identity is not None:
        manifest["repository_identity"] = metadata.repository_identity
        manifest["source_status"] = metadata.source_status
    if metadata.collection_evidence is not None:
        manifest["source_collection"] = metadata.collection_evidence
    if metadata.resource_provenance is not None:
        manifest["resource_provenance"] = metadata.resource_provenance
    if metadata.issue_history is not None:
        manifest["issue_history"] = metadata.issue_history
        manifest["issue_history_repository_id"] = metadata.issue_history_repository_id
    if metadata.pr_merge_history is not None:
        manifest["pr_merge_history"] = metadata.pr_merge_history
        manifest["pr_merge_history_repository_id"] = metadata.pr_merge_history["repository_id"]
    if metadata.commit_time_basis is not None:
        manifest["commit_time_basis"] = metadata.commit_time_basis
    _write_manifest(destination_dir, manifest)

    current_resource: str | None = None
    current_stats: dict[str, Any] | None = None

    try:
        for resource, filename in RESOURCE_FILES.items():
            current_resource = resource
            current_stats = _new_stats(filename, metadata.schema_version)
            input_path = source_dir / filename
            output_path = destination_dir / filename

            try:
                verified_bytes = (
                    (metadata.verified_resource_pages or {}).get(resource) if resource in (metadata.verified_resource_pages or {}) else
                    metadata.verified_commits_bytes if resource == "commits" else
                    metadata.verified_releases_bytes if resource == "releases" else None
                )
                release_digest = hashlib.sha256() if resource == "releases" and metadata.release_history is not None else None
                current_stats["written"] = _write_jsonl_atomic(
                    output_path,
                    (
                        _normalized_records(input_path, resource, metadata, current_stats, verified_bytes=verified_bytes)
                        if verified_bytes is not None or input_path.is_file()
                        else iter(())
                    ),
                    **({"digest": release_digest} if release_digest is not None else {}),
                )
                if release_digest is not None:
                    manifest["release_history"] = metadata.release_history
                    manifest["release_history_processed_sha256"] = release_digest.hexdigest()
            except Exception:
                current_stats["status"] = "failed"
                manifest["resources"][resource] = _public_stats(current_stats)
                raise

            current_stats["status"] = "success"
            manifest["resources"][resource] = _public_stats(current_stats)
            _write_manifest(destination_dir, manifest)

        if metadata.complete_month_window is not None and all(
            stats["skipped"] == 0 for stats in manifest["resources"].values()
        ):
            manifest["complete_month_window"] = metadata.complete_month_window
        manifest["status"] = "success"
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        _write_manifest(destination_dir, manifest)
        return destination_dir
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        if current_resource and current_stats is not None:
            manifest["resources"][current_resource] = _public_stats(current_stats)
        manifest["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
        }
        _write_manifest(destination_dir, manifest)
        raise


def validate_raw_issue_history(manifest: Mapping[str, Any], *, repo: str, source_run_id: str, window_start: datetime, window_end: datetime, collected_at: str, schema_version: int) -> tuple[dict[str, Any] | None, str | None]:
    """Bind optional lifecycle evidence to the original collection metadata."""
    issue_history = None
    issue_history_repository_id = None
    if "issue_history" in manifest:
        from project_health.ingestion.issue_history import validate_issue_history
        try:
            if schema_version != 1:
                raise ValueError("unsupported issue history schema")
            contract = manifest.get("resource_reuse")
            descriptor = None
            if contract is not None:
                descriptor = build_resource_reuse_contract(contract["request"], contract["resources"])["request"]
                identity = descriptor["repository_identity"]
                if (identity["path"].casefold() != repo.casefold()
                        or descriptor["api_url"] != manifest["api_url"]
                        or descriptor["since"] != manifest["since"] or descriptor["until"] != manifest["until"]
                        or window_start != datetime.fromisoformat(descriptor["since"]).replace(tzinfo=timezone.utc)
                        or window_end != datetime.fromisoformat(descriptor["until"]).replace(tzinfo=timezone.utc) + timedelta(days=1)):
                    raise ValueError("issue history source descriptor mismatch")
                issue_history_repository_id = identity["remote_id"] if descriptor["platform"] == "github" else None
            issue_history = validate_issue_history(manifest["issue_history"], repo=repo, run_id=source_run_id, repository_id=issue_history_repository_id, window_start=window_start, window_end=window_end,
                                                   per_page=descriptor["per_page"] if descriptor else None, max_pages=descriptor["max_pages"] if descriptor else None)
            if issue_history["repository_id"] != issue_history_repository_id:
                raise ValueError("issue history source identity mismatch")
            if descriptor is None and (issue_history["status"] != "unavailable" or issue_history["reason"] != "unsupported_repository"):
                raise ValueError("issue history descriptor missing")
            observed = _parse_timestamp(issue_history["observed_at"])
            if not _parse_timestamp(manifest["started_at"]) <= observed <= _parse_timestamp(manifest["completed_at"]) or _parse_timestamp(collected_at) != _parse_timestamp(manifest["completed_at"]):
                raise ValueError("issue observation outside collection")
            if issue_history["status"] == "complete":
                if (descriptor is None or descriptor["platform"] != "github"
                        or descriptor["repository_identity"]["visibility"] != "public"
                        or manifest["resources"]["issues"]["status"] != "success"
                        or any(pages > descriptor["max_pages"] for pages in issue_history["pages"].values())
                        or any(len(issue_history[key]) > issue_history["pages"][key] * descriptor["per_page"]
                               for key in ("issues", "events"))):
                    raise ValueError("unsupported issue history source")
        except (KeyError, TypeError, ValueError) as exc:
            raise ProcessingError("source issue history is invalid") from exc
    return issue_history, issue_history_repository_id


def validate_raw_pr_merge_history(
    manifest: Mapping[str, Any], *, repo: str, source_run_id: str,
    window_start: datetime, window_end: datetime, collected_at: str, schema_version: int,
) -> dict[str, Any] | None:
    if "pr_merge_history" not in manifest:
        return None
    from project_health.ingestion.github_pr_merge_history import validate_pr_merge_history

    try:
        if schema_version != 1 or manifest["status"] != "success" or manifest["api_url"] != "https://api.github.com":
            raise ValueError("unsupported PR merge history source")
        contract = manifest["resource_reuse"]
        source = build_resource_reuse_contract(contract["request"], contract["resources"])
        request = source["request"]
        identity = request["repository_identity"]
        if (request["platform"] != "github" or identity["visibility"] != "public"
                or identity["path"].casefold() != repo.casefold() or request["api_url"] != manifest["api_url"]
                or request["since"] != manifest["since"] or request["until"] != manifest["until"]
                or window_start != datetime.fromisoformat(request["since"]).replace(tzinfo=timezone.utc)
                or window_end != datetime.fromisoformat(request["until"]).replace(tzinfo=timezone.utc) + timedelta(days=1)
                or "pull_requests" not in source["resources"] or manifest["resources"]["pull_requests"]["status"] != "success"):
            raise ValueError("PR merge history source descriptor mismatch")
        history = validate_pr_merge_history(manifest["pr_merge_history"], repo=repo, run_id=source_run_id,
            repository_id=identity["remote_id"], window_start=window_start, window_end=window_end)
        observed = _parse_timestamp(history["observed_at"])
        completed = _parse_timestamp(manifest["completed_at"])
        if not _parse_timestamp(manifest["started_at"]) <= observed <= completed or _parse_timestamp(collected_at) != completed:
            raise ValueError("PR observation outside collection")
        return history
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ProcessingError("source PR merge history is invalid") from exc


def _read_source_metadata(source_dir: Path, snapshots: ExitStack) -> SourceMetadata:
    if not source_dir.is_dir():
        raise ProcessingError(f"input directory does not exist: {source_dir}")

    manifest_path = source_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ProcessingError(f"source manifest does not exist: {manifest_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessingError(f"unable to read source manifest: {manifest_path}") from exc

    if not isinstance(manifest, Mapping):
        raise ProcessingError("source manifest must be a JSON object")
    schema_version = manifest.get("schema_version", 1)
    if isinstance(schema_version, bool) or schema_version not in {1, 2}:
        raise ProcessingError("source manifest schema_version is unsupported")
    if schema_version == 1:
        if manifest.get("status") != "success":
            raise ProcessingError("source manifest status must be success")
        repo = manifest.get("repo")
        if not isinstance(repo, str) or not _REPOSITORY_PATTERN.fullmatch(repo):
            raise ProcessingError("source manifest repo must use the owner/name format")
        repository_identity = None
        collection_evidence = _collection_evidence(manifest)
        source_status = "success"
    else:
        source_status = manifest.get("status")
        if not isinstance(source_status, str) or source_status not in {"success", "partial_failure"}:
            raise ProcessingError("v2 source manifest status is unsupported")
        try:
            repository_identity = validate_repository_identity(
                manifest.get("repository_identity")
            )
        except (TypeError, ValueError) as exc:
            raise ProcessingError("source manifest repository identity is invalid") from exc
        repo = manifest.get("repo")
        if repo != repository_identity["path"]:
            raise ProcessingError("source manifest repo does not match repository identity")
        collection_evidence = _platform_collection_evidence(manifest)

    try:
        if schema_version == 2:
            validate_commit_time_basis(manifest, collection_evidence["commits"], repository_identity["platform"])
        else:
            validate_github_v1_raw_commit_time_basis(manifest)
            if "commit_time_basis" in manifest and collection_evidence is None:
                raise ValueError("explicit Commit time basis requires complete collection evidence")
    except ValueError as exc:
        raise ProcessingError("source Commit time basis is invalid") from exc

    window = manifest.get("window")
    if not isinstance(window, Mapping):
        raise ProcessingError("source manifest window is missing")
    try:
        window_start = _parse_timestamp(window.get("start"))
        window_end = _parse_timestamp(window.get("end_exclusive"))
    except ValueError as exc:
        raise ProcessingError("source manifest window contains an invalid timestamp") from exc
    if window_start >= window_end:
        raise ProcessingError("source manifest window must have a positive duration")

    collected_at_value = manifest.get("completed_at") or manifest.get("started_at")
    try:
        collected_at = _format_timestamp(_parse_timestamp(collected_at_value))
    except ValueError as exc:
        raise ProcessingError("source manifest has no valid collection timestamp") from exc

    source_run_id = source_dir.name
    if not source_run_id or source_run_id in {".", ".."}:
        raise ProcessingError("source run directory name is invalid")
    try:
        resource_provenance, verified_resource_pages = snapshots.enter_context(
            verified_resource_page_snapshots(manifest, source_dir, source_run_id=source_run_id)
        )
        if isinstance(raw_provenance := manifest.get("resource_provenance"), Mapping) and raw_provenance.get("schema_version") == 2:
            if set(verified_resource_pages) != set(RESOURCE_FILES):
                raise ProcessingError("page resume validation did not provide all resource snapshots")
        verified_commits_bytes = verified_resource_pages.get("commits")
    except ResourceProvenanceError as exc:
        raise ProcessingError("source resource provenance is invalid") from exc

    commit_source = (resource_provenance or {}).get("resources", {}).get("commits", {}).get("source")
    if (commit_source in {"page_resumed", GITHUB_SEGMENTED_COMMITS}) != (verified_commits_bytes is not None):
        raise ProcessingError("Commit provenance did not provide a valid snapshot")
    release_history = None
    verified_releases_bytes = None
    if "release_history" in manifest:
        try:
            release_history = validate_release_history(manifest["release_history"], repo=repo, run_id=source_run_id, repository_identity=repository_identity)
            stats = manifest["resources"]["releases"]
            provenance = manifest["resource_provenance"]["resources"]["releases"]
            contract = manifest["resource_reuse"]
            checked = build_resource_reuse_contract(contract["request"], contract["resources"])
            proof = checked["resources"]["releases"]
            descriptor = checked["request"]
            source_identity = descriptor["repository_identity"]
            if (stats.get("status") != ("complete" if schema_version == 2 else "success")
                    or (schema_version == 2 and stats.get("end_reached") is not True)
                    or provenance.get("source") != "collected"
                    or descriptor["platform"] != release_history["platform"]
                    or descriptor["api_url"] != manifest["api_url"]
                    or descriptor["since"] != manifest["since"] or descriptor["until"] != manifest["until"]
                    or source_identity["path"].casefold() != repo.casefold()
                    or (repository_identity is not None and source_identity != repository_identity)
                    or (schema_version == 1 and descriptor.get("release_page_policy") != "exhaust")
                    or release_history["pages"] != stats.get("pages", stats.get("requests"))
                    or release_history["fetched"] != stats.get("fetched")
                    or not release_history["observed_at"] == stats.get("snapshot_at") == proof["snapshot_at"]
                    or _parse_timestamp(release_history["observed_at"]) > _parse_timestamp(collected_at_value)):
                raise ValueError("release history collection mismatch")
            verified_releases_bytes = _read_small_file(_safe_existing_child(source_dir, "releases.jsonl"), 256 * 1024 * 1024, None)
            if (not hashlib.sha256(verified_releases_bytes).hexdigest() == release_history["releases_sha256"] == proof["sha256"]
                    or len(verified_releases_bytes) != proof["byte_count"]
                    or verified_releases_bytes.count(b"\n") != proof["record_count"]):
                raise ValueError("release history resource mismatch")
        except Exception as exc:
            raise ProcessingError("source release history is invalid") from exc
    issue_history, issue_history_repository_id = validate_raw_issue_history(
        manifest, repo=repo, source_run_id=source_run_id, window_start=window_start,
        window_end=window_end, collected_at=collected_at, schema_version=schema_version,
    )
    pr_merge_history = validate_raw_pr_merge_history(
        manifest, repo=repo, source_run_id=source_run_id, window_start=window_start,
        window_end=window_end, collected_at=collected_at, schema_version=schema_version,
    )
    return SourceMetadata(
        repo=repo,
        source_run_id=source_run_id,
        window_start=window_start,
        window_end=window_end,
        collected_at=collected_at,
        collection_evidence=collection_evidence,
        schema_version=schema_version,
        repository_identity=repository_identity,
        source_status=source_status,
        resource_provenance=resource_provenance,
        commit_time_basis=manifest.get("commit_time_basis"),
        verified_commits_bytes=verified_commits_bytes,
        verified_resource_pages=verified_resource_pages,
        release_history=release_history,
        verified_releases_bytes=verified_releases_bytes,
        issue_history=issue_history,
        issue_history_repository_id=issue_history_repository_id,
        pr_merge_history=pr_merge_history,
        complete_month_window=complete_github_month_window(manifest),
    )


def complete_github_month_window(manifest: Mapping[str, Any]) -> dict[str, str] | None:
    """Read the closed months supported by a previously validated ordinary GitHub manifest."""
    if (manifest.get("schema_version", 1) != 1 or manifest.get("commit_time_basis") != COMMITTED_TIME
            or manifest.get("status") != "success"):
        return None
    detail, requested, resources = (
        manifest.get("repository_detail"), manifest.get("window"), manifest.get("resources"),
    )
    if not all(isinstance(value, Mapping) for value in (detail, requested, resources)):
        return None
    birth = github_timestamp(detail.get("created_at"))
    start = github_timestamp(requested.get("start"))
    end = github_timestamp(requested.get("end_exclusive"))
    completed = github_timestamp(manifest.get("completed_at"))
    if birth is None or start is None or end is None or completed is None:
        return None

    snapshots = []
    for name in RESOURCE_FILES:
        if name == "contributors":
            continue
        stats = resources.get(name)
        if (not isinstance(stats, Mapping) or stats.get("status") != "success"
                or type(stats.get("undated_skipped")) is not int or stats["undated_skipped"] != 0):
            return None
        observed = github_timestamp(stats.get("snapshot_at"))
        if observed is None or not birth <= observed <= completed:
            return None
        snapshots.append(observed)

    from project_health.analytics.issue_maintenance import closed_month_window

    bounds = closed_month_window(max(start, birth), end, min(snapshots))
    if bounds is None:
        return None
    return {"start": _format_timestamp(bounds[0]), "end_exclusive": _format_timestamp(bounds[1])}


def _collection_evidence(
    manifest: Mapping[str, Any],
) -> dict[str, dict[str, Any]] | None:
    """Copy only successful page and record counts from a collection manifest."""

    resources = manifest.get("resources")
    if not isinstance(resources, Mapping) or set(resources) != set(RESOURCE_FILES):
        return None

    evidence: dict[str, dict[str, Any]] = {}
    for resource in RESOURCE_FILES:
        stats = resources.get(resource)
        if not isinstance(stats, Mapping) or stats.get("status") != "success":
            return None
        page_count = stats.get("requests")
        fetched = stats.get("fetched")
        written = stats.get("written")
        skipped = stats.get("skipped")
        counts = (page_count, fetched, written, skipped)
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in counts
        ) or page_count < 1 or fetched != written + skipped:
            return None
        evidence[resource] = {
            "status": "success",
            "page_count": page_count,
            "fetched": fetched,
            "written": written,
            "skipped": skipped,
        }
        if resource == "commits" and "commit_time_basis" in manifest:
            evidence[resource]["time_field"] = stats.get("time_field")
        if "undated_skipped" in stats:
            undated = stats["undated_skipped"]
            if (manifest.get("commit_time_basis") != COMMITTED_TIME or resource == "contributors"
                    or type(undated) is not int or not 0 <= undated <= skipped):
                return None
            evidence[resource]["undated_skipped"] = undated
    return evidence


def _platform_collection_evidence(
    manifest: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    resources = manifest.get("resources")
    expected = {"repository", *RESOURCE_FILES}
    if not isinstance(resources, Mapping) or set(resources) != expected:
        raise ProcessingError("v2 source manifest resources are invalid")
    repository = resources.get("repository")
    if not isinstance(repository, Mapping) or repository.get("status") != "complete":
        raise ProcessingError("v2 source manifest repository detail is incomplete")

    evidence: dict[str, dict[str, Any]] = {}
    for name in RESOURCE_FILES:
        stats = resources.get(name)
        if not isinstance(stats, Mapping):
            raise ProcessingError(f"v2 source manifest resource {name} is invalid")
        status = stats.get("status")
        if not isinstance(status, str) or status not in {"complete", "unavailable", "incomplete"}:
            raise ProcessingError(f"v2 source manifest resource {name} status is invalid")
        pages = stats.get("pages")
        requests = stats.get("requests")
        fetched, written, skipped = (
            stats.get("fetched"),
            stats.get("written"),
            stats.get("skipped"),
        )
        for field_name, value in (
            ("pages", pages),
            ("requests", requests),
            ("fetched", fetched),
            ("written", written),
            ("skipped", skipped),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ProcessingError(f"v2 source manifest resource {name} {field_name} is invalid")
        end_reached = stats.get("end_reached")
        if not isinstance(end_reached, bool):
            raise ProcessingError(f"v2 source manifest resource {name} end_reached is invalid")
        if pages != requests or fetched != written + skipped:
            raise ProcessingError(f"v2 source manifest resource {name} counts are inconsistent")
        if status == "complete" and pages < 1:
            raise ProcessingError(f"v2 source manifest resource {name} has no completion request")
        if status == "complete" and not end_reached:
            raise ProcessingError(f"v2 source manifest resource {name} is falsely complete")
        reason = stats.get("reason")
        if status != "complete" and (not isinstance(reason, str) or not reason.strip()):
            raise ProcessingError(f"v2 source manifest resource {name} reason is missing")

        item: dict[str, Any] = {
            "status": status,
            "page_count": pages,
            "fetched": fetched,
            "written": written,
            "skipped": skipped,
            "end_reached": end_reached,
        }
        for field_name in ("time_field", "snapshot_at", "reason"):
            value = stats.get(field_name)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ProcessingError(
                        f"v2 source manifest resource {name} {field_name} is invalid"
                    )
                if field_name == "snapshot_at":
                    try:
                        item[field_name] = _format_timestamp(_parse_timestamp(value))
                    except ValueError as exc:
                        raise ProcessingError(
                            f"v2 source manifest resource {name} snapshot_at is invalid"
                        ) from exc
                else:
                    item[field_name] = value
        state_requests = stats.get("state_requests")
        if state_requests is not None:
            item["state_requests"] = _platform_state_requests(name, state_requests)
            state_complete = all(
                state["status"] == "complete"
                for state in item["state_requests"].values()
            )
            if status == "complete" and not state_complete:
                raise ProcessingError(
                    f"v2 source manifest resource {name} state statuses are inconsistent"
                )
        evidence[name] = item
    return evidence


def _platform_state_requests(resource: str, value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, Mapping):
        raise ProcessingError(f"v2 source manifest resource {resource} state_requests is invalid")
    if not value:
        raise ProcessingError(f"v2 source manifest resource {resource} state_requests is empty")
    result: dict[str, dict[str, Any]] = {}
    for label, item in value.items():
        if not isinstance(label, str) or not label.strip() or not isinstance(item, Mapping):
            raise ProcessingError(f"v2 source manifest resource {resource} state request is invalid")
        allowed = {"status", "requests", "pages", "fetched", "end_reached", "reason"}
        if set(item) - allowed or not {"status", "requests", "pages", "fetched", "end_reached"} <= set(item):
            raise ProcessingError(f"v2 source manifest resource {resource} state request fields are invalid")
        status = item["status"]
        if status not in {"complete", "incomplete"}:
            raise ProcessingError(f"v2 source manifest resource {resource} state request status is invalid")
        for field_name in ("requests", "pages", "fetched"):
            count = item[field_name]
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ProcessingError(f"v2 source manifest resource {resource} state request count is invalid")
        if item["requests"] != item["pages"] or not isinstance(item["end_reached"], bool):
            raise ProcessingError(f"v2 source manifest resource {resource} state request counts are inconsistent")
        reason = item.get("reason")
        if status == "complete" and not item["end_reached"]:
            raise ProcessingError(f"v2 source manifest resource {resource} complete state is invalid")
        if status == "complete" and item["pages"] < 1:
            raise ProcessingError(f"v2 source manifest resource {resource} complete state has no request")
        if status == "incomplete" and (not isinstance(reason, str) or not reason.strip()):
            raise ProcessingError(f"v2 source manifest resource {resource} state reason is missing")
        state = {
            "status": status,
            "page_count": item["pages"],
            "fetched": item["fetched"],
            "end_reached": item["end_reached"],
        }
        if reason is not None:
            state["reason"] = reason
        result[label] = state
    return result


def _normalized_records(
    input_path: Path,
    resource: str,
    metadata: SourceMetadata,
    stats: dict[str, Any],
    *,
    verified_bytes: Any = None,
) -> Iterator[dict[str, Any]]:
    seen: set[str] = set()

    try:
        handle = (io.TextIOWrapper(io.BytesIO(verified_bytes) if isinstance(verified_bytes, bytes) else verified_bytes, encoding="utf-8")
                  if verified_bytes is not None else input_path.open("r", encoding="utf-8"))
    except OSError:
        raise

    with handle:
        for line_number, line in enumerate(handle, start=1):
            stats["input_records"] += 1
            if not line.strip():
                _mark_invalid(stats, "invalid_json")
                continue

            try:
                raw = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                _mark_invalid(stats, "invalid_json")
                continue

            try:
                if (
                    metadata.schema_version == 2
                    and resource == "contributors"
                    and metadata.repository_identity is not None
                    and metadata.repository_identity["platform"] == "gitee"
                    and isinstance(raw, dict)
                ):
                    normalized = _normalize_platform_contributor(
                        raw, metadata, snapshot_row_number=line_number
                    )
                else:
                    normalized = _normalize_record(resource, raw, metadata)
            except RecordInvalid as exc:
                if metadata.schema_version == 2 and exc.reason in {
                    "outside_source_window",
                    "future_release",
                    "release_not_yet_published",
                }:
                    _mark_filtered(stats, exc.reason)
                else:
                    _mark_invalid(stats, exc.reason)
                continue

            record_id = normalized["record_id"]
            if record_id in seen:
                stats["duplicates"] += 1
                stats["skipped"] += 1
                continue
            seen.add(record_id)
            if "actor_events" in stats:
                stats["actor_events"] += 1
                if normalized.get("actor_login") is not None:
                    stats["identified_actors"] += 1
            yield normalized


def _normalize_record(
    resource: str,
    raw: Any,
    metadata: SourceMetadata,
) -> dict[str, Any]:
    if metadata.schema_version == 2:
        return _normalize_platform_record(resource, raw, metadata)
    if not isinstance(raw, dict):
        raise RecordInvalid("not_object")

    if resource == "commits":
        return _normalize_commit(raw, metadata)
    if resource == "issues":
        return _normalize_issue(raw, metadata)
    if resource == "pull_requests":
        return _normalize_pull_request(raw, metadata)
    if resource == "contributors":
        return _normalize_contributor(raw, metadata)
    if resource == "releases":
        return _normalize_release(raw, metadata)
    raise ProcessingError(f"unsupported resource: {resource}")


def _normalize_platform_record(
    resource: str,
    raw: Any,
    metadata: SourceMetadata,
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise RecordInvalid("not_object")
    if resource == "commits":
        return _normalize_platform_commit(raw, metadata)
    if resource == "issues":
        return _normalize_platform_issue(raw, metadata)
    if resource == "pull_requests":
        return _normalize_platform_pull_request(raw, metadata)
    if resource == "contributors":
        return _normalize_platform_contributor(raw, metadata)
    if resource == "releases":
        return _normalize_platform_release(raw, metadata)
    raise ProcessingError(f"unsupported resource: {resource}")


def _normalize_platform_commit(
    raw: dict[str, Any], metadata: SourceMetadata
) -> dict[str, Any]:
    platform = metadata.repository_identity["platform"]
    if platform == "gitlab":
        event_time = _first_valid_time(raw.get("committed_date")) if metadata.commit_time_basis == COMMITTED_TIME else _first_valid_time(raw.get("authored_date"), raw.get("committed_date"))
        author_user = None
        committer_user = None
        author_date_basis = (
            "committed_date" if metadata.commit_time_basis == COMMITTED_TIME else
            "authored_date" if _valid_timestamp(raw.get("authored_date")) is not None else "committed_date"
        )
        author_name = _optional_text(raw.get("author_name"))
        committer_name = _optional_text(raw.get("committer_name"))
    else:
        commit = raw.get("commit")
        author = commit.get("author") if isinstance(commit, Mapping) else None
        committer = commit.get("committer") if isinstance(commit, Mapping) else None
        authored_date = author.get("date") if isinstance(author, Mapping) else None
        committed_date = committer.get("date") if isinstance(committer, Mapping) else None
        if platform == "github" and metadata.commit_time_basis == COMMITTED_TIME:
            event_time = github_committer_timestamp(raw)
        elif metadata.commit_time_basis == COMMITTED_TIME:
            event_time = _first_valid_time(committed_date)
        else:
            event_time = _first_valid_time(authored_date, committed_date)
        author_user = raw.get("author")
        committer_user = raw.get("committer")
        author_date_basis = "commit.committer.date" if metadata.commit_time_basis == COMMITTED_TIME else ("commit.author.date" if _valid_timestamp(authored_date) else "commit.committer.date")
        author_name = _optional_text(author.get("name")) if isinstance(author, Mapping) else None
        committer_name = _optional_text(committer.get("name")) if isinstance(committer, Mapping) else None

    if event_time is None:
        raise RecordInvalid("invalid_timestamp")
    _ensure_in_window(event_time, metadata)
    record_id = _stable_id(raw, "sha", fallback_value=raw.get("id"))
    actor_login = _platform_actor_login(metadata, author_user) or _platform_actor_login(
        metadata, committer_user
    )
    result = _base_record(
        resource="commit",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "sha": record_id,
            "author_login": actor_login,
            "committer_login": _platform_actor_login(metadata, committer_user),
            "author_name": author_name,
            "committer_name": committer_name,
            "event_time_basis": author_date_basis,
        }
    )
    return result


def _normalize_platform_issue(
    raw: dict[str, Any], metadata: SourceMetadata
) -> dict[str, Any]:
    number = _display_number(raw.get("number") if raw.get("number") is not None else raw.get("iid"))
    record_id = _stable_id(raw, "id")
    event_time = _required_time(raw.get("created_at"))
    _ensure_in_window(event_time, metadata)
    state = _optional_text(raw.get("state"))
    if metadata.repository_identity["platform"] == "gitee":
        if state not in {"open", "progressing", "closed", "rejected"}:
            raise RecordInvalid("missing_required_field" if state is None else "invalid_field_type")
        if state in {"closed", "rejected"}:
            finished_at = _format_timestamp(_required_time(raw.get("finished_at")))
        else:
            finished_at = None
        closed_at_basis = "finished_at" if finished_at is not None else None
    else:
        # A current open state may represent a reopened issue; do not infer a
        # completed event from a stale close timestamp.
        if state not in {"opened", "open", "closed"}:
            raise RecordInvalid("missing_required_field" if state is None else "invalid_field_type")
        closed_at = raw.get("closed_at")
        if state == "closed":
            finished_at = _format_timestamp(_required_time(closed_at))
        else:
            finished_at = None
        closed_at_basis = "closed_at" if finished_at is not None else None
    actor_login = _platform_actor_login(metadata, raw.get("user")) or _platform_actor_login(
        metadata, raw.get("author")
    )
    result = _base_record(
        resource="issue",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "number": number,
            "title": _optional_text(raw.get("title")),
            "state": state,
            "updated_at": _format_optional(raw.get("updated_at")),
            "closed_at": _format_optional(finished_at),
            "closed_at_basis": closed_at_basis,
            "author_login": actor_login,
        }
    )
    return result


def _normalize_platform_pull_request(
    raw: dict[str, Any], metadata: SourceMetadata
) -> dict[str, Any]:
    number = _display_number(raw.get("number") if raw.get("number") is not None else raw.get("iid"))
    record_id = _stable_id(raw, "id")
    event_time = _required_time(raw.get("created_at"))
    _ensure_in_window(event_time, metadata)
    state = _optional_text(raw.get("state"))
    platform = metadata.repository_identity["platform"]
    merged_at = raw.get("merged_at")
    native_closed_at = raw.get("closed_at")
    closed_at_basis = "closed_at" if native_closed_at is not None else None
    allowed_states = {"open", "opened", "closed", "merged"}
    if state not in allowed_states:
        raise RecordInvalid("missing_required_field" if state is None else "invalid_field_type")
    if state in {"open", "opened"}:
        native_closed_at = None
        merged_at = None
        closed_at_basis = None
    elif state == "closed":
        native_closed_at = _format_timestamp(_required_time(native_closed_at))
        merged_at = None
        closed_at_basis = "closed_at"
    else:
        merged_at = _format_timestamp(_required_time(merged_at))
        if platform == "gitlab" and native_closed_at is None:
            native_closed_at = merged_at
            closed_at_basis = "merged_at_fallback"
        else:
            native_closed_at = _format_timestamp(_required_time(native_closed_at))
            closed_at_basis = "closed_at"
    actor_login = _platform_actor_login(metadata, raw.get("user")) or _platform_actor_login(
        metadata, raw.get("author")
    )
    result = _base_record(
        resource="pull_request",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "number": number,
            "title": _optional_text(raw.get("title")),
            "state": state,
            "draft": _optional_bool(raw.get("draft")),
            "updated_at": _format_optional(raw.get("updated_at")),
            "closed_at": _format_optional(native_closed_at),
            "closed_at_basis": closed_at_basis,
            "merged_at": _format_optional(merged_at),
            "author_login": actor_login,
        }
    )
    return result


def _normalize_platform_contributor(
    raw: dict[str, Any],
    metadata: SourceMetadata,
    *,
    snapshot_row_number: int | None = None,
) -> dict[str, Any]:
    login = _optional_text(raw.get("login", raw.get("username")))
    account_id = _platform_account_id(raw.get("id"))
    if account_id is not None:
        record_id = str(account_id)
    else:
        name = _optional_text(raw.get("name"))
        email = _optional_text(raw.get("email"))
        if not login and not name and not email:
            if (
                snapshot_row_number is None
                or metadata.repository_identity is None
                or metadata.repository_identity["platform"] != "gitee"
            ):
                raise RecordInvalid("missing_id")
            # This position only preserves a Gitee snapshot row; it is not an
            # account or event-actor identity and is unique within this JSONL.
            record_id = f"snapshot-row:{snapshot_row_number}"
            login = None
        else:
            # Contributor responses are a snapshot; this key is only for de-duplication
            # within that snapshot and never joins an event actor to a platform account.
            record_id = "snapshot:" + "|".join((login or "", name or "", email or ""))
    contributions = raw.get("contributions", raw.get("commits"))
    contributions = _required_int(contributions)
    actor_login = _platform_actor_login(metadata, {"id": account_id})
    result = _base_record(
        resource="contributor",
        record_id=record_id,
        event_time=None,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "user_id": account_id,
            "login": login,
            "contributions": contributions,
        }
    )
    proof = (metadata.resource_provenance or {}).get("resources", {}).get("contributors", {})
    if proof.get("source") == GITHUB_CONTRIBUTOR_SNAPSHOT:
        result["collected_at"] = proof["snapshot_at"]
    return result


def _normalize_platform_release(
    raw: dict[str, Any], metadata: SourceMetadata
) -> dict[str, Any]:
    platform = metadata.repository_identity["platform"]
    published_value = raw.get("published_at")
    basis = "published_at"
    if platform == "gitlab":
        published_value = raw.get("released_at")
        basis = "released_at"
        if published_value is None:
            raise RecordInvalid("release_not_yet_published")
    if platform == "gitee" and published_value is None:
        published_value = raw.get("created_at")
        basis = "created_at_fallback"
    event_time = _valid_timestamp(published_value)
    if event_time is None:
        raise RecordInvalid("invalid_timestamp")
    collected_at = _parse_timestamp(metadata.collected_at)
    if event_time > collected_at:
        raise RecordInvalid("future_release")
    _ensure_in_window(event_time, metadata)
    fallback = raw.get("tag_name")
    record_id = _stable_id(raw, "id", fallback_value=fallback)
    actor_login = _platform_actor_login(metadata, raw.get("author"))
    result = _base_record(
        resource="release",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "release_id": _optional_int(raw.get("id")),
            "tag_name": _optional_text(raw.get("tag_name")),
            "name": _optional_text(raw.get("name")),
            "created_at": _format_optional(raw.get("created_at")),
            "published_at": _format_timestamp(event_time),
            "event_time_basis": basis,
            "draft": _optional_bool(raw.get("draft")),
            "prerelease": _optional_bool(raw.get("prerelease")),
            "author_login": actor_login,
        }
    )
    return result


def _normalize_commit(raw: dict[str, Any], metadata: SourceMetadata) -> dict[str, Any]:
    commit = raw.get("commit")
    if not isinstance(commit, Mapping):
        raise RecordInvalid("missing_commit_object")

    sha = _stable_id(raw, "sha")
    committed = metadata.commit_time_basis == COMMITTED_TIME
    if committed:
        event_time = github_committer_timestamp(raw)
    else:
        author_time = _nested_time(commit.get("author"), "date")
        committer_time = _nested_time(commit.get("committer"), "date")
        event_time = author_time or committer_time
    if event_time is None:
        raise RecordInvalid("invalid_timestamp")
    _ensure_in_window(event_time, metadata)

    author_login = _actor_login(raw.get("author"))
    committer_login = _actor_login(raw.get("committer"))
    result = _base_record(
        resource="commit",
        record_id=sha,
        event_time=event_time,
        actor_login=author_login or committer_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "sha": sha,
            "message": _optional_text(commit.get("message")),
            "author_login": author_login,
            "committer_login": committer_login,
            "parent_count": _parent_count(commit.get("parents")),
            "page_url": _optional_text(raw.get("html_url")),
        }
    )
    if committed:
        result["event_time_basis"] = GITHUB_COMMITTED_TIME_FIELD
    return result


def _normalize_issue(raw: dict[str, Any], metadata: SourceMetadata) -> dict[str, Any]:
    if "pull_request" in raw:
        raise RecordInvalid("issue_is_pull_request")

    number = _required_int(raw.get("number"))
    record_id = _stable_id(raw, "id", fallback_value=number)
    event_time = _required_time(raw.get("created_at"))
    _ensure_in_window(event_time, metadata)
    actor_login = _actor_login(raw.get("user"))
    result = _base_record(
        resource="issue",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "number": number,
            "title": _optional_text(raw.get("title")),
            "state": _optional_text(raw.get("state")),
            "updated_at": _format_optional(raw.get("updated_at")),
            "closed_at": _format_optional(raw.get("closed_at")),
            "comments": _optional_int(raw.get("comments")),
            "author_login": actor_login,
            "label_names": _label_names(raw.get("labels")),
        }
    )
    return result


def _normalize_pull_request(
    raw: dict[str, Any],
    metadata: SourceMetadata,
) -> dict[str, Any]:
    number = _required_int(raw.get("number"))
    record_id = _stable_id(raw, "id", fallback_value=number)
    event_time = _required_time(raw.get("created_at"))
    _ensure_in_window(event_time, metadata)
    actor_login = _actor_login(raw.get("user"))
    result = _base_record(
        resource="pull_request",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "number": number,
            "title": _optional_text(raw.get("title")),
            "state": _optional_text(raw.get("state")),
            "draft": _optional_bool(raw.get("draft")),
            "updated_at": _format_optional(raw.get("updated_at")),
            "closed_at": _format_optional(raw.get("closed_at")),
            "merged_at": _format_optional(raw.get("merged_at")),
            "author_login": actor_login,
            "base_ref": _branch_ref(raw.get("base")),
            "head_ref": _branch_ref(raw.get("head")),
        }
    )
    return result


def _normalize_contributor(
    raw: dict[str, Any],
    metadata: SourceMetadata,
) -> dict[str, Any]:
    user_id = _optional_int(raw.get("id"))
    login = _optional_text(raw.get("login"))
    if user_id is None and login is None:
        raise RecordInvalid("missing_id")
    record_id = _stable_id(raw, "id", fallback_value=login)
    contributions = _required_int(raw.get("contributions"))
    result = _base_record(
        resource="contributor",
        record_id=record_id,
        event_time=None,
        actor_login=login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "user_id": user_id,
            "login": login,
            "contributions": contributions,
            "type": _optional_text(raw.get("type")),
        }
    )
    return result


def _normalize_release(raw: dict[str, Any], metadata: SourceMetadata) -> dict[str, Any]:
    record_id = _stable_id(raw, "id", fallback_value=raw.get("tag_name"))
    created_at = _format_optional(raw.get("created_at"))
    published_at = _format_optional(raw.get("published_at"))
    event_time = _parse_optional(raw.get("published_at")) or _parse_optional(
        raw.get("created_at")
    )
    if event_time is None:
        raise RecordInvalid("invalid_timestamp")
    _ensure_in_window(event_time, metadata)
    actor_login = _actor_login(raw.get("author"))
    result = _base_record(
        resource="release",
        record_id=record_id,
        event_time=event_time,
        actor_login=actor_login,
        raw=raw,
        metadata=metadata,
    )
    result.update(
        {
            "release_id": _optional_int(raw.get("id")),
            "tag_name": _optional_text(raw.get("tag_name")),
            "name": _optional_text(raw.get("name")),
            "created_at": created_at,
            "published_at": published_at,
            "draft": _optional_bool(raw.get("draft")),
            "prerelease": _optional_bool(raw.get("prerelease")),
            "author_login": actor_login,
        }
    )
    return result


def _base_record(
    *,
    resource: str,
    record_id: str,
    event_time: datetime | None,
    actor_login: str | None,
    raw: dict[str, Any],
    metadata: SourceMetadata,
) -> dict[str, Any]:
    return {
        "schema_version": metadata.schema_version,
        "resource": resource,
        "repo": metadata.repo,
        "source_run_id": metadata.source_run_id,
        "record_id": record_id,
        "event_time": _format_timestamp(event_time) if event_time else None,
        "collected_at": metadata.collected_at,
        "actor_login": actor_login,
        "raw": raw,
    }


def _stable_id(
    raw: Mapping[str, Any],
    field: str,
    *,
    fallback_value: Any = None,
) -> str:
    value = raw.get(field)
    if value is None:
        value = fallback_value
    return _as_identifier(value)


def _as_identifier(value: Any) -> str:
    if isinstance(value, bool):
        raise RecordInvalid("invalid_id")
    if isinstance(value, int):
        if value < 0:
            raise RecordInvalid("invalid_id")
        return str(value)
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise RecordInvalid("missing_id")


def _required_int(value: Any) -> int:
    if value is None:
        raise RecordInvalid("missing_required_field")
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RecordInvalid("invalid_field_type")
    return value


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RecordInvalid("invalid_field_type")
    return value


def _platform_account_id(value: Any) -> int | None:
    if value is None:
        return None
    identifier = _as_identifier(value)
    if not identifier.isdecimal():
        raise RecordInvalid("invalid_id")
    try:
        return int(identifier)
    except ValueError as exc:
        raise RecordInvalid("invalid_id") from exc


def _optional_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise RecordInvalid("invalid_field_type")
    return value


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise RecordInvalid("invalid_field_type")
    return value


def _actor_login(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise RecordInvalid("invalid_actor")
    return _optional_text(value.get("login"))


def _platform_actor_login(
    metadata: SourceMetadata,
    value: Any,
) -> str | None:
    if not isinstance(value, Mapping):
        return None
    account_id = value.get("id")
    if isinstance(account_id, bool) or not isinstance(account_id, (int, str)):
        return None
    identity = metadata.repository_identity
    if identity is None:
        return None
    try:
        canonical_id = _as_identifier(account_id)
    except RecordInvalid:
        return None
    if not canonical_id.isdecimal():
        return None
    return f"{identity['platform']}:{identity['instance_url']}:{canonical_id.lstrip('0') or '0'}"


def _display_number(value: Any) -> int | str:
    if isinstance(value, bool):
        raise RecordInvalid("invalid_id")
    if isinstance(value, int):
        if value < 0:
            raise RecordInvalid("invalid_id")
        return value
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise RecordInvalid("missing_id")


def _valid_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return _parse_timestamp(value)
    except (TypeError, ValueError):
        return None


def _first_valid_time(*values: Any) -> datetime | None:
    return next((parsed for value in values if (parsed := _valid_timestamp(value))), None)


def _nested_time(value: Any, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise RecordInvalid("invalid_field_type")
    return _parse_optional(value.get(field))


def _required_time(value: Any) -> datetime:
    parsed = _parse_optional(value)
    if parsed is None:
        raise RecordInvalid("invalid_timestamp")
    return parsed


def _parse_optional(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return _parse_timestamp(value)
    except ValueError as exc:
        raise RecordInvalid("invalid_timestamp") from exc


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty string")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _format_optional(value: Any) -> str | None:
    parsed = _parse_optional(value)
    return _format_timestamp(parsed) if parsed else None


def _format_timestamp(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    timespec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=timespec).replace("+00:00", "Z")


def _ensure_in_window(value: datetime, metadata: SourceMetadata) -> None:
    if not metadata.window_start <= value < metadata.window_end:
        raise RecordInvalid("outside_source_window")


def _parent_count(value: Any) -> int | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise RecordInvalid("invalid_field_type")
    return len(value)


def _label_names(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise RecordInvalid("invalid_field_type")
    names: list[str] = []
    for label in value:
        if not isinstance(label, Mapping):
            raise RecordInvalid("invalid_field_type")
        name = label.get("name")
        if not isinstance(name, str):
            raise RecordInvalid("invalid_field_type")
        names.append(name)
    return names


def _branch_ref(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise RecordInvalid("invalid_field_type")
    return _optional_text(value.get("ref"))


def _new_stats(filename: str, schema_version: int = 1) -> dict[str, Any]:
    stats = {
        "path": filename,
        "input_records": 0,
        "written": 0,
        "invalid": 0,
        "duplicates": 0,
        "skipped": 0,
        "invalid_reasons": {},
    }
    if schema_version == 2:
        stats.update({"filtered": 0, "filter_reasons": {}, "actor_events": 0, "identified_actors": 0})
    return stats


def _mark_invalid(stats: dict[str, Any], reason: str) -> None:
    stats["invalid"] += 1
    stats["skipped"] += 1
    reasons = stats["invalid_reasons"]
    reasons[reason] = reasons.get(reason, 0) + 1


def _mark_filtered(stats: dict[str, Any], reason: str) -> None:
    stats["filtered"] += 1
    stats["skipped"] += 1
    reasons = stats["filter_reasons"]
    reasons[reason] = reasons.get(reason, 0) + 1


def _public_stats(stats: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in stats.items() if not key.startswith("_") and key not in {"actor_events", "identified_actors"}}
    result["invalid_reasons"] = dict(sorted(stats["invalid_reasons"].items()))
    if "filtered" in stats:
        result["filter_reasons"] = dict(sorted(stats["filter_reasons"].items()))
        events = stats["actor_events"]
        identified = stats["identified_actors"]
        actor_status = "complete"
        actor_reason = None
        if identified < events:
            actor_status = "incomplete" if identified else "unavailable"
            reason_prefix = (
                "snapshot_"
                if stats["path"] == RESOURCE_FILES["contributors"]
                else ""
            )
            actor_reason = (
                reason_prefix + "stable_actor_id_missing"
                if identified
                else reason_prefix + "stable_actor_id_unavailable"
            )
        result["actor_identity"] = {"status": actor_status, "reason": actor_reason}
    return result


def _repository_slug(repo: str) -> str:
    if not _REPOSITORY_PATTERN.fullmatch(repo):
        raise ProcessingError("repo must use the owner/name format")
    return repo.replace("/", "__", 1)


def _write_jsonl_atomic(
    target: Path,
    records: Iterator[dict[str, Any]],
    *,
    digest: Any = None,
) -> int:
    partial = target.with_suffix(f"{target.suffix}.partial")
    count = 0
    with partial.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            handle.write(line)
            if digest is not None:
                digest.update(line.encode("utf-8"))
            count += 1
    partial.replace(target)
    return count


def _write_manifest(destination_dir: Path, manifest: dict[str, Any]) -> None:
    target = destination_dir / "manifest.json"
    partial = target.with_suffix(".json.partial")
    with partial.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    partial.replace(target)
