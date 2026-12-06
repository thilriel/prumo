"""Zero-dependency .editorconfig and .gitattributes resolver."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class EffectiveFileConfig:
    """Resolved formatting/encoding rules from .editorconfig and .gitattributes."""

    indent_style: Optional[str] = None          # "space" or "tab"
    indent_size: Optional[int] = None           # e.g. 2, 4, 8
    tab_width: Optional[int] = None
    end_of_line: Optional[str] = None           # "LF", "CRLF", "CR"
    charset: Optional[str] = None               # "UTF-8", "UTF-8 BOM", "Latin-1", "UTF-16 LE", "UTF-16 BE"
    trim_trailing_whitespace: bool = False
    insert_final_newline: bool = False


_CHARSET_MAP: dict[str, str] = {
    "utf-8": "UTF-8",
    "utf-8-bom": "UTF-8 BOM",
    "latin1": "Latin-1",
    "utf-16be": "UTF-16 BE",
    "utf-16le": "UTF-16 LE",
}

_EOL_MAP: dict[str, str] = {
    "lf": "LF",
    "crlf": "CRLF",
    "cr": "CR",
}


def _expand_braces(pattern: str) -> list[str]:
    """Expand simple single-level {a,b,c} brace patterns used in .editorconfig."""
    match = re.search(r"\{([^{}]+)\}", pattern)
    if not match:
        return [pattern]
    prefix = pattern[: match.start()]
    suffix = pattern[match.end() :]
    results: list[str] = []
    for part in match.group(1).split(","):
        results.extend(_expand_braces(prefix + part + suffix))
    return results


def _matches_editorconfig_glob(section: str, rel_posix: str, filename: str) -> bool:
    for expanded in _expand_braces(section.strip()):
        if "/" in expanded:
            target = rel_posix.lstrip("/")
            pat = expanded.lstrip("/")
            if fnmatch.fnmatchcase(target, pat):
                return True
        else:
            if fnmatch.fnmatchcase(filename, expanded) or fnmatch.fnmatchcase(
                rel_posix, f"*/{expanded}"
            ):
                return True
    return False


def _parse_editorconfig_file(path: Path) -> tuple[bool, list[tuple[str, dict[str, str]]]]:
    is_root = False
    sections: list[tuple[str, dict[str, str]]] = []
    current_section: Optional[str] = None
    current_props: dict[str, str] = {}

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False, []

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            if current_section is not None:
                sections.append((current_section, current_props))
            current_section = line[1:-1]
            current_props = {}
            continue
        if "=" in line:
            key, val = line.split("=", 1)
            key = key.strip().lower()
            val = val.strip().lower()
            if current_section is None:
                if key == "root" and val == "true":
                    is_root = True
            else:
                current_props[key] = val

    if current_section is not None:
        sections.append((current_section, current_props))

    return is_root, sections


def _parse_gitattributes_eol(attr_file: Path, rel_posix: str, filename: str) -> Optional[str]:
    eol: Optional[str] = None
    try:
        lines = attr_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        pattern = parts[0]
        attrs = parts[1:]
        matched = (
            fnmatch.fnmatchcase(rel_posix, pattern.lstrip("/"))
            if "/" in pattern
            else fnmatch.fnmatchcase(filename, pattern)
        )
        if not matched:
            continue
        for attr in attrs:
            lower_attr = attr.lower()
            if lower_attr.startswith("eol="):
                val = lower_attr.split("=", 1)[1]
                if val in _EOL_MAP:
                    eol = _EOL_MAP[val]
    return eol


def resolve_file_config(
    file_path: Optional[Path],
    project_root: Optional[Path] = None,
) -> EffectiveFileConfig:
    """Resolve effective formatting rules from .editorconfig and .gitattributes."""
    cfg = EffectiveFileConfig()
    if file_path is None:
        return cfg

    resolved = file_path.resolve()
    filename = resolved.name

    # Collect ancestor directories from closest to farthest
    dirs: list[Path] = []
    cur = resolved.parent
    stop_dir = project_root.resolve() if project_root else None
    while True:
        dirs.append(cur)
        if stop_dir is not None and cur == stop_dir:
            break
        if cur.parent == cur:
            break
        cur = cur.parent

    # 1. Gather .editorconfig files (stopping at root = true)
    ec_chain: list[tuple[Path, list[tuple[str, dict[str, str]]]]] = []
    for d in dirs:
        ec_file = d / ".editorconfig"
        if ec_file.is_file():
            is_root, sections = _parse_editorconfig_file(ec_file)
            ec_chain.append((d, sections))
            if is_root:
                break

    # Apply .editorconfig from farthest parent -> closest directory
    raw_props: dict[str, str] = {}
    for base_dir, sections in reversed(ec_chain):
        try:
            rel_posix = resolved.relative_to(base_dir).as_posix()
        except ValueError:
            rel_posix = filename
        for section, props in sections:
            if _matches_editorconfig_glob(section, rel_posix, filename):
                raw_props.update(props)

    # 2. Gather .gitattributes (farthest -> closest) for eol hints
    git_eol: Optional[str] = None
    for d in reversed(dirs):
        ga_file = d / ".gitattributes"
        if ga_file.is_file():
            try:
                rel_posix = resolved.relative_to(d).as_posix()
            except ValueError:
                rel_posix = filename
            found_eol = _parse_gitattributes_eol(ga_file, rel_posix, filename)
            if found_eol is not None:
                git_eol = found_eol

    # Map parsed values into EffectiveFileConfig
    if raw_props.get("indent_style") in ("space", "tab"):
        cfg.indent_style = raw_props["indent_style"]

    if "tab_width" in raw_props and raw_props["tab_width"].isdigit():
        cfg.tab_width = max(1, int(raw_props["tab_width"]))

    indent_val = raw_props.get("indent_size")
    if indent_val == "tab" and cfg.tab_width is not None:
        cfg.indent_size = cfg.tab_width
    elif indent_val and indent_val.isdigit():
        cfg.indent_size = max(1, int(indent_val))
    elif cfg.tab_width is not None:
        cfg.indent_size = cfg.tab_width

    if raw_props.get("end_of_line") in _EOL_MAP:
        cfg.end_of_line = _EOL_MAP[raw_props["end_of_line"]]
    elif git_eol is not None:
        cfg.end_of_line = git_eol

    if raw_props.get("charset") in _CHARSET_MAP:
        cfg.charset = _CHARSET_MAP[raw_props["charset"]]

    if raw_props.get("trim_trailing_whitespace") == "true":
        cfg.trim_trailing_whitespace = True

    if raw_props.get("insert_final_newline") == "true":
        cfg.insert_final_newline = True

    return cfg
