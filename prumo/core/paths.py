"""Resource path helpers compatible with both source runs and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def get_base_dir() -> Path:
    """Return the bundled _MEIPASS directory when frozen, or the project root otherwise."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent


def get_resource_path(*parts: str) -> Path:
    return get_base_dir().joinpath(*parts)


def get_themes_dirs() -> list[Path]:
    """Return the themes/ directory next to the executable (frozen) or project root (dev)."""
    dirs: list[Path] = []
    if getattr(sys, "frozen", False):
        external = Path(sys.executable).resolve().parent / "themes"
        if external.is_dir():
            dirs.append(external)
        bundled = get_resource_path("themes")
        if bundled.is_dir() and bundled.resolve() != external.resolve():
            dirs.append(bundled)
    else:
        dev_dir = get_resource_path("themes")
        if dev_dir.is_dir():
            dirs.append(dev_dir)
    return dirs
