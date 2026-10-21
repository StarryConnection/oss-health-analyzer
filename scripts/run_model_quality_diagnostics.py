"""Describe the approved development pilot; never tune without independent references."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import time

from project_health.analytics import activity_alerts
from project_health.analytics.activity_alerts import (
    build_activity_alerts, evaluate_alert_replay, evaluate_alert_research_grid,
)
from project_health.analytics.model_quality import evaluate_model_quality, _canonical_sha256
from project_health.analytics.platform_validation import repository_group_key, STUDY_KIND
from project_health.analytics.research_health import research_variants, score_research_variants
from project_health.application.curated_import import (
    _contained_without_reparse, _parse_object, _read_source_file, _validate_metrics_run,
)
from scripts.evaluate_model_quality import month_offset, verify_protection, write_new, digest


def verify_manifest(path: Path) -> None:
    for item in json.loads(path.read_text(encoding="utf-8")):
        file = Path(item["path"])
        if not _contained_without_reparse(file, path.parent):
            raise ValueError("research protection entry is outside the owned evidence root")
        hasher = hashlib.sha256()
        with file.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != item["sha256"]:
            raise ValueError("frozen research input changed")


def development_manifest(design: dict, index: dict, scope_sha: str) -> dict:
    samples, groups = [], {}
    # Unknown family relationships are one conservative pool, not six invented
    # independent families. No identity/independence audit is inferred from paths.
    unknown_family = _canonical_sha256({"family_audit": "unverified_conservative_pool"})
    for item in index["samples"]:
        if item["split"] != "development":
            raise ValueError("development diagnostics must not consume a validation cohort")
        repo = item["repo"]
        if item["curated_schema_version"] != 1:
            raise ValueError("pilot diagnostics expect the collected legacy GitHub schema")
        if repo not in design["development"]["repositories"]:
            raise ValueError("sample is outside the frozen development cohort")
        group = repository_group_key(curated_schema_version=item["curated_schema_version"], repo=repo)
        groups[group] = "development"
        samples.append({"sample_id": item["sample_id"], "repo": repo,
            "source_run_id": item["source_run_id"], "period": item["period"],
            "curated_schema_version": item["curated_schema_version"]})
    latest = design["latest_complete_period"]
    return {"schema_version": 2, "kind": STUDY_KIND,
        "study_id": "study-" + _canonical_sha256({"scope": scope_sha, "samples": samples})[:24],
        "protocol_version": "model-quality-v1", "reference_version": "reference-bundle-v1",
        "window": {"start": month_offset(latest, -26) + "-01T00:00:00Z",
                   "end_exclusive": month_offset(latest, 1) + "-01T00:00:00Z"},
        "split": {"split_version": 1, "assignment_version": "explicit-group-temporal-v1",
                  "temporal_cutoff": month_offset(latest, -11), "groups": groups},
        "samples": samples, "synthetic_fixture": False,
        "research": {"phase": "development", "selection": None,
            "latest_complete_period": latest, "scope_design_sha256": scope_sha,
            "family_groups": {key: unknown_family for key in groups},
            "group_audit": {key: {"identity_status": "verified", "tuning_exposure": "known_exposed"} for key in groups},
            "annotator_audit": {}}}


def run_diagnostics(repo_root: Path, evidence: Path) -> dict:
    repo_root, evidence = repo_root.resolve(), evidence.absolute()
    if not _contained_without_reparse(evidence, repo_root / "build/acceptance"):
        raise ValueError("research must use the owned acceptance directory")
    verify_protection(evidence)
    for name in ("m3-protection-new-inputs.json", "m3-protection-generated.json"):
        verify_manifest(evidence / name)
    target = evidence / "outputs/m4"
    if target.exists():
        raise ValueError("diagnostics output already exists; no repeat research selection")
    target.mkdir(exist_ok=False)
    started = time.monotonic()
    scope_path = evidence / "research/design-pilot-inputs-freeze.json"
    scope_bytes, _ = _read_source_file(scope_path)
    design = _parse_object(scope_bytes, scope_path.name)
    index = _parse_object(_read_source_file(evidence / "research/references/selected-samples.json")[0], "selected-samples.json")
    study = development_manifest(design, index, digest(scope_bytes))
    write_new(target / "study-manifest.json", study)
    report = evaluate_model_quality(target / "study-manifest.json", evidence / "research/pilot/curated",
        evidence / "research/references/references.csv", study_design=scope_path)
    if report["development_selection"] is not None:
        raise ValueError("unexpected selection: this run has no audited independent references")
    write_new(target / "development-evaluation.json", report)
    pilot = _parse_object(_read_source_file(evidence / "outputs/m3-pilot.json")[0], "m3-pilot.json")
    diagnostics = []
    for item in pilot["items"]:
        if item["status"] != "success":
            continue
        if time.monotonic() - started > 1200:
            raise TimeoutError("research soft budget exceeded")
        repo, run_id = item["repo"], item["source_run_id"]
        path = evidence / item["curated_directory"]
        if not _contained_without_reparse(path, evidence / "research/pilot/curated"):
            raise ValueError("unsafe pilot run directory")
        summary, rows = _validate_metrics_run(_read_source_file(path / "summary.json")[0],
            _read_source_file(path / "metrics.jsonl")[0], expected_repo=repo,
            expected_run_id=run_id, expected_repository_dir=path.parent.name)
        candidate = _parse_object(_read_source_file(path / "health-candidate-v1.json")[0], "health-candidate-v1.json")
        baseline = _parse_object(_read_source_file(path / "health.json")[0], "health.json")
        variants = score_research_variants(candidate, summary, rows)
        periods = {sample["period"] for sample in study["samples"] if sample["repo"] == repo}
        sensitivity = []
        for definition in research_variants():
            records = [value for period, value in variants[definition["variant_id"]].items() if period in periods]
            scores = [value["score"] for value in records if value["score"] is not None]
            sensitivity.append({"parameters": definition, "evaluation_months": len(records),
                "scored_months": len(scores), "score_min": min(scores) if scores else None,
                "score_max": max(scores) if scores else None,
                "score_mean": round(math.fsum(scores) / len(scores), 2) if scores else None,
                "accuracy": None, "macro_f1": None, "purpose": "descriptive_only_not_parameter_selection"})
        slug = repo.replace("/", "__")
        alerts = build_activity_alerts(summary, rows)
        replay = evaluate_alert_replay(summary, rows, baseline_health=baseline)
        alert_grid = evaluate_alert_research_grid(summary, rows)
        write_new(target / f"{slug}-activity-alerts.json", alerts)
        write_new(target / f"{slug}-replay.json", replay)
        write_new(target / f"{slug}-sensitivity.json", {"score_variants": sensitivity, "alert_variants": alert_grid})
        diagnostics.append({"repo": repo, "run_id": run_id, "observed_months": len(rows),
            "evaluation_months": len(periods), "alert_status_counts": dict(Counter(p["status"] for p in alerts["periods"])),
            "eligible_proxy_origins": replay["eligible_origins"], "proxy_events": replay["deduplicated_events"],
            "proxy_metrics": replay["metrics"], "prewarning_status": "unvalidated_development_replay_only"})
    elapsed = time.monotonic() - started
    if elapsed > 1200:
        raise TimeoutError("research soft budget exceeded")
    result = {"kind": "model-quality-development-diagnostics", "status": "insufficient",
        "decision": "not_assessed", "calibration_status": "unvalidated", "selected_parameters": None,
        "candidate_v2_productization": "not_started_quality_gate_not_met",
        "formal_validation": "not_run_no_independent_reference_or_validation_cohort",
        "family_audit": "unverified_conservative_pool", "independent_human_reference_count": 0,
        "repositories": diagnostics, "elapsed_seconds": round(elapsed, 3), "soft_budget_seconds": 1200,
        "runner_sha256": digest(Path(__file__).read_bytes()),
        "activity_rule_source_sha256": digest(Path(activity_alerts.__file__).read_bytes()),
        "limitations": ["development_cohort_not_independent_holdout", "no_real_human_reference",
            "low_activity_proxy_not_true_health", "current_snapshot_not_live_as_of_forecast",
            "old_28_and_new_30_month_cohorts_not_pooled"]}
    write_new(target / "decision.json", result)
    verify_protection(evidence)
    for name in ("m3-protection-new-inputs.json", "m3-protection-generated.json"):
        verify_manifest(evidence / name)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    result = run_diagnostics(args.repo_root, args.evidence_root)
    print(json.dumps({"status": result["status"], "selected_parameters": None,
                      "elapsed_seconds": result["elapsed_seconds"]}))


if __name__ == "__main__":
    main()
