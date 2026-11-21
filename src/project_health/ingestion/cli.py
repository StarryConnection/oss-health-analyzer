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
    parser.add_argument("--public-commit-pages", action="store_true", help="enable experimental anonymous public commits page checkpoints")
    parser.add_argument("--pr-merge-history", action="store_true", help="collect public PRs by merge month (additional requests)")
    parser.add_argument("--issue-history", action="store_true", help="collect issue history for public GitHub repositories (additional page requests)")
    parser.add_argument("--page-resume-v2", action="store_true", help="verify and resume pages for all five public GitHub resources")
    parser.add_argument("--resume-commit-run", type=Path, help="explicit prior v4 checkpoint run")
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

    if args.pr_merge_history and args.public_commit_pages:
        parser.error("--pr-merge-history cannot be combined with --public-commit-pages")
    if args.issue_history and args.public_commit_pages:
        parser.error("--issue-history cannot be combined with --public-commit-pages")
    if args.page_resume_v2 and not args.public_commit_pages:
        parser.error("--page-resume-v2 requires --public-commit-pages")
    if args.resume_commit_run is not None and not args.public_commit_pages:
        parser.error("--resume-commit-run requires --public-commit-pages")
    if args.public_commit_pages:
        token = None
        base_url = "https://api.github.com"
    else:
        load_dotenv(Path.cwd() / ".env", override=False)
        token = os.getenv("GITHUB_TOKEN")
        base_url = os.getenv("GITHUB_API_URL", "https://api.github.com")
    if not args.public_commit_pages and (not token or not token.strip()):
        print("Collection failed: GITHUB_TOKEN is not configured", file=sys.stderr)
        return 1

    try:
        client = GitHubClient(
            base_url=base_url,
            token=token,
        )
        collector = RepositoryCollector(client)
        run_dir = (collector.collect(request, public_commit_pages=True, resume_commit_run=args.resume_commit_run, page_resume_v2=args.page_resume_v2)
                   if args.public_commit_pages else collector.collect(request, **({"issue_history": True} if args.issue_history else {}), **({"pr_merge_history": True} if args.pr_merge_history else {})))
    except (GitHubApiError, OSError, ValueError) as exc:
        message = sanitize_error_message(
            str(exc),
            secrets=(token,),
            paths=(str(request.output_dir), str(request.output_dir.resolve()), str(Path.cwd())),
        )
        print(f"Collection failed: {message}", file=sys.stderr)
        return 1

    print(f"Collection completed (partial v2): {run_dir}" if args.page_resume_v2 else f"Collection completed (page provenance verification pending): {run_dir}" if args.public_commit_pages else f"Collection completed: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
