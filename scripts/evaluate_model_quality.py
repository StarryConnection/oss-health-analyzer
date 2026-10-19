"""Explicit, isolated research driver. Never reads .env or private annotations.

The baseline command copies only the previous public aggregate allowlist. Network
metadata checks are opt-in and never fetch events or model reference labels.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from project_health.analytics.candidate_health import build_candidate_result
from project_health.analytics.health import load_model_config
from project_health.analytics.platform_validation import write_platform_validation_report
from project_health.ingestion.github_client import GitHubClient
from project_health.application.curated_import import (
    _contained_without_reparse, _is_link_or_junction, _parse_object,
    _read_source_file, _validate_metrics_run,
)

DEVELOPMENT = ("pallets/flask", "fastapi/fastapi", "psf/requests", "django/django",
               "pandas-dev/pandas", "pytest-dev/pytest")
VALIDATION = ("encode/httpx", "Textualize/rich", "python-poetry/poetry", "pypa/hatch",
              "python-attrs/attrs", "agronholm/anyio")
AGGREGATES = ("summary.json", "metrics.jsonl", "health.json", "health-calibrated.json")


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def write_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_platform_validation_report(value, path)


def month_offset(value: str, offset: int) -> str:
    year, month = map(int, value.split("-"))
    index = year * 12 + month - 1 + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def study_design(now: datetime) -> dict[str, Any]:
    latest = month_offset(now.astimezone(timezone.utc).strftime("%Y-%m"), -1)
    return {
        "protocol_version": "model-quality-v1", "latest_complete_period": latest,
        "development": {"repositories": list(DEVELOPMENT),
                        "start": month_offset(latest, -23), "end": month_offset(latest, -12),
                        "history_start": month_offset(latest, -26)},
        "validation": {"repositories": list(VALIDATION),
                       "start": month_offset(latest, -11), "end": latest,
                       "history_start": month_offset(latest, -14)},
        "split_unit": "repository_family", "history_months": 3,
        "reference_status": "pending_no_independent_humans_supplied",
        "validation_exposure_status": "unverified_not_proven_by_absence_in_git",
        "collection": {"per_page": 100, "max_pages": 100, "pilot_seconds": 900,
                       "total_soft_seconds": 5400, "repository_limit": 12},
        "research": {"score_variants": 9, "alert_variants": 6, "soft_seconds": 1200,
                     "bootstrap_seed": 20261019, "bootstrap_replicates": 2000},
        "selection": {"score_metric": "macro_f1", "tie_break": "ordinal_mae_then_minimum_v1_deviation",
                      "alert_metric": "precision_subject_to_recall_and_false_alarm_gates"},
        "gates": {"validation_groups": 6, "paired_months": 60, "minimum_per_class": 10,
                  "macro_f1_improvement": 0.03, "mae_must_not_increase": True,
                  "abstention_must_not_increase": True, "paired_f1_ci_lower_bound_gt": 0,
                  "alert_events": 10, "nonoverlap_negative_windows": 20,
                  "alert_precision": 0.70, "alert_recall": 0.60,
                  "false_alerts_per_repo_year_max": 1, "median_lead_months_min": 1},
    }


def public_metadata(repo: str) -> dict[str, Any]:
    """Use only the fixed public GitHub metadata endpoint, without credentials."""
    if repo not in DEVELOPMENT + VALIDATION:
        raise ValueError("repository is not allowlisted")
    try:
        # Existing client refuses cross-origin redirects and uses no credential here.
        item = GitHubClient(timeout=10, max_retries=0).get_json(f"/repos/{repo}")
        valid = (item.get("private") is False and item.get("visibility") == "public"
                 and isinstance(item.get("id"), int) and not isinstance(item["id"], bool)
                 and item.get("full_name", "").casefold() == repo.casefold())
        parent = item.get("parent") or {}
        return {"repo": repo, "status": "verified_public" if valid else "ineligible_identity",
                "remote_id": str(item.get("id")) if valid else None,
                "fork": item.get("fork"), "parent": parent.get("full_name"),
                "archived": item.get("archived"), "language": item.get("language"),
                "family_review": "pending_maintainer_and_tuning_exposure_audit"}
    except Exception as exc:
        return {"repo": repo, "status": "unverified_network", "error_type": type(exc).__name__}


def baseline(repo_root: Path, output_root: Path, *, metadata: bool = False) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    requested_output = output_root.absolute()
    allowed_root = repo_root / "build" / "acceptance"
    if (_is_link_or_junction(allowed_root)
            or not _contained_without_reparse(requested_output, allowed_root)
            or requested_output == allowed_root):
        raise ValueError("output must be a non-linked repository build/acceptance child")
    output_root = requested_output.resolve()
    # The supervisor may already have created a report directory; never overwrite artifacts.
    if (output_root / "baseline.json").exists():
        raise ValueError("baseline output already exists")
    for name in ("inputs", "research", "outputs", "workspace", "logs"):
        path = output_root / name
        path.mkdir(parents=True, exist_ok=False)
    manifest_path = repo_root / "build/acceptance/model-candidate-20261017-2348/inputs-manifest.json"
    manifest_bytes, _ = _read_source_file(manifest_path)
    manifest = _parse_object(manifest_bytes, "inputs-manifest.json")
    protection = []
    for path in (repo_root / "docs/plans/next_iteration_scope.md",
                 repo_root / "docs/plans/new_task_scope.md",
                 repo_root / "config/health_models.json", manifest_path):
        if path.is_file():
            payload, _ = _read_source_file(path)
            protection.append({"path": str(path), "sha256": digest(payload), "size": len(payload)})
    old_root = manifest_path.parent / "inputs"
    config = load_model_config("candidate-v1", repo_root / "config/health_models.json")
    runs, months = [], []
    for item in manifest["runs"]:
        requested_source = Path(item["directory"])
        if _is_link_or_junction(old_root) or not _contained_without_reparse(requested_source, old_root):
            raise ValueError("previous input directory is not safe")
        source_dir = requested_source.resolve()
        if not source_dir.is_relative_to(old_root) or _is_link_or_junction(source_dir):
            raise ValueError("previous input directory is not safe")
        target_dir = output_root / "inputs" / source_dir.parent.name / source_dir.name
        target_dir.mkdir(parents=True, exist_ok=False)
        for file in item["files"]:
            if file["name"] not in AGGREGATES:
                raise ValueError("non-aggregate input is forbidden")
            source = source_dir / file["name"]
            original = Path(file["source"])
            if not _contained_without_reparse(original, repo_root):
                raise ValueError("original aggregate path is outside the safe repository")
            payload, _ = _read_source_file(source)
            original_payload, _ = _read_source_file(original)
            if digest(payload) != file["sha256"] or payload != original_payload:
                raise ValueError("old input or original hash differs from frozen manifest")
            with (target_dir / file["name"]).open("xb") as handle:
                handle.write(payload)
            for path in (source, original, target_dir / file["name"]):
                protection.append({"path": str(path), "sha256": digest(payload), "size": len(payload)})
        summary_bytes, _ = _read_source_file(target_dir / "summary.json")
        rows_bytes, _ = _read_source_file(target_dir / "metrics.jsonl")
        summary, rows = _validate_metrics_run(summary_bytes, rows_bytes,
            expected_repo=item["repo"], expected_run_id=item["run_id"],
            expected_repository_dir=target_dir.parent.name)
        result = build_candidate_result(summary, rows, config)
        for period in result["periods"]:
            evidence = period["evidence"]
            months.append({"repo": item["repo"], "run_id": item["run_id"], "period": period["period"],
                           "source_known": bool(summary.get("source")), "score": period["score"],
                           "available_weight": evidence["available_weight"],
                           "components": {name: {"available": c["available"], "reason": c["reason"]}
                                          for name, c in evidence["components"].items()},
                           "limitation": evidence["total_score_limitation"],
                           "reference_status": "pending", "exposure": "previously_used"})
        runs.append({"repo": item["repo"], "run_id": item["run_id"],
                     "period_count": len(rows), "scored_period_count": result["scored_period_count"],
                     "source_schema": summary.get("source", {}).get("schema_version"),
                     "commit_time_basis": summary.get("source", {}).get("commit_time_basis"),
                     "exposure": "previously_used_not_holdout"})
    # Hash old deliverables, without opening workspaces, preferences or secrets.
    for path in sorted((repo_root / "dist").glob("*/ProjectHealthStudio.exe")):
        if _is_link_or_junction(path) or _is_link_or_junction(path.parent):
            raise ValueError("protected executable cannot be linked")
        payload = path.read_bytes()
        protection.append({"path": str(path), "sha256": digest(payload), "size": len(payload)})
    design = study_design(datetime.now(timezone.utc))
    design["protocol_sha256"] = digest((repo_root / "docs/model_quality_protocol.md").read_bytes())
    design["design_signature"] = digest(json.dumps(design, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    write_new(output_root / "research/design-freeze.json", design)
    write_new(output_root / "protection-before.json", protection)
    funnel = {"observed_months": len(months),
              "source_known_months": sum(m["source_known"] for m in months),
              "scored_months": sum(m["score"] is not None for m in months),
              "independent_reference_months": 0, "confirmatory_paired_months": 0,
              "limitation_counts": dict(Counter(m["limitation"] or "score_available" for m in months))}
    report = {"kind": "model-quality-baseline", "schema_version": 1,
              "generated_at": datetime.now(timezone.utc).isoformat(), "runs": runs,
              "funnel": funnel, "months": months, "status": "insufficient",
              "decision": "not_assessed", "calibration_status": "unvalidated"}
    write_new(output_root / "baseline.json", report)
    if metadata:
        write_new(output_root / "research/public-identities.json", [public_metadata(r) for r in DEVELOPMENT + VALIDATION])
    verify_protection(output_root)
    return report


def verify_protection(output_root: Path) -> None:
    entries = json.loads((output_root / "protection-before.json").read_text(encoding="utf-8"))
    for item in entries:
        path = Path(item["path"])
        if not path.is_file() or _is_link_or_junction(path) or digest(path.read_bytes()) != item["sha256"]:
            raise ValueError("protected file changed")


def freeze_identity_scope(repo_root: Path, output_root: Path) -> Path:
    """Enrich (never overwrite) the M1 scope with its checked public GitHub IDs."""
    from project_health.platforms import repository_identity
    repo_root = repo_root.resolve()
    if not _contained_without_reparse(output_root.absolute(), repo_root / "build/acceptance"):
        raise ValueError("identity scope must stay inside the acceptance root")
    research = output_root / "research"
    for path in (research / "design-freeze.json", research / "public-identities.json"):
        if not _contained_without_reparse(path.absolute(), repo_root / "build/acceptance"):
            raise ValueError("identity source path is not safe")
    design_bytes, _ = _read_source_file(research / "design-freeze.json")
    metadata_bytes, _ = _read_source_file(research / "public-identities.json")
    design = _parse_object(design_bytes, "design-freeze.json")
    old_signature = design.pop("design_signature", None)
    if old_signature != digest(json.dumps(design, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()):
        raise ValueError("parent design signature is invalid")
    metadata = json.loads(metadata_bytes)
    approved = set(DEVELOPMENT + VALIDATION)
    if not isinstance(metadata, list) or len(metadata) != len(approved):
        raise ValueError("public identity snapshot is incomplete")
    registry = {}
    for item in metadata:
        if (not isinstance(item, dict) or item.get("repo") not in approved
                or item["repo"] in registry or item.get("status") != "verified_public"
                or item.get("fork") is not False):
            raise ValueError("public identity snapshot is not eligible")
        registry[item["repo"]] = repository_identity("github", "https://github.com",
            item["remote_id"], item["repo"], "public")
    if len({identity["repository_id"] for identity in registry.values()}) != len(approved):
        raise ValueError("repository identities are not unique")
    design.update(parent_design_sha256=digest(design_bytes),
                  public_metadata_sha256=digest(metadata_bytes), identity_registry=registry,
                  legacy_run_bindings={})
    design["design_signature"] = digest(json.dumps(design, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    target = research / "design-identity-freeze.json"
    write_new(target, design)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--metadata", action="store_true", help="check only allowlisted public GitHub identities")
    parser.add_argument("--verify-protection", action="store_true")
    parser.add_argument("--freeze-identities", action="store_true", help="write a new scope from M1 checked public IDs")
    args = parser.parse_args()
    if args.freeze_identities:
        print(freeze_identity_scope(args.repo_root, args.output_root))
    elif args.verify_protection:
        verify_protection(args.output_root)
        print("protected hashes unchanged")
    else:
        result = baseline(args.repo_root, args.output_root, metadata=args.metadata)
        print(json.dumps(result["funnel"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
