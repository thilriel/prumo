"""HSL-based rainbow bracket pair colorizer (theme-aware for dark and light modes)."""

from __future__ import annotations

import random
from typing import Optional

from PySide6.QtGui import QColor

OPEN_TO_CLOSE: dict[str, str] = {"(": ")", "[": "]", "{": "}"}
CLOSING_BRACKETS: set[str] = {")", "]", "}"}
GOLDEN_RATIO_CONJUGATE = 0.6180339887498949


def generate_hsl_bracket_colors(
    theme_type: str = "dark",
    count: int = 12,
    seed_hue: Optional[float] = None,
) -> list[QColor]:
    """Generate distinct, readable HSL colors guaranteed to contrast with dark or light themes."""
    base_hue = random.random() if seed_hue is None else (seed_hue % 1.0)
    is_light = theme_type.lower() == "light"
    saturation = 0.78 if is_light else 0.75
    lightness = 0.36 if is_light else 0.68

    colors: list[QColor] = []
    for i in range(count):
        hue = (base_hue + i * GOLDEN_RATIO_CONJUGATE) % 1.0
        colors.append(QColor.fromHslF(hue, saturation, lightness))
    return colors


def analyze_brackets(
    text: str, language: str = "Plain Text"
) -> tuple[list[tuple[int, int]], dict[int, int], dict[int, int]]:
    """Scan text once and return:
    - depths: list of (char_index, nesting_depth) for (), [], {}
    - pair_map: bidirectional mapping open_pos <-> close_pos (includes quotes)
    - depth_map: mapping char_index -> nesting_depth for brackets
    """
    n = len(text)
    if n == 0:
        return [], {}, {}

    is_hash_comment = language in (
        "Python", "Shell", "YAML", "TOML", "INI", "EditorConfig", "Git"
    )
    is_lua = language == "Lua"
    is_html = language in ("HTML", "XML")

    depths: list[tuple[int, int]] = []
    pair_map: dict[int, int] = {}
    depth_map: dict[int, int] = {}
    stack: list[tuple[str, int, int]] = []  # (expected_closing, depth, open_pos)

    i = 0
    in_string: Optional[str] = None
    string_open_pos: int = -1
    in_block_comment = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_block_comment:
            if is_html and text[i : i + 3] == "-->":
                in_block_comment = False
                i += 3
                continue
            if is_lua and ch == "]" and nxt == "]":
                in_block_comment = False
                i += 2
                continue
            if not is_html and not is_lua and ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_string is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_string:
                if string_open_pos >= 0:
                    pair_map[string_open_pos] = i
                    pair_map[i] = string_open_pos
                in_string = None
                string_open_pos = -1
            i += 1
            continue

        if is_hash_comment and ch == "#":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if is_lua and ch == "-" and nxt == "-":
            if text[i : i + 4] == "--[[":
                in_block_comment = True
                i += 4
                continue
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if not is_hash_comment and not is_lua and not is_html and ch == "/" and nxt == "/":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue

        if is_html and text[i : i + 4] == "<!--":
            in_block_comment = True
            i += 4
            continue
        if not is_hash_comment and not is_lua and not is_html and ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue

        if ch in ('"', "'", "`"):
            in_string = ch
            string_open_pos = i
            i += 1
            continue

        if ch in OPEN_TO_CLOSE:
            depth = len(stack)
            stack.append((OPEN_TO_CLOSE[ch], depth, i))
            depths.append((i, depth))
            depth_map[i] = depth
            i += 1
            continue

        if ch in CLOSING_BRACKETS:
            if stack and stack[-1][0] == ch:
                _, depth, open_pos = stack.pop()
                depths.append((i, depth))
                depth_map[i] = depth
                pair_map[open_pos] = i
                pair_map[i] = open_pos
            elif stack:
                for idx in range(len(stack) - 1, -1, -1):
                    if stack[idx][0] == ch:
                        _, depth, open_pos = stack.pop(idx)
                        depths.append((i, depth))
                        depth_map[i] = depth
                        pair_map[open_pos] = i
                        pair_map[i] = open_pos
                        break
            i += 1
            continue

        i += 1

    return depths, pair_map, depth_map


def find_bracket_depths(text: str, language: str = "Plain Text") -> list[tuple[int, int]]:
    """Return list of (char_index, nesting_depth) for brackets outside strings and comments."""
    depths, _, _ = analyze_brackets(text, language)
    return depths


def find_matched_pair_at_cursor(
    cursor_pos: int, pair_map: dict[int, int]
) -> Optional[tuple[int, int]]:
    """Return (open_pos, close_pos) if the cursor is immediately before or after a delimiter."""
    for probe in (cursor_pos, cursor_pos - 1):
        if probe in pair_map:
            partner = pair_map[probe]
            return (min(probe, partner), max(probe, partner))
    return None


def find_enclosing_bracket_pair(
    cursor_pos: int,
    pair_map: dict[int, int],
    depth_map: dict[int, int],
) -> Optional[tuple[int, int]]:
    """Return the tightest enclosing bracket pair (open_pos, close_pos) around cursor_pos."""
    # First check if cursor is directly on a bracket
    for probe in (cursor_pos, cursor_pos - 1):
        if probe in depth_map and probe in pair_map:
            partner = pair_map[probe]
            return (min(probe, partner), max(probe, partner))

    best_pair: Optional[tuple[int, int]] = None
    best_span = float("inf")
    for pos, partner in pair_map.items():
        if pos >= partner or pos not in depth_map:
            continue
        if pos < cursor_pos <= partner:
            span = partner - pos
            if span < best_span:
                best_span = span
                best_pair = (pos, partner)
    return best_pair
