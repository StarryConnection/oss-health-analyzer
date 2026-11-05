"""Atomic, isolated GitHub page checkpoint primitive (not wired to collection).

Callers must supply a secret-free request identity that binds the repository ID,
window, resource, pagination parameters and authenticated principal. The caller
is responsible for determining that principal, verifying current access,
filtering and deduplication, and choosing a fresh target run. Stored pages are
observations, not a consistent snapshot of a changing remote collection.
Here fetched counts every record in the complete raw HTTP page, unlike the
current collector's consumed-record count when it stops inside a page. Future
integration must preserve separate consumed and terminal-boundary information.
Pages are immutable files referenced by an atomically replaced index. Each page
and the index are limited to 32 MiB. Target-scale performance is unverified.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
import tempfile
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from .github_client import _origin
from .platform_collector import (
    _ReuseSourceChanged, _safe_existing_child, _safe_existing_path, _same_file_stat,
)

_MAX_BYTES = 32 * 1024 * 1024
_RESOURCES = frozenset({"commits", "issues", "pull_requests", "contributors", "releases"})
_STATS = frozenset({"requests", "fetched", "written", "skipped"})


class PageCheckpointError(ValueError):
    """Checkpoint is unsafe, inconsistent, oversized, or belongs to another request."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PageCheckpointError("duplicate checkpoint key")
        result[key] = value
    return result


def _query(url: str) -> dict[str, str] | None:
    """Accept only the parameters emitted by the current GitHub collector."""
    try:
        parsed = urlsplit(url)
        if re.search(r"%(?![0-9A-Fa-f]{2})", parsed.query):
            return None
        pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True,
                          encoding="utf-8", errors="strict", max_num_fields=7)
        values = dict(pairs)
        if len(values) != len(pairs) or set(values) - {"per_page", "page", "since", "until", "state", "sort", "direction"}:
            return None
        for name in ("per_page", "page"):
            if name in values and (not re.fullmatch(r"[1-9][0-9]{0,8}", values[name])
                                   or (name == "per_page" and int(values[name]) > 100)):
                return None
        for timestamp_name in ("since", "until"):
            if timestamp_name not in values:
                continue
            value = values[timestamp_name]
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
                return None
            datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        if any(name in values and values[name] not in allowed for name, allowed in {
            "state": {"all"}, "sort": {"created"}, "direction": {"asc", "desc"},
        }.items()):
            return None
        return values
    except (ValueError, UnicodeError):
        return None


def _url_ok(url: object, initial_url: str) -> bool:
    if not isinstance(url, str) or _origin(url) != _origin(initial_url):
        return False
    try:
        parsed = urlsplit(url)
        initial = urlsplit(initial_url)
        if parsed.scheme.lower() != "https" and not (
            parsed.scheme.lower() == "http" and parsed.hostname is not None
            and parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
        ):
            return False
        query, original = _query(url), _query(initial_url)
        if query is None or original is None:
            return False
        # The server may change only the page cursor; all filters stay bound.
        query.pop("page", None)
        original.pop("page", None)
        return bool(parsed.path) and parsed.path == initial.path and not parsed.fragment and query == original
    except ValueError:
        return False


