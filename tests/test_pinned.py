"""Unit tests for independent PinnedStore persistence and ordering."""

from pathlib import Path

from splitpaste.pinned import PinnedStore


def test_pinned_store_add_deduplicate_and_limit():
    store = PinnedStore(max_items=2)
    item1, reason1 = store.add("alpha")
    assert item1 is not None and reason1 == ""
    assert store.add("   ") == (None, "empty")
    assert store.add("alpha") == (None, "duplicate")

    item2, reason2 = store.add("beta")
    assert item2 is not None and reason2 == ""
    assert store.add("gamma") == (None, "limit")
    assert [i.text for i in store.items] == ["alpha", "beta"]


def test_pinned_store_move_remaps_pasted_indices():
    store = PinnedStore()
    store.add("first")
    store.add("second")
    store.add("third")
    store.pasted_indices.add(0)
    store.pasted_indices.add(2)

    assert store.move(0, 2) is True
    assert [i.text for i in store.items] == ["second", "third", "first"]
    assert store.pasted_indices == {1, 2}

    assert store.move(2, 0) is True
    assert [i.text for i in store.items] == ["first", "second", "third"]
    assert store.pasted_indices == {0, 2}
    assert store.move(1, 1) is False
    assert store.move(-1, 2) is False


def test_pinned_store_update_and_remove_adjust_pasted_indices():
    store = PinnedStore()
    a, _ = store.add("A")
    b, _ = store.add("B")
    c, _ = store.add("C")
    assert a and b and c
    store.pasted_indices = {0, 2}

    assert store.update(b.item_id, "A") == (False, "duplicate")
    assert store.update(b.item_id, "   ") == (False, "empty")
    assert store.update(a.item_id, "A-edited") == (True, "")
    assert 0 not in store.pasted_indices

    assert store.remove(b.item_id) is True
    assert [i.text for i in store.items] == ["A-edited", "C"]
    assert store.pasted_indices == {1}


def test_pinned_store_save_load_roundtrip_and_clear_removes_file(tmp_path: Path):
    path = tmp_path / "pinned.json"
    s1 = PinnedStore()
    s1.add("姓名")
    s1.add("13800138000")
    s1.collapsed = True
    s1.save(path)
    assert path.exists()

    s2 = PinnedStore()
    s2.load(path)
    assert s2.collapsed is True
    assert [i.text for i in s2.items] == ["姓名", "13800138000"]

    assert s2.clear() == 2
    s2.save(path)
    assert not path.exists()


def test_pinned_store_load_ignores_corrupted_json(tmp_path: Path):
    path = tmp_path / "pinned.json"
    path.write_text("{corrupt", encoding="utf-8")
    store = PinnedStore()
    store.load(path)
    assert store.items == []
