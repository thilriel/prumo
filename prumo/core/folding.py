"""Language-aware code folding region detection.

A fold region describes a header line and the last line of the block it opens.
The editor uses these regions to hide and reveal block bodies without needing to
know how each language represents blocks.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Optional

from prumo.core.bracket_colors import analyze_brackets

BRACE_LANGUAGES: set[str] = {
    "C",
    "C++",
    "C#",
    "CSS",
    "D",
    "Go",
    "Java",
    "JavaScript",
    "JSON",
    "Rust",
    "SCSS",
    "TypeScript",
}
INDENT_LANGUAGES: set[str] = {"Plain Text", "Python", "YAML"}

_CLASS_KEYWORDS = (
    "class",
    "struct",
    "interface",
    "enum",
    "union",
    "namespace",
    "trait",
    "impl",
    "record",
    "module",
    "object",
)
_CONTROL_KEYWORDS = (
    "if",
    "elif",
    "else",
    "for",
    "while",
    "switch",
    "catch",
    "try",
    "do",
    "match",
    "case",
    "loop",
)
_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_TAG_PATTERN = re.compile(r"<\s*(/?)\s*([A-Za-z][\w:.-]*)([^>]*)>", re.DOTALL)
_BLOCK_COMMENT_PATTERN = re.compile(r"<!--.*?-->", re.DOTALL)


@dataclass(frozen=True)
class FoldRegion:
    """A collapsible block, identified by its header line and last body line."""

    start_line: int
    end_line: int
    kind: str = "block"
    header: str = ""


def compute_fold_regions(
    text: str,
    language: str,
    brace_pairs: Optional[dict[int, int]] = None,
) -> list[FoldRegion]:
    """Return foldable regions for a document in the given language."""
    if not text:
        return []

    if language in BRACE_LANGUAGES:
        regions = _brace_regions(text, language, brace_pairs)
    elif language == "Lua":
        regions = _lua_regions(text)
    elif language in ("HTML", "XML"):
        regions = _markup_regions(text)
    elif language in INDENT_LANGUAGES:
        regions = _indentation_regions(text, language)
    else:
        regions = []

    unique: dict[tuple[int, int, str], FoldRegion] = {}
    for region in regions:
        unique[(region.start_line, region.end_line, region.kind)] = region
    return sorted(unique.values(), key=lambda region: (region.start_line, -region.end_line))


def _brace_regions(
    text: str,
    language: str,
    brace_pairs: Optional[dict[int, int]],
) -> list[FoldRegion]:
    if brace_pairs is None:
        _, brace_pairs, _ = analyze_brackets(text, language)

    lines = text.splitlines()
    line_starts = _line_start_offsets(text)
    regions: list[FoldRegion] = []

    for open_pos, close_pos in brace_pairs.items():
        if open_pos >= close_pos or text[open_pos] != "{":
            continue
        start_line = _line_for_offset(line_starts, open_pos)
        close_line = _line_for_offset(line_starts, close_pos)
        if start_line >= len(lines) or close_line >= len(lines):
            continue

        # Keep the closing brace line visible so a collapsed block shows both
        # its opening and closing braces.
        end_line = close_line - 1
        if end_line <= start_line:
            continue

        header = lines[start_line].strip()
        regions.append(
            FoldRegion(
                start_line=start_line,
                end_line=end_line,
                kind=_classify_header(header, language),
                header=header,
            )
        )
    return regions


def _indentation_regions(text: str, language: str) -> list[FoldRegion]:
    lines = text.splitlines()
    regions: list[FoldRegion] = []
    stack: list[tuple[int, int, str, str]] = []  # (header indent, start line, kind, header)

    for line_number, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue

        indent = _indent_width(line)
        is_comment = stripped.startswith("#")
        if not is_comment:
            while stack and indent <= stack[-1][0]:
                header_indent, start_line, kind, header = stack.pop()
                end_line = _trim_block_end(
                    lines, start_line, line_number - 1, header_indent
                )
                if end_line > start_line:
                    regions.append(FoldRegion(start_line, end_line, kind, header))

        if is_comment:
            continue

        if _opens_indentation_block(stripped, language):
            stack.append(
                (
                    indent,
                    line_number,
                    _classify_header(stripped, language),
                    stripped,
                )
            )

    while stack:
        header_indent, start_line, kind, header = stack.pop()
        end_line = _trim_block_end(lines, start_line, len(lines) - 1, header_indent)
        if end_line > start_line:
            regions.append(FoldRegion(start_line, end_line, kind, header))
    return regions


def _trim_block_end(
    lines: list[str],
    start_line: int,
    candidate_end: int,
    header_indent: int,
) -> int:
    end_line = min(candidate_end, len(lines) - 1)
    while end_line > start_line:
        stripped = lines[end_line].strip()
        if not stripped:
            end_line -= 1
            continue
        if stripped.startswith("#") and _indent_width(lines[end_line]) <= header_indent:
            end_line -= 1
            continue
        break
    return end_line


def _lua_regions(text: str) -> list[FoldRegion]:
    lines = text.splitlines()
    stack: list[tuple[str, int]] = []
    regions: list[FoldRegion] = []

    for word, line_number in _lua_tokens(text):
        if word in ("function", "if", "do", "repeat"):
            stack.append((word, line_number))
        elif word == "end":
            if not stack:
                continue
            _, start_line = stack.pop()
            _append_region(regions, lines, start_line, line_number, "Lua")
        elif word == "until":
            while stack and stack[-1][0] != "repeat":
                stack.pop()
            if stack:
                _, start_line = stack.pop()
                _append_region(regions, lines, start_line, line_number, "Lua")
    return regions


def _lua_tokens(text: str) -> list[tuple[str, int]]:
    """Return Lua words with their line numbers, skipping comments and strings."""
    tokens: list[tuple[str, int]] = []
    line = 0
    i = 0
    length = len(text)
    in_block_comment = False
    in_long_string = False

    while i < length:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < length else ""

        if in_block_comment:
            if text.startswith("]]", i):
                in_block_comment = False
                i += 2
            else:
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if in_long_string:
            if text.startswith("]]", i):
                in_long_string = False
                i += 2
            else:
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if text.startswith("--[[", i):
            in_block_comment = True
            i += 4
            continue
        if text.startswith("--", i):
            newline = text.find("\n", i)
            i = length if newline == -1 else newline
            continue
        if text.startswith("[[", i):
            in_long_string = True
            i += 2
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            while i < length:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                if text[i] == "\n":
                    line += 1
                i += 1
            continue
        if ch.isalpha() or ch == "_":
            start = i
            while i < length and (text[i].isalnum() or text[i] == "_"):
                i += 1
            tokens.append((text[start:i], line))
            continue
        if ch == "\n":
            line += 1
        i += 1

    return tokens


def _markup_regions(text: str) -> list[FoldRegion]:
    cleaned = _BLOCK_COMMENT_PATTERN.sub(
        lambda match: "\n" * match.group(0).count("\n"), text
    )
    lines = text.splitlines()
    line_starts = _line_start_offsets(cleaned)
    stack: list[tuple[str, int]] = []
    regions: list[FoldRegion] = []

    for match in _TAG_PATTERN.finditer(cleaned):
        closing = match.group(1) == "/"
        tag = match.group(2).lower()
        attributes = match.group(3)
        line_number = _line_for_offset(line_starts, match.start())

        if closing:
            for index in range(len(stack) - 1, -1, -1):
                if stack[index][0] == tag:
                    _, start_line = stack[index]
                    del stack[index:]
                    _append_region(regions, lines, start_line, line_number, "HTML")
                    break
            continue

        if tag in _VOID_TAGS or attributes.rstrip().endswith("/"):
            continue
        stack.append((tag, line_number))
    return regions


def _append_region(
    regions: list[FoldRegion],
    lines: list[str],
    start_line: int,
    end_line: int,
    language: str,
) -> None:
    if end_line <= start_line or start_line >= len(lines):
        return
    header = lines[start_line].strip()
    regions.append(
        FoldRegion(
            start_line=start_line,
            end_line=end_line,
            kind=_classify_header(header, language),
            header=header,
        )
    )


def _classify_header(header: str, language: str) -> str:
    if language in ("HTML", "XML"):
        return "tag"
    if language == "Python":
        if re.match(r"\s*(?:async\s+)?def\b", header):
            return "function"
        if re.match(r"\s*class\b", header):
            return "class"
    if language == "Lua" and re.search(r"\bfunction\b", header.lower()):
        return "function"

    lower = header.lower()
    for keyword in _CLASS_KEYWORDS:
        if re.search(rf"\b{keyword}\b", lower):
            return keyword
    if any(re.match(rf"\s*{keyword}\b", lower) for keyword in _CONTROL_KEYWORDS):
        return "block"
    if re.search(r"\b(?:function|def|fn|func)\b", lower) or "(" in header:
        return "function"
    return "block"


def _opens_indentation_block(stripped: str, language: str) -> bool:
    if language not in ("Python", "YAML"):
        return False
    return bool(re.search(r":\s*(?:#.*)?$", stripped))


def _indent_width(line: str, tab_size: int = 4) -> int:
    width = 0
    for ch in line:
        if ch == " ":
            width += 1
        elif ch == "\t":
            width += tab_size - (width % tab_size)
        else:
            break
    return width


def _line_start_offsets(text: str) -> list[int]:
    offsets = [0]
    start = 0
    while True:
        newline = text.find("\n", start)
        if newline == -1:
            return offsets
        offsets.append(newline + 1)
        start = newline + 1


def _line_for_offset(line_starts: list[int], offset: int) -> int:
    return max(0, bisect_right(line_starts, offset) - 1)
