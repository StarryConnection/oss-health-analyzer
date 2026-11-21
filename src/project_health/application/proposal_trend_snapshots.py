"""Proposal result snapshots and the local file store.

The caller must hold the workspace lock, validate the workspace, and compute
response on the server before saving. These checks do not defeat an external
process racing directory replacement.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile

from .curated_import import _contained_without_reparse, _is_link_or_junction
from project_health.ingestion.platform_collector import _safe_existing_path

MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024
MAX_DEPTH = 64
MAX_LIST = 100
MAX_SCAN = 1000
MAX_LIST_BYTES = 32 * 1024 * 1024
_ID = re.compile(r"^[0-9a-f]{32}$")
_BATCH_PERIOD = re.compile(r"(?!0000)[0-9]{4}-(0[1-9]|1[0-2])")
_FIELDS = {"version", "snapshot_id", "created_at", "request", "response", "sha256"}


class SnapshotConflict(ValueError):
    """The destination already holds different content for this snapshot ID."""


class SnapshotSourceMismatch(ValueError):
    """The transferred request and result differ from the target evaluation."""


def _json_value(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("snapshot nesting too deep")
    if value is None or type(value) in (bool, int, str):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("non-finite number")
        return
    if type(value) is list:
        for item in value:
            _json_value(item, depth + 1)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("invalid JSON key")
            _json_value(item, depth + 1)
        return
    raise ValueError("invalid JSON value")


def _encode(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid snapshot JSON") from exc


def _directory(workspace_root, create=False, *, period=None):
    root = _safe_existing_path(Path(workspace_root), directory=True)
    if period is not None and (type(period) is not str or not _BATCH_PERIOD.fullmatch(period)):
        raise ValueError("invalid batch month")
    report_path = ("proposal_fixed_trend",) if period is None else ("proposal_batches", period)
    path = root
    for component in ("data", "reports", *report_path):
        path = path / component
        if not _contained_without_reparse(path, root):
            raise ValueError("unsafe snapshot directory")
        if create:
            try:
                path.mkdir()
            except FileExistsError:
                pass
        elif not path.exists() and not _is_link_or_junction(path):
            return None
        _safe_existing_path(path, directory=True)
    return path


def _valid_id(snapshot_id):
    if type(snapshot_id) is not str or not _ID.fullmatch(snapshot_id):
        raise ValueError("invalid snapshot id")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def save_snapshot(workspace_root, request_body, computed_response):
    """Persist the caller's server-computed response as a new snapshot."""
    if type(request_body) is not dict or type(computed_response) is not dict:
        raise ValueError("request and response must be objects")
    _json_value(request_body)
    _json_value(computed_response)
    snapshot_id = secrets.token_hex(16)
    content = {"version": 1, "snapshot_id": snapshot_id,
               "created_at": datetime.now(timezone.utc).isoformat(),
               "request": request_body, "response": computed_response}
    _publish_snapshot(workspace_root, _with_digest(content))
    return snapshot_id


def _with_digest(content):
    return {**content, "sha256": hashlib.sha256(_encode(content)).hexdigest()}


def evaluation_digest(response):
    return hashlib.sha256(_encode(response)).hexdigest()


def save_batch_snapshot(workspace_root, request_body, computed_response):
    """Save a server-calculated monthly batch once for these exact inputs and results."""
    identity = {"request": request_body, "response": computed_response}
    _json_value(identity)
    snapshot_id = evaluation_digest(identity)[:32]
    doc = _with_digest({
        "version": 1, "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(), **identity,
    })
    period = request_body["period"]
    _check_batch_scope(doc, period)
    try:
        _publish_snapshot(workspace_root, doc, period=period)
    except FileExistsError:
        current = load_batch_snapshot(workspace_root, period, snapshot_id)
        if _encode(identity) != _encode({"request": current["request"], "response": current["response"]}):
            raise SnapshotConflict("a different batch snapshot already exists") from None
        return current, "unchanged"
    return doc, "saved"


