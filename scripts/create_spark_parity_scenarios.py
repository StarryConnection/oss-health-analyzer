"""Create deterministic, ignored input runs for Spark parity smoke scenarios."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from project_health.analytics.metrics import calculate_metrics


REPO = "codex-scenarios/spark-parity"
WINDOW = {
    "start": "2024-01-01T00:00:00Z",
    "end_exclusive": "2024-05-01T00:00:00Z",
}
COLLECTED_AT = "2024-05-01T00:00:00Z"


def _record(
    resource: str,
    record_id: str,
    event_time: str | None,
    actor_login: str | None,
    **fields: Any,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "resource": resource,
        "repo": REPO,
        "source_run_id": fields.pop("source_run_id"),
        "record_id": record_id,
        "event_time": event_time,
        "collected_at": COLLECTED_AT,
        "actor_login": actor_login,
        "raw": {"synthetic": True, "record_id": record_id},
        **fields,
    }


def _case_records(case: str, run_id: str) -> dict[str, list[dict[str, Any]]]:
    empty = {name: [] for name in ("commits", "issues", "pull_requests", "contributors", "releases")}
    if case == "sparse":
        empty["commits"] = [
            _record("commit", "sparse-jan", "2024-01-02T00:00:00Z", "one", source_run_id=run_id, sha="sparse-jan"),
            _record("commit", "sparse-mar", "2024-03-02T00:00:00Z", "one", source_run_id=run_id, sha="sparse-mar"),
        ]
        return empty
    if case == "malformed":
        empty["commits"] = [
            _record("commit", "malformed-valid", "2024-01-02T00:00:00Z", "one", source_run_id=run_id, sha="malformed-valid"),
        ]
        return empty

    empty["commits"] = [
        _record("commit", "start-commit", "2024-01-01T00:00:00Z", "shared", source_run_id=run_id, sha="start-commit"),
        _record("commit", "march-commit", "2024-03-15T12:00:00Z", " ", source_run_id=run_id, sha="march-commit"),
    ]
    empty["issues"] = [
        _record("issue", "start-close", "2024-01-01T00:00:00Z", "shared", source_run_id=run_id, number=1, closed_at="2024-01-01T00:00:00Z"),
        _record("issue", "cross-month-close", "2024-01-31T12:00:00Z", "shared", source_run_id=run_id, number=2, closed_at="2024-02-01T12:00:00Z"),
        _record("issue", "negative-close", "2024-03-20T00:00:00Z", "issue-author", source_run_id=run_id, number=3, closed_at="2024-03-19T00:00:00Z"),
        _record("issue", "end-exclusive-close", "2024-04-30T23:00:00Z", "issue-author", source_run_id=run_id, number=4, closed_at=WINDOW["end_exclusive"]),
    ]
    empty["pull_requests"] = [
        _record("pull_request", "cross-month-pr", "2024-01-31T12:00:00Z", "shared", source_run_id=run_id, number=10, closed_at="2024-02-01T12:00:00Z", merged_at="2024-02-03T00:00:00Z"),
        _record("pull_request", "unmerged-march-pr", "2024-01-15T00:00:00Z", None, source_run_id=run_id, number=13, closed_at="2024-03-25T00:00:00Z", merged_at=None),
        _record("pull_request", "end-exclusive-close-pr", "2024-04-03T00:00:00Z", "merge-author", source_run_id=run_id, number=11, closed_at=WINDOW["end_exclusive"], merged_at="2024-04-04T00:00:00Z"),
        _record("pull_request", "negative-duration-pr", "2024-04-10T00:00:00Z", "negative-author", source_run_id=run_id, number=12, closed_at="2024-03-31T23:00:00Z", merged_at="2024-03-31T22:00:00Z"),
    ]
    empty["contributors"] = [
        _record("contributor", "snapshot-only", None, "snapshot-only", source_run_id=run_id, contributions=3),
    ]
    empty["releases"] = [
        _record("release", "release-author-only", "2024-04-20T00:00:00Z", "release-only", source_run_id=run_id, release_id=1, created_at="2024-04-19T00:00:00Z", published_at="2024-04-20T00:00:00Z"),
    ]
    return empty


def create_scenarios(output_dir: Path) -> dict[str, Any]:
    output_dir = Path(output_dir)
    if output_dir.exists():
        raise FileExistsError("scenario output already exists")
    output_dir.mkdir(parents=True)
    cases: dict[str, Any] = {}
    for index, name in enumerate(("temporal", "sparse", "malformed"), start=1):
        run_id = f"20240101T00000000000{index}Z"
        case_dir = output_dir / name
        slug = REPO.replace("/", "__")
        run_dir = case_dir / "processed" / slug / run_id
        run_dir.mkdir(parents=True)
        manifest = {
            "schema_version": 1,
            "status": "success",
            "repo": REPO,
            "source_run_id": run_id,
            "window": WINDOW,
        }
        (run_dir / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
        records = _case_records(name, run_id)
        for resource, filename in (
            ("commits", "commits.jsonl"),
            ("issues", "issues.jsonl"),
            ("pull_requests", "pull_requests.jsonl"),
            ("contributors", "contributors.jsonl"),
            ("releases", "releases.jsonl"),
        ):
            (run_dir / filename).write_text(
                "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in records[resource]),
                encoding="utf-8",
            )
        curated_dir = calculate_metrics(run_dir, case_dir / "curated")
        if name == "malformed":
            (run_dir / "commits.jsonl").write_text("{invalid json\n", encoding="utf-8")
        metrics = [
            json.loads(line)
            for line in (curated_dir / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        cases[name] = {
            "repo": REPO,
            "source_run_id": run_id,
            "processed_directory": (Path(name) / "processed" / slug / run_id).as_posix(),
            "metrics_file": (Path(name) / "curated" / slug / run_id / "metrics.jsonl").as_posix(),
            "period_count": len(metrics),
        }
    payload = {
        "schema_version": 1,
        "window": WINDOW,
        "cases": cases,
    }
    (output_dir / "scenario_manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Create ignored synthetic Spark parity scenarios.")
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        create_scenarios(args.output_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
