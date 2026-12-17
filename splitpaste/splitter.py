"""Text splitting engine supporting configurable delimiters."""

from __future__ import annotations

import re
from dataclasses import dataclass


DEFAULT_TEXT_LIMIT = 10_000
MAX_SPLIT_ITEMS = 300


@dataclass(frozen=True)
class SplitOptions:
    """Configuration for splitting clipboard text into pasteable items."""

    comma: bool = True
    semicolon: bool = True
    space: bool = False
    newline: bool = True
    custom_delimiters: str | tuple[str, ...] = ""
    strip_items: bool = True
    ignore_empty: bool = True
    tab: bool | None = None  # Legacy callers grouped tabs with spaces.
    custom_literal: bool = False
    text_limit: int = DEFAULT_TEXT_LIMIT
    key_value: bool = False


def build_delimiter_pattern(options: SplitOptions) -> str | None:
    """Build a regex pattern from the enabled delimiter flags.

    Returns ``None`` if no delimiter is enabled.
    """
    parts: list[str] = []
    if options.comma:
        # English comma and full-width Chinese comma
        parts.append(r"[,，]")
    if options.semicolon:
        # English semicolon and full-width Chinese semicolon
        parts.append(r"[;；]")
    if options.newline:
        parts.append(r"\r\n|\r|\n")
    if options.space:
        parts.append(r"[ \u3000]+")
    split_tab = options.space if options.tab is None else options.tab
    if split_tab:
        parts.append(r"\t")
    # Match a longer delimiter before its prefix and before built-in characters.
    tokens = options.custom_delimiters
    if isinstance(tokens, str) and options.custom_literal:
        tokens = (tokens,)
    literals = sorted(dict.fromkeys(filter(None, tokens)), key=len, reverse=True)
    parts[:0] = [re.escape(value) for value in literals]
    if not parts:
        return None
    return "|".join(parts)


def split_text(text: str, options: SplitOptions | None = None) -> list[str]:
    """Split *text* according to *options* and return the resulting list of items."""
    items = try_split_text(text, options or SplitOptions())
    return [text] if items is None else items


_PRESERVED_COLON_PREFIX_RE = re.compile(r"^\s*(?:[a-zA-Z][a-zA-Z0-9+.-]*://|[a-zA-Z]:[\\/])")


def try_split_text(text: str, opts: SplitOptions) -> list[str] | None:
    """Return None when the UI should keep one unmodified, unsplit entry."""
    if not text:
        return []

    if len(text) > opts.text_limit:
        return None
    pattern = build_delimiter_pattern(opts)
    raw_items = re.split(pattern, text, maxsplit=MAX_SPLIT_ITEMS) if pattern else [text]
    if len(raw_items) > MAX_SPLIT_ITEMS:
        return None

    result: list[str] = []
    for item in raw_items:
        if opts.key_value and not _PRESERVED_COLON_PREFIX_RE.match(item):
            delimiter = re.search(r"[:：]", item)
            if delimiter and item[:delimiter.start()].strip():
                item = item[delimiter.end():]
        value = item.strip() if opts.strip_items else item
        if opts.ignore_empty and not value:
            continue
        result.append(value)

    return result
