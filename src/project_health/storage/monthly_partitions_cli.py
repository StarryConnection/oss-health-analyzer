"""Explicit commands for creating and reading local monthly projections."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from project_health.storage.monthly_partitions import (
    PartitionError,
    create_monthly_projection,
    read_contributor_snapshot,
    read_month,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create or read a derived local monthly projection.")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="create a new projection from one run")
    create.add_argument("--source", required=True, type=Path)
    create.add_argument("--destination", required=True, type=Path)
    create.add_argument("--kind", required=True, choices=("processed", "metrics"))
    month = commands.add_parser("read-month", help="read one UTC month")
    month.add_argument("--projection", required=True, type=Path)
    month.add_argument("--month", required=True, help="UTC month, YYYY-MM")
    month.add_argument("--resource", required=True, choices=("commits", "issues", "pull_requests", "releases", "metrics"))
    snapshot = commands.add_parser("read-snapshot", help="read a contributor snapshot")
    snapshot.add_argument("--projection", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create":
            path = create_monthly_projection(args.source, args.destination, kind=args.kind)
            result = {"status": "success", "projection": str(path)}
        elif args.command == "read-month":
            result = {"status": "success", "records": read_month(args.projection, args.month, args.resource)}
        else:
            result = {"status": "success", "records": read_contributor_snapshot(args.projection)}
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
