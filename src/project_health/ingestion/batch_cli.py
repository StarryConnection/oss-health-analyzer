"""Command-line entry point for batch GitHub repository collection."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from dotenv import load_dotenv

from .batch import BatchConfigError, load_batch_config, run_batch
from .sanitization import sanitize_error_message


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect multiple GitHub repositories serially into local JSONL files."
    )
    parser.add_argument("--config", required=True, help="path to a batch JSON configuration")
    parser.add_argument(
        "--output-dir",
        default="data/raw",
        help="directory for repository runs and batch manifests (default: data/raw)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate the configuration without loading credentials or making requests",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config_file = Path(args.config)

    try:
        config = load_batch_config(config_file)
    except BatchConfigError as exc:
        parser.error(str(exc))

    if args.dry_run:
        print(f"Batch configuration valid: {len(config.repositories)} repositories")
        for repo in config.repositories:
            print(f"- {repo}")
        return 0

    load_dotenv(Path.cwd() / ".env", override=False)
    try:
        batch_dir = run_batch(config_file, Path(args.output_dir))
    except (BatchConfigError, OSError, ValueError, RuntimeError) as exc:
        message = sanitize_error_message(
            str(exc),
            secrets=(os.getenv("GITHUB_TOKEN"),),
            paths=(str(Path(args.output_dir)), str(Path(args.output_dir).resolve()), str(Path.cwd())),
        )
        print(f"Batch collection failed: {message}", file=sys.stderr)
        return 1

    manifest = json.loads((batch_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] != "success":
        print(
            f"Batch collection completed with failures: {batch_dir} "
            f"({manifest['failure_count']} failed)",
            file=sys.stderr,
        )
        return 1

    print(f"Batch collection completed: {batch_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
