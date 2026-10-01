# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import os


repo_root = Path(SPECPATH).resolve().parent
src_root = repo_root / "src"
entry_point = repo_root / "scripts" / "project_health_desktop_entry.py"
frontend_dist = Path(
    os.environ.get("PROJECT_HEALTH_FRONTEND_DIST", repo_root / "frontend" / "dist")
).resolve()
health_model_config = repo_root / "config" / "health_models.json"
version_info = repo_root / "packaging" / "windows_version_info.txt"

if not (frontend_dist / "index.html").is_file() or not (frontend_dist / "assets").is_dir():
    raise SystemExit("frontend/dist is incomplete; run npm run build in frontend first")

a = Analysis(
    [str(entry_point)],
    pathex=[str(src_root)],
    binaries=[],
    datas=[
        (str(frontend_dist), "frontend/dist"),
        (str(health_model_config), "config"),
    ],
    hiddenimports=[
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "cefpython3",
        "gtk",
        "qtpy",
        "tkinter",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ProjectHealthStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=True,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=str(version_info),
)
