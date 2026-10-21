"""Bounded, explicit GitHub public pilot for the approved frozen study.

Credentials are loaded only inside this process using the existing dotenv
contract. Values never enter CLI arguments, reports or exception output.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import time
from typing import Callable

from project_health.analytics.health import calculate_health
from project_health.analytics.metrics import calculate_metrics
from project_health.analytics.model_quality import _canonical_sha256, _check_study_scope
from project_health.analytics.platform_validation import _read_selected_sample, repository_group_key
from project_health.application.curated_import import _contained_without_reparse, _read_source_file
from project_health.ingestion.collector import CollectionRequest, RepositoryCollector
from project_health.ingestion.github_client import GitHubClient
from project_health.processing.normalizer import process_run
from scripts.evaluate_model_quality import DEVELOPMENT, digest, month_offset, verify_protection, write_new


class PilotLimit(RuntimeError):
    pass


class Budget:
    def __init__(self, seconds: float, *, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        if not 0 < seconds <= 900:
            raise ValueError("pilot must stay within the approved 15 minute soft budget")
        self.clock, self.sleep = clock, sleep
        self.started = clock()
        self.deadline = self.started + seconds
        self.limit_reached = False

    def expired(self) -> bool:
        if self.clock() >= self.deadline:
            self.limit_reached = True
        return self.limit_reached

    def check(self) -> None:
        if self.expired():
            raise PilotLimit("pilot soft deadline reached")

    def bounded_sleep(self, seconds: float) -> None:
        self.check()
        if seconds > 30 or seconds > self.deadline - self.clock():
            self.limit_reached = True
            raise PilotLimit("rate-limit wait exceeds pilot budget")
        self.sleep(seconds)
        self.check()


class BudgetedClient(GitHubClient):
    def __init__(self, token: str, budget: Budget):
        self.budget = budget
        super().__init__(base_url="https://api.github.com", token=token,
                         timeout=30, max_retries=3, sleep=budget.bounded_sleep)

    def get_json(self, path):
        self.budget.check()
        return super().get_json(path)

    def paginate(self, path, *, params, max_pages=100, on_page=None):
        self.budget.check()
        for row in super().paginate(path, params=params, max_pages=max_pages, on_page=on_page):
            self.budget.check()
            yield row


def _load_token(repo_root: Path) -> str | None:
    from dotenv import load_dotenv
    load_dotenv(repo_root / ".env", override=False)
    token = os.getenv("GITHUB_TOKEN", "").strip()
    return token or None


def _assert_public_identity(metadata, expected):
    if (not isinstance(metadata, dict) or metadata.get("private") is not False
            or metadata.get("visibility") != "public" or metadata.get("fork") is not False
            or str(metadata.get("id")) != expected["remote_id"]
            or str(metadata.get("full_name", "")).casefold() != expected["path"].casefold()):
        raise ValueError("public repository identity no longer matches frozen scope")


def _owned_path(root: Path, path: str | Path) -> Path:
    candidate = root / path
    if not _contained_without_reparse(candidate, root):
        raise ValueError("pilot evidence path is unsafe")
    return candidate


def _write_owned(root: Path, path: str, value: dict) -> None:
    target = _owned_path(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    _owned_path(root, path)  # Recheck the now-existing parent before atomic creation.
    write_new(target, value)


def collect_pilot(repo_root: Path, evidence_root: Path, *, token_loader=_load_token,
                  client_factory=BudgetedClient) -> dict:
    repo_root = repo_root.resolve()
    evidence_root = evidence_root.absolute()
    if not _contained_without_reparse(evidence_root, repo_root / "build/acceptance"):
        raise ValueError("pilot output must stay inside the owned acceptance directory")
    # Validate every fixed descendant before reading inputs or loading credentials.
    for relative in ("protection-before.json", "research/design-identity-freeze.json",
                     "research/design-freeze.json", "research/public-identities.json",
                     "research/design-pilot-inputs-freeze.json", "research/pilot/raw",
                     "research/pilot/processed", "research/pilot/curated", "outputs/m3-pilot.json"):
        _owned_path(evidence_root, relative)
    target = _owned_path(evidence_root, "outputs/m3-pilot.json")
    if target.exists():
        raise ValueError("pilot result already exists; no automatic re-collection")
    verify_protection(evidence_root)
    body, _ = _read_source_file(_owned_path(evidence_root, "research/design-identity-freeze.json"))
    design = json.loads(body)
    scope = _check_study_scope({"scope_design_sha256": digest(body), "synthetic_fixture": False,
        "phase": "development", "latest_complete_period": design["latest_complete_period"], "samples": []},
        _owned_path(evidence_root, "research/design-identity-freeze.json"))
    if scope is None:
        raise ValueError("M1 full public identity registry is required before collection")
    parent, _ = _read_source_file(_owned_path(evidence_root, "research/design-freeze.json"))
    metadata, _ = _read_source_file(_owned_path(evidence_root, "research/public-identities.json"))
    if digest(parent) != design["parent_design_sha256"] or digest(metadata) != design["public_metadata_sha256"]:
        raise ValueError("M1 parent design or public metadata changed")
    allowed = list(DEVELOPMENT[:2])
    if not set(allowed) <= set(design["development"]["repositories"]):
        raise ValueError("pilot repository is outside frozen development cohort")
    result = {"schema_version": 1, "kind": "model-quality-public-pilot",
              "status": "not_started", "credential_values_logged": False,
              "repositories": allowed, "items": [], "reference_status": "pending",
              "decision": "not_assessed", "calibration_status": "unvalidated",
              "remaining_collection": "not_started_requires_pilot_review",
              "scope_design_sha256": digest(body)}
    token = token_loader(repo_root)
    if not token:
        result.update(status="skipped", reason="github_credential_unavailable")
        _write_owned(evidence_root, "outputs/m3-pilot.json", result)
        return result
    base = _owned_path(evidence_root, "research/pilot")
    base.mkdir(parents=True, exist_ok=False)
    for name in ("raw", "processed", "curated"):
        _owned_path(evidence_root, base / name).mkdir()
    budget = Budget(900)
    client = client_factory(token, budget)
    collector = RepositoryCollector(client)
    start = design["development"]["history_start"] + "-01"
    end = (date.fromisoformat(month_offset(design["development"]["end"], 1) + "-01") - timedelta(days=1)).isoformat()
    bindings = {}
    for repo in allowed:
        collector.last_run_dir = None  # preflight failure must not inherit the preceding repository's run
        item = {"repo": repo, "status": "not_started"}
        began = budget.clock()
        try:
            budget.check()
            expected = scope["identity_registry"][repo]
            _assert_public_identity(client.get_json(f"/repos/{repo}"), expected)
            request = CollectionRequest.from_strings(repo=repo, since=start, until=end,
                output_dir=base / "raw", per_page=100, max_pages=100)
            _owned_path(evidence_root, base / "raw")
            run = collector.collect(request, cancel_requested=budget.expired)
            _assert_public_identity(client.get_json(f"/repos/{repo}"), expected)
            manifest_bytes, _ = _read_source_file(_owned_path(evidence_root, run / "manifest.json"))
            manifest = json.loads(manifest_bytes)
            embedded = manifest.get("resource_reuse", {}).get("request", {}).get("repository_identity")
            if manifest.get("status") != "success" or manifest.get("api_url") != "https://api.github.com" or embedded != expected:
                raise ValueError("collector identity proof does not match approved public repository")
            item.update(source_run_id=run.name, collection_status="success",
                        resources={name: {key: value.get(key) for key in ("status", "requests", "fetched", "written")}
                                   for name, value in manifest["resources"].items()})
            budget.check()
            processed = process_run(_owned_path(evidence_root, run),
                                    _owned_path(evidence_root, base / "processed"))
            budget.check()
            curated = calculate_metrics(_owned_path(evidence_root, processed),
                                        _owned_path(evidence_root, base / "curated"))
            budget.check()
            for model in ("baseline-v1", "calibrated-v1", "candidate-v1"):
                calculate_health(_owned_path(evidence_root, curated), model_name=model,
                                 config_file=repo_root / "config/health_models.json")
                budget.check()
            sample = {"sample_id": "pilot-audit", "repo": repo, "source_run_id": run.name,
                      "period": design["development"]["start"], "curated_schema_version": 1,
                      "repository_identity": None, "repository_dir": curated.parent.name,
                      "group_key": repository_group_key(curated_schema_version=1, repo=repo),
                      "partition": "development"}
            checked = _read_selected_sample(_owned_path(evidence_root, base / "curated"),
                                            sample, include_candidate=True)
            budget.check()
            key = _canonical_sha256({"repo": repo, "source_run_id": run.name})
            bindings[key] = {"repository_identity": expected,
                             "source_evidence_sha256": checked["source_evidence_sha256"]}
            item.update(status="success", curated_directory=curated.relative_to(evidence_root).as_posix(),
                        source_status=checked["source_status"],
                        period_count=len(checked["_metric_rows"]),
                        source_evidence_sha256=checked["source_evidence_sha256"])
        except Exception as exc:
            # Do not serialize arbitrary HTTP/OS exception text or credential values.
            budget.expired()
            item.update(status="failed", error_type=type(exc).__name__,
                        http_status=getattr(exc, "status", None), budget_limited=budget.limit_reached)
            if collector.last_run_dir is not None and "source_run_id" not in item:
                item["source_run_id"] = collector.last_run_dir.name
            result["items"].append({**item, "elapsed_seconds": round(budget.clock() - began, 3)})
            result.update(status="partial_failure", reason="pilot_failure_remaining_not_started")
            break
        item["elapsed_seconds"] = round(budget.clock() - began, 3)
        result["items"].append(item)
    else:
        result["status"] = "success"
    if bindings:
        frozen = dict(scope)
        frozen.pop("design_signature", None)
        frozen["parent_identity_scope_sha256"] = digest(body)
        frozen["legacy_run_bindings"] = bindings
        frozen["design_signature"] = _canonical_sha256(frozen)
        _write_owned(evidence_root, "research/design-pilot-inputs-freeze.json", frozen)
        result["bound_scope"] = "research/design-pilot-inputs-freeze.json"
    _owned_path(evidence_root, "protection-before.json")
    verify_protection(evidence_root)
    budget.expired()
    result.update(elapsed_seconds=round(budget.clock() - budget.started, 3),
                  soft_budget_seconds=900, budget_limited=budget.limit_reached,
                  computation_scope="normalization_metrics_and_existing_models_only")
    if budget.limit_reached:
        result.update(status="partial_failure", reason="pilot_budget_exhausted")
    _write_owned(evidence_root, "outputs/m3-pilot.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    result = collect_pilot(args.repo_root, args.evidence_root)
    print(json.dumps({"status": result["status"], "completed": sum(i["status"] == "success" for i in result["items"]),
                      "credential_values_logged": False}))


if __name__ == "__main__":
    main()
