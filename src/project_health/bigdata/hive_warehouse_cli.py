"""Command-line staging and validation for the local Hive warehouse demo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from project_health.bigdata.hive_warehouse import (
    EXPECTED_STACK_VERSIONS,
    HiveWarehouseError,
    prepare_hive_stage,
    verify_hive_results,
    write_report_atomic,
)
from project_health.bigdata.hive_warehouse_v2 import (
    prepare_hive_stage_v2,
    verify_hive_results_v2,
    write_hive_v2_report_atomic,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Stage experiment reports and verify results in the versioned local Hive warehouse."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare = subparsers.add_parser("prepare", help="validate and stage the legacy fixed 2024/2025 cohort")
    prepare.add_argument("--report-2024", type=Path, required=True)
    prepare.add_argument("--report-2025", type=Path, required=True)
    prepare.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    prepare.add_argument("--curated-root", type=Path, default=Path("data/curated"))
    prepare.add_argument("--staging-dir", type=Path, required=True)
    prepare.add_argument("--attempt-id", required=True)

    verify = subparsers.add_parser("verify", help="compare Hive query results with staged sources")
    verify.add_argument("--staging-dir", type=Path, required=True)
    verify.add_argument("--counts-csv", type=Path, required=True)
    verify.add_argument("--summaries-csv", type=Path, required=True)
    verify.add_argument("--metrics-csv", type=Path, required=True)
    verify.add_argument("--grouped-csv", type=Path, required=True)
    verify.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    verify.add_argument("--curated-root", type=Path, default=Path("data/curated"))
    verify.add_argument("--report-file", type=Path, required=True)

    prepare_v2 = subparsers.add_parser(
        "prepare-v2", help="validate and stage one or more successful experiment reports"
    )
    prepare_v2.add_argument("--experiment-reports", type=Path, nargs="+", required=True)
    prepare_v2.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    prepare_v2.add_argument("--curated-root", type=Path, default=Path("data/curated"))
    prepare_v2.add_argument("--staging-dir", type=Path, required=True)
    prepare_v2.add_argument("--attempt-id", required=True)

    verify_v2 = subparsers.add_parser(
        "verify-v2", help="compare Hive v2 query results with staged experiment sources"
    )
    verify_v2.add_argument("--staging-dir", type=Path, required=True)
    verify_v2.add_argument("--counts-csv", type=Path, required=True)
    verify_v2.add_argument("--summaries-csv", type=Path, required=True)
    verify_v2.add_argument("--metrics-csv", type=Path, required=True)
    verify_v2.add_argument("--grouped-csv", type=Path, required=True)
    verify_v2.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    verify_v2.add_argument("--curated-root", type=Path, default=Path("data/curated"))
    verify_v2.add_argument("--report-file", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "prepare":
            prepare_hive_stage(
                report_2024=args.report_2024,
                report_2025=args.report_2025,
                processed_root=args.processed_root,
                curated_root=args.curated_root,
                staging_dir=args.staging_dir,
                attempt_id=args.attempt_id,
            )
            print("Prepared ten validated annual runs and 120 monthly metric rows.")
            return 0

        if args.command == "prepare-v2":
            stage = prepare_hive_stage_v2(
                experiment_reports=args.experiment_reports,
                processed_root=args.processed_root,
                curated_root=args.curated_root,
                staging_dir=args.staging_dir,
                attempt_id=args.attempt_id,
            )
            manifest = json.loads((stage / "stage_manifest.json").read_text(encoding="utf-8"))
            print(json.dumps({
                "status": "prepared",
                "experiment_count": len(manifest["experiments"]),
                "experiment_ids": manifest["experiment_ids"],
                "run_count": len(manifest["runs"]),
                "monthly_metric_rows": sum(run["monthly_metric_rows"] for run in manifest["runs"]),
            }, ensure_ascii=False))
            return 0

        if args.command == "verify-v2":
            query_csv = {
                name: path.read_text(encoding="utf-8-sig")
                for name, path in {
                    "counts": args.counts_csv,
                    "summaries": args.summaries_csv,
                    "metrics": args.metrics_csv,
                    "grouped": args.grouped_csv,
                }.items()
            }
            report = verify_hive_results_v2(
                staging_dir=args.staging_dir,
                counts_csv=query_csv["counts"],
                summaries_csv=query_csv["summaries"],
                metrics_csv=query_csv["metrics"],
                grouped_csv=query_csv["grouped"],
                processed_root=args.processed_root,
                curated_root=args.curated_root,
                versions=EXPECTED_STACK_VERSIONS,
            )
            write_hive_v2_report_atomic(args.report_file, report)
            print(json.dumps({
                "status": report["status"],
                "experiment_count": report["experiment_count"],
                "run_count": report["run_count"],
                "monthly_metric_rows": report["monthly_metric_rows"],
                "mismatch_count": report["comparison"]["mismatch_count"],
                "source_hashes_unchanged": report["comparison"]["source_hashes_unchanged"],
            }, ensure_ascii=False))
            return 0 if report["status"] == "success" else 1

        query_csv = {
            name: path.read_text(encoding="utf-8-sig")
            for name, path in {
                "counts": args.counts_csv,
                "summaries": args.summaries_csv,
                "metrics": args.metrics_csv,
                "grouped": args.grouped_csv,
            }.items()
        }
        report = verify_hive_results(
            staging_dir=args.staging_dir,
            counts_csv=query_csv["counts"],
            summaries_csv=query_csv["summaries"],
            metrics_csv=query_csv["metrics"],
            grouped_csv=query_csv["grouped"],
            processed_root=args.processed_root,
            curated_root=args.curated_root,
            versions=EXPECTED_STACK_VERSIONS,
        )
        write_report_atomic(args.report_file, report)
        print(
            json.dumps(
                {
                    "status": report["status"],
                    "run_count": report["run_count"],
                    "summary_rows": report["summary_rows"],
                    "monthly_metric_rows": report["monthly_metric_rows"],
                    "mismatch_count": report["comparison"]["mismatch_count"],
                    "source_hashes_unchanged": report["comparison"]["source_hashes_unchanged"],
                },
                ensure_ascii=False,
            )
        )
        return 0 if report["status"] == "success" else 1
    except HiveWarehouseError as exc:
        print(f"Hive warehouse task failed: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        print("Hive warehouse task failed: invalid, unreadable, or unavailable input/output.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
