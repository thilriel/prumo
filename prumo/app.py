"""Application bootstrap for Prumo."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from prumo.core.paths import get_resource_path
from prumo.core.settings import AppSettings
from prumo.theme import ThemePalette, ThemeRegistry, build_stylesheet
from prumo.ui.main_window import MainWindow

APP_ICON_PATH = get_resource_path("assets", "prumo-icon.png")


def apply_qt_palette(app: QApplication, p: ThemePalette) -> None:
    qt_palette = QPalette()
    qt_palette.setColor(QPalette.ColorRole.Window, QColor(p.window_bg))
    qt_palette.setColor(QPalette.ColorRole.WindowText, QColor(p.text_primary))
    qt_palette.setColor(QPalette.ColorRole.Base, QColor(p.editor_bg))
    qt_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(p.sidebar_bg))
    qt_palette.setColor(QPalette.ColorRole.Text, QColor(p.text_primary))
    qt_palette.setColor(QPalette.ColorRole.Button, QColor(p.menu_bg))
    qt_palette.setColor(QPalette.ColorRole.ButtonText, QColor(p.text_primary))
    qt_palette.setColor(QPalette.ColorRole.Highlight, QColor(p.editor_selection))
    qt_palette.setColor(QPalette.ColorRole.HighlightedText, QColor(p.text_primary))
    app.setPalette(qt_palette)


def _clean_pyinstaller_env() -> dict[str, str]:
    """Restore pre-PyInstaller environment so a detached child boots cleanly."""
    env = os.environ.copy()
    lp_orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if lp_orig is not None:
        env["LD_LIBRARY_PATH"] = lp_orig
    else:
        env.pop("LD_LIBRARY_PATH", None)

    for key in list(env.keys()):
        if key.startswith("_MEIPASS") or key.startswith("_PYI_"):
            env.pop(key, None)
    return env


def _detach_if_frozen_posix(args: list[str]) -> bool:
    """Release the terminal immediately when running the compiled Linux/macOS binary."""
    if sys.platform == "win32" or not getattr(sys, "frozen", False):
        return False
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    flags = set(args[1:])
    if flags & {"--foreground", "--wait", "-w"}:
        return False

    subprocess.Popen(
        [sys.executable, "--foreground", *args[1:]],
        env=_clean_pyinstaller_env(),
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    return True


def run(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    if _detach_if_frozen_posix(args):
        return 0

    cli_targets = [a for a in args[1:] if a not in ("--foreground", "--wait", "-w")]

    app = QApplication(args)
    app.setApplicationName("Prumo")
    app.setStyle("Fusion")

    app_icon = QIcon(str(APP_ICON_PATH)) if APP_ICON_PATH.is_file() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    settings = AppSettings.load()
    registry = ThemeRegistry()
    initial_palette = registry.get(settings.theme)
    apply_qt_palette(app, initial_palette)
    app.setStyleSheet(build_stylesheet(initial_palette))

    window = MainWindow(
        theme_registry=registry,
        palette=initial_palette,
        settings=settings,
    )
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)

    # Optional CLI arguments:
    # - `prumo .` or `prumo /path/to/dir`: open folder as project
    # - `prumo file.txt`: open existing file OR create a new buffer bound to file.txt
    if cli_targets:
        targets = [Path(arg).expanduser().resolve() for arg in cli_targets]
        first = targets[0]
        if first.is_dir():
            window.open_folder_path(first)
            window.restore_open_files_session()
            for extra in targets[1:]:
                if extra.is_file():
                    window.open_file_path(extra)
                elif extra.parent.is_dir():
                    window.open_new_file_at_path(extra)
        else:
            if first.parent.is_dir():
                window.open_folder_path(first.parent)
            for target in targets:
                if target.is_dir():
                    window.open_folder_path(target)
                elif target.is_file():
                    window.open_file_path(target)
                elif target.parent.is_dir():
                    window.open_new_file_at_path(target)
    else:
        if settings.remember_last_folder and settings.last_folder:
            last_dir = Path(settings.last_folder)
            if last_dir.is_dir():
                window.open_folder_path(last_dir)
        window.restore_open_files_session()

    window.showMaximized()
    return app.exec()
