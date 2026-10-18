from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPOSITORY_ROOT / "scripts" / "verify_local.ps1"


def _powershell_executables() -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for name, command in (
        ("powershell-7", "pwsh.exe"),
        ("windows-powershell-5.1", "powershell.exe"),
    ):
        executable = shutil.which(command)
        if executable is None and name == "windows-powershell-5.1":
            system_root = os.environ.get("SystemRoot", r"C:\Windows")
            candidate = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / command
            if candidate.is_file():
                executable = str(candidate)
        if executable:
            candidate = Path(executable).resolve()
            if all(str(candidate).casefold() != str(item[1]).casefold() for item in found):
                found.append((name, candidate))
    return found


def _ps_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


@pytest.fixture
def validation_scratch():
    build_root = REPOSITORY_ROOT / "build"
    build_root.mkdir(exist_ok=True)
    scratch = build_root / f"vl-test-{uuid.uuid4().hex}"
    scratch.mkdir()
    try:
        yield scratch
    finally:
        resolved = scratch.resolve()
        if (
            resolved.parent == build_root.resolve()
            and resolved.name.startswith("vl-test-")
            and not scratch.is_symlink()
        ):
            shutil.rmtree(resolved)


@pytest.mark.parametrize(
    "engine_name,executable",
    _powershell_executables(),
    ids=lambda value: str(value),
)
def test_script_parses_with_each_installed_powershell(
    engine_name: str, executable: Path
) -> None:
    del engine_name
    path = str(SCRIPT_PATH)
    command = (
        "$tokens=$null; $errors=$null; "
        f"[System.Management.Automation.Language.Parser]::ParseFile({_ps_literal(path)}, "
        "[ref]$tokens, [ref]$errors) | Out-Null; "
        "if ($errors.Count -gt 0) { "
        "$errors | ForEach-Object { [Console]::Error.WriteLine($_.Message) }; exit 1 }; exit 0"
    )
    completed = subprocess.run(
        [str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("stage", ["cli-main-help", "frontend-test"])
@pytest.mark.parametrize("engine_name,executable", _powershell_executables(), ids=lambda value: str(value))
def test_isolated_entry_from_chinese_empty_working_directory(
    validation_scratch: Path, stage: str, engine_name: str, executable: Path,
) -> None:
    del engine_name
    shell = executable
    working_directory = validation_scratch / "中文验收空目录"
    working_directory.mkdir()
    evidence_name = f"local-validation-test-{uuid.uuid4().hex[:12]}"
    environment = os.environ.copy()
    environment["GITHUB_TOKEN"] = "synthetic-verify-local-must-not-leak"
    environment["API_DATA_BACKEND"] = "mysql"
    environment["PROJECT_HEALTH_HOME"] = str(validation_scratch / "should-not-be-used")
    host_npm_config = validation_scratch / "host-global.npmrc"
    host_npm_content = b"script-shell=verify-local-no-such-shell-abc123\n"
    host_npm_config.write_bytes(host_npm_content)
    environment["NPM_CONFIG_GLOBALCONFIG"] = str(host_npm_config)
    environment["NPM_CONFIG_SCRIPT_SHELL"] = "verify-local-no-such-shell-abc123"
    environment["NPM_CONFIG_WORKSPACES"] = "true"

    completed = subprocess.run(
        [
            str(shell),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT_PATH),
            "-Stage",
            stage,
            "-EvidenceName",
            evidence_name,
        ],
        cwd=working_directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )

    evidence_root = REPOSITORY_ROOT / "build" / "acceptance" / evidence_name
    report_path = evidence_root / "validation.json"
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert report_path.is_file()
    assert list(working_directory.iterdir()) == []
    assert "synthetic-verify-local-must-not-leak" not in completed.stdout
    assert "synthetic-verify-local-must-not-leak" not in completed.stderr

    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    assert report["scope"] == "targeted"
    assert report["status"] == "passed"
    assert report["exitCode"] == 0
    assert report["repositoryRoot"] == str(REPOSITORY_ROOT)
    assert report["workingDirectoryInitiallyEmpty"] is True
    assert report["isolation"]["processEnvironmentRestoredInFinally"] is True
    assert report["isolation"]["valuesRecorded"] is False
    assert report["isolation"]["backend"] == "files"
    temporary_root = Path(report["isolation"]["temporaryRoot"])
    assert temporary_root.parent == REPOSITORY_ROOT / "build"
    assert re.fullmatch(r"vl-[0-9a-f]{8}", temporary_root.name)
    assert not temporary_root.exists()
    assert "GITHUB_TOKEN" in report["isolation"]["scrubbedVariableNames"]
    assert "API_DATA_BACKEND" in report["isolation"]["scrubbedVariableNames"]
    for name in ("NPM_CONFIG_GLOBALCONFIG", "NPM_CONFIG_SCRIPT_SHELL", "NPM_CONFIG_WORKSPACES"):
        assert name in report["isolation"]["scrubbedVariableNames"]
    assert "NPM_CONFIG_GLOBALCONFIG" in report["isolation"]["assignedVariableNames"]
    assert host_npm_config.read_bytes() == host_npm_content
    if stage == "frontend-test":
        counts = report["stages"][0]["testCounts"]
        assert counts["tests"] == counts["pass"] > 0
        assert counts["fail"] == 0
    assert all(
        stage["status"] == "passed" and stage["exitCode"] == 0
        for stage in report["stages"]
    )
    assert report["stages"][0]["name"] == stage
    assert "synthetic-verify-local-must-not-leak" not in report_path.read_text(
        encoding="utf-8-sig"
    )


@pytest.mark.parametrize(
    "engine_name,executable",
    _powershell_executables(),
    ids=lambda value: str(value),
)
def test_environment_is_restored_after_cancellation_and_first_failure_stops(
    validation_scratch: Path, engine_name: str, executable: Path
) -> None:
    del engine_name
    helper_path = validation_scratch / "恢复环境-测验.ps1"
    source_literal = _ps_literal(str(SCRIPT_PATH))
    helper = f"""
$ErrorActionPreference = 'Stop'
. {source_literal}
[Environment]::SetEnvironmentVariable('VERIFY_LOCAL_KEEP', 'original-value', 'Process')
$processEnvironment = [Environment]::GetEnvironmentVariables('Process')
if (-not $processEnvironment.Contains('VERIFY_LOCAL_EMPTY') -or $processEnvironment['VERIFY_LOCAL_EMPTY'] -ne '') {{ throw 'empty test value missing' }}
if ($processEnvironment.Contains('VERIFY_LOCAL_UNSET')) {{ throw 'unset test value was unexpectedly present' }}
$cancelCaught = $false
try {{
    Invoke-WithIsolatedEnvironment -Overrides @{{ PYTHONPATH = 'isolated'; API_DATA_BACKEND = 'files' }} -Action {{
        param($context)
        if ($context.environment.ContainsKey('GITHUB_TOKEN')) {{ throw 'credential was not scrubbed from child environment' }}
        if ($context.environment.ContainsKey('AWS_ACCESS_KEY_ID')) {{ throw 'access key was not scrubbed from child environment' }}
        if ($context.environment.ContainsKey('GITLAB_PAT')) {{ throw 'PAT was not scrubbed from child environment' }}
        if ($context.environment.ContainsKey('PAT')) {{ throw 'bare PAT was not scrubbed from child environment' }}
        if (-not $context.environment.ContainsKey('PATH')) {{ throw 'PATH was wrongly scrubbed' }}
        if ($context.environment.Keys | Where-Object {{ $_ -like 'NPM_CONFIG_*' }}) {{ throw 'inherited npm configuration was not scrubbed' }}
        if ($context.environment['PYTHONPATH'] -ne 'isolated') {{ throw 'override missing' }}
        if ($context.environment['API_DATA_BACKEND'] -ne 'files') {{ throw 'backend was not isolated' }}
        if ($context.clearedNames -notcontains 'GITHUB_TOKEN') {{ throw 'scrub list missing token variable name' }}
        if ($context.clearedNames -notcontains 'AWS_ACCESS_KEY_ID') {{ throw 'scrub list missing access-key variable name' }}
        throw [System.OperationCanceledException] 'synthetic cancellation'
    }} | Out-Null
}} catch [System.OperationCanceledException] {{
    $cancelCaught = $true
}}
if (-not $cancelCaught) {{ throw 'cancellation did not propagate' }}
$afterEnvironment = [Environment]::GetEnvironmentVariables('Process')
if ($afterEnvironment['VERIFY_LOCAL_KEEP'] -ne 'original-value') {{ throw 'set value changed' }}
if ($afterEnvironment['GITHUB_TOKEN'] -ne 'synthetic-restoration-sentinel') {{ throw 'parent secret environment changed' }}
if ($afterEnvironment['NPM_CONFIG_SCRIPT_SHELL'] -ne 'synthetic-npm-shell-sentinel') {{ throw 'parent npm configuration changed' }}
if (-not $afterEnvironment.Contains('VERIFY_LOCAL_EMPTY') -or $afterEnvironment['VERIFY_LOCAL_EMPTY'] -ne '') {{ throw 'empty value changed' }}
if ($afterEnvironment.Contains('VERIFY_LOCAL_UNSET')) {{ throw 'unset value changed' }}

$isolatedEnvironment = Invoke-WithIsolatedEnvironment -Overrides @{{ PYTHONPATH = 'isolated'; API_DATA_BACKEND = 'files' }} -Action {{
    param($context)
    return $context.environment
}}
$childCheck = @'
if ([Environment]::GetEnvironmentVariable('GITHUB_TOKEN', 'Process')) {{ exit 41 }}
if ([Environment]::GetEnvironmentVariable('API_DATA_BACKEND', 'Process') -ne 'files') {{ exit 42 }}
if ([Environment]::GetEnvironmentVariable('PYTHONPATH', 'Process') -ne 'isolated') {{ exit 43 }}
if (Get-ChildItem Env: | Where-Object {{ $_.Name -like 'NPM_CONFIG_*' }}) {{ exit 44 }}
exit 0
'@
$childShell = [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
$childResult = Invoke-ValidationCommand -Name 'child-environment' -Executable $childShell -Arguments @('-NoLogo', '-NoProfile', '-NonInteractive', '-Command', $childCheck) -WorkingDirectory (Get-Location).Path -Environment $isolatedEnvironment
if ($childResult.status -ne 'passed' -or $childResult.exitCode -ne 0) {{ throw 'the actual child process did not receive its isolated environment' }}
$runnerPath = Join-Path (Get-Location).Path 'nested-runner.ps1'
Set-Content -LiteralPath $runnerPath -Encoding UTF8 -Value @'
param([string]$Executable, [string]$ArgumentsBase64)
$ErrorActionPreference = 'Continue'
$json = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($ArgumentsBase64))
$arguments = @(ConvertFrom-Json -InputObject $json | ForEach-Object {{ [string]$_ }})
& $Executable @arguments
if ($null -ne $LASTEXITCODE) {{ exit [int]$LASTEXITCODE }}
exit 0
'@
$probePath = Join-Path (Get-Location).Path '目标 命令.ps1'
Set-Content -LiteralPath $probePath -Encoding UTF8 -Value @'
param([string]$Value)
if ($Value -ne 'argument with spaces') {{ exit 47 }}
if (Test-Path Env:GITHUB_TOKEN) {{ exit 48 }}
if ($env:API_DATA_BACKEND -ne 'files') {{ exit 49 }}
exit 29
'@
$wrappedResult = Invoke-ValidationCommand -Name 'wrapped-script' -Executable $probePath -Arguments @('argument with spaces') -WorkingDirectory (Get-Location).Path -Environment $isolatedEnvironment -ShellExecutable $childShell -RunnerScript $runnerPath
if ($wrappedResult.status -ne 'failed' -or $wrappedResult.exitCode -ne 29 -or $wrappedResult.failureKind -ne 'nonzero-exit') {{
    throw 'the nested PowerShell command did not preserve its real exit code or arguments'
}}

$visited = New-Object 'System.Collections.Generic.List[string]'
$plan = Invoke-ValidationPlan -Stages @('first', 'second') -StageRunner {{
    param($stage)
    $visited.Add($stage)
    if ($stage -eq 'first') {{
        return [pscustomobject]@{{ name = $stage; status = 'failed'; exitCode = 23 }}
    }}
    return [pscustomobject]@{{ name = $stage; status = 'passed'; exitCode = 0 }}
}}
if ($plan.exitCode -ne 23 -or $plan.results.Count -ne 1 -or $visited.Count -ne 1 -or $visited[0] -ne 'first') {{
    throw 'the runner did not stop at and preserve the first failure'
}}

$missing = Invoke-ValidationCommand -Name 'missing-tool' -Executable 'verify-local-no-such-executable-abc123' -Arguments @() -WorkingDirectory (Get-Location).Path
if ($missing.status -ne 'tool-missing' -or $missing.exitCode -ne 127) {{ throw 'missing tool was not reported explicitly' }}
    """
    helper_path.write_text(helper, encoding="utf-8-sig")
    helper_environment = os.environ.copy()
    helper_environment.update(
        {
            "VERIFY_LOCAL_KEEP": "original-value",
            "VERIFY_LOCAL_EMPTY": "",
            "GITHUB_TOKEN": "synthetic-restoration-sentinel",
            "AWS_ACCESS_KEY_ID": "synthetic-access-key-sentinel",
            "GITLAB_PAT": "synthetic-pat-sentinel",
            "PAT": "synthetic-bare-pat-sentinel",
            "API_DATA_BACKEND": "mysql",
            "NPM_CONFIG_SCRIPT_SHELL": "synthetic-npm-shell-sentinel",
        }
    )
    helper_environment.pop("VERIFY_LOCAL_UNSET", None)
    completed = subprocess.run(
        [
            str(executable),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(helper_path),
        ],
        cwd=validation_scratch,
        env=helper_environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "synthetic-restoration-sentinel" not in completed.stdout
    assert "synthetic-restoration-sentinel" not in completed.stderr
