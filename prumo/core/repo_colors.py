"""Repository detection and stable per-repository tab color assignment."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

# Directories that are never descended into while looking for repositories.
SKIP_SCAN_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    "target",
    ".idea",
    ".vscode",
    ".mypy_cache",
    ".pytest_cache",
    ".tox",
}

MAX_SCAN_DEPTH = 8
MAX_REPOSITORIES = 64

# Distinguishable colors that remain readable on both dark and light themes.
REPO_TAB_PALETTE = (
    "#e06c75",
    "#61afef",
    "#98c379",
    "#e5c07b",
    "#c678dd",
    "#56b6c2",
    "#d19a66",
    "#be5046",
    "#7f9f7f",
    "#4fc1ff",
    "#f0a35e",
    "#b57edc",
    "#5fb3b3",
    "#ec5f67",
    "#82aaff",
    "#c3e88d",
)


def find_repositories(root: Path) -> list[Path]:
    """Return repository roots found at or below ``root``.

    A directory is considered a repository when it contains a ``.git`` entry
    (either a directory for normal clones or a file for worktrees/submodules).
    The walk stops descending as soon as a repository root is found so large
    working trees are not scanned needlessly. The project root itself is
    returned immediately when it is a repository.
    """
    resolved_root = root.resolve()
    if not resolved_root.is_dir():
        return []

    repositories: list[Path] = []
    try:
        for dirpath, dirnames, _filenames in os.walk(
            resolved_root, topdown=True, followlinks=False
        ):
            current = Path(dirpath)
            try:
                depth = len(current.relative_to(resolved_root).parts)
            except ValueError:
                continue

            dirnames[:] = sorted(
                name for name in dirnames if name not in SKIP_SCAN_DIRS
            )

            if (current / ".git").exists():
                repositories.append(current.resolve())
                if current == resolved_root or len(repositories) >= MAX_REPOSITORIES:
                    return repositories
                # Do not scan inside a detected repository.
                dirnames[:] = []
                continue

            if depth >= MAX_SCAN_DEPTH:
                dirnames[:] = []
    except OSError:
        pass

    return repositories


class RepoColorResolver:
    """Maps file paths to repository roots and assigns each repository a color."""

    def __init__(self) -> None:
        self._repositories: list[Path] = []
        self._repo_colors: dict[Path, str] = {}

    @property
    def repositories(self) -> list[Path]:
        return list(self._repositories)

    def scan(self, root: Optional[Path]) -> None:
        """Discover repositories under ``root`` and assign colors by sorted order."""
        self._repositories = []
        self._repo_colors.clear()
        if root is None:
            return

        repositories = find_repositories(root)
        self._repositories = repositories
        for index, repository in enumerate(repositories):
            self._repo_colors[repository] = REPO_TAB_PALETTE[
                index % len(REPO_TAB_PALETTE)
            ]

    def repo_for(self, path: Optional[Path]) -> Optional[Path]:
        """Return the nearest repository root containing ``path``, if any."""
        if path is None:
            return None

        resolved = path.resolve()
        current = resolved if resolved.is_dir() else resolved.parent
        for candidate in (current, *current.parents):
            if candidate in self._repo_colors:
                return candidate
            if (candidate / ".git").exists():
                return candidate.resolve()
        return None

    def color_for(self, path: Optional[Path]) -> Optional[str]:
        """Return the color assigned to the repository containing ``path``."""
        repository = self.repo_for(path)
        if repository is None:
            return None

        color = self._repo_colors.get(repository)
        if color is None:
            color = REPO_TAB_PALETTE[len(self._repo_colors) % len(REPO_TAB_PALETTE)]
            self._repo_colors[repository] = color
        return color
