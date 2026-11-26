"""Atomic GitHub page checkpoint primitive for the opt-in experimental collector.

Callers must supply a secret-free request identity that binds the repository ID,
window, resource, pagination parameters and authenticated principal. The caller
is responsible for determining that principal, verifying current access,
filtering and deduplication, and choosing a fresh target run. Stored pages are
observations, not a consistent snapshot of a changing remote collection.
Version 3 stores immutable fetched page data separately from its consumed prefix.
The caller supplies the reason for stopping and must atomically coordinate any
external output with this checkpoint before using it for end-to-end recovery.
Versions 1 and 2 can be inspected but cannot be extended or silently migrated.
Pages are immutable files referenced by an atomically replaced index. Each page
and the index are limited to 32 MiB. Target-scale performance is unverified.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from .github_client import _origin
from .platform_collector import (
    _ReuseSourceChanged, _require_plain_file, _safe_existing_child, _safe_existing_path, _same_file_stat,
)

_MAX_BYTES = 32 * 1024 * 1024
PUBLIC_PAGE_ENDPOINTS = {"commits": "commits", "issues": "issues", "pull_requests": "pulls", "contributors": "contributors", "releases": "releases"}
PAGE_RESUME_COPY_MARKER = "github-pages-copy-in-progress"
_RESOURCES = frozenset(PUBLIC_PAGE_ENDPOINTS)
_STATS = frozenset({"requests", "fetched", "written", "skipped"})
_V2_STATS = _STATS | {"consumed"}
_TERMINATIONS = {"complete", "interrupted", "window_boundary"}


class PageCheckpointError(ValueError):
    """Checkpoint is unsafe, inconsistent, oversized, or belongs to another request."""


@dataclass(frozen=True)
class _VerifiedRecordCount:
    count: int


def _open_windows_page_guard(path: Path) -> int:
    """Keep a read descriptor that denies write and delete sharing."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    generic_read, share_read, open_existing, open_reparse_point = 0x80000000, 1, 3, 0x00200000
    handle = create_file(str(path), generic_read, share_read, None, open_existing, open_reparse_point, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        close_handle = kernel.CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle.restype = wintypes.BOOL
        close_handle(handle)
        raise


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
                          encoding="utf-8", errors="strict", max_num_fields=8)
        values = dict(pairs)
        if len(values) != len(pairs) or set(values) - {"per_page", "page", "since", "until", "state", "sort", "direction", "after", "before", "sha"}:
            return None
        if "sha" in values and (
            not re.fullmatch(r"[0-9a-f]{40}", values["sha"])
            or _origin(url) != _origin("https://api.github.com")
            or not re.fullmatch(r"/(?:repos/[^/]+/[^/]+|repositories/[1-9][0-9]*)/commits", parsed.path)
            or set(values) - {"sha", "per_page", "since", "until", "page"}
            or not {"sha", "per_page", "since", "until"} <= set(values)
            or values["per_page"] != "100"
        ):
            return None
        cursors = {name for name in ("after", "before") if name in values}
        if cursors:
            if (len(cursors) != 1 or "page" not in values
                    or _origin(url) != _origin("https://api.github.com")
                    or not re.fullmatch(r"/(?:repos/[^/]+/[^/]+|repositories/[1-9][0-9]*)/issues", parsed.path)):
                return None
            cursor = values[next(iter(cursors))]
            if (len(cursor) > 256 or not re.fullmatch(r"[A-Za-z0-9+/_-]+={0,2}", cursor)
                    or (any(c in cursor for c in "+/") and any(c in cursor for c in "-_"))):
                return None
            url_safe = any(c in cursor for c in "-_")
            try:
                decoded = base64.b64decode(cursor, altchars=b"-_" if url_safe else None, validate=True)
            except (ValueError, binascii.Error):
                return None
            encoded = base64.urlsafe_b64encode(decoded) if url_safe else base64.b64encode(decoded)
            if (not decoded.startswith(b"cursor:v2:") or len(decoded) <= len(b"cursor:v2:")
                    or encoded.decode("ascii") != cursor):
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
        # Cursor values are opaque server state; only the original filters are bound.
        if "after" in original or "before" in original:
            return False
        query.pop("page", None)
        query.pop("after", None)
        query.pop("before", None)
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

    def __init__(self, run_dir: Path, *, resource: str, identity: str, initial_url: str, repository_id: str | None = None) -> None:
        if resource not in _RESOURCES or not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity):
            raise PageCheckpointError("invalid checkpoint identity")
        if not isinstance(initial_url, str) or _origin(initial_url) is None or not _url_ok(initial_url, initial_url):
            raise PageCheckpointError("invalid initial URL")
        try:
            self.run_dir = _safe_existing_path(run_dir, directory=True)
        except (OSError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("unsafe checkpoint directory") from exc
        self.resource, self.identity, self.initial_url = resource, identity, initial_url
        self.alias_initial = None
        if repository_id is not None:
            parts = urlsplit(initial_url)
            endpoint = PUBLIC_PAGE_ENDPOINTS[resource]
            if (not isinstance(repository_id, str)
                    or not re.fullmatch(r'[1-9][0-9]*', repository_id)
                    or _origin(initial_url) != _origin('https://api.github.com')
                    or not re.fullmatch(r'/repos/[^/]+/[^/]+/' + re.escape(endpoint), parts.path)):
                raise PageCheckpointError('invalid repository pagination binding')
            self.alias_initial = urlunsplit((parts.scheme, parts.netloc, f'/repositories/{repository_id}/{endpoint}', parts.query, ''))
        self.filename = f"{resource}.pages.index.json"
        self.legacy_filename = f"{resource}.pages.json"

    def _empty(self) -> dict[str, Any]:
        return {"version": 3, "resource": self.resource, "identity": self.identity,
                "initial_url": self.initial_url, "pages": [], "next_url": self.initial_url,
                "termination": "ready",
                "stats": {"requests": 0, "fetched": 0, "consumed": 0, "written": 0, "skipped": 0}}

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

    def _read_index(self) -> tuple[dict[str, Any], bytes | None]:
        try:
            _safe_existing_path(self.run_dir, directory=True)
            marker = self.run_dir / f"{self.resource}.pages.copy-in-progress"
            if (marker.exists() or marker.is_symlink()) and not getattr(self, "_copy_active", False):
                raise PageCheckpointError("checkpoint copy is incomplete")
            path = self.run_dir / self.filename
            legacy = self.run_dir / self.legacy_filename
            if legacy.exists() or legacy.is_symlink():
                raise PageCheckpointError("legacy checkpoint requires explicit migration")
            if not path.exists() and not path.is_symlink():
                if next(self.run_dir.glob(f"{self.resource}.page-*.json"), None) is not None:
                    raise PageCheckpointError("checkpoint index missing; page commitment is uncertain")
                return self._empty(), None
            raw = self._read_file(self.filename)
            envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
            if not isinstance(envelope, dict) or set(envelope) != {"state", "sha256"}:
                raise PageCheckpointError("invalid checkpoint envelope")
            index = envelope["state"]
            if not isinstance(envelope["sha256"], str) or hashlib.sha256(_canonical(index)).hexdigest() != envelope["sha256"]:
                raise PageCheckpointError("checkpoint digest mismatch")
            self._validate_header(index)
            return index, raw
        except PageCheckpointError:
            raise
        except (OSError, _ReuseSourceChanged, UnicodeError, ValueError, TypeError, RecursionError) as exc:
            raise PageCheckpointError("invalid or unsafe checkpoint") from exc

    def _index_pages(self, index: dict[str, Any], *, appending: bool) -> Iterator[dict[str, Any]]:
        try:
            version = index["version"]
            names: set[str] = set()
            for ref in index["pages"]:
                ref_keys = {"name", "sha256", "consumed", "termination", "stats"} if version in (3, 4) else {"name", "sha256"}
                if (not isinstance(ref, dict) or set(ref) != ref_keys
                    or not isinstance(ref["name"], str)
                    or not re.fullmatch(rf"{re.escape(self.resource)}[.]page-[0-9a-f]{{32}}[.]json", ref["name"])
                    or ref["name"] in names
                    or not isinstance(ref["sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", ref["sha256"])):
                    raise PageCheckpointError("invalid checkpoint page reference")
                names.add(ref["name"])
                page = self._read_page(ref, version, appending=appending)
                if version in (3, 4):
                    page.update({key: ref[key] for key in ("consumed", "termination", "stats")})
                yield page
        except PageCheckpointError:
            raise
        except (OSError, _ReuseSourceChanged, UnicodeError, ValueError, TypeError, RecursionError) as exc:
            raise PageCheckpointError("invalid or unsafe checkpoint") from exc

    def _read_page(self, ref: dict[str, Any], version: int, *, appending: bool) -> dict[str, Any]:
        name = ref["name"]
        guards = getattr(self, "_append_guards", None) if appending and version == 4 else None
        cache = self._append_cache if guards is not None else None
        if cache is not None and name in cache:
            digest, snapshot, page = cache[name]
            current = (self.run_dir / name).lstat()
            _require_plain_file(current)
            if digest != ref["sha256"] or not _same_file_stat(current, snapshot):
                raise PageCheckpointError("checkpoint page changed during append")
            return dict(page)

        descriptor = None
        if guards is not None:
            path = _safe_existing_child(self.run_dir, name)
            try:
                descriptor = _open_windows_page_guard(path)
            except OSError:
                # Some filesystems and long paths cannot supply the guard.
                # The ordinary read still verifies all bytes of this page.
                pass
            else:
                guards.callback(os.close, descriptor)
                snapshot = os.fstat(descriptor)
                _require_plain_file(snapshot)
                if not _same_file_stat(snapshot, path.lstat()):
                    raise PageCheckpointError("checkpoint page changed before append")

        raw = self._read_file(name)
        if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
            raise PageCheckpointError("checkpoint page digest mismatch")
        page = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if version in (3, 4):
            fields = {"url", "records", "next_url"}
            if version == 4:
                fields.update(("first_observed_at", "source", "origin_run_id"))
            if not isinstance(page, dict) or set(page) != fields:
                raise PageCheckpointError("invalid immutable page data")
        if descriptor is not None:
            current = (self.run_dir / name).lstat()
            _require_plain_file(current)
            if not _same_file_stat(current, snapshot) or not _same_file_stat(os.fstat(descriptor), snapshot):
                raise PageCheckpointError("checkpoint page changed during append")
        if appending and version == 4:
            page["records"] = _VerifiedRecordCount(self._record_count(page["records"]))
        if descriptor is not None:
            cache[name] = (ref["sha256"], snapshot, dict(page))
        return page

    def _scan_pages(self, index: dict[str, Any], raw_index: bytes | None, *, appending: bool) -> Iterator[dict[str, Any]]:
        yield from self._validated_pages(index, self._index_pages(index, appending=appending))
        unchanged = (not os.path.lexists(self.run_dir / self.filename) if raw_index is None
                     else self._read_file(self.filename) == raw_index)
        if not unchanged:
            raise PageCheckpointError("checkpoint index changed while scanning")

    def read_pages(self) -> tuple[dict[str, Any], Iterator[dict[str, Any]]]:
        """Return the index and a one-pass verified page reader. Exhaust it before accepting results."""
        index, raw_index = self._read_index()
        return index, self._scan_pages(index, raw_index, appending=False)

    def _load(self, *, appending: bool = False) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        index, raw_index = self._read_index()
        pages = list(self._scan_pages(index, raw_index, appending=appending))
        return {**index, "pages": pages}, index["pages"]

    def load(self) -> dict[str, Any]:
        """Return indexed pages; ignore orphans only when the index exists."""
        return self._load()[0]

    def _validate_header(self, state: Any) -> None:
        if not isinstance(state, dict) or type(state.get("version")) is not int or state["version"] not in (1, 2, 3, 4):
            raise PageCheckpointError("unsupported checkpoint version")
        version = state["version"]
        keys = {"version", "resource", "identity", "initial_url", "pages", "next_url", "stats"}
        if version in (2, 3, 4):
            keys.add("termination")
        if set(state) != keys:
            raise PageCheckpointError("invalid checkpoint state")
        if (state["resource"], state["identity"], state["initial_url"]) != (self.resource, self.identity, self.initial_url):
            raise PageCheckpointError("checkpoint identity mismatch")
        if not isinstance(state["pages"], list):
            raise PageCheckpointError("invalid checkpoint pages")

    @staticmethod
    def _record_count(records: Any) -> int:
        if isinstance(records, _VerifiedRecordCount):
            return records.count
        if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
            raise PageCheckpointError("invalid checkpoint records")
        return len(records)

    def _validate(self, state: Any) -> None:
        self._validate_header(state)
        for _ in self._validated_pages(state, state["pages"]):
            pass

    def _validated_pages(self, state: dict[str, Any], pages: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
        version = state["version"]
        page_count = len(state["pages"])
        expected_url: str | None = self.initial_url
        prior = {"requests": 0, "fetched": 0, "written": 0, "skipped": 0}
        if version in (2, 3, 4):
            prior["consumed"] = 0
        seen_urls: set[str] = set()
        expected_termination = "ready"
        prior_observed = None

        def valid_url(url: object) -> bool:
            query = _query(url) if isinstance(url, str) else None
            return (query is not None and "before" not in query
                    and ("after" not in query or int(query["page"]) > 1)
                    and (_url_ok(url, self.initial_url) or (
                        version == 4 and self.alias_initial is not None and _url_ok(url, self.alias_initial)
                    )))

        for i, page in enumerate(pages):
            page_keys = {"url", "records", "next_url", "stats"}
            if version in (2, 3, 4):
                page_keys |= {"consumed", "termination"}
            if version == 4:
                page_keys |= {"first_observed_at", "source", "origin_run_id"}
            if not isinstance(page, dict) or set(page) != page_keys or page["url"] != expected_url or not valid_url(page["url"]) or page["url"] in seen_urls:
                raise PageCheckpointError("invalid checkpoint page chain")
            if version == 4:
                stamp = page["first_observed_at"]
                if (not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp)
                        or page["source"] != "github_api" or not isinstance(page["origin_run_id"], str)
                        or not re.fullmatch(r"[0-9a-f]{64}", page["origin_run_id"])):
                    raise PageCheckpointError("invalid page provenance")
                try:
                    observed = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                except ValueError as exc:
                    raise PageCheckpointError("invalid observation time") from exc
                if observed > datetime.now(timezone.utc) or (prior_observed is not None and observed < prior_observed):
                    raise PageCheckpointError("invalid observation time order")
                prior_observed = observed
            seen_urls.add(page["url"])
            records, stats, next_url = page["records"], page["stats"], page["next_url"]
            record_count = self._record_count(records)
            if next_url is not None:
                if not valid_url(next_url) or next_url in seen_urls:
                    raise PageCheckpointError("invalid checkpoint next URL")
                current_query, next_query = _query(page["url"]), _query(next_url)
                if current_query is None or next_query is None or int(next_query.get("page", "1")) != int(current_query.get("page", "1")) + 1:
                    raise PageCheckpointError("checkpoint page must advance by one")
            required_stats = _V2_STATS if version in (2, 3, 4) else _STATS
            if not isinstance(stats, dict) or set(stats) != required_stats or any(type(stats[k]) is not int or stats[k] < prior[k] for k in required_stats):
                raise PageCheckpointError("invalid checkpoint statistics")
            if stats["requests"] != prior["requests"] + 1 or stats["fetched"] - prior["fetched"] != record_count:
                raise PageCheckpointError("inconsistent checkpoint statistics")
            if version == 1:
                if stats["fetched"] != stats["written"] + stats["skipped"]:
                    raise PageCheckpointError("inconsistent checkpoint statistics")
            else:
                consumed, termination = page["consumed"], page["termination"]
                if type(consumed) is not int or not 0 <= consumed <= record_count or not isinstance(termination, str) or termination not in _TERMINATIONS:
                    raise PageCheckpointError("invalid page consumption")
                if stats["consumed"] - prior["consumed"] != consumed or stats["consumed"] != stats["written"] + stats["skipped"]:
                    raise PageCheckpointError("inconsistent checkpoint consumption statistics")
                if termination == "complete" and consumed != record_count:
                    raise PageCheckpointError("completed page has unconsumed records")
                if termination == "window_boundary" and consumed == 0:
                    raise PageCheckpointError("window boundary requires a consumed record")
                if termination != "complete" and i != page_count - 1:
                    raise PageCheckpointError("page follows a stopped page")
                expected_termination = termination if termination != "complete" else ("ready" if next_url else "exhausted")
            prior, expected_url = stats, next_url
            yield page
        if state["stats"] != prior or state["next_url"] != expected_url or (version in (2, 3, 4) and state["termination"] != expected_termination):
            raise PageCheckpointError("inconsistent checkpoint tail")

    @staticmethod
    def _v2_stats(stats: dict[str, int]) -> dict[str, int]:
        if not isinstance(stats, dict):
            raise PageCheckpointError("invalid checkpoint statistics")
        result = dict(stats)
        if set(result) == _STATS and all(type(result[k]) is int for k in ("written", "skipped")):
            result["consumed"] = result["written"] + result["skipped"]
        return result

    def _write_version(self) -> int:
        return 3

    def commit_page(self, *, url: str, records: list[dict[str, Any]], next_url: str | None,
                    stats: dict[str, int], consumed: int | None = None,
                    termination: str = "complete", first_observed_at: str | None = None,
                    origin_run_id: str | None = None) -> None:
        """Commit the full HTTP page and a consumed prefix (v3).

        ``interrupted`` permits resuming that prefix with ``advance_page``;
        ``window_boundary`` is terminal for the request, even if next_url exists.
        The remaining raw records stay available in ``load()["pages"][-1]``.
        """
        state, refs = self._load(appending=True)
        if state["version"] != self._write_version():
            raise PageCheckpointError(f"version {state['version']} checkpoint is read-only")
        if state["termination"] != "ready" or state["next_url"] is None or url != state["next_url"]:
            raise PageCheckpointError("page does not follow checkpoint")
        if consumed is None:
            consumed = len(records)
        page = {"url": url, "records": records, "next_url": next_url,
                "stats": self._v2_stats(stats), "consumed": consumed, "termination": termination}
        if state["version"] == 4:
            page.update(first_observed_at=first_observed_at, source="github_api", origin_run_id=origin_run_id)
        elif first_observed_at is not None or origin_run_id is not None:
            raise PageCheckpointError("provenance requires version 4")
        state["pages"].append(page)
        state["next_url"], state["stats"] = next_url, page["stats"]
        state["termination"] = termination if termination != "complete" else ("ready" if next_url else "exhausted")
        self._validate(state)
        self._write_page(state, refs, page, replace_last=False)

    def advance_page(self, *, consumed: int, termination: str, stats: dict[str, int]) -> None:
        """Atomically advance an interrupted page without fetching it again."""
        state, refs = self._load()
        if state["version"] != self._write_version() or state["termination"] != "interrupted":
            raise PageCheckpointError("no interrupted page to advance")
        old = state["pages"][-1]
        new_stats = self._v2_stats(stats)
        if (type(consumed) is not int or consumed < old["consumed"] or
            set(new_stats) != _V2_STATS or any(type(new_stats[k]) is not int for k in _V2_STATS) or
            new_stats["requests"] != old["stats"]["requests"] or new_stats["fetched"] != old["stats"]["fetched"] or
            any(new_stats[k] < old["stats"][k] for k in ("consumed", "written", "skipped"))):
            raise PageCheckpointError("invalid page consumption advance")
        page = {**old, "consumed": consumed, "termination": termination, "stats": new_stats}
        state["pages"][-1] = page
        state["stats"] = new_stats
        state["termination"] = termination if termination != "complete" else ("ready" if page["next_url"] else "exhausted")
        self._validate(state)
        updated_refs = list(refs)
        updated_refs[-1] = {**updated_refs[-1], "consumed": consumed, "termination": termination, "stats": new_stats}
        self._write_index(state, updated_refs)

    def _write_page(self, state: dict[str, Any], refs: list[dict[str, Any]], page: dict[str, Any], *, replace_last: bool) -> None:
        try:
            raw_page = _canonical({key: page[key] for key in (("url", "records", "next_url", "first_observed_at", "source", "origin_run_id") if state["version"] == 4 else ("url", "records", "next_url"))})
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
            ref = {"name": name, "sha256": hashlib.sha256(raw_page).hexdigest(),
                   "consumed": page["consumed"], "termination": page["termination"], "stats": page["stats"]}
            refs = [*(refs[:-1] if replace_last else refs), ref]
            self._write_index(state, refs)
        except PageCheckpointError:
            raise
        except (OSError, _ReuseSourceChanged, ValueError, TypeError, RecursionError) as exc:
            raise PageCheckpointError("cannot commit checkpoint") from exc

    def _write_index(self, state: dict[str, Any], refs: list[dict[str, Any]]) -> None:
        try:
            _safe_existing_path(self.run_dir, directory=True)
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
            raise PageCheckpointError("cannot commit checkpoint index") from exc


class GitHubPageCheckpointV4(GitHubPageCheckpoint):
    """Opt-in provenance checkpoint; single writer, digest is not authentication.

    origin_run_id is a secret-free SHA-256 run identity. The caller records the
    actual first UTC fetch time; neither the timestamp nor origin is attested.
    Copies retain the original provenance; v1-v3 are never promoted.
    """
    def _empty(self) -> dict[str, Any]:
        return {**super()._empty(), "version": 4}

    def _write_version(self) -> int:
        return 4

    @contextmanager
    def append_session(self) -> Iterator[dict[str, Any]]:
        """Reuse validated page counts while Windows holds immutable page handles."""
        if getattr(self, "_append_guards", None) is not None:
            raise PageCheckpointError("checkpoint is already being appended")
        with ExitStack() as guards:
            self._append_guards = guards if os.name == "nt" else None
            self._append_cache = {}
            try:
                yield self._load(appending=True)[0]
            finally:
                self._append_cache.clear()
                self._append_guards = None

    def copy_to(self, target: "GitHubPageCheckpointV4") -> None:
        if not isinstance(target, GitHubPageCheckpointV4):
            raise PageCheckpointError("version 4 target required")
        state, pages = self.read_pages()
        try:
            _safe_existing_path(self.run_dir, directory=True)
            _safe_existing_path(target.run_dir, directory=True)
            same_directory = os.path.samefile(self.run_dir, target.run_dir)
        except (OSError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("unsafe checkpoint directory") from exc
        if not state["pages"] or same_directory:
            raise PageCheckpointError("nonempty source and distinct target required")
        target_state, target_pages = target.read_pages()
        target_index = target.run_dir / target.filename
        if (state["version"] != 4 or target_state["version"] != 4 or target_state["pages"]
                or target_index.exists() or target_index.is_symlink()):
            raise PageCheckpointError("version 4 source and fresh target required")
        if (self.resource, self.identity, self.initial_url) != (target.resource, target.identity, target.initial_url):
            raise PageCheckpointError("checkpoint identity mismatch")
        for _ in target_pages:
            pass
        marker = target.run_dir / f"{target.resource}.pages.copy-in-progress"
        try:
            _safe_existing_path(target.run_dir, directory=True)
            with marker.open("xb") as handle:
                handle.write(b"copy in progress\n")
                handle.flush()
                os.fsync(handle.fileno())
        except (OSError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("cannot begin checkpoint copy") from exc
        target._copy_active = True
        try:
            with target.append_session():
                for page in pages:
                    target.commit_page(url=page["url"], records=page["records"], next_url=page["next_url"],
                                       stats=page["stats"], consumed=page["consumed"], termination=page["termination"],
                                       first_observed_at=page["first_observed_at"], origin_run_id=page["origin_run_id"])
                _, copied_pages = target.read_pages()
                for _ in copied_pages:
                    pass
            _safe_existing_path(target.run_dir, directory=True)
            _safe_existing_child(target.run_dir, marker.name)
            marker.unlink()
        except (OSError, _ReuseSourceChanged) as exc:
            raise PageCheckpointError("cannot complete checkpoint copy") from exc
        finally:
            target._copy_active = False
