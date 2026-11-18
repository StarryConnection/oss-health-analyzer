"""Explicit commands for creating and reading local monthly projections."""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

from project_health.storage.monthly_partitions import (
    PartitionError,
    create_monthly_projection,
    read_contributor_snapshot,
    read_month,
)
from project_health.storage.raw_monthly_partitions import (
    create_raw_monthly_projection,
    read_raw_partition,
    reconstruct_raw_file,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create or read a derived local monthly projection.")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="create a new projection from one run")
    create.add_argument("--source", required=True, type=Path)
    create.add_argument("--destination", required=True, type=Path)
    create.add_argument("--kind", required=True, choices=("raw", "processed", "metrics"))
    month = commands.add_parser("read-month", help="read one UTC month")
    month.add_argument("--projection", required=True, type=Path)
    month.add_argument("--month", required=True, help="UTC month, YYYY-MM")
    month.add_argument("--resource", required=True, choices=("commits", "issues", "pull_requests", "releases", "metrics"))
    snapshot = commands.add_parser("read-snapshot", help="read a contributor snapshot")
    snapshot.add_argument("--projection", required=True, type=Path)
    raw = commands.add_parser("read-raw", help="read raw lines from a month, unassigned group, or snapshot")
    raw.add_argument("--projection", required=True, type=Path)
    raw.add_argument("--resource", required=True, choices=("commits", "issues", "pull_requests", "contributors", "releases"))
    raw.add_argument("--group", choices=("month", "unassigned", "snapshot"), default="month")
    raw.add_argument("--month", help="UTC month, YYYY-MM (only for group month)")
    reconstruct = commands.add_parser("reconstruct-raw", help="reconstruct one original raw file as base64")
    reconstruct.add_argument("--projection", required=True, type=Path)
    reconstruct.add_argument("--resource", required=True, choices=("manifest", "commits", "issues", "pull_requests", "contributors", "releases"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create":
            path = (create_raw_monthly_projection(args.source, args.destination) if args.kind == "raw"
                    else create_monthly_projection(args.source, args.destination, kind=args.kind))
            result = {"status": "success", "projection": str(path)}
        elif args.command == "read-month":
            result = {"status": "success", "records": read_month(args.projection, args.month, args.resource)}
        elif args.command == "read-snapshot":
            result = {"status": "success", "records": read_contributor_snapshot(args.projection)}
        elif args.command == "read-raw":
            result = {"status": "success", "records": read_raw_partition(
                args.projection, args.resource, month=args.month, group=args.group),
                "coverage": "unknown",
                "note": "No returned rows do not establish complete coverage or a zero count."}
        else:
            content = reconstruct_raw_file(args.projection, args.resource)
            result = {"status": "success", "bytes_base64": base64.b64encode(content).decode("ascii")}
        output = json.dumps(result)
    except PartitionError as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}), file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError, OverflowError):
        print(json.dumps({"status": "failed", "error": "projection data is invalid or unreadable"}), file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
