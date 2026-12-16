"""Isolate startup, migration and theme loading from real user data."""

import json
import sys
from pathlib import Path

import pytest

from splitpaste import config, storage, themes
from splitpaste.appearance import Appearance
from splitpaste.history import ClipboardHistory
from splitpaste.styles import get_stylesheet

SAMPLE = Path(__file__).parents[1] / "assets" / "jade-coast.json"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    yield
    monkeypatch.setenv("APPDATA", str(tmp_path / "empty"))
    themes.reload_themes()


def test_migrate_and_move_exe(tmp_path, monkeypatch):
    old = tmp_path / "desktop"
    old.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(old / "SplitPaste.exe"))
    source = old / "settings.json"
    legacy_config = config.AppConfig(theme="custom", persist_history=True, custom_shared=False,
                                     main_appearance=Appearance(font_color="#123456"),
                                     settings_appearance=Appearance(font_color="#abcdef"))
    config.save_config(legacy_config, source)
    history = ClipboardHistory()
    history.add("old")
    history.save(old / "history.json")
    assert not storage.migrate_legacy_data()
    assert storage.get_app_data_dir() == tmp_path / "roaming" / "SplitPaste"
    migrated = config.load_config()
    assert migrated.theme == "custom"
    assert migrated.appearance_for("main").font_color == "#123456"
    assert migrated.appearance_for("settings").font_color == "#abcdef"
    assert not migrated.persist_history
    assert not migrated.import_system_history
    probe = ClipboardHistory()
    probe.load()
    assert probe.entries == []
    assert storage.read_legacy_history(old / "history.json", 50)[0]["raw_text"] == "old"
    config.save_config(config.AppConfig(theme="dark"))
    assert config.load_config(source).theme == "custom"
    history.add("new")
    history.save()
    assert not storage.migrate_legacy_data()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "moved" / "SplitPaste.exe"))
    assert config.load_config().theme == "dark"
    history.load()
    assert [item.raw_text for item in history.entries] == ["new", "old"]
    assert sorted(p.name for p in old.iterdir()) == ["history.json", "settings.json"]


def test_fallback_and_partial_migration(tmp_path, monkeypatch):
    monkeypatch.delenv("APPDATA")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert storage.get_app_data_dir() == tmp_path / "home" / "SplitPaste"
    config.save_config(config.AppConfig(theme="dark"))
    (tmp_path / "settings.json").write_text('{"theme":"azur"}')
    (tmp_path / "history.json").write_text('[{"raw_text":"test"}]')
    assert not storage.migrate_legacy_data(tmp_path)
    assert config.load_config().theme == "dark"
    history = ClipboardHistory()
    history.load()
    assert history.entries == []
    assert storage.read_legacy_history(tmp_path / "history.json", 50) == [{"raw_text": "test"}]


def test_reload_and_fallback():
    key = themes.import_theme(SAMPLE)
    assert key == "jade_coast"
    assert "border-radius: 15px" in get_stylesheet(key)
    config.save_config(config.AppConfig(theme=key))
    with pytest.raises(ValueError, match="已存在"):
        themes.import_theme(SAMPLE)
    assert not themes.reload_themes()
    assert config.load_config().theme == key
    target = next((storage.get_app_data_dir() / "themes").glob("*.json"))
    target.rename(target.with_suffix(".off"))
    assert not themes.reload_themes()
    notices = []
    assert config.load_config(notices=notices).theme == "light"
    assert notices and key not in themes.THEMES
    target.write_text("{bad")
    assert themes.reload_themes()
    assert config.load_config().theme == "light"
    assert set(themes.THEMES) == set(themes.BUILTINS)


@pytest.mark.parametrize("bad", [
    {"id": "../bad"}, {"id": "light"}, {"id": "custom"}, {"name": ""}, {"variant": "unknown"},
    {"palette": {"ink": "#FFFFFF"}}, {"color": "#fff; background: url(x)"},
])
def test_invalid_theme_not_installed(tmp_path, bad):
    data = json.loads(SAMPLE.read_text(encoding="utf8"))
    if "color" in bad:
        data["palette"]["ink"] = bad["color"]
    else:
        data.update(bad)
    source = tmp_path / "input.json"
    storage.write_json(source, data)
    with pytest.raises(ValueError):
        themes.import_theme(source)
    assert not list((storage.get_app_data_dir() / "themes").glob("*.json"))


def test_builtin_image_themes_assets_contrast_and_styles():
    from splitpaste.styles import contrast_ratio

    pairs = (
        ("ink", "panel"), ("ink", "canvas"), ("ink", "hover"),
        ("muted", "panel"), ("muted", "canvas"),
        ("active", "tint"), ("done", "mint"), ("queued", "waiting"), ("danger", "rose"),
        ("on", "accent"), ("on", "strong"), ("on", "pressed"),
    )
    presets = [key for key in themes.BUILTINS if key not in ("light", "dark")]
    assert len(presets) == 15
    for key in presets:
        colors = themes.palette(key)
        appearance = themes.builtin_appearance(key)
        assert appearance is not None
        assert Path(appearance.image_path).is_file(), f"Missing asset for {key}"
        assert 0.5 <= appearance.control_opacity < 1.0
        for fg, bg in pairs:
            assert contrast_ratio(colors[fg], colors[bg]) >= 4.5, (key, fg, bg)
        qss = get_stylesheet(key)
        assert "rgba(" in qss
        if themes.is_islands(key):
            assert "border-radius: 15px" in qss
