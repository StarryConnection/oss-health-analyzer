from __future__ import annotations

import ast
from pathlib import Path
import re
import shutil

import pytest


ROOT = Path(__file__).resolve().parents[1]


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
