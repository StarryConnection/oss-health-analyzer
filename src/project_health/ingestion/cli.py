"""Command-line entry point for local GitHub data collection."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from dotenv import load_dotenv

from .collector import CollectionRequest, RepositoryCollector
from .github_client import GitHubApiError, GitHubClient
from .sanitization import sanitize_error_message


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect GitHub repository activity into local JSONL files."
    )
    parser.add_argument("--repo", required=True, help="repository in owner/name format")
    parser.add_argument("--since", required=True, help="inclusive UTC start date, YYYY-MM-DD")
    parser.add_argument("--until", required=True, help="inclusive UTC end date, YYYY-MM-DD")
    parser.add_argument(
        "--output-dir",
        default="data/raw",
        help="directory for collection runs (default: data/raw)",
    )
    parser.add_argument(
        "--per-page",
        type=int,
        default=100,
        help="records requested per page, from 1 to 100 (default: 100)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=100,
        help="maximum pages per resource (default: 100)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        request = CollectionRequest.from_strings(
            repo=args.repo,
            since=args.since,
            until=args.until,
            output_dir=args.output_dir,
            per_page=args.per_page,
            max_pages=args.max_pages,
        )
    except ValueError as exc:
        parser.error(str(exc))

    load_dotenv(Path.cwd() / ".env", override=False)
    token = os.getenv("GITHUB_TOKEN")
    if not token or not token.strip():
        print("Collection failed: GITHUB_TOKEN is not configured", file=sys.stderr)
        return 1

    try:
        client = GitHubClient(
            base_url=os.getenv("GITHUB_API_URL", "https://api.github.com"),
            token=token,
        )
        run_dir = RepositoryCollector(client).collect(request)
    except (GitHubApiError, OSError, ValueError) as exc:
        message = sanitize_error_message(
            str(exc),
            secrets=(token,),
            paths=(str(request.output_dir), str(request.output_dir.resolve()), str(Path.cwd())),
        )
        print(f"Collection failed: {message}", file=sys.stderr)
        return 1

    print(f"Collection completed: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
