"""Cross-platform PyInstaller build script for Prumo (Windows & Linux)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APP_NAME = "prumo"
ENTRY_POINT = ROOT / "main.py"
ASSETS = ROOT / "assets"
THEMES = ROOT / "themes"

DIST = ROOT / "dist"
BUILD = ROOT / "build"

IS_WINDOWS = sys.platform == "win32"

EXCLUDED_MODULES = [
    "tkinter",
    "unittest",
    "pydoc",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
    "PySide6.QtSql",
    "PySide6.QtNetwork",
    "PySide6.QtCharts",
    "PySide6.QtDesigner",
]


def clean() -> None:
    """Remove previous build artifacts."""
    for path in (DIST, BUILD):
        if path.exists():
            shutil.rmtree(path)


def build() -> None:
    """Build an optimized standalone executable for the current OS (Windows or Linux)."""
    sep = os.pathsep  # ';' on Windows, ':' on Linux

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--optimize", "2",
        "--name", APP_NAME,
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
    ]

    if not IS_WINDOWS:
        command.append("--strip")

    for mod in EXCLUDED_MODULES:
        command.extend(["--exclude-module", mod])

    if ASSETS.is_dir():
        command.extend(["--add-data", f"{ASSETS}{sep}assets"])

    icon = (ASSETS / "prumo-icon.ico") if IS_WINDOWS else (ASSETS / "prumo-icon.png")
    if icon.is_file():
        command.extend(["--icon", str(icon)])

    command.append(str(ENTRY_POINT))

    print(f"Building {APP_NAME} for {platform.system()} ({platform.machine()})...")
    subprocess.run(command, check=True)

    # Copy themes/ next to the executable so users can edit or add JSON themes without rebuilding
    if THEMES.is_dir():
        shutil.copytree(THEMES, DIST / "themes", dirs_exist_ok=True)

    output_name = f"{APP_NAME}.exe" if IS_WINDOWS else APP_NAME
    print("\nBuild completed!")
    print(f"Executable: {DIST / output_name}")
    print(f"Themes:     {DIST / 'themes'}")


if __name__ == "__main__":
    clean()
    build()
