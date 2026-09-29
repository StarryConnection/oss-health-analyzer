"""Unified command-line interface for local project analysis."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable

from dotenv import load_dotenv

from . import __version__
from .application import (
    AnalysisRequestError,
    AnalysisResult,
    preflight_analysis,
    run_analysis,
    run_existing_batch,
)
from .ingestion.batch import BatchConfigError, load_batch_config
from .ingestion.sanitization import sanitize_error_message


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m project_health",
        description="Collect and analyze GitHub repository activity with local project data.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser(
        "doctor",
        help="check the local source workspace without network access",
    )
    doctor.add_argument("--json", action="store_true", help="print machine-readable JSON")
    doctor.set_defaults(handler=_doctor_command)

    analyze = subparsers.add_parser(
        "analyze",
        help="analyze one GitHub repository or one existing local batch",
    )
    source = analyze.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo", help="owner/repo or https://github.com/owner/repo")
    source.add_argument("--batch-id", help="existing local collection batch ID")
    analyze.add_argument("--since", help="inclusive UTC start date, YYYY-MM-DD")
    analyze.add_argument("--until", help="inclusive UTC end date, YYYY-MM-DD")
    analyze.add_argument("--per-page", type=int, default=100, help="GitHub page size, 1 to 100")
    analyze.add_argument("--max-pages", type=int, default=100, help="maximum pages per resource")
    analyze.add_argument(
        "--dry-run",
        action="store_true",
        help="validate an online repository request without credentials, network, or writes",
    )
    analyze.add_argument("--json", action="store_true", help="print machine-readable JSON")
    analyze.set_defaults(handler=_analyze_command)

    batch = subparsers.add_parser(
        "batch",
        help="analyze repositories from an existing batch configuration",
    )
    batch.add_argument("--config", required=True, type=Path, help="batch JSON configuration")
    batch.add_argument(
        "--dry-run",
        action="store_true",
        help="validate configuration without credentials, network, or writes",
    )
    batch.add_argument("--json", action="store_true", help="print machine-readable JSON")
    batch.set_defaults(handler=_batch_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = args.handler
    return handler(args)


def _doctor_command(args: argparse.Namespace) -> int:
    root = Path.cwd()
    checks = [
        _check(
            "python",
            sys.version_info >= (3, 10),
            f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        ),
        _check(
            "project_layout",
            all(
                path.exists()
                for path in (
                    root / "requirements.txt",
                    root / "src" / "project_health",
                    root / "frontend" / "package.json",
                )
            ),
            "source workspace files",
        ),
        _check(
            "data_parent_writable",
            _nearest_existing_parent_is_writable(root / "data"),
            "local data parent",
        ),
        {
            "name": "github_token",
            "status": "ok" if _token_configured() else "warning",
            "detail": "configured" if _token_configured() else "not configured",
        },
    ]
    status = "error" if any(item["status"] == "error" for item in checks) else "ok"
    payload = {"status": status, "network_checked": False, "checks": checks}
    _print_payload(payload, as_json=args.json)
    return 0 if status == "ok" else 1


def _analyze_command(args: argparse.Namespace) -> int:
    if args.batch_id is not None:
        if args.since or args.until or args.dry_run:
            return _input_error(
                "--batch-id cannot be combined with --since, --until, or --dry-run"
            )
        try:
            result = run_existing_batch(args.batch_id)
        except AnalysisRequestError as exc:
            return _input_error(str(exc))
        except (OSError, RuntimeError, ValueError) as exc:
            return _runtime_error(exc)
        return _finish_result(result, as_json=args.json)

    if not args.since or not args.until:
        return _input_error("--repo requires both --since and --until")
    try:
        plan = preflight_analysis(
            args.repo,
            args.since,
            args.until,
            per_page=args.per_page,
            max_pages=args.max_pages,
        )
    except AnalysisRequestError as exc:
        return _input_error(str(exc))

    if args.dry_run:
        _print_payload(
            {"status": "ready", "network_checked": False, "plan": plan.to_dict()},
            as_json=args.json,
        )
        return 0

    load_dotenv(Path.cwd() / ".env", override=False)
    try:
        result = run_analysis(plan)
    except (OSError, RuntimeError, ValueError) as exc:
        return _runtime_error(exc)
    return _finish_result(result, as_json=args.json)


def _batch_command(args: argparse.Namespace) -> int:
    try:
        config = load_batch_config(args.config)
        plan = preflight_analysis(
            list(config.repositories),
            config.since.isoformat(),
            config.until.isoformat(),
            per_page=config.per_page,
            max_pages=config.max_pages,
        )
    except AnalysisRequestError as exc:
        return _input_error(str(exc))
    except BatchConfigError as exc:
        return _input_error(_safe_error_message(str(exc)))

    if args.dry_run:
        _print_payload(
            {"status": "ready", "network_checked": False, "plan": plan.to_dict()},
            as_json=args.json,
        )
        return 0

    load_dotenv(Path.cwd() / ".env", override=False)
    try:
        result = run_analysis(plan)
    except (OSError, RuntimeError, ValueError) as exc:
        return _runtime_error(exc)
    return _finish_result(result, as_json=args.json)


def _finish_result(result: AnalysisResult, *, as_json: bool) -> int:
    _print_payload(result.to_dict(), as_json=as_json)
    return 0 if result.status == "success" else 1


def _print_payload(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        return
    status = payload.get("status", "unknown")
    if "checks" in payload:
        for check in payload["checks"]:
            print(f"[{check['status'].upper()}] {check['name']}: {check['detail']}")
        print(f"Doctor completed: {status}")
        return
    if "plan" in payload:
        plan = payload["plan"]
        print(
            "Request valid: "
            f"{plan['repository_count']} repositories, {plan['since']} to {plan['until']}"
        )
        return
    print(
        f"Analysis {status}: {payload['success_count']} succeeded, "
        f"{payload['failure_count']} failed (batch {payload['batch_id']})"
    )
    for item in payload["items"]:
        run_id = item.get("source_run_id") or "no-run"
        print(f"- {item['repo']}: {item['status']} ({run_id})")


def _runtime_error(exc: Exception) -> int:
    message = _safe_error_message(str(exc))
    print(f"Analysis failed: {message}", file=sys.stderr)
    return 1


def _safe_error_message(message: str) -> str:
    root = Path.cwd()
    return sanitize_error_message(
        message,
        secrets=(os.getenv("GITHUB_TOKEN"),),
        paths=(
            str(root),
            str(root.resolve()),
            str(root / "data"),
            str((root / "data").resolve()),
        ),
    )
def _input_error(message: str) -> int:
    print(f"Input error: {message}", file=sys.stderr)
    return 2


def _check(name: str, ok: bool, detail: str) -> dict[str, str]:
    return {"name": name, "status": "ok" if ok else "error", "detail": detail}


def _nearest_existing_parent_is_writable(path: Path) -> bool:
    candidate = path
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate.is_dir() and os.access(candidate, os.W_OK)


def _token_configured() -> bool:
    value = os.getenv("GITHUB_TOKEN")
    return bool(value and value.strip())
