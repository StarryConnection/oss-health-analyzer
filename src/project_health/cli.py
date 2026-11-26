"""Unified command-line interface for local project analysis."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable

from dotenv import load_dotenv

from . import __version__
from .application import (
    AnalysisPlan,
    AnalysisRequestError,
    AnalysisResult,
    preflight_analysis,
    run_analysis,
    run_existing_batch,
)
from .application.jobs import (
    JOB_STATUSES,
    JobNotFoundError,
    JobRecord,
    JobStateError,
    JobStore,
    JobStoreError,
    RunnerBusyError,
    SerialJobRunner,
)
from .application.curated_import import CuratedImportError, CuratedImportService
from .application.curated_archive_workflow import read_archive_file, write_new_archive
from .application.curated_backup import CuratedBackupError, build_curated_backup
from .application.curated_restore import CuratedRestoreError, CuratedRestoreService
from .ingestion.batch import BatchConfigError, load_batch_config
from .ingestion.sanitization import sanitize_error_message
from .local_app import (
    DEFAULT_APP_HOST,
    DEFAULT_APP_PORT,
    LocalAppError,
    run_local_application,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m project_health",
        description="Collect and analyze GitHub, Gitee and GitLab repositories with local project data.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser(
        "doctor",
        help="check the local source workspace without network access",
    )
    doctor.add_argument("--json", action="store_true", help="print machine-readable JSON")
    doctor.set_defaults(handler=_doctor_command)

    proposal_score = subparsers.add_parser(
        "proposal-score",
        help="score explicitly selected local curated runs without network access",
    )
    proposal_score.add_argument("--config", required=True, type=Path, help="explicit proposal scoring configuration")
    proposal_score.set_defaults(handler=_proposal_score_command)

    proposal_sensitivity = subparsers.add_parser(
        "proposal-sensitivity", help="compare weights on an existing proposal scoring result"
    )
    proposal_sensitivity.add_argument("--input-file", required=True, type=Path, help="proposal batch result JSON")
    proposal_sensitivity.set_defaults(handler=_proposal_sensitivity_command)

    proposal_trend = subparsers.add_parser(
        "proposal-trend", help="evaluate monthly trends on an explicit frozen historical basis"
    )
    proposal_trend.add_argument("--input-file", required=True, type=Path, help="fixed-basis trend input JSON")
    proposal_trend.set_defaults(handler=_proposal_trend_command)

    history_basis = subparsers.add_parser(
        "proposal-history-basis", help="reproduce a historical trend basis from selected local curated months"
    )
    history_basis.add_argument("--config", required=True, type=Path, help="historical runs, months and metric selections JSON")
    history_basis.set_defaults(handler=_proposal_history_basis_command)

    curated_trend = subparsers.add_parser(
        "proposal-curated-trend", help="export a fixed-basis trend from local curated runs as JSON"
    )
    trend_source = curated_trend.add_mutually_exclusive_group(required=True)
    trend_source.add_argument("--run", type=Path, help="absolute path of the curated run")
    trend_source.add_argument("--monthly-sources", type=Path, help="JSON mapping each month to an absolute curated run path")
    curated_trend.add_argument("--config", required=True, type=Path, help="fixed-basis trend configuration JSON")
    curated_trend.add_argument("--history-config", type=Path, help="reproduce the basis from the same historical selection JSON")
    curated_trend.add_argument("--history-sha256", help="expected digest from proposal-history-basis")
    curated_trend.set_defaults(handler=_proposal_curated_trend_command)

    analyze = subparsers.add_parser(
        "analyze",
        help="analyze one platform repository or one existing local batch",
    )
    source = analyze.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo", help="repository namespace/path or a URL on the selected instance")
    source.add_argument("--batch-id", help="existing local collection batch ID")
    analyze.add_argument("--since", help="inclusive UTC start date, YYYY-MM-DD")
    analyze.add_argument("--until", help="inclusive UTC end date, YYYY-MM-DD")
    analyze.add_argument("--per-page", type=int, default=100, help="resource page size, 1 to 100")
    analyze.add_argument("--max-pages", type=int, default=100, help="maximum pages per resource")
    analyze.add_argument("--platform", choices=("github", "gitee", "gitlab"), default="github")
    analyze.add_argument("--instance-id", help="registered platform instance ID")
    analyze.add_argument("--pr-merge-history", action="store_true", help="collect public PRs by merge month")
    analyze.add_argument("--segmented-commits-plan", type=Path, help="JSON plan for anonymous fixed-SHA Commit segments")
    analyze.add_argument("--issue-history", action="store_true", help="collect issue history for public GitHub repositories (additional page requests)")
    analyze.add_argument(
        "--dry-run",
        action="store_true",
        help="validate an online repository request without credentials, network, or writes",
    )
    analyze.add_argument(
        "--enqueue",
        action="store_true",
        help="save a validated online request as a queued local job without running it",
    )
    analyze.add_argument("--json", action="store_true", help="print machine-readable JSON")
    analyze.set_defaults(handler=_analyze_command)

    batch = subparsers.add_parser(
        "batch",
        help="analyze repositories from an existing batch configuration",
    )
    batch.add_argument("--config", required=True, type=Path, help="batch JSON configuration")
    batch.add_argument("--pr-merge-history", action="store_true", help="collect public PRs by merge month")
    batch.add_argument("--issue-history", action="store_true", help="collect issue history for public GitHub repositories")
    batch.add_argument(
        "--dry-run",
        action="store_true",
        help="validate configuration without credentials, network, or writes",
    )
    batch.add_argument(
        "--enqueue",
        action="store_true",
        help="save the validated batch as a queued local job without running it",
    )
    batch.add_argument("--json", action="store_true", help="print machine-readable JSON")
    batch.set_defaults(handler=_batch_command)

    jobs = subparsers.add_parser("jobs", help="inspect and operate persistent local jobs")
    job_commands = jobs.add_subparsers(dest="jobs_command", required=True)

    jobs_list = job_commands.add_parser("list", help="list local jobs")
    jobs_list.add_argument("--status", choices=sorted(JOB_STATUSES), help="filter by status")
    jobs_list.add_argument("--json", action="store_true", help="print machine-readable JSON")
    jobs_list.set_defaults(handler=_jobs_list_command)

    jobs_show = job_commands.add_parser("show", help="show one local job")
    jobs_show.add_argument("job_id")
    jobs_show.add_argument("--json", action="store_true", help="print machine-readable JSON")
    jobs_show.set_defaults(handler=_jobs_show_command)

    jobs_run = job_commands.add_parser(
        "run-next",
        help="explicitly run the oldest queued job in the foreground",
    )
    jobs_run.add_argument("--json", action="store_true", help="print machine-readable JSON")
    jobs_run.set_defaults(handler=_jobs_run_next_command)

    jobs_cancel = job_commands.add_parser("cancel", help="request safe cancellation")
    jobs_cancel.add_argument("job_id")
    jobs_cancel.add_argument("--json", action="store_true", help="print machine-readable JSON")
    jobs_cancel.set_defaults(handler=_jobs_cancel_command)

    retry = subparsers.add_parser(
        "retry",
        help="create a new queued job for failed repositories",
    )
    retry.add_argument("job_id")
    retry.add_argument("--reuse-complete-resources", action="store_true",
                       help="reuse validated complete snapshots from this failed job; recheck current access")
    retry.add_argument("--json", action="store_true", help="print machine-readable JSON")
    retry.set_defaults(handler=_retry_command)

    curated_import = subparsers.add_parser(
        "curated-import",
        help="preview or import validated curated run files into an explicit workspace",
    )
    curated_import.add_argument(
        "--source", required=True, type=Path, help="selected curated source directory"
    )
    curated_import.add_argument(
        "--project-root",
        required=True,
        type=Path,
        help="target workspace root; required so the command does not infer a data root",
    )
    curated_import.add_argument(
        "--confirm",
        action="store_true",
        help="commit the batch after the full preview passes validation",
    )
    curated_import.add_argument("--json", action="store_true", help="print machine-readable JSON")
    curated_import.set_defaults(handler=_curated_import_command)

    backup = subparsers.add_parser("backup", help="create, preview or restore bounded curated ZIP archives offline")
    backup_actions = backup.add_subparsers(dest="backup_action", required=True)
    for action in ("create", "preview", "restore"):
        command = backup_actions.add_parser(action)
        command.add_argument("--project-root", required=True, type=Path, help="explicit source or target workspace")
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
        if action == "create":
            command.add_argument("--selection-file", required=True, type=Path, help="JSON object containing a selections list")
            command.add_argument("--output", required=True, type=Path, help="new .zip target; existing files are never replaced")
        else:
            command.add_argument("--archive", required=True, type=Path, help="explicitly selected .zip source")
            if action == "restore":
                command.add_argument("--expected-sha256", required=True, help="archive SHA-256 from the reviewed preview")
        command.set_defaults(handler=_backup_command)

    app = subparsers.add_parser("app", help="run the local project health web application")
    app.add_argument(
        "--host",
        type=_parse_app_host,
        default=_parse_app_host(DEFAULT_APP_HOST),
        metavar="HOST",
        help="loopback address (only 127.0.0.1 is allowed)",
    )
    app.add_argument(
        "--port",
        type=_parse_app_port,
        default=_parse_app_port(str(DEFAULT_APP_PORT)),
        metavar="PORT",
        help="local application port (1024 to 65535)",
    )
    app.add_argument(
        "--no-open",
        dest="open_browser",
        action="store_false",
        help="do not open the default browser",
    )
    app.add_argument("--frontend-dist", type=Path, help="explicit compatible frontend build directory; preserves the old default build")
    app.set_defaults(handler=_app_command, open_browser=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = args.handler
    return handler(args)


def _proposal_score_command(args: argparse.Namespace) -> int:
    # The standalone handler requires an explicit policy and never loads .env.
    from .analytics.proposal_curated_cli import main as proposal_main

    return proposal_main(["--config", str(args.config)])


def _proposal_sensitivity_command(args: argparse.Namespace) -> int:
    from .analytics.proposal_sensitivity import main as sensitivity_main

    return sensitivity_main(["--input-file", str(args.input_file)])


def _proposal_trend_command(args: argparse.Namespace) -> int:
    from .analytics.proposal_fixed_trend import main as trend_main

    return trend_main(["--input-file", str(args.input_file)])


def _proposal_history_basis_command(args: argparse.Namespace) -> int:
    from .analytics.proposal_history_basis import export_history_basis

    return export_history_basis(args.config)


def _proposal_curated_trend_command(args: argparse.Namespace) -> int:
    if args.history_config is not None or args.history_sha256 is not None:
        if args.history_config is None or args.history_sha256 is None:
            return _input_error("--history-config and --history-sha256 must be supplied together")
    if args.monthly_sources is not None:
        from .analytics.proposal_monthly_sources_cli import export_monthly_trend

        return export_monthly_trend(args.monthly_sources, args.config, args.history_config, args.history_sha256)
    if args.history_config is not None:
        from .analytics.proposal_history_basis import export_trend_with_history

        return export_trend_with_history(args.run, args.config, args.history_config, args.history_sha256)
    from .analytics.proposal_curated_trend import export_curated_trend

    return export_curated_trend(args.run, args.config)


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
        if args.segmented_commits_plan is not None:
            return _input_error("--batch-id cannot be combined with --segmented-commits-plan")
        if args.since or args.until or args.dry_run or args.enqueue or args.platform != "github" or args.instance_id or args.issue_history or args.pr_merge_history:
            return _input_error(
                "--batch-id cannot be combined with --since, --until, --dry-run, or --enqueue"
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
        from .application.platform_registry import PlatformRegistry
        instance = PlatformRegistry(Path.cwd()).get(args.platform, args.instance_id)
        plan = preflight_analysis(
            args.repo,
            args.since,
            args.until,
            per_page=args.per_page,
            max_pages=args.max_pages,
            platform=args.platform, instance_id=instance["instance_id"], instance_url=instance["base_url"], issue_history=args.issue_history, pr_merge_history=args.pr_merge_history,
        )
    except (AnalysisRequestError, ValueError) as exc:
        return _input_error(str(exc))

    if args.dry_run and args.enqueue:
        return _input_error("--dry-run cannot be combined with --enqueue")
    segmented_plan = None
    if args.segmented_commits_plan is not None:
        if (plan.platform != "github" or len(plan.repositories) != 1 or plan.per_page != 100
                or plan.max_pages > 10000 or plan.issue_history or plan.pr_merge_history
                or plan.page_resume_v2 or plan.reuse_source_job_id is not None
                or plan.resume_source_job_id is not None):
            return _input_error("segmented collection requires one public GitHub repository and cannot be combined with other modes")
        try:
            from .application.github_segmented_batch import segmented_plan_id
            from .ingestion.collector import CollectionRequest
            from .ingestion.github_segmented_run import load_segmented_plan
            request = CollectionRequest(repo=plan.repositories[0], since=plan.since, until=plan.until,
                                        per_page=plan.per_page, max_pages=plan.max_pages)
            segmented_plan = load_segmented_plan(args.segmented_commits_plan, request)
            plan = preflight_analysis(plan.repositories, args.since, args.until, per_page=plan.per_page,
                                      max_pages=plan.max_pages, platform=plan.platform, instance_id=plan.instance_id,
                                      instance_url=plan.instance_url, segmented_plan_id=segmented_plan_id(segmented_plan))
        except (OSError, ValueError, TypeError, OverflowError):
            return _input_error("segmented Commit plan could not be validated")

    if args.dry_run:
        _print_payload(
            {"status": "ready", "network_checked": False, "plan": plan.to_dict()},
            as_json=args.json,
        )
        return 0
    if args.enqueue:
        return _enqueue_plan(plan, as_json=args.json, segmented_plan=segmented_plan)

    if segmented_plan is None:
        load_dotenv(Path.cwd() / ".env", override=False)
    try:
        result = (run_analysis(plan, segmented_plan=segmented_plan) if segmented_plan is not None
                  else run_analysis(plan))
    except (OSError, RuntimeError, ValueError) as exc:
        if segmented_plan is not None:
            return _runtime_error(RuntimeError("segmented Commit collection or processing failed"))
        return _runtime_error(exc)
    return _finish_result(result, as_json=args.json)


def _batch_command(args: argparse.Namespace) -> int:
    try:
        plan = _load_batch_plan(args.config)
        if args.issue_history or args.pr_merge_history:
            plan = preflight_analysis(list(plan.repositories), plan.since.isoformat(), plan.until.isoformat(),
                                      per_page=plan.per_page, max_pages=plan.max_pages, platform=plan.platform,
                                      instance_id=plan.instance_id, instance_url=plan.instance_url, issue_history=args.issue_history, pr_merge_history=args.pr_merge_history)
    except AnalysisRequestError as exc:
        return _input_error(str(exc))
    except (BatchConfigError, ValueError) as exc:
        return _input_error(_safe_error_message(str(exc)))

    if args.dry_run and args.enqueue:
        return _input_error("--dry-run cannot be combined with --enqueue")
    if args.dry_run:
        _print_payload(
            {"status": "ready", "network_checked": False, "plan": plan.to_dict()},
            as_json=args.json,
        )
        return 0
    if args.enqueue:
        return _enqueue_plan(plan, as_json=args.json)

    load_dotenv(Path.cwd() / ".env", override=False)
    try:
        result = run_analysis(plan)
    except (OSError, RuntimeError, ValueError) as exc:
        return _runtime_error(exc)
    return _finish_result(result, as_json=args.json)


def _load_batch_plan(config_file: Path) -> AnalysisPlan:
    from .application.curated_import import _parse_object
    from .application.platform_registry import PlatformRegistry
    try:
        payload = _parse_object(config_file.read_bytes(), "batch config")
    except (OSError, UnicodeError, ValueError) as exc:
        raise BatchConfigError(f"unable to read batch configuration: {config_file}") from exc
    if payload.get("schema_version") == 2:
        if set(payload) != {"schema_version", "platform", "instance_id", "instance_url", "since", "until", "per_page", "max_pages", "repositories"}:
            raise BatchConfigError("v2 batch fields are invalid; credentials are not accepted")
        plan = preflight_analysis(payload["repositories"], payload["since"], payload["until"],
                                  per_page=payload["per_page"], max_pages=payload["max_pages"],
                                  platform=payload["platform"], instance_id=payload["instance_id"], instance_url=payload["instance_url"])
        PlatformRegistry(Path.cwd()).check_plan(plan)
        return plan
    if set(payload) & {"platform", "instance_id", "instance_url"}:
        raise BatchConfigError("platform batches require schema_version 2")
    config = load_batch_config(config_file)
    return preflight_analysis(list(config.repositories), config.since.isoformat(), config.until.isoformat(),
                              per_page=config.per_page, max_pages=config.max_pages)


def _jobs_list_command(args: argparse.Namespace) -> int:
    try:
        records = JobStore().list(status=args.status)
    except JobStoreError as exc:
        return _runtime_error(exc)
    payload = {"count": len(records), "jobs": [record.to_dict() for record in records]}
    if args.json:
        _print_payload(payload, as_json=True)
    elif records:
        for record in records:
            _print_job(record)
    else:
        print("No local jobs.")
    return 0


def _jobs_show_command(args: argparse.Namespace) -> int:
    try:
        record = JobStore().get(args.job_id)
    except (JobNotFoundError, JobStateError) as exc:
        return _input_error(str(exc))
    except JobStoreError as exc:
        return _runtime_error(exc)
    _print_job_record(record, as_json=args.json)
    return 0


def _jobs_run_next_command(args: argparse.Namespace) -> int:
    def execute(
        record: JobRecord,
        cancel_check: Callable[[], bool],
        stage_callback: Callable[[str], None],
    ) -> AnalysisResult:
        if record.plan.segmented_plan_id is not None:
            return runner._execute_analysis(record, cancel_check, stage_callback)
        load_dotenv(Path.cwd() / ".env", override=False)
        from .application.platform_registry import PlatformRegistry
        PlatformRegistry(Path.cwd()).check_plan(record.plan)
        from .application.jobs import resolve_retry_source_runs
        from .application.analysis import AnalysisPaths
        return run_analysis(
            record.plan,
            cancel_check=cancel_check,
            stage_callback=stage_callback,
            **({"reuse_source_runs": resolve_retry_source_runs(JobStore(), record.plan, AnalysisPaths().raw_root)}
               if record.plan.reuse_source_job_id is not None else {}),
        )

    try:
        store = JobStore()
        runner = SerialJobRunner(store, executor=execute)
        record = runner.run_next()
    except RunnerBusyError as exc:
        return _runtime_error(exc)
    except JobStoreError as exc:
        return _runtime_error(exc)
    if record is None:
        if args.json:
            _print_payload({"status": "idle", "job": None}, as_json=True)
        else:
            print("No queued jobs.")
        return 0
    _print_job_record(record, as_json=args.json)
    return 0 if record.status == "success" else 1


def _jobs_cancel_command(args: argparse.Namespace) -> int:
    try:
        record = JobStore().request_cancel(args.job_id)
    except (JobNotFoundError, JobStateError) as exc:
        return _input_error(str(exc))
    except JobStoreError as exc:
        return _runtime_error(exc)
    _print_job_record(record, as_json=args.json)
    return 0


def _retry_command(args: argparse.Namespace) -> int:
    try:
        from .application.platform_registry import PlatformRegistry
        store = JobStore()
        PlatformRegistry(Path.cwd()).check_plan(store.get(args.job_id).plan)
        record = store.retry(args.job_id, reuse_complete_resources=args.reuse_complete_resources)
    except (JobNotFoundError, JobStateError, ValueError) as exc:
        return _input_error(str(exc))
    except JobStoreError as exc:
        return _runtime_error(exc)
    _print_job_record(record, as_json=args.json)
    return 0


def _archive_selections(path: Path) -> list[dict[str, Any]]:
    from .application.curated_import import _parse_object
    try:
        with path.open("rb") as source:
            payload = source.read(1024 * 1024 + 1)
        if len(payload) > 1024 * 1024:
            raise ValueError("selection file exceeds limit")
        document = _parse_object(payload, path.name)
        if set(document) != {"selections"} or not isinstance(document["selections"], list):
            raise ValueError("invalid selections document")
        selections = document["selections"]
        for item in selections:
            if not isinstance(item, dict):
                raise ValueError("invalid run selection")
            fields = {"schema_version", "repo", "source_run_id"}
            if item.get("schema_version") == 2:
                fields.add("repository_identity")
            if set(item) != fields:
                raise ValueError("unknown or missing run selection field")
        return selections
    except (OSError, TypeError, ValueError, CuratedImportError) as exc:
        raise CuratedBackupError("invalid_selection", "运行选择文件无效、超限或不可读取") from exc


def _backup_command(args: argparse.Namespace) -> int:
    service = None
    try:
        if args.backup_action == "create":
            backup = build_curated_backup(args.project_root, _archive_selections(args.selection_file))
            write_new_archive(args.output, backup.archive)
            result = {"status": "saved", "schema_version": 1, "run_count": backup.manifest["run_count"],
                      "file_count": backup.manifest["payload_file_count"], "archive_byte_count": len(backup.archive),
                      "archive_sha256": sha256(backup.archive).hexdigest()}
        else:
            payload = read_archive_file(args.archive)
            digest = sha256(payload).hexdigest()
            if args.backup_action == "restore" and digest != args.expected_sha256:
                raise CuratedRestoreError("archive_changed", "归档摘要与已审阅预览不一致；请重新预览", status_code=409)
            service = CuratedRestoreService(args.project_root, import_service=CuratedImportService(
                args.project_root, query_backend=_cli_import_backend
            ))
            preview = service.preview(payload)
            if args.backup_action == "preview":
                result = {**preview, "archive_sha256": digest}
            elif not preview["can_restore"]:
                result = {"status": "blocked", "preview": preview, "archive_sha256": digest}
            else:
                if sha256(read_archive_file(args.archive)).hexdigest() != digest:
                    raise CuratedRestoreError("archive_changed", "归档在预览后发生变化；请重新预览", status_code=409)
                result = {**service.commit(preview["preview_id"]), "archive_sha256": digest}
        print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
        return 0 if result["status"] in {"saved", "ready", "imported", "unchanged"} else 1
    except (CuratedBackupError, CuratedRestoreError, CuratedImportError) as exc:
        print(json.dumps({"status": "error", "code": exc.code, "message": exc.message}, ensure_ascii=False))
        return 1
    except KeyboardInterrupt:
        print(json.dumps({"status": "cancelled", "message": "已取消归档操作；已完成运行保留，未完成运行未提交"}, ensure_ascii=False))
        return 130
    finally:
        if service is not None:
            service.close()


def _curated_import_command(args: argparse.Namespace) -> int:
    try:
        service = CuratedImportService(
            args.project_root,
            query_backend=_cli_import_backend,
        )
        preview = service.preview(args.source)
        if not args.confirm:
            _print_curated_import_preview(preview, as_json=args.json)
            return 0 if preview["can_import"] else 1
        if not preview["can_import"]:
            _print_curated_import_result(
                {
                    "status": "blocked",
                    "preview": preview,
                },
                as_json=args.json,
            )
            return 1
        result = service.commit(preview["preview_id"])
        _print_curated_import_result(
            {"status": "complete", "preview": preview, "import": result},
            as_json=args.json,
        )
        return 0
    except CuratedImportError as exc:
        _print_curated_import_result(
            {"status": "error", "code": exc.code, "message": exc.message},
            as_json=args.json,
        )
        return 1
    except KeyboardInterrupt:
        _print_curated_import_result(
            {"status": "cancelled", "code": "cancelled", "message": "导入已取消"},
            as_json=args.json,
        )
        return 130


def _print_curated_import_preview(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        _print_payload(payload, as_json=True)
        return
    summary = payload["summary"]
    print(
        f"Curated preview {payload['status']}: {summary['run_count']} runs, "
        f"{summary['copy_count']} to import, {summary['unchanged_count']} unchanged, "
        f"{summary['conflict_count']} conflicts, {summary['invalid_count']} invalid"
    )
    for item in payload["items"]:
        print(
            f"- {item['repo'] or 'unknown'} / {item['source_run_id'] or 'unknown'}: "
            f"{item['state']} ({', '.join(item['models']) or 'no valid model'})"
        )
    for error in payload["errors"]:
        print(f"! {error['code']}: {error['message']}")


def _print_curated_import_result(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        _print_payload(payload, as_json=True)
        return
    status = payload.get("status", "unknown")
    if status == "complete":
        summary = payload["import"]["summary"]
        print(
            f"Curated import complete: {summary['imported_run_count']} imported, "
            f"{summary['unchanged_run_count']} unchanged"
        )
        return
    if status == "blocked":
        _print_curated_import_preview(payload["preview"], as_json=False)
        return
    print(f"Curated import {status}: {payload.get('message', 'request failed')}")


def _cli_import_backend() -> str:
    backend = os.getenv("API_DATA_BACKEND", "files").strip().lower() or "files"
    if backend not in {"files", "mysql"}:
        raise CuratedImportError(
            "workspace_unavailable", "当前数据源配置无效", status_code=503
        )
    return backend


def _app_command(args: argparse.Namespace) -> int:
    try:
        run_local_application(
            host=args.host,
            port=args.port,
            open_browser=args.open_browser,
            project_root=Path.cwd(),
            **({"frontend_dist": args.frontend_dist} if args.frontend_dist is not None else {}),
        )
    except LocalAppError as exc:
        print(exc.safe_message, file=sys.stderr)
        return exc.exit_code
    except (OSError, RuntimeError, ValueError):
        print("Local application failed to start.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Local application stopped by Ctrl+C.", file=sys.stderr)
        return 130
    return 0


def _enqueue_plan(plan: AnalysisPlan, *, as_json: bool, segmented_plan=None) -> int:
    try:
        store = JobStore()
        if segmented_plan is not None:
            from .application.github_segmented_batch import save_segmented_plan
            try:
                saved_id = save_segmented_plan(store.root.parent, segmented_plan)
                if saved_id != plan.segmented_plan_id:
                    raise ValueError("saved plan identity differs")
            except (OSError, ValueError, TypeError, OverflowError):
                return _input_error("segmented Commit plan could not be saved")
        record = store.create(plan)
    except JobStoreError as exc:
        return _runtime_error(exc)
    _print_job_record(record, as_json=as_json)
    return 0


def _finish_result(result: AnalysisResult, *, as_json: bool) -> int:
    _print_payload(result.to_dict(), as_json=as_json)
    return 0 if result.status == "success" else 1


def _print_job_record(record: JobRecord, *, as_json: bool) -> None:
    if as_json:
        _print_payload(record.to_dict(), as_json=True)
    else:
        _print_job(record)


def _print_job(record: JobRecord) -> None:
    print(
        f"Job {record.job_id}: {record.status} "
        f"({len(record.plan.repositories)} repositories, stage {record.current_stage})"
    )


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


def _parse_app_host(value: str) -> str:
    if value != "127.0.0.1":
        raise argparse.ArgumentTypeError("host must be 127.0.0.1")
    return value


def _parse_app_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer from 1024 to 65535") from exc
    if not 1024 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be an integer from 1024 to 65535")
    return port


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
