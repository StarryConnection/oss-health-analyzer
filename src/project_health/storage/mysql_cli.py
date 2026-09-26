"""Initialize the optional local MySQL schema and explicitly import snapshots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_health.storage import mysql_store
from project_health.storage.importer import import_sources


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the optional MySQL query backend.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="create or verify the versioned MySQL schema")
    import_parser = commands.add_parser("import", help="import API-visible local snapshots")
    import_parser.add_argument("--curated-root", type=Path, required=True)
    import_parser.add_argument("--reports-root", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            version = mysql_store.initialize_schema()
            print(json.dumps({"status": "success", "schema_version": version}))
            return 0
        result = import_sources(args.curated_root, args.reports_root)
    except mysql_store.MySQLStoreError as exc:
        # Store errors are intentionally generic; never print driver diagnostics or credentials.
        print(json.dumps({"status": "failed", "error": str(exc)}))
        return 1
    except (OSError, ValueError):
        print(json.dumps({"status": "failed", "error": "source data is invalid or unreadable"}))
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return int(any(counts["failed"] for key, counts in result.items() if key != "failures"))


if __name__ == "__main__":
    raise SystemExit(main())