def _check_batch_scope(doc, period):
    request = doc["request"]
    response = doc["response"]
    result = response.get("result")
    if (type(period) is not str or not _BATCH_PERIOD.fullmatch(period) or request.get("period") != period
            or type(result) is not dict or result.get("period") != period
            or type(request.get("workspace_id")) is not str
            or not re.fullmatch(r"workspace-[a-f0-9]{64}", request["workspace_id"])
            or response.get("workspace_id") != request.get("workspace_id") or response.get("experimental") is not True
            or type(request.get("batch_id")) is not str or not 1 <= len(request["batch_id"]) <= 128
            or result.get("batch_id") != request["batch_id"]
            or evaluation_digest({"request": request, "response": response})[:32] != doc["snapshot_id"]):
        raise ValueError("invalid monthly batch snapshot")


def decode_batch_snapshot(raw, period, snapshot_id, workspace_id=None):
    doc = decode_snapshot(raw, snapshot_id)
    _check_batch_scope(doc, period)
    if workspace_id is not None and doc["request"]["workspace_id"] != workspace_id:
        raise ValueError("batch snapshot workspace does not match")
    return doc


def encode_batch_snapshot(doc):
    """Serialize a batch record using the local file format."""
    return _encode(doc)


def batch_snapshot_summary(doc):
    request = doc["request"]
    return {
        "snapshot_id": doc["snapshot_id"],
        "created_at": doc["created_at"],
        "request": {"workspace_id": request["workspace_id"]},
        "batch_id": request["batch_id"],
        "period": request["period"],
    }


def load_batch_snapshot(workspace_root, period, snapshot_id):
    if period is None:
        raise ValueError("batch month required")
    return _load_snapshot(workspace_root, snapshot_id, MAX_SNAPSHOT_BYTES, period=period)


def transfer_snapshot(workspace_root, original, request_body, computed_response):
    """Publish a validated snapshot after an exact destination replay."""
    workspace_id = request_body["workspace_id"]
    if (_encode({**original["request"], "workspace_id": workspace_id}) != _encode(request_body)
            or _encode({**original["response"], "workspace_id": workspace_id}) != _encode(computed_response)):
        raise SnapshotSourceMismatch("snapshot differs from the target evaluation")
    doc = _with_digest({
        "version": original["version"], "snapshot_id": original["snapshot_id"],
        "created_at": original["created_at"], "request": request_body, "response": computed_response,
    })
    try:
        _publish_snapshot(workspace_root, doc)
    except FileExistsError as exc:
        try:
            current = load_snapshot(workspace_root, doc["snapshot_id"])
        except (ValueError, OSError, RuntimeError) as read_exc:
            raise SnapshotConflict("the destination snapshot cannot be matched") from read_exc
        if current["sha256"] != doc["sha256"]:
            raise SnapshotConflict("a different destination snapshot already exists") from exc
        return doc, "unchanged"
    return doc, "imported"


def _publish_snapshot(workspace_root, doc, *, period=None):
    snapshot_id = doc["snapshot_id"]
    _valid_id(snapshot_id)
    payload = _encode(doc)
    if len(payload) > MAX_SNAPSHOT_BYTES:
        raise ValueError("snapshot too large")
    directory = _directory(workspace_root, create=True, period=period)
    target = directory / (snapshot_id + ".json")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", prefix=".snapshot-", dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        _safe_existing_path(directory, directory=True)
        if os.name == "nt":
            os.rename(temporary, target)  # Windows rename fails if target exists.
        else:
            os.link(temporary, target)  # Atomic create-if-absent on POSIX.
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load_snapshot(workspace_root, snapshot_id):
    """Load a bounded, structurally valid and integrity-checked snapshot."""
    return _load_snapshot(workspace_root, snapshot_id, MAX_SNAPSHOT_BYTES)


