from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import textwrap

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _build_fixture(tmp_path: Path) -> tuple[Path, Path]:
    repo = tmp_path / "fixture repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "frontend").mkdir()
    (repo / "packaging").mkdir()
    (repo / "src" / "project_health").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "build_desktop.ps1", repo / "scripts")
    (repo / "frontend" / "package-lock.json").write_text("{}\n", encoding="utf-8")
    (repo / "packaging" / "project_health_desktop.spec").write_text("# fixture\n", encoding="utf-8")
    (repo / "src" / "project_health" / "__init__.py").write_text(
        '__version__ = "0.2.0"\n', encoding="utf-8"
    )
    (repo / "tracked.txt").write_text("committed source\n", encoding="utf-8")
    (repo / ".gitignore").write_text("dist/\nbuild/\n", encoding="utf-8")

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            capture_output=True,
            text=True,
        )

    git("init", "-q")
    git("config", "user.name", "Packaging Fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("add", ".")
    git("commit", "-q", "-m", "fixture source")

    driver = tmp_path / "run_build_fixture.ps1"
    driver.write_text(
        textwrap.dedent(
            r"""
            param(
                [Parameter(Mandatory = $true)][string]$BuildScript,
                [Parameter(Mandatory = $true)][string]$OutputDirectory,
                [Parameter(Mandatory = $true)][string]$WorkDirectory
            )

            $ErrorActionPreference = "Stop"

            function Add-Trace([System.Collections.IDictionary]$Entry) {
                $line = $Entry | ConvertTo-Json -Compress -Depth 8
                [System.IO.File]::AppendAllText(
                    $env:DESKTOP_BUILD_TRACE,
                    $line + [Environment]::NewLine,
                    [System.Text.Encoding]::UTF8
                )
            }

            function npm {
                $global:LASTEXITCODE = 0
                $vite = @{}
                foreach ($item in (Get-ChildItem Env: | Where-Object {
                    $_.Name.StartsWith("VITE_", [StringComparison]::OrdinalIgnoreCase)
                })) { $vite[$item.Name] = $item.Value }
                Add-Trace ([ordered]@{
                    tool = "npm"
                    vite = $vite
                    frontend_dist = [Environment]::GetEnvironmentVariable("PROJECT_HEALTH_FRONTEND_DIST", "Process")
                })
                $exitCode = [int]$env:STUB_NPM_EXIT_CODE
                if ($exitCode -ne 0) {
                    $global:LASTEXITCODE = $exitCode
                    Write-Output "stub npm failed"
                    return
                }
                $frontendDist = [string]$args[$args.Length - 1]
                New-Item -ItemType Directory -Path $frontendDist -Force | Out-Null
                Set-Content -LiteralPath (Join-Path $frontendDist "index.html") -Value "<html></html>" -Encoding UTF8
                Write-Output "stub npm succeeded"
            }

            function python {
                $global:LASTEXITCODE = 0
                $distPath = $null
                $workPath = $null
                $vite = @{}
                for ($i = 0; $i -lt $args.Length; $i++) {
                    if ([string]$args[$i] -eq "--distpath") { $distPath = [string]$args[$i + 1] }
                    if ([string]$args[$i] -eq "--workpath") { $workPath = [string]$args[$i + 1] }
                }
                foreach ($item in (Get-ChildItem Env: | Where-Object {
                    $_.Name.StartsWith("VITE_", [StringComparison]::OrdinalIgnoreCase)
                })) { $vite[$item.Name] = $item.Value }
                Add-Trace ([ordered]@{
                    tool = "python"
                    vite = $vite
                    config_dir = [Environment]::GetEnvironmentVariable("PYINSTALLER_CONFIG_DIR", "Process")
                    work_dir = $workPath
                })
                $artifact = Join-Path $distPath "ProjectHealthStudio.exe"
                [System.IO.File]::WriteAllBytes($artifact, [System.Text.Encoding]::UTF8.GetBytes("fixture executable"))

                switch ($env:BUILD_ACTION) {
                    "tracked-change" {
                        Set-Content -LiteralPath (Join-Path $env:FIXTURE_REPO "tracked.txt") -Value "changed during build" -Encoding UTF8
                    }
                    "untracked-change" {
                        Set-Content -LiteralPath (Join-Path $env:FIXTURE_REPO "during-build.txt") -Value "created during build" -Encoding UTF8
                    }
                    "new-commit" {
                        Set-Content -LiteralPath (Join-Path $env:FIXTURE_REPO "tracked.txt") -Value "committed during build" -Encoding UTF8
                        & git -C $env:FIXTURE_REPO add tracked.txt
                        & git -C $env:FIXTURE_REPO commit -q -m "concurrent fixture commit"
                        if ($LASTEXITCODE -ne 0) { throw "fixture commit failed" }
                    }
                }

                $exitCode = [int]$env:STUB_PYINSTALLER_EXIT_CODE
                if ($exitCode -ne 0) {
                    $global:LASTEXITCODE = $exitCode
                    Write-Output "stub PyInstaller failed"
                    return
                }
                Write-Output "stub PyInstaller succeeded"
            }

            $exitCode = 0
            try {
                & $BuildScript -OutputDirectory $OutputDirectory -WorkDirectory $WorkDirectory
            }
            catch {
                [Console]::Error.WriteLine($_.Exception.Message)
                $exitCode = 1
            }
            finally {
                $vite = @{}
                foreach ($item in (Get-ChildItem Env: | Where-Object {
                    $_.Name.StartsWith("VITE_", [StringComparison]::OrdinalIgnoreCase)
                })) { $vite[$item.Name] = $item.Value }
                [ordered]@{
                    exit_code = $exitCode
                    vite = $vite
                    frontend_dist = [Environment]::GetEnvironmentVariable("PROJECT_HEALTH_FRONTEND_DIST", "Process")
                    pyinstaller_config_dir = [Environment]::GetEnvironmentVariable("PYINSTALLER_CONFIG_DIR", "Process")
                } | ConvertTo-Json -Compress -Depth 8 | Set-Content -LiteralPath $env:DESKTOP_BUILD_STATE -Encoding UTF8
            }
            exit $exitCode
            """
        ).lstrip(),
        encoding="utf-8",
    )
    return repo, driver


def _run_build_fixture(
    repo: Path,
    driver: Path,
    tmp_path: Path,
    *,
    shell: str | None = None,
    action: str = "",
    npm_exit_code: int = 0,
    pyinstaller_exit_code: int = 0,
    output_directory: str = "dist/fixture-output",
    work_directory: str = "build/fixture-work",
) -> tuple[subprocess.CompletedProcess[str], dict[str, object], list[dict[str, object]]]:
    shell = shell or os.environ.get("DESKTOP_BUILD_TEST_POWERSHELL", "powershell.exe")
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is unavailable")

    trace_path = tmp_path / "tool-trace.jsonl"
    state_path = tmp_path / "build-state.json"
    env = {
        name: os.environ[name]
        for name in ("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
        if name in os.environ
    }
    env.update(
        {
            "DESKTOP_BUILD_TRACE": str(trace_path),
            "DESKTOP_BUILD_STATE": str(state_path),
            "FIXTURE_REPO": str(repo),
            "BUILD_ACTION": action,
            "STUB_NPM_EXIT_CODE": str(npm_exit_code),
            "STUB_PYINSTALLER_EXIT_CODE": str(pyinstaller_exit_code),
            "VITE_TEST_SENTINEL": "synthetic-vite-sentinel",
            "VITE_API_BASE_URL": "synthetic-api-sentinel",
            "PROJECT_HEALTH_FRONTEND_DIST": "synthetic-frontend-dist-sentinel",
            "PYINSTALLER_CONFIG_DIR": "synthetic-pyinstaller-config-sentinel",
        }
    )
    command = subprocess.run(
        [
            executable,
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(driver),
            str(repo / "scripts" / "build_desktop.ps1"),
            output_directory,
            work_directory,
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    state = json.loads(state_path.read_text(encoding="utf-8-sig"))
    trace = [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8-sig").splitlines()
    ] if trace_path.exists() else []
    return command, state, trace


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
@pytest.mark.parametrize("dirty_path", ["tracked", "untracked"])
def test_build_rejects_dirty_source_before_allocating_output_or_running_tools(
    tmp_path: Path,
    dirty_path: str,
) -> None:
    repo, driver = _build_fixture(tmp_path)
    if dirty_path == "tracked":
        (repo / "tracked.txt").write_text("modified before build\n", encoding="utf-8")
    else:
        (repo / "untracked.txt").write_text("untracked before build\n", encoding="utf-8")

    command, _state, trace = _run_build_fixture(repo, driver, tmp_path)

    output = command.stdout + command.stderr
    assert command.returncode != 0
    assert "requires a clean Git working tree" in output
    assert "Commit your changes or retry from a new clean checkout." in output
    assert trace == []
    assert not (repo / "dist").exists()
    assert not (repo / "build").exists()
    assert not (repo / "dist" / "fixture-output" / "ProjectHealthStudio.build-info.json").exists()


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
def test_clean_build_fixture_writes_identity_and_preserves_environment_sentinels(
    tmp_path: Path,
) -> None:
    repo, driver = _build_fixture(tmp_path)

    command, state, trace = _run_build_fixture(repo, driver, tmp_path)

    assert command.returncode == 0, command.stdout + command.stderr
    artifact = repo / "dist" / "fixture-output" / "ProjectHealthStudio.exe"
    manifest_path = repo / "dist" / "fixture-output" / "ProjectHealthStudio.build-info.json"
    summary_path = repo / "build" / "fixture-work" / "build-summary.json"
    assert artifact.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    source_commit = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    assert manifest["source_commit"] == source_commit
    assert manifest["source_dirty"] is False
    assert manifest["artifact_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert manifest["synthetic_vite_marker_absent"] is True
    assert summary["identity_manifest_written"] is True
    restored_vite = dict(state["vite"])
    assert restored_vite.pop("VITE_PLAN60_SANITIZER_TEST", None) in (None, "")
    assert restored_vite == {
        "VITE_TEST_SENTINEL": "synthetic-vite-sentinel",
        "VITE_API_BASE_URL": "synthetic-api-sentinel",
    }
    assert state["frontend_dist"] == "synthetic-frontend-dist-sentinel"
    assert state["pyinstaller_config_dir"] == "synthetic-pyinstaller-config-sentinel"
    assert [item["tool"] for item in trace] == ["npm", "python"]
    assert all(value == "" for value in trace[0]["vite"].values())
    assert str(trace[0]["frontend_dist"]).endswith("frontend-dist")
    assert all(value == "" for value in trace[1]["vite"].values())
    assert str(trace[1]["config_dir"]).endswith("pyinstaller-config")


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
@pytest.mark.parametrize("action", ["tracked-change", "untracked-change", "new-commit"])
def test_build_rejects_source_changes_or_new_commit_before_writing_identity(
    tmp_path: Path,
    action: str,
) -> None:
    repo, driver = _build_fixture(tmp_path)

    command, _state, trace = _run_build_fixture(repo, driver, tmp_path, action=action)

    output = command.stdout + command.stderr
    assert command.returncode != 0
    assert "Source changed during packaging" in output
    assert [item["tool"] for item in trace] == ["npm", "python"]
    assert (repo / "dist" / "fixture-output" / "ProjectHealthStudio.exe").is_file()
    assert not (repo / "dist" / "fixture-output" / "ProjectHealthStudio.build-info.json").exists()
    summary = json.loads(
        (repo / "build" / "fixture-work" / "build-summary.json").read_text(encoding="utf-8-sig")
    )
    assert summary["failure"] == "Source changed during packaging."
    if action == "new-commit":
        assert subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip() != summary["source_commit"]


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
@pytest.mark.parametrize(
    ("tool", "exit_code"),
    [("npm", 23), ("pyinstaller", 29)],
)
def test_tool_failures_keep_summary_exit_codes_and_restore_environment(
    tmp_path: Path,
    tool: str,
    exit_code: int,
) -> None:
    repo, driver = _build_fixture(tmp_path)
    command, state, trace = _run_build_fixture(
        repo,
        driver,
        tmp_path,
        npm_exit_code=exit_code if tool == "npm" else 0,
        pyinstaller_exit_code=exit_code if tool == "pyinstaller" else 0,
    )

    assert command.returncode != 0
    summary = json.loads(
        (repo / "build" / "fixture-work" / "build-summary.json").read_text(encoding="utf-8-sig")
    )
    assert summary["source_dirty"] is False
    assert summary["identity_manifest_written"] is False
    assert summary["npm_exit_code"] == (exit_code if tool == "npm" else 0)
    assert summary["pyinstaller_exit_code"] == (exit_code if tool == "pyinstaller" else None)
    assert f"exit code {exit_code}" in str(summary["failure"])
    assert not (repo / "dist" / "fixture-output" / "ProjectHealthStudio.build-info.json").exists()
    restored_vite = dict(state["vite"])
    assert restored_vite.pop("VITE_PLAN60_SANITIZER_TEST", None) in (None, "")
    assert restored_vite == {
        "VITE_TEST_SENTINEL": "synthetic-vite-sentinel",
        "VITE_API_BASE_URL": "synthetic-api-sentinel",
    }
    assert state["frontend_dist"] == "synthetic-frontend-dist-sentinel"
    assert state["pyinstaller_config_dir"] == "synthetic-pyinstaller-config-sentinel"
    assert [item["tool"] for item in trace] == (["npm"] if tool == "npm" else ["npm", "python"])


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
def test_existing_output_sentinel_is_preserved_and_tools_do_not_run(
    tmp_path: Path,
) -> None:
    repo, driver = _build_fixture(tmp_path)
    output = repo / "dist" / "fixture-output"
    output.mkdir(parents=True)
    sentinel = output / "keep.txt"
    sentinel.write_bytes(b"existing output sentinel\n")

    command, _state, trace = _run_build_fixture(repo, driver, tmp_path)

    assert command.returncode != 0
    assert "already exists" in command.stdout + command.stderr
    assert sentinel.read_bytes() == b"existing output sentinel\n"
    assert trace == []


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
@pytest.mark.parametrize(
    ("label", "output_directory", "work_directory"),
    [
        ("output", "dist/nested/output", "build/fixture-work"),
        ("work", "dist/fixture-output", "build/nested/work"),
    ],
)
def test_non_direct_child_paths_are_rejected_without_starting_tools(
    tmp_path: Path,
    label: str,
    output_directory: str,
    work_directory: str,
) -> None:
    repo, driver = _build_fixture(tmp_path)

    command, _state, trace = _run_build_fixture(
        repo,
        driver,
        tmp_path,
        output_directory=output_directory,
        work_directory=work_directory,
    )

    assert command.returncode != 0
    assert f"{label.capitalize()} directory must be a new direct child" in command.stdout + command.stderr
    assert trace == []
    assert not (repo / "dist" / "fixture-output").exists()
    assert not (repo / "build" / "fixture-work").exists()


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
def test_existing_work_directory_sentinel_is_preserved_and_tools_do_not_run(
    tmp_path: Path,
) -> None:
    repo, driver = _build_fixture(tmp_path)
    work = repo / "build" / "fixture-work"
    work.mkdir(parents=True)
    sentinel = work / "keep.txt"
    sentinel.write_bytes(b"existing work sentinel\n")

    command, _state, trace = _run_build_fixture(repo, driver, tmp_path)

    assert command.returncode != 0
    assert "Work directory already exists" in command.stdout + command.stderr
    assert sentinel.read_bytes() == b"existing work sentinel\n"
    assert trace == []
    assert not (repo / "dist" / "fixture-output").exists()


@pytest.mark.skipif(os.name != "nt", reason="desktop packaging is Windows-only")
def test_output_parent_junction_is_rejected_before_writing_outside_fixture(
    tmp_path: Path,
) -> None:
    repo, driver = _build_fixture(tmp_path)
    outside = tmp_path / "outside output target"
    outside.mkdir()
    sentinel = outside / "keep.txt"
    sentinel.write_bytes(b"outside output sentinel\n")
    dist_parent = repo / "dist"
    junction = subprocess.run(
        ["cmd.exe", "/c", "mklink", "/J", str(dist_parent), str(outside)],
        capture_output=True,
        text=True,
        encoding="mbcs",
    )
    if junction.returncode != 0:
        pytest.skip(f"Windows could not create an isolated output junction: {junction.stderr}")

    try:
        command, _state, trace = _run_build_fixture(repo, driver, tmp_path)

        assert command.returncode != 0
        assert "link or junction" in command.stdout + command.stderr
        assert trace == []
        assert sentinel.read_bytes() == b"outside output sentinel\n"
        assert not (outside / "fixture-output").exists()
    finally:
        os.rmdir(dist_parent)


def test_windows_version_resource_matches_package_version() -> None:
    module = ast.parse(
        (ROOT / "src" / "project_health" / "__init__.py").read_text(
            encoding="utf-8"
        )
    )
    package_version = next(
        ast.literal_eval(statement.value)
        for statement in module.body
        if isinstance(statement, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__"
            for target in statement.targets
        )
    )
    resource = (ROOT / "packaging" / "windows_version_info.txt").read_text(
        encoding="utf-8"
    )
    expected_parts = tuple(int(part) for part in package_version.split("."))
    expected_parts = (expected_parts + (0, 0, 0, 0))[:4]
    numeric_version = re.search(r"filevers=\(([^)]*)\)", resource)
    string_versions = re.findall(
        r'StringStruct\("(?:FileVersion|ProductVersion)", "([^"]+)"\)',
        resource,
    )

    assert numeric_version is not None
    assert tuple(int(part.strip()) for part in numeric_version.group(1).split(",")) == expected_parts
    assert string_versions == [package_version, package_version]


def test_pyinstaller_spec_executes_with_only_runtime_resources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build_main = pytest.importorskip("PyInstaller.building.build_main")
    from PyInstaller.config import CONF

    project_root = tmp_path / "中文 workspace"
    packaging_dir = project_root / "packaging"
    frontend_dist = project_root / "frontend" / "dist"
    health_config = project_root / "config" / "health_models.json"
    version_info = packaging_dir / "windows_version_info.txt"
    spec_path = packaging_dir / "project_health_desktop.spec"
    frontend_dist.joinpath("assets").mkdir(parents=True)
    health_config.parent.mkdir(parents=True)
    packaging_dir.mkdir(parents=True, exist_ok=True)
    (frontend_dist / "index.html").write_text("<!doctype html>", encoding="utf-8")
    health_config.write_text('{"models": {}}', encoding="utf-8")
    shutil.copy2(ROOT / "packaging" / "project_health_desktop.spec", spec_path)
    shutil.copy2(ROOT / "packaging" / "windows_version_info.txt", version_info)

    captured: dict[str, object] = {}

    class AnalysisResult:
        pure = ("pure",)
        scripts = ("scripts",)
        binaries: tuple[object, ...] = ()
        datas: tuple[object, ...] = ()

    def analysis(scripts: list[str], **kwargs: object) -> AnalysisResult:
        captured["scripts"] = scripts
        captured["analysis"] = kwargs
        return AnalysisResult()

    def pyz(pure: object) -> object:
        captured["pyz_pure"] = pure
        return object()

    def exe(*args: object, **kwargs: object) -> object:
        captured["exe"] = kwargs
        return object()

    previous_conf = CONF.copy()
    monkeypatch.setattr(build_main, "Analysis", analysis)
    monkeypatch.setattr(build_main, "PYZ", pyz)
    monkeypatch.setattr(build_main, "EXE", exe)
    try:
        build_main.build(
            str(spec_path),
            str(tmp_path / "dist"),
            str(tmp_path / "build"),
            clean_build=False,
        )
    finally:
        CONF.clear()
        CONF.update(previous_conf)

    analysis_args = captured["analysis"]
    assert isinstance(analysis_args, dict)
    expected_data = [
        (str(frontend_dist), "frontend/dist"),
        (str(health_config), "config"),
    ]
    assert captured["scripts"] == [str(project_root / "scripts" / "project_health_desktop_entry.py")]
    assert analysis_args["pathex"] == [str(project_root / "src")]
    assert analysis_args["datas"] == expected_data
    assert all(Path(source).exists() for source, _ in analysis_args["datas"])
    assert set(analysis_args["hiddenimports"]) == {
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
    }

    exe_args = captured["exe"]
    assert isinstance(exe_args, dict)
    assert exe_args["console"] is False
    assert exe_args["version"] == str(version_info)
    assert Path(exe_args["version"]).is_file()
