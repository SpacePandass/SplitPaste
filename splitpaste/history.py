"""Clipboard history model and JSON persistence for SplitPaste."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from splitpaste.media import Media
from splitpaste.storage import get_app_data_dir, write_json
from splitpaste.splitter import SplitOptions, try_split_text


@dataclass
class HistoryEntry:
    """One copied clipboard text entry, kept in history and split on demand."""

    raw_text: str
    entry_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    collapsed: bool = False
    pasted_indices: set[int] = field(default_factory=set)
    excel: bool = False
    media: Media | None = None
    ocr_text: str = ""
    ocr_status: str = ""  # "" | "pending" | "done" | "empty" | "error"
    ocr_error: str = ""

    def use_grid(self, options: SplitOptions) -> bool:
        return self.excel and len(self.raw_text) <= options.text_limit

    def split_items(self, options: SplitOptions) -> list[str] | None:
        if self.use_grid(options):
            return []
        if self.media:
            if self.media.image is not None and self.ocr_text:
                ocr_items = try_split_text(self.ocr_text, options)
                if ocr_items is None:
                    return None
                return [self.media.label, *ocr_items]
            return [self.media.label]
        return try_split_text(self.raw_text, options)


class ClipboardHistory:
    """Ordered list of copied clipboard entries (newest first), never overwriting prior copies."""

    def __init__(self, max_entries: int = 50) -> None:
        self.max_entries = max(1, int(max_entries))
        self.entries: list[HistoryEntry] = []

    def add(self, text: str, created_at: str | None = None, *, excel: bool = False,
            media: Media | None = None, reset_progress: bool = True) -> HistoryEntry | None:
        """Insert *text* at the top of history.

        If an identical raw_text already exists, move it to the top and refresh its timestamp.
        """
        if not text or (not excel and text.isspace()):
            return None

        time_str = created_at or datetime.now().strftime("%H:%M:%S")
        for idx, existing in enumerate(self.entries):
            if existing.raw_text == text and existing.excel == excel and existing.media == media:
                entry = self.entries.pop(idx)
                entry.created_at = time_str
                if reset_progress:
                    entry.collapsed = False
                    entry.pasted_indices.clear()
                self.entries.insert(0, entry)
                return entry

        entry = HistoryEntry(raw_text=text, created_at=time_str, excel=excel, media=media)
        self.entries.insert(0, entry)
        self.trim()
        return entry

    def merge_system_history(self, items: list[tuple[str, str]]) -> int:
        """Merge newest-first ``(text, timestamp)`` items from OS clipboard history."""
        added = 0
        for text, ts in reversed(items):
            if self.add(text, created_at=ts, reset_progress=False) is not None:
                added += 1
        return added

    def remove(self, entry_id: str) -> bool:
        for idx, entry in enumerate(self.entries):
            if entry.entry_id == entry_id:
                self.entries.pop(idx)
                return True
        return False

    def clear(self) -> None:
        self.entries.clear()

    def reset_pasted(self) -> None:
        for entry in self.entries:
            entry.pasted_indices.clear()

    def get(self, entry_id: str) -> HistoryEntry | None:
        for entry in self.entries:
            if entry.entry_id == entry_id:
                return entry
        return None

    def set_max_entries(self, max_entries: int) -> None:
        self.max_entries = max(1, int(max_entries))
        self.trim()

    def trim(self) -> None:
        if len(self.entries) > self.max_entries:
            del self.entries[self.max_entries :]
        # Bound decoded image memory independently of the entry count.
        used = 0
        for entry in self.entries[:]:
            if entry.media and entry.media.image is not None:
                size = entry.media.image.sizeInBytes()
                if used and used + size > 128 * 1024 * 1024:
                    self.entries.remove(entry)
                else:
                    used += size

    def save(self, path: Path | None = None) -> None:
        target = path or get_app_data_dir() / "history.json"
        payload = [
            {
                "entry_id": e.entry_id,
                "raw_text": e.raw_text,
                "created_at": e.created_at,
                "collapsed": e.collapsed,
                "excel": e.excel,
            }
            for e in self.entries[: self.max_entries] if e.media is None
        ]
        if payload:
            write_json(target, payload)
        else:
            self.clear_saved(target)

    @staticmethod
    def clear_saved(path: Path | None = None) -> None:
        target = path or get_app_data_dir() / "history.json"
        target.unlink(missing_ok=True)

    def load(self, path: Path | None = None) -> None:
        target = path or get_app_data_dir() / "history.json"
        if not target.exists():
            return
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return
            loaded: list[HistoryEntry] = []
            for item in raw:
                if not isinstance(item, dict):
                    continue
                text = item.get("raw_text")
                excel = item.get("excel") is True
                if not isinstance(text, str) or not text or (not excel and text.isspace()):
                    continue
                loaded.append(
                    HistoryEntry(
                        raw_text=text,
                        excel=excel,
                        entry_id=str(item.get("entry_id") or uuid.uuid4().hex[:10]),
                        created_at=str(item.get("created_at") or ""),
                        collapsed=bool(item.get("collapsed", False)),
                    )
                )
            self.entries = loaded[: self.max_entries]
        except Exception:
            pass
