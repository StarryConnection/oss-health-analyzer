"""Frozen, independently referenced GitHub segmented plans and batch execution."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import shutil

from project_health.analytics.metrics import _publish_directory_without_replace
from project_health.application.analysis import AnalysisCancelled, AnalysisRequestError, _check_cancelled
from project_health.ingestion.batch import _create_batch_directory, _write_manifest
from project_health.ingestion.github_client import GitHubClient
from project_health.ingestion.github_commit_segments import _MAX_PAGES, _MAX_RECORDS
from project_health.ingestion.github_segmented_run import SegmentedPlan, _utc, collect_segmented_run
from project_health.platforms import validate_repository_identity

_HEX40 = re.compile(r"[0-9a-f]{40}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_PLAN_LIMIT = 1024 * 1024
_REFERENCE_LIMIT = 64 * 1024 * 1024


def _canonical(plan: SegmentedPlan) -> bytes:
    if not isinstance(plan, SegmentedPlan):
        raise ValueError("invalid segmented plan")
    identity = validate_repository_identity(plan.identity)
    if ((identity['platform'], identity['instance_url'], identity['visibility']) !=
            ('github', 'https://github.com', 'public') or not re.fullmatch(r'[1-9][0-9]*', identity['remote_id'])):
        raise ValueError("invalid segmented plan")
    start, end = _utc(plan.window_start), _utc(plan.window_end_exclusive)
    if start >= end or start.year < 1970 or end.year >= 2100:
        raise ValueError("invalid segmented plan")
    if not isinstance(plan.anchor, str) or not _HEX40.fullmatch(plan.anchor):
        raise ValueError("invalid segmented plan")
    if not isinstance(plan.segment_ends, tuple) or not 1 <= len(plan.segment_ends) <= _MAX_PAGES:
        raise ValueError("invalid segmented plan")
    previous = start
    for boundary in plan.segment_ends:
        current = _utc(boundary)
        if not previous < current <= end:
            raise ValueError("invalid segmented plan")
        previous = current
    if previous != end or not isinstance(plan.reference_bytes, bytes) or len(plan.reference_bytes) > _REFERENCE_LIMIT:
        raise ValueError("invalid segmented plan")
    seen = set()
    for line in plan.reference_bytes.decode('utf-8').splitlines():
        fields = line.split('\t')
        if len(fields) != 2 or not _HEX40.fullmatch(fields[0]):
            raise ValueError("invalid segmented plan")
        moment = _utc(fields[1])
        if fields[0] in seen or len(seen) >= _MAX_RECORDS or not start <= moment < end:
            raise ValueError("invalid segmented plan")
        seen.add(fields[0])
    obj = {'schema_version': 1, 'identity': identity, 'window_start': plan.window_start,
           'window_end_exclusive': plan.window_end_exclusive, 'anchor': plan.anchor,
           'segment_ends': list(plan.segment_ends), 'reference_sha256': sha256(plan.reference_bytes).hexdigest()}
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(data) > _PLAN_LIMIT:
        raise ValueError("invalid segmented plan")
    return data


def segmented_plan_id(plan: SegmentedPlan) -> str:
    try:
        return sha256(_canonical(plan)).hexdigest()
    except Exception:
        raise ValueError("invalid segmented plan") from None


def _safe(root: Path, candidate: Path) -> bool:
    from .jobs import _contained_without_reparse
    return _contained_without_reparse(candidate, root)


def _file_identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("unsafe plan file")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink)


def _read_regular(path: Path, root: Path, limit: int) -> bytes:
    if not _safe(root, path):
        raise ValueError("unsafe plan file")
    before = _file_identity(path.lstat())
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, 'rb') as handle:
        if _file_identity(os.fstat(handle.fileno())) != before:
            raise ValueError("plan file changed")
        data = handle.read(limit + 1)
        if _file_identity(os.fstat(handle.fileno())) != before:
            raise ValueError("plan file changed")
    if (len(data) > limit or len(data) != before[2] or not _safe(root, path)
            or _file_identity(path.lstat()) != before):
        raise ValueError("plan file changed")
    return data


def _read_saved(root: Path, identifier: str) -> SegmentedPlan:
    if not isinstance(identifier, str) or not _HEX64.fullmatch(identifier):
        raise ValueError("invalid identifier")
    directory = root / 'segmented-plans' / identifier
    if not _safe(root, directory) or not stat.S_ISDIR(directory.lstat().st_mode):
        raise ValueError("unsafe plan directory")
    raw = _read_regular(directory / 'plan.json', root, _PLAN_LIMIT)
    reference = _read_regular(directory / 'reference.tsv', root, _REFERENCE_LIMIT)
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {'schema_version', 'identity', 'window_start', 'window_end_exclusive', 'anchor', 'segment_ends', 'reference_sha256'} or type(obj['schema_version']) is not int or obj['schema_version'] != 1:
        raise ValueError("invalid plan document")
    if not isinstance(obj['segment_ends'], list) or obj['reference_sha256'] != sha256(reference).hexdigest():
        raise ValueError("invalid plan reference")
    plan = SegmentedPlan(obj['identity'], obj['window_start'], obj['window_end_exclusive'], obj['anchor'], tuple(obj['segment_ends']), reference)
    if _canonical(plan) != raw or sha256(raw).hexdigest() != identifier:
        raise ValueError("plan digest differs")
    return plan


def save_segmented_plan(runtime_root: Path, plan: SegmentedPlan) -> str:
    try:
        data = _canonical(plan)
        identifier = sha256(data).hexdigest()
        root = Path(os.path.abspath(runtime_root))
        parent = root / 'segmented-plans'
        if not _safe(root, parent):
            raise ValueError("unsafe plan storage")
        parent.mkdir(parents=True, exist_ok=True)
        if not _safe(root, parent) or not stat.S_ISDIR(parent.lstat().st_mode):
            raise ValueError("unsafe plan storage")
        target = parent / identifier
        if target.exists() or target.is_symlink():
            if _read_saved(root, identifier) != plan:
                raise ValueError("plan differs")
            return identifier
        staging = Path(tempfile.mkdtemp(prefix='.plan-', dir=parent))
        try:
            for name, content in (('plan.json', data), ('reference.tsv', plan.reference_bytes)):
                fd = os.open(staging / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'wb') as handle:
                    handle.write(content)
            try:
                _publish_directory_without_replace(staging, target)
            except FileExistsError:
                if _read_saved(root, identifier) != plan:
                    raise ValueError("plan differs")
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        return identifier
    except Exception:
        raise ValueError("unable to save segmented plan") from None


def _stamp(value):
    return value.isoformat(timespec='seconds').replace('+00:00', 'Z')


def load_saved_segmented_plan(runtime_root: Path, identifier: str, request) -> SegmentedPlan:
    try:
        root = Path(os.path.abspath(runtime_root))
        plan = _read_saved(root, identifier)
        if (plan.identity['path'] != request.repo or plan.window_start != _stamp(request.window_start)
                or plan.window_end_exclusive != _stamp(request.window_end)):
            raise ValueError("request differs")
        return plan
    except Exception:
        raise ValueError("unable to load segmented plan") from None


def collect_github_segmented_batch(plan, segmented_plan: SegmentedPlan, raw_root: Path, *, cancel_check=None) -> Path:
    if (plan.platform, plan.instance_id, plan.instance_url) != ('github', 'github-com', 'https://github.com'):
        raise AnalysisRequestError("segmented collection requires official GitHub")
    if any(getattr(plan, field, None) for field in ('page_resume_v2', 'reuse_source_job_id',
                                                    'resume_source_job_id', 'issue_history', 'pr_merge_history')):
        raise AnalysisRequestError("segmented collection has conflicting options")
    config = plan.to_batch_config()
    identifier = segmented_plan_id(segmented_plan)
    if len(config.repositories) != 1 or getattr(plan, 'segmented_plan_id', None) != identifier:
        raise AnalysisRequestError("segmented plan differs from analysis")
    root = Path(os.path.abspath(raw_root))
    request = config.request_for(config.repositories[0], root)
    if (request.repo != segmented_plan.identity['path'] or request.per_page != 100
            or not 1 <= request.max_pages <= 10000 or _stamp(request.window_start) != segmented_plan.window_start
            or _stamp(request.window_end) != segmented_plan.window_end_exclusive):
        raise AnalysisRequestError("segmented plan differs from analysis")
    if not _safe(root, root / 'batches') or not _safe(root, root / segmented_plan.identity['repository_id']):
        raise AnalysisRequestError("segmented storage path is unsafe")
    _check_cancelled(cancel_check)
    batch_dir, batch_id = _create_batch_directory(root)
    repo = request.repo
    item = {'repo': repo, 'status': 'running'}
    manifest = {'schema_version': 2, 'batch_id': batch_id, 'platform': 'github', 'instance_id': 'github-com',
                'instance_url': 'https://github.com', 'status': 'running',
                'request': {'repositories': [repo], 'since': config.since.isoformat(), 'until': config.until.isoformat(),
                            'per_page': config.per_page, 'max_pages': config.max_pages}, 'items': [item]}
    _write_manifest(batch_dir, manifest)
    def check():
        _check_cancelled(cancel_check)
        return False
    try:
        run = Path(collect_segmented_run(GitHubClient(base_url='https://api.github.com', token=None), request,
                                          segmented_plan, cancel_check=check))
        check()
        expected_parent = root / segmented_plan.identity['repository_id']
        if (run.parent != expected_parent or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', run.name)
                or not _safe(root, run)):
            raise ValueError("invalid collection run")
        source = json.loads(_read_regular(run / 'manifest.json', root, 4 * 1024 * 1024))
        if source.get('status') != 'partial_failure' or source.get('repository_identity') != segmented_plan.identity:
            raise ValueError("invalid collection manifest")
        item.update(status='partial_failure', run_id=run.name,
                    run_directory=f"{segmented_plan.identity['repository_id']}/{run.name}",
                    repository_identity=segmented_plan.identity)
        manifest['status'] = 'partial_failure'
    except AnalysisCancelled:
        raise
    except Exception:
        check()
        item.update(status='failed', error_type='CollectionError', error='GitHub segmented collection failed.')
        manifest['status'] = 'failed'
    _write_manifest(batch_dir, manifest)
    return batch_dir
