"""JSON theme loader and registry scanning the 'themes/' directory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from prumo.core.paths import get_resource_path, get_themes_dirs
from .palette import DARK_PALETTE, ThemePalette

DEFAULT_THEMES_DIR = get_resource_path("themes")


class ThemeRegistry:
    """Loads and manages themes from JSON files in the themes directory."""

    def __init__(self, themes_dir: Optional[Path] = None) -> None:
        self._custom_themes_dir = themes_dir
        self._themes_dir = themes_dir or DEFAULT_THEMES_DIR
        self._themes: dict[str, ThemePalette] = {}
        self.reload()

    @property
    def themes_dir(self) -> Path:
        return self._themes_dir

    def reload(self) -> None:
        self._themes.clear()
        dirs = (
            [self._custom_themes_dir]
            if self._custom_themes_dir is not None
            else get_themes_dirs()
        )
        for directory in dirs:
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.json")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    palette = ThemePalette.from_dict(data)
                    self._themes[palette.name] = palette
                except (OSError, ValueError, TypeError):
                    continue

        if not self._themes:
            self._themes[DARK_PALETTE.name] = DARK_PALETTE

    def list_names(self) -> list[str]:
        return sorted(self._themes.keys(), key=str.casefold)

    def get(self, name: str) -> ThemePalette:
        return self._themes.get(name, self.default_theme())

    def default_theme(self) -> ThemePalette:
        if "Potatismos" in self._themes:
            return self._themes["Potatismos"]
        if "Mariana Dark" in self._themes:
            return self._themes["Mariana Dark"]
        first_key = next(iter(self._themes))
        return self._themes[first_key]
