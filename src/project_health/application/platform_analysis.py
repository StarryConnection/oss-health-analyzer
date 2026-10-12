"""Thin platform collection adapter to the existing local batch pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from project_health.ingestion.sanitization import sanitize_error_message
from .analysis import AnalysisCancelled, AnalysisPlan, _check_cancelled
from .platform_registry import PlatformRegistry


_PARTIAL_RESOURCE_NAMES = ("commits", "issues", "pull_requests", "contributors", "releases")


def collect_platform_batch(plan: AnalysisPlan, raw_root: Path, *, token=None, cancel_check=None,
                           reuse_source_runs=None) -> Path:
    from project_health.ingestion.platform_collector import collect_platform_repository

    registry = PlatformRegistry(Path(raw_root).resolve().parent.parent if Path(raw_root).name == "raw" else None)
    registry.check_plan(plan)
    selected_token = token if token is not None else registry.token(plan.platform, plan.instance_id)
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid4().hex[:8]
    batch_dir = Path(raw_root) / "batches" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=False)
    items = []
    config = SimpleNamespace(since=plan.since, until=plan.until, output_dir=Path(raw_root), per_page=plan.per_page, max_pages=plan.max_pages)
    for repo in plan.repositories:
        _check_cancelled(cancel_check)
        try:
            run = collect_platform_repository(config, platform=plan.platform, instance_url=plan.instance_url, repo=repo,
                                              token=selected_token, cancel_requested=cancel_check,
                                              **({"reuse_source_run": reuse_source_runs[repo]}
                                                 if reuse_source_runs and repo in reuse_source_runs else {}))
            manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
            _check_cancelled(cancel_check)
            item = {"repo": repo, "status": manifest["status"], "run_id": run.name,
                    "run_directory": f"{run.parent.name}/{run.name}", "repository_identity": manifest["repository_identity"]}
            if manifest["status"] == "partial_failure":
                message = _partial_resource_message(manifest, selected_token, raw_root, run)
                if message:
                    item.update(error_type="PartialCollectionError", error=message)
            items.append(item)
        except AnalysisCancelled:
            raise
        except Exception as exc:
            _check_cancelled(cancel_check)
            items.append({"repo": repo, "status": "failed", "error_type": type(exc).__name__,
                          "error": sanitize_error_message(str(exc), secrets=(selected_token,), paths=(str(raw_root), str(Path.cwd())))})
    statuses = {i["status"] for i in items}
    manifest = {"schema_version": 2, "batch_id": batch_id, "platform": plan.platform, "instance_id": plan.instance_id,
                "instance_url": plan.instance_url, "status": ("success" if statuses == {"success"} else
                                                             "partial_failure" if statuses & {"success", "partial_failure"} else "failed"), "items": items}
    target = batch_dir / "manifest.json"
    partial = target.with_suffix(".json.partial")
    partial.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    partial.replace(target)
    return batch_dir


def _partial_resource_message(manifest, token, raw_root: Path, run: Path) -> str | None:
    resources = manifest.get("resources")
    if not isinstance(resources, dict):
        return None
    paths = (str(raw_root), str(raw_root.resolve()), str(run), str(run.resolve()),
             str(Path.cwd()), str(Path.cwd().resolve()))
    reasons = []
    for name in _PARTIAL_RESOURCE_NAMES:
        resource = resources.get(name)
        if not isinstance(resource, dict) or resource.get("status") not in {"incomplete", "unavailable"}:
            continue
        reason = resource.get("reason")
        if isinstance(reason, str) and reason.strip():
            safe_reason = sanitize_error_message(reason, secrets=(token,), paths=paths)
            reasons.append(f"{name}: {safe_reason}")
    if not reasons:
        return None
    return sanitize_error_message(
        "Collection is partial. " + "; ".join(reasons),
        secrets=(token,),
        paths=paths,
    )
