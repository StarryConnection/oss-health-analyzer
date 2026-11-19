"""Explicit commands for the optional three-layer MySQL monthly store."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import sys

from . import mysql_monthly, mysql_monthly_store
from .mysql_store import MySQLStoreError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Store and read local analysis runs by UTC month in MySQL.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="initialize the separate monthly schema")
    import_parser = commands.add_parser("import", help="validate and import all three layers of one local run")
    for layer in ("raw", "processed", "curated"):
        import_parser.add_argument(f"--{layer}-run", type=Path, required=True)
    month = commands.add_parser("read-month", help="read one resource in one UTC month")
    month.add_argument("--layer", required=True, choices=("raw", "processed", "metrics"))
    month.add_argument("--month", required=True)
    group = commands.add_parser("read-group", help="read an unassigned resource or contributor snapshot")
    group.add_argument("--layer", required=True, choices=("raw", "processed"))
    group.add_argument("--group", required=True, choices=("unassigned", "snapshot"))
    reconstruct = commands.add_parser("reconstruct-raw", help="reconstruct a verified raw file as base64")
    for command in (month, group, reconstruct):
        command.add_argument("--repository-key", required=True)
        command.add_argument("--run-id", required=True)
        command.add_argument("--resource", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            result = {"status": "success", "schema_version": mysql_monthly_store.initialize_schema()}
        elif args.command == "import":
            result = mysql_monthly.import_run(args.raw_run, args.processed_run, args.curated_run)
        elif args.command == "read-month":
            result = mysql_monthly.read_month(
                args.repository_key, args.run_id, layer=args.layer, month=args.month, resource=args.resource,
            )
        elif args.command == "read-group":
            result = mysql_monthly.read_group(
                args.repository_key, args.run_id, layer=args.layer, group=args.group, resource=args.resource,
            )
        else:
            content = mysql_monthly.reconstruct_raw(args.repository_key, args.run_id, args.resource)
            result = ({"status": "not_imported"} if content is None else
                      {"status": "success", "bytes_base64": base64.b64encode(content).decode("ascii")})
        payload = json.dumps(result, ensure_ascii=True, allow_nan=False)
    except MySQLStoreError as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}), file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError, OverflowError):
        print(json.dumps({"status": "failed", "error": "monthly inputs or data are invalid or unreadable"}), file=sys.stderr)
        return 1
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
