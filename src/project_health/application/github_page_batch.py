"""Anonymous official GitHub page-resume collection for the batch pipeline."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

from project_health.ingestion.batch import _create_batch_directory, _repository_slug, _write_manifest
from project_health.ingestion.collector import RepositoryCollector
from project_health.ingestion.github_client import GitHubClient
from .analysis import AnalysisCancelled, AnalysisRequestError, _check_cancelled


def collect_github_page_batch(plan, raw_root, *, cancel_check=None, resume_source_runs=None, batch_created=None, run_registered=None):
    if (plan.platform, plan.instance_id, plan.instance_url) != ("github", "github-com", "https://github.com"):
        raise AnalysisRequestError("page resume requires official GitHub")
    config = plan.to_batch_config()
    root = Path(os.path.abspath(raw_root))
    from .jobs import _contained_without_reparse
    if not _contained_without_reparse(root / "batches", root):
        raise AnalysisRequestError("page batch storage path is unsafe")
    batch_dir, batch_id = _create_batch_directory(root)
    manifest = {"schema_version": 2, "batch_id": batch_id, "platform": "github",
                "instance_id": "github-com", "instance_url": "https://github.com",
                "status": "running", "request": {"repositories": list(config.repositories),
                    "since": config.since.isoformat(), "until": config.until.isoformat(),
                    "per_page": config.per_page, "max_pages": config.max_pages}, "items": []}
    _write_manifest(batch_dir, manifest)
    if batch_created is not None:
        batch_created(batch_id)
    collector = RepositoryCollector(GitHubClient(base_url="https://api.github.com", token=None))
    for repo in config.repositories:
        _check_cancelled(cancel_check)
        if not _contained_without_reparse(root / _repository_slug(repo), root):
            raise AnalysisRequestError("page run storage path is unsafe")
        current = {"repo": repo, "status": "running"}
        manifest["items"].append(current)
        _write_manifest(batch_dir, manifest)
        if resume_source_runs is not None and repo in resume_source_runs and resume_source_runs[repo] is None:
            current.update(status="failed", error_type="CollectionError",
                           error="该仓库没有可续传的检查点；可取消续传后重新采集。")
            _write_manifest(batch_dir, manifest)
            continue
        callback_failed = False

        def run_created(run_dir):
            nonlocal callback_failed
            try:
                current.update(_run_reference(root, repo, run_dir))
                _write_manifest(batch_dir, manifest)
                if run_registered is not None:
                    run_registered(repo, current["run_id"])
            except Exception:
                callback_failed = True
                raise

        try:
            run = collector.collect(config.request_for(repo, root), public_commit_pages=True,
                                    page_resume_v2=True,
                                    resume_commit_run=(resume_source_runs or {}).get(repo),
                                    cancel_requested=cancel_check, run_created=run_created)
            _check_cancelled(cancel_check)
            reference = _run_reference(root, repo, run)
            if any(current.get(key) != value for key, value in reference.items()):
                raise ValueError("collection run does not match its registered identity")
            source = json.loads((Path(run) / "manifest.json").read_text(encoding="utf-8"))
            if source.get("status") != "partial_failure" or not isinstance(source.get("repository_identity"), dict):
                raise ValueError("invalid page collection manifest")
            current.update(reference, status="partial_failure", repository_identity=source["repository_identity"])
        except AnalysisCancelled:
            raise
        except Exception:
            if callback_failed:
                raise
            _check_cancelled(cancel_check)
            current.update(status="failed", error_type="CollectionError", error="GitHub 采集失败；请检查网络、公开仓库及续传来源。")
            # Only the callback can establish that this run belongs to this attempt.
        _write_manifest(batch_dir, manifest)
    manifest["status"] = ("partial_failure" if any(item["status"] == "partial_failure" for item in manifest["items"])
                          else "failed")
    _write_manifest(batch_dir, manifest)
    return batch_dir


def _run_reference(root, repo, run_dir):
    from .jobs import _contained_without_reparse
    path = Path(run_dir)
    slug = _repository_slug(repo)
    run_id = path.name
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id)
            or run_id in {".", ".."}
            or os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(root / slug / run_id))
            or not _contained_without_reparse(path, root)
            or path.parent.resolve() != (root.resolve() / slug)
            or path.resolve().parent != path.parent.resolve()):
        raise ValueError("invalid collection run directory")
    return {"run_id": run_id, "run_directory": f"{slug}/{run_id}"}
