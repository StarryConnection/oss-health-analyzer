"""Lossless, local raw-run projections. Integrity hashes do not authenticate origin.

Path checks and file identity checks reduce races, but on Windows cannot prevent
an adversary from replacing an ancestor between a path check and open.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from project_health.analytics.metrics import _publish_directory_without_replace
from project_health.analytics.resource_provenance import verified_resource_page_snapshots
from project_health.commit_time import (
    COMMITTED_TIME, github_committer_timestamp, segmented_commit_entry, validate_commit_time_basis, validate_github_v1_raw_commit_time_basis,
)
from project_health.ingestion.github_commit_segments import require_segment_collection, validate_commit_segments
from project_health.ingestion.github_contributor_snapshot import (
    contributor_snapshot_entry, require_contributor_collection, validate_contributor_snapshot,
)
from project_health.ingestion.platform_collector import (
    _ReuseSourceChanged, _read_small_file, _require_plain_file, _safe_existing_child, _same_file_stat,
)
from project_health.ingestion.resource_reuse import RESOURCE_FILENAMES, build_resource_reuse_contract, validate_request_descriptor
from project_health.platforms import validate_repository_identity
from project_health.storage.monthly_partitions import PartitionError, _check_path, _month

_LIMIT = 256 * 1024 * 1024
_RESOURCE_LIMIT = 1024 * 1024 * 1024
_MANIFEST_LIMIT = _LIMIT
_INDEX_LIMIT = 32 * 1024 * 1024
_MAX_ROWS = 500_000


def _read(path: Path, max_bytes: int = _LIMIT) -> bytes:
    try:
        return _read_small_file(_safe_existing_child(path.parent, path.name), max_bytes, None)
    except Exception as exc:
        raise PartitionError('unable to safely read projection or source') from exc


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@contextmanager
def _open_resource(path: Path):
    try:
        path = _safe_existing_child(path.parent, path.name)
        before = path.lstat()
        _require_plain_file(before)
        if before.st_size > _RESOURCE_LIMIT:
            raise PartitionError('raw resource byte limit exceeded')
        with path.open('rb') as handle:
            if not _same_file_stat(before, os.fstat(handle.fileno())):
                raise PartitionError('raw source changed during projection')
            yield handle, before.st_size
            after_open = os.fstat(handle.fileno())
        after_path = _safe_existing_child(path.parent, path.name).lstat()
        if not _same_file_stat(before, after_open) or not _same_file_stat(before, after_path):
            raise PartitionError('raw source changed during projection')
    except (OSError, _ReuseSourceChanged) as exc:
        raise PartitionError('unable to safely read or project raw source') from exc


def _loads(data: bytes):
    try:
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('duplicate key')
                result[key] = value
            return result
        return json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
    except (ValueError, UnicodeError) as exc:
        raise PartitionError('invalid JSON') from exc


def _semantics(manifest: dict) -> tuple[str | None, str | None]:
    if segmented_commit_entry(manifest) is not None:
        return "github", COMMITTED_TIME
    try:
        desc = validate_request_descriptor(manifest['resource_reuse']['request'])
        if manifest.get('repo') != desc['repository_identity']['path']:
            return None, None
        if manifest.get('api_url') != desc['api_url'] or manifest.get('since') != desc['since'] or manifest.get('until') != desc['until']:
            return None, None
        platform = desc['platform']
        if platform == 'github':
            basis = validate_github_v1_raw_commit_time_basis(manifest)
            return platform, COMMITTED_TIME if basis == COMMITTED_TIME else 'legacy'
        if manifest.get('repository_identity') != desc['repository_identity'] or manifest.get('commit_time_basis') != COMMITTED_TIME:
            return None, None
        return platform, COMMITTED_TIME
    except (KeyError, TypeError, ValueError):
        return None, None


def _segmented_projection_proofs(manifest):
    entry = segmented_commit_entry(manifest)
    snapshot = contributor_snapshot_entry(manifest)
    if entry is None:
        if snapshot is not None:
            raise PartitionError("contributor snapshot requires a segmented Commit projection")
        return {}
    try:
        if (type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 2
                or manifest.get("status") != "partial_failure" or manifest.get("api_url") != "https://api.github.com"
                or manifest.get("resource_reuse") is not None):
            raise ValueError("segmented Commit projection requires partial GitHub evidence")
        identity = validate_repository_identity(manifest.get("repository_identity"))
        proof = validate_commit_segments(entry, identity=identity, repo=manifest["repo"], window=manifest["window"])
        stats = manifest["resources"]["commits"]
        validate_commit_time_basis(manifest, stats, "github")
        require_segment_collection(proof, stats, page_key="pages")
        proofs = {"commits": proof}
        if snapshot is not None:
            proof = validate_contributor_snapshot(snapshot, identity=identity, repo=manifest["repo"])
            require_contributor_collection(proof, manifest["resources"]["contributors"], page_key="pages")
            proofs["contributors"] = proof
        return {name: {"sha256": proof["output_sha256"], "byte_count": proof["byte_count"], "record_count": proof["record_count"]}
                for name, proof in proofs.items()}
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise PartitionError("invalid segmented Commit projection proof") from exc


def _bucket(resource: str, record: dict, platform: str | None, basis: str | None) -> str:
    if platform is None:
        return 'unassigned'
    if resource == 'contributors':
        return 'snapshot'
    values = []
    if resource == 'commits':
        if platform == 'github' and basis == COMMITTED_TIME:
            timestamp = github_committer_timestamp(record)
            return 'months/' + timestamp.strftime('%Y-%m') if timestamp is not None else 'unassigned'
        commit = record.get('commit')
        commit = commit if isinstance(commit, dict) else {}
        author = commit.get('author') if isinstance(commit.get('author'), dict) else {}
        committer = commit.get('committer') if isinstance(commit.get('committer'), dict) else {}
        if platform == 'gitlab' and committer.get('date') is not None:
            try:
                if _month(committer['date']) != _month(record.get('committed_date')):
                    return 'unassigned'
            except PartitionError:
                return 'unassigned'
        values = ([author.get('date'), committer.get('date')] if basis == 'legacy' else [record.get('committed_date')] if platform == 'gitlab' else [committer.get('date')])
    elif resource in ('issues', 'pull_requests'):
        values = [record.get('created_at')]
    elif resource == 'releases':
        values = ([record.get('published_at'), record.get('created_at')] if platform == 'github' else [record.get('published_at'), record.get('released_at'), record.get('created_at')])
    for value in values:
        if not isinstance(value, str) or not value:
            continue
        try:
            # Unlike the collectors, a timezone-less date does not prove a UTC month.
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if parsed.utcoffset() is None:
                return 'unassigned'
            return 'months/' + parsed.astimezone(timezone.utc).strftime('%Y-%m')
        except (ValueError, OverflowError):
            return 'unassigned'
    return 'unassigned'


def _project_resource(path: Path, destination: Path, resource: str, platform: str | None,
                      basis: str | None, row_limit: int) -> tuple[dict, int]:
    digest = hashlib.sha256()
    total_bytes = records = 0
    order, partitions = [], {}
    current_bucket = None
    with _open_resource(path) as (source, expected_size), ExitStack() as writers:
        while line := source.readline(_LIMIT + 1):
            length = len(line)
            if length > _LIMIT:
                raise PartitionError('raw partition byte limit exceeded')
            if not line.endswith(b'\n'):
                raise PartitionError('truncated JSONL')
            if len(order) >= row_limit:
                raise PartitionError('raw projection row limit exceeded')
            total_bytes += length
            if total_bytes > expected_size:
                raise PartitionError('raw source changed during projection')
            if line.strip():
                record = _loads(line)
                if not isinstance(record, dict):
                    raise PartitionError('raw row must be an object')
                records += 1
                bucket = _bucket(resource, record, platform, basis)
            else:
                bucket = 'snapshot' if platform and resource == 'contributors' else 'unassigned'
            if current_bucket != bucket:
                writers.close()
                target = destination / bucket / f'{resource}.jsonl'
                _check_path(target)
                target.parent.mkdir(parents=True, exist_ok=True)
                output = writers.enter_context(target.open('ab' if bucket in partitions else 'xb'))
                if bucket not in partitions:
                    partitions[bucket] = {'digest': hashlib.sha256(), 'bytes': 0}
                current_bucket = bucket
            info = partitions[bucket]
            info['bytes'] += length
            if info['bytes'] > _LIMIT:
                raise PartitionError('raw partition byte limit exceeded')
            output.write(line)
            digest.update(line)
            info['digest'].update(line)
            order.append([bucket, length])
        if total_bytes != expected_size:
            raise PartitionError('raw source changed during projection')
    files = {bucket: {'sha256': info['digest'].hexdigest(), 'bytes': info['bytes']}
             for bucket, info in partitions.items()}
    return {'sha256': digest.hexdigest(), 'bytes': total_bytes, 'order': order, 'files': files}, records


def create_raw_monthly_projection(
    source: Path,
    destination: Path,
    *,
    expected_repo: str | None = None,
    expected_run_id: str | None = None,
    expected_repository_identity: dict[str, str] | None = None,
) -> Path:
    """Create a new derived view; source and destination must be disjoint.

    Each resource is streamed once into bounded, unpublished calendar files.
    The consumed bytes and their file identity are checked before publishing.
    """
    source, destination = Path(source), Path(destination)
    strict = any(value is not None for value in (expected_repo, expected_run_id, expected_repository_identity))
    if strict and (not expected_repo or not expected_run_id):
        raise PartitionError('expected repo and run ID are required together')
    _check_path(source)
    _check_path(destination)
    if not source.is_dir() or not destination.parent.is_dir() or os.path.lexists(destination):
        raise PartitionError('invalid source or destination')
    s, d = source.resolve(), destination.resolve()
    if s == d or s in d.parents or d in s.parents:
        raise PartitionError('source and destination overlap')
    manifest_bytes = _read(source / 'manifest.json')
    manifest = _loads(manifest_bytes)
    if not isinstance(manifest, dict):
        raise PartitionError('invalid source manifest')
    if expected_repo is not None and manifest.get('repo') != expected_repo:
        raise PartitionError('raw source repository does not match the expected run')
    if expected_run_id is not None and source.name != expected_run_id:
        raise PartitionError('raw source run does not match the expected run')
    if expected_repository_identity is not None:
        try:
            expected_identity = validate_repository_identity(expected_repository_identity)
            identity = validate_repository_identity(manifest.get('repository_identity'))
        except (TypeError, ValueError) as exc:
            raise PartitionError('invalid raw source repository identity') from exc
        if (identity != expected_identity or identity['path'] != expected_repo
                or type(manifest.get('schema_version')) is not int or manifest['schema_version'] != 2):
            raise PartitionError('raw source repository identity does not match the expected run')
    elif strict and (type(manifest.get('schema_version', 1)) is not int
                     or manifest.get('schema_version', 1) != 1 or 'repository_identity' in manifest):
        raise PartitionError('raw source schema does not match the expected run')
    platform, basis = _semantics(manifest)
    contract = manifest.get('resource_reuse')
    proofs = {}
    if contract is not None:
        if not isinstance(contract, dict) or set(contract) != {'schema_version', 'request', 'resources'} or type(contract.get('schema_version')) is not int or contract['schema_version'] != 1:
            raise PartitionError('invalid raw resource contract')
        try:
            checked_contract = build_resource_reuse_contract(contract['request'], contract['resources'])
        except (ValueError, KeyError, TypeError) as exc:
            raise PartitionError('invalid raw resource contract') from exc
        if checked_contract != contract:
            raise PartitionError('invalid raw resource contract')
        proofs = checked_contract['resources']
        if proofs and platform is None:
            raise PartitionError('raw resource proof conflicts with source identity')
    segmented = _segmented_projection_proofs(manifest)
    if segmented:
        try:
            with verified_resource_page_snapshots(manifest, source, source_run_id=source.name) as (_, snapshots):
                if set(snapshots) != set(segmented):
                    raise ValueError('verified resource snapshot is missing')
        except (TypeError, ValueError, OSError) as exc:
            raise PartitionError('segmented source archives could not be verified') from exc
        proofs.update(segmented)
    resources = manifest.get('resources')
    if not isinstance(resources, dict):
        raise PartitionError('invalid source resources')
    captured = {}
    for resource, filename in RESOURCE_FILENAMES.items():
        path = source / filename
        _check_path(path)
        if path.exists():
            captured[resource] = path
        elif resource in proofs or (isinstance(resources.get(resource), dict) and resources[resource].get('written', 0)):
            raise PartitionError('source resource is missing')
    if not captured:
        raise PartitionError('no raw resources')
    final_destination = destination
    for _ in range(100):
        destination = final_destination.parent / ('.raw-projection-' + secrets.token_hex(16))
        try:
            # Raw projections can contain private repository data. On POSIX,
            # keep both the staging directory and its published result private.
            destination.mkdir(mode=0o700)
            break
        except FileExistsError:
            continue
    else:
        raise PartitionError('unable to create raw projection staging directory')
    with (destination / 'manifest.json').open('xb') as handle:
        handle.write(manifest_bytes)
    index = {'version': 1, 'kind': 'raw', 'origin_authenticated': False, 'coverage': 'unknown', 'time_semantics': 'raw_collector_timestamp_not_published_or_metric', 'platform': platform, 'commit_time_basis': basis, 'manifest_sha256': _hash(manifest_bytes), 'resources': {}}
    total_rows = 0
    for resource, path in captured.items():
        proof = proofs.get(resource)
        resource_platform = platform if proof is not None else None
        if resource == 'commits' and resource_platform in ('gitee', 'gitlab'):
            try:
                validate_commit_time_basis(manifest, resources.get('commits'), platform)
            except ValueError:
                resource_platform = None
        entry, records = _project_resource(path, destination, resource, resource_platform, basis,
                                           _MAX_ROWS - total_rows)
        row_count = len(entry['order'])
        total_rows += row_count
        if proof is not None and (proof['sha256'] != entry['sha256'] or proof['byte_count'] != entry['bytes']
                                  or proof['record_count'] != row_count):
            raise PartitionError('raw resource proof mismatch')
        stats = resources.get(resource)
        if isinstance(stats, dict) and type(stats.get('written')) is int and stats['written'] != records:
            raise PartitionError('raw resource count mismatch')
        index['resources'][resource] = {'sha256': entry['sha256'], 'bytes': entry['bytes'],
                                        'proof_validated': proof is not None, 'order': entry['order'],
                                        'files': entry['files']}
    index_bytes = (json.dumps(index, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    if len(index_bytes) > _INDEX_LIMIT:
        raise PartitionError('raw projection index limit exceeded')
    with (destination / 'projection.json').open('xb') as handle:
        handle.write(index_bytes)
    try:
        _publish_directory_without_replace(destination, final_destination)
    except FileExistsError as exc:
        raise PartitionError('destination already exists') from exc
    return final_destination


def _validate_raw_contents(read_file: Callable[[str, int], bytes], resource: str, *,
                           reconstruct: bool = False, selected_bucket: str | None = None
                           ) -> tuple[bytes | None, list[tuple[int, bytes]]]:
    index = _loads(read_file('projection.json', _INDEX_LIMIT))
    if not isinstance(index, dict) or type(index.get('version')) is not int or index['version'] != 1 or index.get('kind') != 'raw' or index.get('origin_authenticated') is not False or index.get('coverage') != 'unknown':
        raise PartitionError('invalid raw projection')
    manifest = read_file('manifest.json', _MANIFEST_LIMIT)
    if _hash(manifest) != index.get('manifest_sha256'):
        raise PartitionError('manifest checksum mismatch')
    manifest_obj = _loads(manifest)
    if not isinstance(manifest_obj, dict):
        raise PartitionError('invalid source manifest')
    platform, basis = _semantics(manifest_obj)
    segmented = _segmented_projection_proofs(manifest_obj)
    if 'platform' not in index or 'commit_time_basis' not in index or index['platform'] != platform or index['commit_time_basis'] != basis:
        raise PartitionError('projection source semantics mismatch')
    if resource == 'manifest':
        return manifest, []
    if resource not in RESOURCE_FILENAMES:
        raise PartitionError('invalid raw resource')
    try:
        entry = index['resources'][resource]
        files = entry['files']
        order = entry['order']
        if not isinstance(files, dict) or not isinstance(order, list) or len(order) > _MAX_ROWS or len(files) > len(order):
            raise ValueError()
        declared_bytes = entry['bytes']
        if type(declared_bytes) is not int or not 0 <= declared_bytes <= _RESOURCE_LIMIT:
            raise ValueError()
        total_bytes = 0
        for evidence in files.values():
            if (not isinstance(evidence, dict) or type(evidence.get('bytes')) is not int
                    or not 0 < evidence['bytes'] <= _LIMIT):
                raise ValueError()
            total_bytes += evidence['bytes']
            if total_bytes > declared_bytes:
                raise ValueError()
        if total_bytes != declared_bytes:
            raise ValueError()
        contract = manifest_obj.get('resource_reuse')
        proof = segmented.get(resource)
        if contract is not None:
            if not isinstance(contract, dict) or set(contract) != {'schema_version', 'request', 'resources'} or type(contract.get('schema_version')) is not int or contract['schema_version'] != 1:
                raise ValueError()
            checked = build_resource_reuse_contract(contract['request'], contract['resources'])
            if checked != contract or (checked['resources'] and platform is None):
                raise ValueError()
            proof = checked['resources'].get(resource)
        if proof is not None and (proof['sha256'] != entry['sha256'] or proof['byte_count'] != declared_bytes
                                  or proof['record_count'] != len(order)):
            raise ValueError()
        if type(entry.get('proof_validated')) is not bool or entry['proof_validated'] != (proof is not None):
            raise ValueError()
        resource_platform = platform if proof is not None else None
        if resource == 'commits' and resource_platform in ('gitee', 'gitlab'):
            try:
                validate_commit_time_basis(manifest_obj, manifest_obj.get('resources', {}).get('commits'), platform)
            except (ValueError, AttributeError):
                resource_platform = None
        contents = {}
        for bucket, evidence in files.items():
            if bucket not in ('snapshot', 'unassigned'):
                if not isinstance(bucket, str) or not bucket.startswith('months/') or _month(bucket[7:] + '-01T00:00:00+00:00') != bucket[7:]:
                    raise ValueError()
            content = read_file(f'{bucket}/{resource}.jsonl', evidence['bytes'])
            if _hash(content) != evidence['sha256'] or len(content) != evidence['bytes']:
                raise ValueError()
            contents[bucket] = content
        offsets = {key: 0 for key in contents}
        digest = hashlib.sha256()
        result = BytesIO() if reconstruct else None
        lines = []
        for number, item in enumerate(order, 1):
            bucket, length = item
            if bucket not in contents or type(length) is not int or length <= 0:
                raise ValueError()
            offset = offsets[bucket]
            line = contents[bucket][offset:offset + length]
            if len(line) != length or not line.endswith(b'\n') or b'\n' in line[:-1]:
                raise ValueError()
            offsets[bucket] += length
            if line.strip():
                record = _loads(line)
                if not isinstance(record, dict):
                    raise ValueError()
                expected_bucket = _bucket(resource, record, resource_platform, basis)
            else:
                expected_bucket = 'snapshot' if resource_platform and resource == 'contributors' else 'unassigned'
            if bucket != expected_bucket:
                raise ValueError()
            digest.update(line)
            if result is not None:
                result.write(line)
            if bucket == selected_bucket:
                lines.append((number, line))
        if any(offsets[key] != len(content) for key, content in contents.items()) or digest.hexdigest() != entry['sha256']:
            raise ValueError()
        return result.getvalue() if result is not None else None, lines
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise PartitionError('invalid or altered raw projection') from exc


def reconstruct_raw_file(projection: Path, resource: str) -> bytes:
    """Return the original verified bytes; resource 'manifest' returns manifest bytes."""
    projection = Path(projection)
    return reconstruct_raw_from_reader(lambda name, limit: _read(projection / name, limit), resource)


def reconstruct_raw_from_reader(read_file: Callable[[str, int], bytes], resource: str) -> bytes:
    """Reconstruct from a reader that supplies bytes for a relative key and limit."""
    content, _ = _validate_raw_contents(read_file, resource, reconstruct=True)
    assert content is not None
    return content


def verify_raw_from_reader(read_file: Callable[[str, int], bytes], resource: str) -> None:
    """Check the same projection and source digest without rebuilding the full file."""
    _validate_raw_contents(read_file, resource)


def read_raw_partition(projection: Path, resource: str, *, month: str | None = None, group: str = 'month') -> list[dict]:
    """Return original 1-based line numbers and base64-encoded line bytes."""
    if group == 'month' and isinstance(month, str):
        try:
            if _month(month + '-01T00:00:00+00:00') != month:
                raise ValueError()
        except ValueError as exc:
            raise PartitionError('invalid month') from exc
        bucket = 'months/' + month
    elif group in ('snapshot', 'unassigned') and month is None:
        bucket = group
    else:
        raise PartitionError('invalid raw partition selection')
    if resource == 'manifest':
        raise PartitionError('manifest has no partitions')
    projection = Path(projection)
    _, lines = _validate_raw_contents(lambda name, limit: _read(projection / name, limit), resource,
                                      selected_bucket=bucket)
    selected = projection / bucket / (resource + '.jsonl')
    _check_path(selected)
    if selected.exists() and not lines:
        raise PartitionError('undeclared raw partition')
    return [{'line': number, 'base64': base64.b64encode(line).decode('ascii')} for number, line in lines]
