"""Rebuild commit JSONL from an already validated, exhausted v4 page checkpoint.

This helper is not a collector or a provenance validator. The caller must first
load the checkpoint with GitHubPageCheckpointV4, bind it to the actual request,
and retain the pages. Locally recorded pages cannot prove remote completeness.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator

from project_health.commit_time import COMMITTED_TIME, github_committer_timestamp


def rebuild_commit_pages(state: dict[str, Any], *, window_start: datetime, window_end: datetime,
                         commit_time_basis: str | None = None) -> bytes:
    """Produce RunStorage-compatible JSONL in page order or reject conflicts."""
    if not isinstance(state, dict) or state.get("resource") != "commits":
        raise ValueError("a complete v4 commits checkpoint is required")
    return b"".join(iter_rebuilt_resource_lines(
        state, window_start=window_start, window_end=window_end,
        commit_time_basis=commit_time_basis,
    ))


def build_public_commit_request(*, repo_id: int | str, repo: str, window_start: datetime,
                                window_end: datetime, per_page: int, max_pages: int,
                                commit_time_basis: str | None = None) -> dict[str, Any]:
    """Build the secret-free descriptor for one anonymous public GitHub request."""
    from urllib.parse import quote, urlencode
    if commit_time_basis not in (None, COMMITTED_TIME):
        raise ValueError("unsupported commit time basis")
    if isinstance(repo_id, bool) or not isinstance(repo_id, (int, str)) or not str(repo_id).isdigit() or int(repo_id) <= 0:
        raise ValueError("invalid repository identity")
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("invalid repository path")
    if type(per_page) is not int or not 1 <= per_page <= 100 or type(max_pages) is not int or max_pages <= 0:
        raise ValueError("invalid pagination parameters")
    if any(not isinstance(v, datetime) or v.tzinfo is None or v.utcoffset() is None for v in (window_start, window_end)) or window_start >= window_end:
        raise ValueError("invalid collection window")
    def stamp(value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    start, end = stamp(window_start), stamp(window_end)
    owner, name = repo.split("/", 1)
    url = "https://api.github.com/repos/" + quote(owner, safe="") + "/" + quote(name, safe="") + "/commits?" + urlencode({"per_page": per_page, "since": start, "until": end})
    descriptor = {"version": 1, "platform": "github", "api_url": "https://api.github.com", "auth": "anonymous", "visibility": "public", "repository_id": str(int(repo_id)), "repository_path": repo.casefold(), "resource": "commits", "window_start": start, "window_end_exclusive": end, "per_page": per_page, "max_pages": max_pages, "initial_url": url}
    if commit_time_basis is not None:
        descriptor["commit_time_basis"] = commit_time_basis
    return descriptor


def build_public_page_request(resource: str, *, repo_id: int | str, repo: str,
                              window_start: datetime, window_end: datetime,
                              per_page: int, max_pages: int, commit_time_basis: str | None = None) -> dict[str, Any]:
    """Build the existing public request descriptor for any supported endpoint."""
    from urllib.parse import urlencode
    from .github_page_checkpoint import PUBLIC_PAGE_ENDPOINTS

    if resource not in PUBLIC_PAGE_ENDPOINTS:
        raise ValueError("unsupported resource")
    if commit_time_basis not in (None, COMMITTED_TIME):
        raise ValueError("unsupported commit time basis")
    descriptor = build_public_commit_request(repo_id=repo_id, repo=repo, window_start=window_start,
                                             window_end=window_end, per_page=per_page, max_pages=max_pages,
                                             commit_time_basis=commit_time_basis if resource == "commits" else None)
    if resource == "commits":
        return descriptor
    params: dict[str, str | int] = {"per_page": per_page}
    if resource == "issues":
        params.update(since=descriptor["window_start"], state="all", sort="created", direction="asc")
    elif resource == "pull_requests":
        params.update(state="all", sort="created", direction="desc")
    base = descriptor["initial_url"].split("/commits?", 1)[0]
    descriptor.update(resource=resource, initial_url=base + "/" + PUBLIC_PAGE_ENDPOINTS[resource] + "?" + urlencode(params))
    return descriptor


def _window(window_start: datetime, window_end: datetime) -> tuple[datetime, datetime]:
    if (any(not isinstance(v, datetime) or v.tzinfo is None or v.utcoffset() is None
            for v in (window_start, window_end)) or window_start >= window_end):
        raise ValueError("an explicit ordered time window is required")
    return window_start.astimezone(timezone.utc), window_end.astimezone(timezone.utc)


def public_page_crosses_window(resource: str, records: list[dict[str, Any]], *,
                               window_start: datetime, window_end: datetime) -> bool:
    """Check the whole page before using ordered timestamps as a stopping boundary."""
    from .collector import _parse_timestamp, _record_timestamp

    start, end = _window(window_start, window_end)
    if resource not in {"issues", "pull_requests"} or not isinstance(records, list) or not records:
        return False
    if any(not isinstance(record, dict) for record in records):
        return False
    stamps = [_parse_timestamp(_record_timestamp(resource, record)) for record in records]
    if any(stamp is None for stamp in stamps):
        return False
    if resource == "issues":
        return all(a <= b for a, b in zip(stamps, stamps[1:])) and stamps[-1] >= end
    return all(a >= b for a, b in zip(stamps, stamps[1:])) and stamps[-1] < start


def rebuild_resource_pages(state: dict[str, Any], *, window_start: datetime, window_end: datetime,
                           commit_time_basis: str | None = None) -> bytes:
    """Rebuild deterministic JSONL from a fully consumed resource checkpoint."""
    return b"".join(iter_rebuilt_resource_lines(
        state, window_start=window_start, window_end=window_end,
        commit_time_basis=commit_time_basis,
    ))


def iter_rebuilt_resource_lines(state: dict[str, Any], *, window_start: datetime,
                                window_end: datetime, commit_time_basis: str | None = None,
                                pages: Iterable[dict[str, Any]] | None = None) -> Iterator[bytes]:
    """Yield JSONL from ordered, already verified pages; exhaust to validate all pages."""
    from .collector import _parse_timestamp, _record_timestamp
    from .github_page_checkpoint import PUBLIC_PAGE_ENDPOINTS

    if commit_time_basis not in (None, COMMITTED_TIME):
        raise ValueError("unsupported commit time basis")
    start, end = _window(window_start, window_end)
    if not isinstance(state, dict) or type(state.get("version")) is not int or state["version"] != 4:
        raise ValueError("a complete v4 checkpoint is required")
    resource = state.get("resource")
    if resource not in PUBLIC_PAGE_ENDPOINTS:
        raise ValueError("unsupported resource")
    refs = state.get("pages")
    if not isinstance(refs, list) or not refs:
        raise ValueError("checkpoint has no pages")
    boundary = state.get("termination") == "window_boundary"
    if boundary:
        if resource not in {"issues", "pull_requests"} or not isinstance(state.get("next_url"), str) or not state["next_url"]:
            raise ValueError("invalid window boundary")
    elif state.get("termination") != "exhausted" or state.get("next_url") is not None:
        raise ValueError("a complete v4 checkpoint is required")

    iterator = iter(refs if pages is None else pages)
    seen: dict[str | int, bytes] = {}
    previous_next = None
    for index, ref in enumerate(refs):
        try:
            page = next(iterator)
        except StopIteration as exc:
            raise ValueError("checkpoint page count mismatch") from exc
        if not isinstance(page, dict) or not isinstance(page.get("records"), list):
            raise ValueError("invalid page")
        records = page["records"]
        expected = "window_boundary" if boundary and index == len(refs) - 1 else "complete"
        if page.get("termination") != expected or type(page.get("consumed")) is not int or page["consumed"] != len(records):
            raise ValueError("checkpoint page is not fully consumed")
        if pages is not None and isinstance(ref, dict):
            for key in ("consumed", "termination", "stats"):
                if key in ref and ref[key] != page.get(key):
                    raise ValueError("checkpoint page does not match reference")
        if index == 0 and "initial_url" in state and page.get("url") != state["initial_url"]:
            raise ValueError("checkpoint page order mismatch")
        if index and previous_next is not None and page.get("url") != previous_next:
            raise ValueError("checkpoint page order mismatch")
        previous_next = page.get("next_url")
        if index < len(refs) - 1 and (pages is not None or "next_url" in page) and not previous_next:
            raise ValueError("checkpoint page order mismatch")
        if boundary and index == len(refs) - 1:
            if (previous_next != state["next_url"] or not public_page_crosses_window(
                    resource, records, window_start=start, window_end=end)):
                raise ValueError("invalid window boundary")
        elif index == len(refs) - 1 and "next_url" in page and previous_next is not None:
            raise ValueError("invalid terminal page")
        for record in records:
            if resource == "commits":
                if not isinstance(record, dict) or not isinstance(record.get("sha"), str) or not re.fullmatch(r"[0-9a-fA-F]{40}", record["sha"]):
                    raise ValueError("commit identity is invalid")
                identity: str | int = record["sha"].lower()
            else:
                if not isinstance(record, dict) or type(record.get("id")) is not int or record["id"] <= 0:
                    raise ValueError("record identity is invalid")
                identity = record["id"]
            try:
                canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
                line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
            except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
                raise ValueError("record is invalid") from exc
            digest = hashlib.sha256(canonical).digest()
            if identity in seen:
                if seen[identity] != digest:
                    raise ValueError("conflicting duplicate record")
                continue
            seen[identity] = digest
            if resource == "issues" and "pull_request" in record:
                continue
            if resource == "commits" and commit_time_basis == COMMITTED_TIME:
                stamp = github_committer_timestamp(record)
                if stamp is None:
                    raise ValueError("commit has no valid committer timestamp")
            elif resource != "contributors":
                stamp = _parse_timestamp(_record_timestamp(resource, record))
            else:
                stamp = None
            if resource != "contributors" and (stamp is None or not start <= stamp < end):
                continue
            yield line
    try:
        next(iterator)
    except StopIteration:
        return
    raise ValueError("checkpoint page count mismatch")