class GitHubPageCheckpoint:
    """One resource's cumulative page checkpoint in an existing isolated run.

    ``identity`` is a lowercase SHA-256 hexadecimal request fingerprint. It
    MUST cover repository stable ID, window, resource, all request parameters,
    API origin and authenticated principal; never pass a token. ``initial_url``
    is the exact first request URL. URLs may not contain credentials or secrets.
    Only current collector query fields are accepted; a new GitHub pagination
    field or a next link without a numeric page requires an explicit contract update. One writer only. No claim is made about sudden power loss or concurrent path
    replacement; filesystem access to the run directory must be controlled.
    """

    def __init__(self, run_dir: Path, *, resource: str, identity: str, initial_url: str) -> None:
        if resource not in _RESOURCES or not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity):
            raise PageCheckpointError("invalid checkpoint identity")
        if not isinstance(initial_url, str) or _origin(initial_url) is None or not _url_ok(initial_url, initial_url):
            raise PageCheckpointError("invalid initial URL")
        try:
            self.run_dir = _safe_existing_path(run_dir, directory=True)
        except (OSError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("unsafe checkpoint directory") from exc
        self.resource, self.identity, self.initial_url = resource, identity, initial_url
        self.filename = f"{resource}.pages.index.json"
        self.legacy_filename = f"{resource}.pages.json"

    def _empty(self) -> dict[str, Any]:
        return {"version": 1, "resource": self.resource, "identity": self.identity,
                "initial_url": self.initial_url, "pages": [], "next_url": self.initial_url,
                "stats": {"requests": 0, "fetched": 0, "written": 0, "skipped": 0}}

    def _read_file(self, name: str) -> bytes:
        try:
            path = _safe_existing_child(self.run_dir, name)
            before = path.lstat()
            with path.open("rb") as handle:
                if not _same_file_stat(before, os.fstat(handle.fileno())):
                    raise PageCheckpointError("checkpoint changed while reading")
                raw = handle.read(_MAX_BYTES + 1)
                after = os.fstat(handle.fileno())
            if len(raw) > _MAX_BYTES or not _same_file_stat(before, after) or not _same_file_stat(before, path.lstat()):
                raise PageCheckpointError("checkpoint changed or exceeds size limit")
            return raw
        except (OSError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("invalid or unsafe checkpoint file") from exc

    def _load(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        try:
            _safe_existing_path(self.run_dir, directory=True)
            path = self.run_dir / self.filename
            legacy = self.run_dir / self.legacy_filename
            if legacy.exists() or legacy.is_symlink():
                raise PageCheckpointError("legacy checkpoint requires explicit migration")
            if not path.exists() and not path.is_symlink():
                if next(self.run_dir.glob(f"{self.resource}.page-*.json"), None) is not None:
                    raise PageCheckpointError("checkpoint index missing; page commitment is uncertain")
                return self._empty(), []
            envelope = json.loads(self._read_file(self.filename).decode("utf-8"), object_pairs_hook=_unique)
            if not isinstance(envelope, dict) or set(envelope) != {"state", "sha256"}:
                raise PageCheckpointError("invalid checkpoint envelope")
            index = envelope["state"]
            if not isinstance(envelope["sha256"], str) or hashlib.sha256(_canonical(index)).hexdigest() != envelope["sha256"]:
                raise PageCheckpointError("checkpoint digest mismatch")
            if not isinstance(index, dict) or not isinstance(index.get("pages"), list):
                raise PageCheckpointError("invalid checkpoint index")
            refs = index["pages"]
            pages = []
            names: set[str] = set()
            for ref in refs:
                if (not isinstance(ref, dict) or set(ref) != {"name", "sha256"}
                    or not isinstance(ref["name"], str)
                    or not re.fullmatch(rf"{re.escape(self.resource)}[.]page-[0-9a-f]{{32}}[.]json", ref["name"])
                    or ref["name"] in names
                    or not isinstance(ref["sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", ref["sha256"])):
                    raise PageCheckpointError("invalid checkpoint page reference")
                names.add(ref["name"])
                raw = self._read_file(ref["name"])
                if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
                    raise PageCheckpointError("checkpoint page digest mismatch")
                pages.append(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
            state = dict(index)
            state["pages"] = pages
            self._validate(state)
            return state, refs
        except PageCheckpointError:
            raise
        except (OSError, _ReuseSourceChanged, UnicodeError, ValueError, TypeError, RecursionError) as exc:
            raise PageCheckpointError("invalid or unsafe checkpoint") from exc

    def load(self) -> dict[str, Any]:
        """Return indexed pages; ignore orphans only when the index exists."""
        return self._load()[0]

    def _validate(self, state: Any) -> None:
        if not isinstance(state, dict) or set(state) != {"version", "resource", "identity", "initial_url", "pages", "next_url", "stats"}:
            raise PageCheckpointError("invalid checkpoint state")
        if type(state["version"]) is not int or state["version"] != 1 or (state["resource"], state["identity"], state["initial_url"]) != (self.resource, self.identity, self.initial_url):
            raise PageCheckpointError("checkpoint identity mismatch")
        pages = state["pages"]
        if not isinstance(pages, list):
            raise PageCheckpointError("invalid checkpoint pages")
        expected_url: str | None = self.initial_url
        prior = {"requests": 0, "fetched": 0, "written": 0, "skipped": 0}
        seen_urls: set[str] = set()
        for page in pages:
            if not isinstance(page, dict) or set(page) != {"url", "records", "next_url", "stats"} or page["url"] != expected_url or not _url_ok(page["url"], self.initial_url) or page["url"] in seen_urls:
                raise PageCheckpointError("invalid checkpoint page chain")
            seen_urls.add(page["url"])
            records, stats, next_url = page["records"], page["stats"], page["next_url"]
            if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
                raise PageCheckpointError("invalid checkpoint records")
            if next_url is not None:
                if not _url_ok(next_url, self.initial_url) or next_url in seen_urls:
                    raise PageCheckpointError("invalid checkpoint next URL")
                current_query, next_query = _query(page["url"]), _query(next_url)
                if current_query is None or next_query is None or int(next_query.get("page", "1")) != int(current_query.get("page", "1")) + 1:
                    raise PageCheckpointError("checkpoint page must advance by one")
            if not isinstance(stats, dict) or set(stats) != _STATS or any(type(stats[k]) is not int or stats[k] < prior[k] for k in _STATS):
                raise PageCheckpointError("invalid checkpoint statistics")
            if stats["requests"] != prior["requests"] + 1 or stats["fetched"] - prior["fetched"] != len(records) or stats["fetched"] != stats["written"] + stats["skipped"]:
                raise PageCheckpointError("inconsistent checkpoint statistics")
            prior, expected_url = stats, next_url
        if state["stats"] != prior or state["next_url"] != expected_url:
            raise PageCheckpointError("inconsistent checkpoint tail")

    def commit_page(self, *, url: str, records: list[dict[str, Any]], next_url: str | None, stats: dict[str, int]) -> None:
        """Atomically commit a complete raw page and cumulative filter statistics."""
        state, refs = self._load()
        if state["next_url"] is None or url != state["next_url"]:
            raise PageCheckpointError("page does not follow checkpoint")
        page = {"url": url, "records": records, "next_url": next_url, "stats": stats}
        state["pages"].append(page)
        state["next_url"], state["stats"] = next_url, stats
        self._validate(state)
        try:
            raw_page = _canonical(page)
            if len(raw_page) > _MAX_BYTES:
                raise PageCheckpointError("checkpoint page exceeds size limit")
            _safe_existing_path(self.run_dir, directory=True)
            # A failed or interrupted write leaves an unreferenced file. Never
            # overwrite or infer commitment from such files.
            import uuid
            name = f"{self.resource}.page-{uuid.uuid4().hex}.json"
            page_path = self.run_dir / name
            with page_path.open("xb") as handle:
                handle.write(raw_page)
                handle.flush()
                os.fsync(handle.fileno())
            refs = [*refs, {"name": name, "sha256": hashlib.sha256(raw_page).hexdigest()}]
            index = dict(state)
            index["pages"] = refs
            data = _canonical({"state": index, "sha256": hashlib.sha256(_canonical(index)).hexdigest()})
            if len(data) > _MAX_BYTES:
                raise PageCheckpointError("checkpoint index exceeds size limit")
            fd, temp_name = tempfile.mkstemp(prefix=f".{self.resource}-index-", suffix=".tmp", dir=self.run_dir)
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.run_dir / self.filename)
        except PageCheckpointError:
            raise
        except (OSError, _ReuseSourceChanged, ValueError, TypeError, RecursionError) as exc:
            raise PageCheckpointError("cannot commit checkpoint") from exc
