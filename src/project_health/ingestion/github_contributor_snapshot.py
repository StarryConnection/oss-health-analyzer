"""Check the local evidence for one ordinary GitHub contributor snapshot."""
from collections.abc import Mapping
from hashlib import sha256
import json
import re

from project_health.commit_time import github_timestamp
from project_health.ingestion.github_archived_pages import ArchivedGithubPageClient
from project_health.platforms import validate_repository_identity


GITHUB_CONTRIBUTOR_SNAPSHOT = "archived_contributor_snapshot"
CONTRIBUTOR_PAGE_DIRECTORY = "contributor-pages"
_OUTPUT_LIMIT = 256 * 1024 * 1024
_ROW_LIMIT = 500_000


def contributor_snapshot_entry(document):
    provenance = document.get("resource_provenance")
    resources = provenance.get("resources") if isinstance(provenance, Mapping) else None
    entry = resources.get("contributors") if isinstance(resources, Mapping) else None
    return entry if isinstance(entry, Mapping) and entry.get("source") == GITHUB_CONTRIBUTOR_SNAPSHOT else None


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def validate_contributor_snapshot(value, *, identity=None, repo=None):
    fields = {"source", "schema_version", "repository_id", "repository_path", "snapshot_at", "page_sha256",
              "output_sha256", "byte_count", "record_count", "contribution_total"}
    if (not isinstance(value, Mapping) or set(value) != fields or value["source"] != GITHUB_CONTRIBUTOR_SNAPSHOT
            or type(value["schema_version"]) is not int or value["schema_version"] != 1
            or not _matches(r"[1-9][0-9]*", value["repository_id"])
            or not _matches(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value["repository_path"])):
        raise ValueError("invalid contributor snapshot proof")
    if repo is not None and value["repository_path"] != repo:
        raise ValueError("contributor snapshot repository path differs")
    if identity is not None:
        source = validate_repository_identity(identity)
        if (source["platform"], source["instance_url"], source["visibility"], source["remote_id"], source["path"]) != (
            "github", "https://github.com", "public", value["repository_id"], value["repository_path"],
        ):
            raise ValueError("contributor snapshot repository identity differs")
    moment = github_timestamp(value["snapshot_at"])
    if moment is None or moment.isoformat(timespec="seconds").replace("+00:00", "Z") != value["snapshot_at"]:
        raise ValueError("invalid contributor snapshot timestamp")
    for field, limit in (("byte_count", _OUTPUT_LIMIT), ("record_count", _ROW_LIMIT), ("contribution_total", (1 << 63) - 1)):
        if type(value[field]) is not int or not 0 <= value[field] <= limit:
            raise ValueError("invalid contributor snapshot bounds")
    pages = value["page_sha256"]
    if (not isinstance(pages, list) or not 1 <= len(pages) <= 10_000
            or any(not _matches(r"[0-9a-f]{64}", digest) for digest in pages)
            or not _matches(r"[0-9a-f]{64}", value["output_sha256"])):
        raise ValueError("invalid contributor snapshot page or output digest")
    return {**value, "page_sha256": list(pages)}


def require_contributor_collection(proof, stats, *, page_key="page_count"):
    if not isinstance(stats, Mapping) or stats.get("status") != "complete" or stats.get("end_reached") is not True:
        raise ValueError("contributor snapshot requires completed collection")
    expected = {page_key: len(proof["page_sha256"]), "fetched": proof["record_count"],
                "written": proof["record_count"], "skipped": 0}
    if (any(type(stats.get(key)) is not int or stats[key] != value for key, value in expected.items())
            or stats.get("snapshot_at") != proof["snapshot_at"]):
        raise ValueError("contributor snapshot collection counts or time differ")


def rebuild_contributor_snapshot(proof, read_evidence, target):
    digests = proof["page_sha256"]
    client = ArchivedGithubPageClient(read_evidence, CONTRIBUTOR_PAGE_DIRECTORY, digests, require_date=True)
    pages = client.stream_pages(f"/repos/{proof['repository_path']}/contributors", params={"per_page": 100},
                                max_pages=len(digests), pagination_alias=f"/repositories/{proof['repository_id']}/contributors")
    seen = set()
    byte_count = 0
    contribution_total = 0
    digest = sha256()
    for page in pages:
        for record in page["records"]:
            account = record.get("id")
            login = record.get("login")
            contributions = record.get("contributions")
            if (type(account) is not int or not 0 < account < (1 << 63) or account in seen or not isinstance(login, str)
                    or not login or login != login.strip() or type(contributions) is not int or contributions < 0):
                raise ValueError("invalid or duplicate contributor account")
            seen.add(account)
            contribution_total += contributions
            line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode() + b"\n"
            byte_count += len(line)
            if byte_count > proof["byte_count"] or len(seen) > proof["record_count"]:
                raise ValueError("contributor snapshot output exceeds its proof")
            target.write(line)
            digest.update(line)
    if (client.page != len(digests) or len(seen) != proof["record_count"]
            or contribution_total != proof["contribution_total"]
            or byte_count != proof["byte_count"] or digest.hexdigest() != proof["output_sha256"]):
        raise ValueError("contributor snapshot output or terminal page differs")
    if client.last_response_at != github_timestamp(proof["snapshot_at"]):
        raise ValueError("contributor snapshot timestamp differs from the final response")
    target.seek(0)
