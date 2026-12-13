"""Reproduce chapter 5 from the 15 offline demonstration runs, without a database."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from project_health.analytics.proposal_cli import evaluate_batch
from project_health.analytics.proposal_curated import build_proposal_batch
from project_health.analytics.proposal_history_basis import evaluate_trend_on_history_basis, read_history_basis
from project_health.analytics.proposal_normalization import IMPUTATION_POLICY
from project_health.analytics.proposal_sensitivity import analyze_batch


MONTHS = [f"{2024 + index // 12}-{index % 12 + 1:02d}" for index in range(10, 34)]
METRICS = {
    "DA": [("active_development_days", False), ("commit_mean_interval_days", True)],
    "IM": [("issue_closed_count", False), ("issue_closed_median_days", True)],
    "PR": [("pr_merged_count", False), ("pr_merged_median_days", True)],
    "CA": [("active_contributor_count", False), ("commit_author_retention_rate", False)],
    "RM": [("days_since_latest_release", True), ("latest_release_interval_days", True)],
}
DIMENSIONS = {d: [{"metric": m, "reverse": rev} for m, rev in items] for d, items in METRICS.items()}
PANDAS = "pandas-dev/pandas"


def read_runs(curated):
    runs = {}
    for path in sorted(curated.glob("*/*/metrics.jsonl")):
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        if [row["period"] for row in rows] != MONTHS:
            raise ValueError(f"expected all 24 UTC months in {path}")
        repo = rows[0]["repo"]
        if repo in runs or path.parent.parent.name != repo.replace("/", "__"):
            raise ValueError(f"duplicate or mismatched repository {repo}")
        runs[repo] = path.parent
    if len(runs) != 15 or PANDAS not in runs:
        raise ValueError("select the 15-repository curated directory supplied with the demonstration")
    return runs


def reverse_full_credit(project):
    return any(m["reverse"] and m["normalization"]["quality"] != "observed"
               and m["normalization"]["score"] == 100
               for d in project["dimensions"].values() for m in d["metrics"])


def monthly(runs):
    counts = Counter()
    scenarios = defaultdict(Counter)
    details = []
    for month in MONTHS:
        batch = build_proposal_batch(
            runs, period=month, batch_id="public-15-weight-" + month, allow_imputed=True,
            dimensions={d: {"metrics": m} for d, m in DIMENSIONS.items()},
        )["batch"]
        current = evaluate_batch(batch)
        legacy = evaluate_batch(batch, legacy_imputation=True)["projects"]
        strict = evaluate_batch({**batch, "allow_imputed": False})["projects"]
        analysis = analyze_batch(current)
        for repo, row in current["projects"].items():
            old = legacy[repo]
            scored = row["score"] is not None
            counts["total"] += 1
            counts["scored"] += scored
            counts["strict_scored"] += strict[repo]["score"] is not None
            counts["imputed_scored"] += scored and bool(row["imputed_dimensions"])
            counts["reverse_full_before"] += scored and reverse_full_credit(old)
            counts["reverse_full_after"] += scored and reverse_full_credit(row)
            counts["level_changed"] += old["level"] != row["level"]
            details.append({"period": month, "repo": repo, "score": row["score"], "level": row["level"],
                            "imputed": row["imputed_dimensions"], "previous_score": old["score"],
                            "without_imputed_total": strict[repo]["score"]})
            for name, result in analysis["projects"][repo]["scenarios"].items():
                if scored:
                    scenarios[name]["level_changed"] += result["level_changed"]
                    scenarios[name]["rank_changed"] += result["rank_change"] != 0
    return {"counts": counts, "scenarios": scenarios, "monthly": details}


def fixed(runs):
    history = {"runs": [{"path": str(p), "periods": MONTHS[:12]} for p in runs.values()],
               "dimensions": DIMENSIONS, "baseline_id": f"defense-{len(runs)}-repos",
               "baseline_end": MONTHS[11]}
    target = {"start_period": MONTHS[12], "end_period": MONTHS[-1], "allow_imputed": True,
              "stable_threshold": 2, "fast_decline_threshold": 5}
    basis, sources = read_history_basis(history)
    rows = {}
    for repo, path in runs.items():
        result = evaluate_trend_on_history_basis(path, target, basis, history_observations=sources)
        for row in result["months"]:
            rows[repo, row["period"]] = {"repo": repo, "period": row["period"], "score": row["score"],
                                         "level": row["level"], "imputed": row["imputed_dimensions"],
                                         "trend": row["trend"]["trend"], "reason": row["trend"]["reason"],
                                         "risk": row["high_risk"]}
    for source in sources:
        source.recheck()
    return rows


def compare_history(runs):
    before = fixed({k: v for k, v in runs.items() if k != PANDAS})
    after = fixed(runs)
    differences = [abs(old["score"] - after[key]["score"]) for key, old in before.items()
                   if old["score"] is not None and after[key]["score"] is not None]
    return {
        "scored": sum(r["score"] is not None for r in after.values()),
        "imputed": sum(bool(r["imputed"]) for r in after.values()),
        "trends": Counter(r["reason"] or r["trend"] for r in after.values()),
        "paired": len(differences), "median_absolute_delta": median(differences),
        "changed": {field: sum(old[field] != after[key][field] for key, old in before.items())
                    for field in ("level", "trend", "risk")},
        "rows": list(after.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("curated", type=Path)
    parser.add_argument("--output", type=Path, help="new JSON file for all scores and trends")
    args = parser.parse_args()
    runs = read_runs(args.curated.resolve())
    result = {"imputation_policy": IMPUTATION_POLICY, "runs": {k: p.name for k, p in runs.items()},
              **monthly(runs), "history": compare_history(runs)}
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, allow_nan=False, indent=2)
    result.pop("monthly")
    result.pop("runs")
    result["history"].pop("rows")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
