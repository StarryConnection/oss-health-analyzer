"""Rebuild commit JSONL from an already validated, exhausted v4 page checkpoint.

This helper is not a collector or a provenance validator. The caller must first
load the checkpoint with GitHubPageCheckpointV4, bind it to the actual request,
and retain the pages. Locally recorded pages cannot prove remote completeness.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any


def rebuild_commit_pages(state: dict[str, Any], *, window_start: datetime, window_end: datetime) -> bytes:
    """Produce RunStorage-compatible JSONL in page order or reject conflicts."""
    # Import at call time so a future collector can reuse this helper without an
    # import cycle. This preserves the current collector's author-first time basis.
    from .collector import _parse_timestamp, _record_timestamp

    if (not isinstance(state, dict) or state.get("version") != 4 or state.get("resource") != "commits"
            or state.get("termination") != "exhausted" or state.get("next_url") is not None):
        raise ValueError("a complete v4 commits checkpoint is required")
    if (not isinstance(window_start, datetime) or not isinstance(window_end, datetime)
            or window_start.tzinfo is None or window_end.tzinfo is None
            or window_start.utcoffset() is None or window_end.utcoffset() is None
            or window_start >= window_end):
        raise ValueError("an explicit ordered time window is required")
    start, end = window_start.astimezone(timezone.utc), window_end.astimezone(timezone.utc)
    pages = state.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("checkpoint has no pages")
    seen: dict[str, str] = {}
    lines: list[bytes] = []
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("records"), list):
            raise ValueError("invalid page")
        records = page["records"]
        if page.get("termination") != "complete" or type(page.get("consumed")) is not int or page["consumed"] != len(records):
            raise ValueError("checkpoint page is not fully consumed")
        for record in records:
            if not isinstance(record, dict) or not isinstance(record.get("sha"), str) or not re.fullmatch(r"[0-9a-fA-F]{40}", record["sha"]):
                raise ValueError("commit identity is invalid")
            try:
                canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
                line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
            except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
                raise ValueError("commit record is invalid") from exc
            sha = record["sha"].lower()
            if sha in seen:
                if seen[sha] != canonical:
                    raise ValueError("conflicting duplicate commit")
                continue
            seen[sha] = canonical
            stamp = _parse_timestamp(_record_timestamp("commits", record))
            if stamp is not None and start <= stamp < end:
                lines.append(line)
    return b"".join(lines)


def build_public_commit_request(*, repo_id: int | str, repo: str, window_start: datetime,
                                window_end: datetime, per_page: int, max_pages: int) -> dict[str, Any]:
    """Build the secret-free descriptor for one anonymous public GitHub request."""
    from urllib.parse import quote, urlencode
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
    return {"version": 1, "platform": "github", "api_url": "https://api.github.com", "auth": "anonymous", "visibility": "public", "repository_id": str(int(repo_id)), "repository_path": repo.casefold(), "resource": "commits", "window_start": start, "window_end_exclusive": end, "per_page": per_page, "max_pages": max_pages, "initial_url": url}
