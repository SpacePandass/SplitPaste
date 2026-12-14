"""Unit tests for ClipboardHistory model and persistence."""

from pathlib import Path

from splitpaste.history import ClipboardHistory


def test_history_keeps_previous_copies_newest_first():
    h = ClipboardHistory(max_entries=10)
    h.add("张三, 李四")
    h.add("王五; 赵六")
    h.add("单条文本")
    assert [e.raw_text for e in h.entries] == ["单条文本", "王五; 赵六", "张三, 李四"]


def test_history_deduplicates_and_promotes_existing():
    h = ClipboardHistory(max_entries=10)
    h.add("第一条")
    h.add("第二条")
    h.add("第一条")
    assert [e.raw_text for e in h.entries] == ["第一条", "第二条"]


def test_history_respects_max_entries():
    h = ClipboardHistory(max_entries=2)
    h.add("A")
    h.add("B")
    h.add("C")
    assert [e.raw_text for e in h.entries] == ["C", "B"]


def test_history_save_and_load_roundtrip(tmp_path: Path):
    path = tmp_path / "history.json"
    h1 = ClipboardHistory(max_entries=10)
    e1 = h1.add("张三, 李四")
    assert e1 is not None
    e1.collapsed = True
    h1.add("王五")
    h1.save(path)

    h2 = ClipboardHistory(max_entries=10)
    h2.load(path)
    assert [e.raw_text for e in h2.entries] == ["王五", "张三, 李四"]
    assert h2.entries[1].collapsed is True


def test_history_merge_system_history_preserves_order_and_timestamps():
    h = ClipboardHistory(max_entries=10)
    # Newest first, matching Windows Clipboard History order
    sys_items = [
        ("最新一条", "19:06:46"),
        ("中间一条", "19:05:10"),
        ("较早一条", "18:59:00"),
    ]
    count = h.merge_system_history(sys_items)
    assert count == 3
    assert [(e.raw_text, e.created_at) for e in h.entries] == sys_items
