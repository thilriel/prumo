"""Pure, UI-independent search and replace engine (Match Case, Whole Word, Regex)."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchOptions:
    query: str
    case_sensitive: bool = False
    whole_word: bool = False
    use_regex: bool = False


class InvalidRegexError(ValueError):
    """Raised when a user-supplied regular expression fails to compile."""


def compile_search_pattern(options: SearchOptions) -> re.Pattern[str]:
    if not options.query:
        raise ValueError("Empty query")

    pattern_text = options.query if options.use_regex else re.escape(options.query)
    if options.whole_word:
        pattern_text = rf"\b(?:{pattern_text})\b"

    flags = 0 if options.case_sensitive else re.IGNORECASE
    try:
        return re.compile(pattern_text, flags)
    except re.error as exc:
        raise InvalidRegexError(str(exc)) from exc


def find_all_matches(text: str, options: SearchOptions) -> list[tuple[int, int]]:
    """Return list of (start, end) character spans for all non-overlapping matches."""
    if not options.query:
        return []
    pattern = compile_search_pattern(options)
    matches: list[tuple[int, int]] = []
    for match in pattern.finditer(text):
        start, end = match.span()
        if end > start:
            matches.append((start, end))
    return matches


def replace_single_text(
    matched_text: str,
    replacement: str,
    options: SearchOptions,
) -> str:
    """Compute replacement text for a single matched substring (supports regex groups)."""
    if not options.use_regex:
        return replacement
    pattern = compile_search_pattern(options)
    return pattern.sub(replacement, matched_text, count=1)