def _load_snapshot(workspace_root, snapshot_id, byte_limit, *, period=None):
    _valid_id(snapshot_id)
    directory = _directory(workspace_root, period=period)
    if directory is None:
        raise FileNotFoundError(snapshot_id)
    path = directory / (snapshot_id + ".json")
    if not _contained_without_reparse(path, directory):
        raise ValueError("unsafe snapshot file")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > byte_limit:
        raise ValueError("invalid snapshot file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        signature = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink)
        if signature(before) != signature(opened):
            raise ValueError("snapshot changed")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(byte_limit + 1)
        if (len(raw) > byte_limit or len(raw) != opened.st_size
                or signature(opened) != signature(os.fstat(fd))
                or signature(before) != signature(path.lstat())
                or not _contained_without_reparse(path, directory)):
            raise ValueError("snapshot changed")
    finally:
        os.close(fd)
    if period is not None:
        return decode_batch_snapshot(raw, period, snapshot_id)
    return decode_snapshot(raw, snapshot_id)


def decode_snapshot(raw: bytes, expected_id: str | None = None) -> dict:
    """Check the bounded snapshot document independently of its storage path."""
    if type(raw) is not bytes or len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("invalid snapshot file length")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid number")))
        _json_value(doc)
        if (type(doc) is not dict or set(doc) != _FIELDS or type(doc["version"]) is not int
                or doc["version"] != 1 or (expected_id is not None and doc["snapshot_id"] != expected_id)
                or type(doc["request"]) is not dict or type(doc["response"]) is not dict
                or type(doc["created_at"]) is not str or type(doc["sha256"]) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", doc["sha256"])):
            raise ValueError("invalid snapshot document")
        _valid_id(doc["snapshot_id"])
        timestamp = datetime.fromisoformat(doc["created_at"])
        if timestamp.utcoffset() != timezone.utc.utcoffset(None):
            raise ValueError("invalid snapshot time")
        content = {key: value for key, value in doc.items() if key != "sha256"}
        if not hmac.compare_digest(doc["sha256"], hashlib.sha256(_encode(content)).hexdigest()):
            raise ValueError("snapshot integrity mismatch")
        return doc
    except (UnicodeError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid snapshot") from exc


def list_snapshots(workspace_root, *, period=None):
    """Return compact verified summaries from a bounded directory scan.

    Scan at most MAX_SCAN directory entries in filesystem order, and stop
    before a candidate would exceed MAX_LIST_BYTES. Thus a truncated list is
    not necessarily the newest across the whole directory. Among scanned,
    valid documents return the newest MAX_LIST, sorted by UTC creation time
    and ID descending. The budget includes one extra byte per candidate to
    detect a file growing while read. Returns (items, truncated, skipped_count);
    skipped_count counts invalid candidates encountered before truncation.
    """
    directory = _directory(workspace_root, period=period)
    if directory is None:
        return [], False, 0
    reports = []
    truncated = False
    skipped_count = 0
    remaining = MAX_LIST_BYTES
    with os.scandir(directory) as entries:
        for count, entry in enumerate(entries):
            if count >= MAX_SCAN:
                truncated = True
                break
            if not entry.name.endswith(".json") or not _ID.fullmatch(entry.name[:-5]):
                continue
            try:
                size = entry.stat(follow_symlinks=False).st_size
                if size > MAX_SNAPSHOT_BYTES:
                    skipped_count += 1
                    continue
                if size + 1 > remaining:
                    truncated = True
                    break
                remaining -= size + 1
                doc = _load_snapshot(workspace_root, entry.name[:-5], size, period=period)
                workspace_id = doc["request"].get("workspace_id")
                if workspace_id is not None and (type(workspace_id) is not str or len(workspace_id) > 128):
                    raise ValueError("invalid workspace identifier")
                if period is None:
                    summary = {"snapshot_id": doc["snapshot_id"], "created_at": doc["created_at"],
                               "request": {"workspace_id": workspace_id},
                               "mode": "compare" if "projects" in doc["request"] else "single"}
                else:
                    summary = batch_snapshot_summary(doc)
                reports.append(summary)
                reports.sort(key=lambda item: (datetime.fromisoformat(item["created_at"]), item["snapshot_id"]), reverse=True)
                if len(reports) > MAX_LIST:
                    truncated = True
                    del reports[MAX_LIST:]
            except (OSError, ValueError, RuntimeError):
                skipped_count += 1
                continue
    return reports, truncated, skipped_count
