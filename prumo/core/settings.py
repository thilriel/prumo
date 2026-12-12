"""Cross-platform persistent user settings stored as JSON."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


def default_settings_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "prumo" / "settings.json"


@dataclass
class AppSettings:
    """User preferences persisted across sessions."""

    bracket_pair_colorization: bool = True
    remember_last_folder: bool = True
    remember_open_files: bool = True
    git_status_colors: bool = True
    repo_tab_colors: bool = True
    last_folder: Optional[str] = None
    last_open_files: list[str] = field(default_factory=list)
    last_active_file: Optional[str] = None
    editor_font_size: int = 11
    project_panel_width: int = 270
    theme: str = "Potatismos"

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "AppSettings":
        target = path or default_settings_path()
        if not target.is_file():
            return cls()
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return cls()
        if not isinstance(data, dict):
            return cls()

        raw_files = data.get("last_open_files", [])
        open_files = [str(p) for p in raw_files if isinstance(p, str)] if isinstance(raw_files, list) else []

        raw_font_size = data.get("editor_font_size", 11)
        font_size = raw_font_size if isinstance(raw_font_size, int) and 7 <= raw_font_size <= 36 else 11

        raw_panel_w = data.get("project_panel_width", 270)
        panel_w = raw_panel_w if isinstance(raw_panel_w, int) and 180 <= raw_panel_w <= 900 else 270

        return cls(
            bracket_pair_colorization=bool(data.get("bracket_pair_colorization", True)),
            remember_last_folder=bool(data.get("remember_last_folder", True)),
            remember_open_files=bool(data.get("remember_open_files", True)),
            git_status_colors=bool(data.get("git_status_colors", True)),
            repo_tab_colors=bool(data.get("repo_tab_colors", True)),
            last_folder=data.get("last_folder") if isinstance(data.get("last_folder"), str) else None,
            last_open_files=open_files,
            last_active_file=(
                data.get("last_active_file")
                if isinstance(data.get("last_active_file"), str)
                else None
            ),
            editor_font_size=font_size,
            project_panel_width=panel_w,
            theme=str(data.get("theme", "Potatismos")),
        )

    def save(self, path: Optional[Path] = None) -> None:
        target = path or default_settings_path()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError:
            pass
