"""Validate explicit commit time semantics while preserving legacy data."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from typing import Any

LEGACY_COMMIT_TIME = "authored_with_committer_fallback"
COMMITTED_TIME = "committed_at"
COMMITTED_TIME_FIELDS = {"gitee": "commit.committer.date", "gitlab": "committed_date"}
GITHUB_COMMITTED_TIME_FIELD = "commit.committer.date"
GITHUB_SEGMENTED_COMMITS = "segmented_commits"


def segmented_commit_entry(document: Mapping[str, Any]) -> Mapping[str, Any] | None:
    provenance = document.get("resource_provenance")
    resources = provenance.get("resources") if isinstance(provenance, Mapping) else None
    commits = resources.get("commits") if isinstance(resources, Mapping) else None
    return commits if isinstance(commits, Mapping) and commits.get("source") == GITHUB_SEGMENTED_COMMITS else None


def github_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def github_committer_timestamp(record: Mapping[str, Any]) -> datetime | None:
    commit = record.get("commit")
    committer = commit.get("committer") if isinstance(commit, Mapping) else None
    return github_timestamp(committer.get("date")) if isinstance(committer, Mapping) else None


def validate_github_v1_commit_time_basis(document: Mapping[str, Any], collection: Mapping[str, Any]) -> str:
    if not isinstance(collection, Mapping):
        raise ValueError("GitHub commit collection evidence is invalid")
    field = collection.get("time_field")
    if "commit_time_basis" not in document and "time_field" not in collection:
        return LEGACY_COMMIT_TIME
    if document.get("commit_time_basis") == COMMITTED_TIME and field == GITHUB_COMMITTED_TIME_FIELD:
        return COMMITTED_TIME
    raise ValueError("GitHub commit time basis does not match the collection field")


def validate_github_v1_raw_commit_time_basis(manifest: Mapping[str, Any]) -> str:
    """Require the ordinary hosted collection request and public repository evidence."""
    resources = manifest.get("resources")
    commits = resources.get("commits") if isinstance(resources, Mapping) else None
    collection = commits if isinstance(commits, Mapping) else {}
    reuse = manifest.get("resource_reuse")
    request = reuse.get("request") if isinstance(reuse, Mapping) else None
    if "commit_time_basis" not in manifest:
        if (collection.get("time_field") == GITHUB_COMMITTED_TIME_FIELD
                or (isinstance(request, Mapping) and "commit_time_basis" in request)):
            raise ValueError("GitHub commit request disagrees with the manifest")
        return LEGACY_COMMIT_TIME
    basis = validate_github_v1_commit_time_basis(manifest, collection)

    from project_health.ingestion.resource_reuse import validate_request_descriptor

    schema_version = manifest.get("schema_version", 1)
    if (type(schema_version) is not int or schema_version != 1 or not isinstance(reuse, Mapping)
            or type(reuse.get("schema_version")) is not int or reuse["schema_version"] != 1):
        raise ValueError("GitHub commit time basis requires an ordinary collection request")
    descriptor = validate_request_descriptor(request)
    identity = descriptor["repository_identity"]
    detail = manifest.get("repository_detail")
    if (
        descriptor.get("commit_time_basis") != COMMITTED_TIME or descriptor["platform"] != "github"
        or manifest.get("api_url") != descriptor["api_url"] or manifest.get("repo") != identity["path"]
        or identity["visibility"] != "public" or not isinstance(detail, Mapping)
        or type(detail.get("id")) not in {int, str} or str(detail["id"]) != identity["remote_id"]
        or not isinstance(detail.get("full_name"), str)
        or detail["full_name"].casefold() != identity["path"].casefold() or detail.get("private") is not False
    ):
        raise ValueError("GitHub commit time repository evidence disagrees")
    since, until = descriptor["since"], descriptor["until"]
    after = date.fromisoformat(until) + timedelta(days=1)
    if (
        manifest.get("since") != since or manifest.get("until") != until
        or manifest.get("window") != {"start": f"{since}T00:00:00Z", "end_exclusive": f"{after.isoformat()}T00:00:00Z"}
    ):
        raise ValueError("GitHub commit time request window disagrees")
    return basis


def validate_commit_time_basis(
    document: Mapping[str, Any],
    collection: Mapping[str, Any],
    platform: str | None = None,
) -> str:
    """Reject missing/new-marker contradictions without relabeling old data."""
    if not isinstance(collection, Mapping):
        raise ValueError("Commit collection evidence is invalid")
    field = collection.get("time_field")
    if platform == "github":
        provenance = document.get("resource_provenance")
        resources = provenance.get("resources") if isinstance(provenance, Mapping) else None
        commits = resources.get("commits") if isinstance(resources, Mapping) else None
        request = commits.get("request") if isinstance(commits, Mapping) else None
        if isinstance(request, Mapping) and "commit_time_basis" in request:
            if (type(provenance.get("schema_version")) is int and provenance["schema_version"] == 1
                    and commits.get("source") == GITHUB_SEGMENTED_COMMITS
                    and request.get("commit_time_basis") == document.get("commit_time_basis") == COMMITTED_TIME
                    and field == GITHUB_COMMITTED_TIME_FIELD):
                from project_health.ingestion.github_commit_segments import validate_commit_segments

                validate_commit_segments(commits)
                return COMMITTED_TIME
            if (type(provenance.get("schema_version")) is int and provenance["schema_version"] == 2
                    and commits.get("source") == "page_resumed"
                    and request.get("commit_time_basis") == COMMITTED_TIME
                    and document.get("commit_time_basis") == COMMITTED_TIME
                    and field == GITHUB_COMMITTED_TIME_FIELD):
                return COMMITTED_TIME
            raise ValueError("GitHub page commit time basis does not match the request and collection")
    if "commit_time_basis" not in document:
        if field in COMMITTED_TIME_FIELDS.values():
            raise ValueError("committed Commit time field requires an explicit basis")
        return LEGACY_COMMIT_TIME
    basis = document["commit_time_basis"]
    if not isinstance(basis, str) or basis not in {COMMITTED_TIME, LEGACY_COMMIT_TIME}:
        raise ValueError("Commit time basis is unsupported")
    if basis == COMMITTED_TIME:
        if platform is None:
            raise ValueError("committed Commit time basis requires platform identity")
        allowed = (COMMITTED_TIME_FIELDS.get(platform),)
        if field is None or field not in allowed:
            raise ValueError("Commit time basis does not match the platform time field")
    elif field in COMMITTED_TIME_FIELDS.values():
        raise ValueError("legacy Commit time basis conflicts with committed time field")
    return basis
