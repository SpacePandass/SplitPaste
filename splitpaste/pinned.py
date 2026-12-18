"""Independent persistent store for pinned split-card items."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from splitpaste.storage import get_app_data_dir, write_json

MAX_PINNED_ITEMS = 50


@dataclass
class PinnedItem:
    """One pinned split-card text snapshot, independent of clipboard history."""

    text: str
    item_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])


class PinnedStore:
    """Ordered list of pinned split-card items with independent JSON persistence."""

    def __init__(self, max_items: int = MAX_PINNED_ITEMS) -> None:
        self.max_items = max(1, int(max_items))
        self.items: list[PinnedItem] = []
        self.collapsed: bool = False
        self.pasted_indices: set[int] = set()

    def contains_text(self, text: str) -> bool:
        return any(item.text == text for item in self.items)

    def index_of(self, item_id: str) -> int | None:
        for idx, item in enumerate(self.items):
            if item.item_id == item_id:
                return idx
        return None

    def add(self, text: str) -> tuple[PinnedItem | None, str]:
        """Append *text* to pinned items. Returns ``(item, reason)``."""
        if not text or text.isspace():
            return None, "empty"
        if self.contains_text(text):
            return None, "duplicate"
        if len(self.items) >= self.max_items:
            return None, "limit"
        item = PinnedItem(text=text)
        self.items.append(item)
        return item, ""

    def remove(self, item_id: str) -> bool:
        idx = self.index_of(item_id)
        if idx is None:
            return False
        self.items.pop(idx)
        self.pasted_indices = {
            (i - 1 if i > idx else i)
            for i in self.pasted_indices
            if i != idx
        }
        return True

    def update(self, item_id: str, new_text: str) -> tuple[bool, str]:
        idx = self.index_of(item_id)
        if idx is None:
            return False, "missing"
        if not new_text or new_text.isspace():
            return False, "empty"
        if any(i != idx and item.text == new_text for i, item in enumerate(self.items)):
            return False, "duplicate"
        self.items[idx].text = new_text
        self.pasted_indices.discard(idx)
        return True, ""

    def move(self, from_index: int, to_index: int) -> bool:
        """Move item at *from_index* to *to_index*, remapping session pasted markers."""
        count = len(self.items)
        if not (0 <= from_index < count and 0 <= to_index < count) or from_index == to_index:
            return False
        order = list(range(count))
        moved_idx = order.pop(from_index)
        order.insert(to_index, moved_idx)
        self.items = [self.items[i] for i in order]
        old_pasted = self.pasted_indices
        self.pasted_indices = {
            new_pos for new_pos, old_pos in enumerate(order) if old_pos in old_pasted
        }
        return True

    def clear(self) -> int:
        count = len(self.items)
        self.items.clear()
        self.pasted_indices.clear()
        return count

    def reset_pasted(self) -> None:
        self.pasted_indices.clear()

    @staticmethod
    def default_path() -> Path:
        return get_app_data_dir() / "pinned.json"

    def save(self, path: Path | None = None) -> None:
        target = path or self.default_path()
        if not self.items:
            self.clear_saved(target)
            return
        payload = {
            "collapsed": self.collapsed,
            "items": [{"item_id": item.item_id, "text": item.text} for item in self.items[: self.max_items]],
        }
        write_json(target, payload)

    @classmethod
    def clear_saved(cls, path: Path | None = None) -> None:
        target = path or cls.default_path()
        target.unlink(missing_ok=True)

    def load(self, path: Path | None = None) -> None:
        target = path or self.default_path()
        if not target.exists():
            return
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.collapsed = bool(raw.get("collapsed", False))
                entries = raw.get("items")
            elif isinstance(raw, list):
                entries = raw
            else:
                return
            if not isinstance(entries, list):
                return
            loaded: list[PinnedItem] = []
            seen_ids: set[str] = set()
            seen_texts: set[str] = set()
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                text = entry.get("text")
                if not isinstance(text, str) or not text or text.isspace() or text in seen_texts:
                    continue
                item_id = str(entry.get("item_id") or uuid.uuid4().hex[:10])
                if item_id in seen_ids:
                    item_id = uuid.uuid4().hex[:10]
                seen_ids.add(item_id)
                seen_texts.add(text)
                loaded.append(PinnedItem(text=text, item_id=item_id))
                if len(loaded) >= self.max_items:
                    break
            self.items = loaded
            self.pasted_indices.clear()
        except Exception:
            pass
