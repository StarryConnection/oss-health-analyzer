"""Local content fingerprints for reproducible exports (no data copies)."""

import hashlib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import subprocess

from .thesis_export import ThesisExportError


def fingerprints(paths: dict[str, Path]) -> list[dict]:
    result = []
    for role, path in sorted(paths.items()):
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ThesisExportError('unable to fingerprint a source input') from exc
        result.append({'role': role, 'size_bytes': len(data),
                       'sha256': hashlib.sha256(data).hexdigest()})
    return result


def runtime_context() -> dict:
    root = Path(__file__).resolve().parents[3]
    revision, dirty = None, None
    try:
        revision = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=root, capture_output=True,
            text=True, check=True, timeout=5,
        ).stdout.strip()
        dirty = bool(subprocess.run(
            ['git', 'status', '--porcelain', '--untracked-files=no'], cwd=root,
            capture_output=True, text=True, check=True, timeout=5,
        ).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        revision = None
    sources = {f'code/{name}': Path(__file__).with_name(name) for name in
               ('longitudinal_export.py', 'thesis_export.py', 'longitudinal.py', 'provenance.py')}
    config = root / 'config/health_models.json'
    return {
        'python_version': platform.python_version(),
        'python_implementation': platform.python_implementation(),
        'platform': platform.platform(aliased=True),
        'git_commit': revision, 'tracked_worktree_dirty': dirty,
        'dependencies': {
            name: _distribution_version(name)
            for name in (
                'fastapi', 'uvicorn', 'httpx', 'pytest', 'python-dotenv', 'pyspark'
            )
        },
        'code_files': fingerprints(sources),
        'export_time_reference_config': fingerprints({'health-model-config': config}) if config.is_file() else [],
        'scoring_parameter_authority': 'embedded model parameters in hashed health inputs',
    }


def _distribution_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None
