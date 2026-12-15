"""Text splitting engine supporting configurable delimiters."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SplitOptions:
    """Configuration for splitting clipboard text into pasteable items."""

    comma: bool = True
    semicolon: bool = True
    space: bool = False
    newline: bool = True
    custom_delimiters: str = ""
    strip_items: bool = True
    ignore_empty: bool = True
    tab: bool | None = None  # Legacy callers grouped tabs with spaces.
    custom_literal: bool = False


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
    if options.custom_delimiters and options.custom_literal:
        parts.insert(0, re.escape(options.custom_delimiters))
    elif options.custom_delimiters:
        # Each unique character in custom_delimiters acts as a delimiter
        chars = "".join(dict.fromkeys(options.custom_delimiters))
        if chars:
            parts.append("[" + re.escape(chars) + "]")

    if not parts:
        return None
    return "|".join(parts)


def split_text(text: str, options: SplitOptions | None = None) -> list[str]:
    """Split *text* according to *options* and return the resulting list of items."""
    if not text:
        return []

    opts = options or SplitOptions()
    pattern = build_delimiter_pattern(opts)

    if pattern is None:
        raw_items = [text]
    else:
        raw_items = re.split(pattern, text)

    result: list[str] = []
    for item in raw_items:
        value = item.strip() if opts.strip_items else item
        if opts.ignore_empty and not value:
            continue
        result.append(value)

    return result
