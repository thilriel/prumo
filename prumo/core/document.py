"""Document model encapsulating metadata for an open buffer."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from prumo.core.project_config import EffectiveFileConfig

FILENAME_LANGUAGES: dict[str, str] = {
    ".editorconfig": "EditorConfig",
    ".gitattributes": "Git",
    ".gitignore": "Git",
    ".gitmodules": "Git",
    ".env": "Shell",
    "makefile": "Makefile",
    "dockerfile": "Dockerfile",
}

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "Python",
    ".pyw": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".html": "HTML",
    ".htm": "HTML",
    ".xml": "XML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".md": "Markdown",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".ini": "INI",
    ".cfg": "INI",
    ".sh": "Shell",
    ".bash": "Shell",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".hxx": "C++",
    ".d": "D",
    ".di": "D",
    ".cs": "C#",
    ".java": "Java",
    ".lua": "Lua",
    ".rs": "Rust",
    ".go": "Go",
    ".sql": "SQL",
    ".txt": "Plain Text",
}


def detect_language(path: Optional[Path]) -> str:
    """Return a human-readable language label for a given file path."""
    if path is None:
        return "Plain Text"
    name_lower = path.name.lower()
    if name_lower in FILENAME_LANGUAGES:
        return FILENAME_LANGUAGES[name_lower]
    return EXTENSION_LANGUAGES.get(path.suffix.lower(), "Plain Text")


@dataclass
class Document:
    """Metadata for a single open editor document."""

    path: Optional[Path] = None
    is_modified: bool = False
    indent_style: str = "space"  # "space" or "tab"
    tab_size: int = 4
    encoding: str = "UTF-8"
    line_ending: str = "LF"      # "LF", "CRLF", "CR"
    trim_trailing_whitespace: bool = False
    insert_final_newline: bool = False
    disk_signature: Optional[tuple[int, int, int]] = None  # (mtime_ns, size, ino)

    @property
    def title(self) -> str:
        name = self.path.name if self.path else "untitled"
        return f"●  {name}" if self.is_modified else name

    @property
    def language(self) -> str:
        return detect_language(self.path)

    @property
    def indent_label(self) -> str:
        if self.indent_style == "tab":
            return f"Tab Size: {self.tab_size}"
        return f"Spaces: {self.tab_size}"

    def apply_effective_config(
        self,
        cfg: EffectiveFileConfig,
        override_eol_and_encoding: bool = False,
    ) -> None:
        if cfg.indent_style is not None:
            self.indent_style = cfg.indent_style
        if cfg.indent_size is not None:
            self.tab_size = cfg.indent_size
        self.trim_trailing_whitespace = cfg.trim_trailing_whitespace
        self.insert_final_newline = cfg.insert_final_newline

        if cfg.end_of_line is not None and override_eol_and_encoding:
            self.line_ending = cfg.end_of_line
        if cfg.charset is not None and override_eol_and_encoding:
            self.encoding = cfg.charset
