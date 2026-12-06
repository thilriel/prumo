"""Lightweight, cross-platform Git status service for Project panel coloring."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class GitStatusMap:
    """Stores per-path Git status ('ignored', 'modified', 'added') for a repository."""

    file_statuses: dict[Path, str] = field(default_factory=dict)
    dir_statuses: dict[Path, str] = field(default_factory=dict)
    ignored_dirs: set[Path] = field(default_factory=set)

    def status_for(self, path: Path) -> Optional[str]:
        resolved = path.resolve()
        if resolved in self.file_statuses:
            return self.file_statuses[resolved]
        if resolved in self.dir_statuses:
            return self.dir_statuses[resolved]
        if resolved in self.ignored_dirs:
            return "ignored"
        for parent in resolved.parents:
            if parent in self.ignored_dirs:
                return "ignored"
        return None


def _unquote_git_path(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1]
    return s


def query_git_status(project_root: Optional[Path]) -> GitStatusMap:
    """Query git status for project_root; returns an empty map if not a git repo."""
    result = GitStatusMap()
    if project_root is None or not project_root.is_dir():
        return result

    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        top_proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
            **kwargs,
        )
        if top_proc.returncode != 0:
            return result
        repo_root = Path(top_proc.stdout.strip()).resolve()

        proc = subprocess.run(
            ["git", "status", "--porcelain=v1", "-uall", "--ignored=matching"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
            **kwargs,
        )
        if proc.returncode != 0:
            return result
    except (OSError, subprocess.SubprocessError):
        return result

    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        code = line[:2]
        raw_path = line[3:]

        # Handle renames: "R  old -> new"
        if " -> " in raw_path:
            raw_path = raw_path.split(" -> ", 1)[1]

        is_dir_entry = raw_path.endswith("/")
        rel = _unquote_git_path(raw_path.rstrip("/"))
        full_path = (repo_root / rel).resolve()

        if code == "!!":
            if is_dir_entry or full_path.is_dir():
                result.ignored_dirs.add(full_path)
                result.dir_statuses[full_path] = "ignored"
            else:
                result.file_statuses[full_path] = "ignored"
            continue

        if code == "??" or "A" in code:
            status = "added"
        elif any(ch in code for ch in ("M", "R", "C", "T", "U", "D")):
            status = "modified"
        else:
            continue

        result.file_statuses[full_path] = status

        # Propagate modified/added status upward to ancestor directories up to repo_root
        cur = full_path.parent
        while True:
            prev = result.dir_statuses.get(cur)
            # 'modified' takes priority over 'added' on parent folders
            if prev != "modified":
                result.dir_statuses[cur] = status
            if cur == repo_root or cur.parent == cur:
                break
            cur = cur.parent

    return result
