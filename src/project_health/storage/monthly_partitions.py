"""Explicit, disposable monthly projections of existing local run files.

The original processed/curated files remain authoritative. Event partitions use
UTC event_time; contributor rows are snapshots and never acquire an event month.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from project_health.processing.normalizer import RESOURCE_FILES
from project_health.api import curated
from project_health.analytics.metrics import _publish_directory_without_replace
from project_health.platforms import validate_repository_identity


class PartitionError(ValueError):
    """Invalid source, destination, or partition selection."""


_MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_RESOURCES = {name: name[:-1] if name != "pull_requests" else "pull_request" for name in RESOURCE_FILES}


def _month(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PartitionError("event_time must be a timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError("timezone missing")
        return parsed.astimezone(timezone.utc).strftime("%Y-%m")
    except (ValueError, OverflowError) as exc:
        raise PartitionError("event_time must be a timestamp with timezone") from exc


def _check_path(path: Path) -> None:
    """Reject links and Windows reparse points in every existing component."""
    if ".." in path.parts:
        raise PartitionError("parent traversal is not allowed")
    current = Path(os.path.abspath(path))
    while True:
        try:
            info = current.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise PartitionError("unable to inspect path") from exc
        else:
            if stat.S_ISLNK(info.st_mode) or (getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
                raise PartitionError("links and reparse points are not allowed")
        if current == current.parent:
            return
        current = current.parent


def _file(directory: Path, name: str) -> Path:
    path = directory / name
    _check_path(path)
    if not path.is_file():
        raise PartitionError(f"missing or unsafe source file: {name}")
    return path


def _object(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise PartitionError(f"expected object: {path.name}")
    return value


def _digest(path: Path) -> str:
    _file(path.parent, path.name)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _records(path: Path, digest: Any, *, reject_blank: bool = False) -> Iterator[dict[str, Any]]:
    _file(path.parent, path.name)
    with path.open("rb") as handle:
        for line in handle:
            digest.update(line)
            if not line.strip():
                if reject_blank:
                    raise PartitionError("blank metric row")
                continue
            value = json.loads(line.decode("utf-8"))
            if not isinstance(value, dict):
                raise PartitionError(f"expected JSON object in {path.name}")
            yield value


def _verify_sources(paths: dict[str, Path], baseline: dict[str, str]) -> None:
    for name, path in paths.items():
        if _digest(path) != baseline[name]:
            raise PartitionError(f"source file changed: {name}")


def create_monthly_projection(source: Path, destination: Path, *, kind: str,
                              expected_repo: str | None = None, expected_run_id: str | None = None,
                              expected_repository_identity: dict[str, str] | None = None) -> Path:
    """Create a new projection from one processed or curated run.

    The destination's parent must already exist and the destination must not
    exist or overlap the source. Failures retain a separate staging directory.
    This derived index does not authenticate origin or establish monthly completeness.
    """
    source, destination = Path(source), Path(destination)
    strict = any(value is not None for value in (expected_repo, expected_run_id, expected_repository_identity))
    if strict and (not expected_repo or not expected_run_id):
        raise PartitionError("expected repo and run ID are required together")
    if kind not in {"processed", "metrics"}:
        raise PartitionError("kind must be processed or metrics")
    _check_path(source)
    _check_path(destination)
    if not source.is_dir():
        raise PartitionError("source must be an existing non-symlink directory")
    if destination.is_symlink() or destination.exists():
        raise PartitionError("destination already exists")
    if not destination.parent.is_dir():
        raise PartitionError("destination parent must exist")
    source_resolved, dest_resolved = source.resolve(), destination.resolve()
    if source_resolved in dest_resolved.parents or dest_resolved in source_resolved.parents or source_resolved == dest_resolved:
        raise PartitionError("source and destination must not overlap")

    metadata_name = "manifest.json" if kind == "processed" else "summary.json"
    files = RESOURCE_FILES if kind == "processed" else {"metrics": "metrics.jsonl"}
    paths = {key: _file(source, name) for key, name in files.items()}
    source_paths = {metadata_name: _file(source, metadata_name), **{path.name: path for path in paths.values()}}
    baseline = {name: _digest(path) for name, path in source_paths.items()}
    metadata_bytes = source_paths[metadata_name].read_bytes()
    if hashlib.sha256(metadata_bytes).hexdigest() != baseline[metadata_name]:
        raise PartitionError(f"source file changed: {metadata_name}")
    metadata = json.loads(metadata_bytes)
    if not isinstance(metadata, dict):
        raise PartitionError("source metadata must be an object")
    if strict:
        version = metadata.get("schema_version")
        if type(version) is not int or version not in (1, 2):
            raise PartitionError("invalid source schema version")
        if metadata.get("repo") != expected_repo or metadata.get("source_run_id") != expected_run_id:
            raise PartitionError("source identity mismatch")
        if version == 2:
            try:
                identity = validate_repository_identity(metadata.get("repository_identity"))
                expected_identity = validate_repository_identity(expected_repository_identity)
            except (TypeError, ValueError) as exc:
                raise PartitionError("invalid repository identity") from exc
            if identity != expected_identity or identity["path"] != expected_repo:
                raise PartitionError("source repository identity mismatch")
        elif expected_repository_identity is not None or "repository_identity" in metadata:
            raise PartitionError("unexpected repository identity")
    if kind == "processed":
        if metadata.get("status") != "success":
            raise PartitionError("processed source status must be success")
        resources = metadata.get("resources")
        if not isinstance(resources, dict):
            raise PartitionError("processed resources are missing")
        for resource in files:
            stats = resources.get(resource)
            if not isinstance(stats, dict) or stats.get("status") != "success" or isinstance(stats.get("written"), bool) or not isinstance(stats.get("written"), int) or stats["written"] < 0:
                raise PartitionError(f"invalid processed resource: {resource}")
    else:
        try:
            curated._validate_summary(metadata)
        except curated.CuratedDataError as exc:
            raise PartitionError("invalid curated summary") from exc
    final_destination = destination
    for _ in range(100):
        destination = final_destination.parent / ('.monthly-projection-' + secrets.token_hex(16))
        try:
            destination.mkdir(mode=0o700)
            break
        except FileExistsError:
            continue
    else:
        raise PartitionError("unable to create projection staging directory")
    counts: dict[str, int] = {}
    for resource, path in paths.items():
        handles = OrderedDict()
        seen = set()
        record_count = 0
        actual_digest = hashlib.sha256()
        first_period = last_period = None
        try:
            for record in _records(path, actual_digest, reject_blank=kind == "metrics"):
                if strict and (type(record.get("schema_version")) is not int
                               or record.get("schema_version") != metadata["schema_version"]):
                    raise PartitionError(f"projection row schema mismatch in {path.name}")
                if kind == "metrics":
                    try:
                        curated._validate_metric_row(record, metadata, record_count + 1)
                    except curated.CuratedDataError as exc:
                        raise PartitionError("invalid projected metric row") from exc
                    if last_period is not None and last_period != record["period_start"]:
                        raise PartitionError("projected metric periods are not contiguous")
                    if first_period is None:
                        first_period = record["period_start"]
                    last_period = record["period_end"]
                    period = record.get("period")
                    if not isinstance(period, str) or not _MONTH.fullmatch(period) or period.startswith("0000"):
                        raise PartitionError("metrics period must be YYYY-MM")
                    if _month(record.get("period_start")) != period:
                        raise PartitionError("metrics period_start does not match period")
                    relative = Path("months") / period / "metrics.jsonl"
                else:
                    if strict and (record.get("repo") != expected_repo
                                   or record.get("source_run_id") != expected_run_id):
                        raise PartitionError(f"processed row identity mismatch in {path.name}")
                    if record.get("resource") != _RESOURCES[resource]:
                        raise PartitionError(f"resource mismatch in {path.name}")
                    if resource == "contributors":
                        if record.get("event_time") is not None:
                            raise PartitionError("contributor event_time must be null")
                        relative = Path("snapshots") / "contributors.jsonl"
                    else:
                        relative = Path("months") / _month(record.get("event_time")) / path.name
                key = relative.as_posix()
                if key not in handles:
                    target = destination / relative
                    _check_path(target)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    _check_path(target)
                    if len(handles) >= 32:
                        _, old_handle = handles.popitem(last=False)
                        old_handle.close()
                    handles[key] = target.open("a" if key in seen else "x", encoding="utf-8", newline="\n")
                    seen.add(key)
                else:
                    handles.move_to_end(key)
                handles[key].write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                counts[key] = counts.get(key, 0) + 1
                record_count += 1
        finally:
            for handle in handles.values():
                handle.close()
        if actual_digest.hexdigest() != baseline[path.name]:
            raise PartitionError(f"source file changed: {path.name}")
        if kind == "metrics":
            if record_count != metadata["period_count"]:
                raise PartitionError("projected metric count does not match summary")
            if record_count:
                try:
                    matches = (curated._parse_timestamp(first_period, "period_start") == curated._parse_timestamp(metadata["period_start"], "summary period_start") and curated._parse_timestamp(last_period, "period_end") == curated._parse_timestamp(metadata["period_end"], "summary period_end"))
                except curated.CuratedDataError as exc:
                    raise PartitionError("invalid projected metric range") from exc
                if not matches:
                    raise PartitionError("projected metric range does not match summary")
            elif metadata["period_start"] is not None or metadata["period_end"] is not None:
                raise PartitionError("projected empty metric range does not match summary")
        if kind == "processed" and record_count != resources[resource]["written"]:
            raise PartitionError(f"processed resource count mismatch: {resource}")
    files_index = {}
    for relative, count in counts.items():
        path = destination / relative
        files_index[relative] = {"rows": count, "sha256": _digest(path)}
    _verify_sources(source_paths, baseline)
    index = {"version": 1, "kind": kind, "source_metadata": metadata, "source_sha256": baseline, "files": files_index}
    partial = destination / "projection.json.partial"
    _check_path(partial)
    with partial.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(index, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    _check_path(partial)
    _check_path(destination / "projection.json")
    partial.rename(destination / "projection.json")
    _check_path(final_destination)
    try:
        _publish_directory_without_replace(destination, final_destination)
    except FileExistsError as exc:
        raise PartitionError("destination already exists") from exc
    return final_destination


def _read_index(projection: Path) -> dict[str, Any]:
    index = _object(_file(projection, "projection.json"))
    if type(index.get("version")) is not int or index["version"] != 1:
        raise PartitionError("unsupported projection version")
    kind = index.get("kind")
    metadata = index.get("source_metadata")
    hashes = index.get("source_sha256")
    files = index.get("files")
    if kind not in ("processed", "metrics") or not isinstance(metadata, dict) or not isinstance(hashes, dict) or not isinstance(files, dict):
        raise PartitionError("invalid projection index")
    expected = ({"manifest.json", *RESOURCE_FILES.values()} if kind == "processed" else {"summary.json", "metrics.jsonl"})
    if set(hashes) != expected or any(not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None for value in hashes.values()):
        raise PartitionError("invalid projection source hashes")
    if kind == "processed":
        resources = metadata.get("resources")
        if metadata.get("status") != "success" or not isinstance(resources, dict):
            raise PartitionError("invalid projection source metadata")
        for resource in RESOURCE_FILES:
            stats = resources.get(resource)
            if not isinstance(stats, dict) or stats.get("status") != "success" or type(stats.get("written")) is not int or stats["written"] < 0:
                raise PartitionError("invalid projection source metadata")
    else:
        try:
            curated._validate_summary(metadata)
        except curated.CuratedDataError as exc:
            raise PartitionError("invalid projection source metadata") from exc
    allowed = set(RESOURCE_FILES.values()) - {"contributors.jsonl"} if kind == "processed" else {"metrics.jsonl"}
    row_counts = {name: 0 for name in (RESOURCE_FILES.values() if kind == "processed" else ("metrics.jsonl",))}
    for name, entry in files.items():
        if not isinstance(name, str):
            raise PartitionError("invalid projection file index")
        parts = name.split("/")
        snapshot = kind == "processed" and parts == ["snapshots", "contributors.jsonl"]
        monthly = (len(parts) == 3 and parts[0] == "months" and _MONTH.fullmatch(parts[1]) is not None and not parts[1].startswith("0000") and parts[2] in allowed)
        if not (snapshot or monthly) or not isinstance(entry, dict) or type(entry.get("rows")) is not int or entry["rows"] < 0 or not isinstance(entry.get("sha256"), str) or re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) is None:
            raise PartitionError("invalid projection file index")
        row_counts[parts[-1]] += entry["rows"]
    if kind == "processed":
        for resource, filename in RESOURCE_FILES.items():
            if row_counts[filename] != metadata["resources"][resource]["written"]:
                raise PartitionError("projection row count does not match source resource")
    elif row_counts["metrics.jsonl"] != metadata["period_count"]:
        raise PartitionError("projection row count does not match source metrics")
    return index


def _read_partition(projection: Path, index: dict[str, Any], relative: Path) -> list[dict[str, Any]]:
    files = index.get("files")
    if not isinstance(files, dict):
        raise PartitionError("invalid projection file index")
    key = relative.as_posix()
    path = projection / relative
    _check_path(path)
    present = path.exists()
    if key not in files:
        if present:
            raise PartitionError("undeclared partition file")
        return []
    entry = files[key]
    if not isinstance(entry, dict) or isinstance(entry.get("rows"), bool) or not isinstance(entry.get("rows"), int) or entry["rows"] < 0 or not isinstance(entry.get("sha256"), str):
        raise PartitionError("invalid partition index entry")
    if not present:
        raise PartitionError("declared partition file is missing")
    _file(path.parent, path.name)
    try:
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise PartitionError("partition checksum mismatch")
        records = [json.loads(line) for line in data.decode("utf-8").split("\n") if line.strip()]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PartitionError("unable to read partition") from exc
    if len(records) != entry["rows"] or any(not isinstance(record, dict) for record in records):
        raise PartitionError("partition row count or content mismatch")
    return records


def read_month(projection: Path, month: str, resource: str) -> list[dict[str, Any]]:
    """Read one UTC month; an absent partition means no projected rows."""
    return _read_month(projection, month, resource)[0]


def read_month_payload(projection: Path, month: str, resource: str) -> dict[str, Any]:
    """Return the month rows and optional evidence for the selected month."""
    from project_health.analytics.commit_activity import commit_activity_source, validate_commit_activity
    from project_health.analytics.issue_maintenance import issue_maintenance_source, validate_issue_maintenance
    from project_health.analytics.pr_merge_history import pr_merge_source, validate_pr_merge_summary

    rows, index = _read_month(projection, month, resource)
    result = {"status": "success", "records": rows}
    if index["kind"] == "metrics" and rows and "issue_maintenance" in index["source_metadata"]:
        summary = index["source_metadata"]
        if len(rows) != 1 or rows[0].get("period") != month:
            raise PartitionError("issue maintenance does not match the partition")
        result["issue_maintenance"] = issue_maintenance_source(summary, validate_issue_maintenance(summary), [month])
    if index["kind"] == "metrics" and rows and "commit_activity" in index["source_metadata"]:
        summary = index["source_metadata"]
        try:
            activity = validate_commit_activity(summary)
            expected = activity[month]["commit_count"]
            if len(rows) != 1 or rows[0]["period"] != month or rows[0]["commit_count"] != expected:
                raise ValueError("commit activity does not match the partition")
            result["commit_activity"] = commit_activity_source(summary, activity, [month])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise PartitionError("invalid monthly commit activity") from exc
    if index["kind"] == "metrics" and rows and "pr_merge_history" in index["source_metadata"]:
        summary = index["source_metadata"]
        try:
            if len(rows) != 1 or rows[0].get("period") != month:
                raise ValueError("PR merge history does not match the partition")
            result["pr_merge_history"] = pr_merge_source(summary, validate_pr_merge_summary(summary), [month])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise PartitionError("invalid monthly PR merge history") from exc
    return result


def _read_month(projection: Path, month: str, resource: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not isinstance(month, str) or not _MONTH.fullmatch(month) or month.startswith("0000"):
        raise PartitionError("month must be YYYY-MM")
    index = _read_index(Path(projection))
    kind = index.get("kind")
    if kind == "metrics" and resource == "metrics":
        filename = "metrics.jsonl"
    elif kind == "processed" and resource in RESOURCE_FILES and resource != "contributors":
        filename = RESOURCE_FILES[resource]
    else:
        raise PartitionError("invalid monthly resource")
    return _read_partition(Path(projection), index, Path("months") / month / filename), index


def read_contributor_snapshot(projection: Path) -> list[dict[str, Any]]:
    """Read the unpartitioned contributor collection snapshot."""
    projection = Path(projection)
    index = _read_index(projection)
    if index.get("kind") != "processed":
        raise PartitionError("snapshot requires a processed projection")
    return _read_partition(projection, index, Path("snapshots") / "contributors.jsonl")
