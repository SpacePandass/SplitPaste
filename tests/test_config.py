"""Unit tests for configuration persistence, custom delimiters, and hotkey parsing."""

from pathlib import Path

import pytest

from splitpaste.config import AppConfig, load_config, save_config
from splitpaste.splitter import SplitOptions, split_text
from splitpaste.styles import get_stylesheet
from splitpaste.win_input import MOD_ALT, MOD_CONTROL, MOD_SHIFT, parse_hotkey


def test_release_version_matches_windows_executable_metadata():
    from splitpaste import __version__

    version = Path(__file__).parents[1] / "assets" / "version.txt"
    source = version.read_text(encoding="utf-8")
    win_tuple = tuple(int(piece) for piece in __version__.split(".")) + (0,)
    assert f"filevers={win_tuple}" in source
    assert f"prodvers={win_tuple}" in source
    assert f"StringStruct('FileVersion', '{__version__}')" in source
    assert f"StringStruct('ProductVersion', '{__version__}')" in source


def test_config_save_and_load_roundtrip(tmp_path: Path):
    cfg_file = tmp_path / "settings.json"
    cfg = AppConfig(
        theme="dark",
        opacity=0.85,
        always_on_top=False,
        custom_delimiters="|、",
        post_key="enter",
        click_delay_ms=50,
        paste_delay_ms=120,
        hotkey_paste_next="Ctrl+Shift+V",
    )
    save_config(cfg, cfg_file)
    loaded = load_config(cfg_file)
    assert loaded.theme == "dark"
    assert loaded.opacity == 0.85
    assert loaded.always_on_top is False
    assert loaded.custom_delimiters == "|、"
    assert loaded.post_key == "enter"
    assert loaded.click_delay_ms == 50
    assert loaded.paste_delay_ms == 120
    assert loaded.hotkey_paste_next == "Ctrl+Shift+V"


def test_config_sanitizes_out_of_range_values(tmp_path: Path):
    cfg_file = tmp_path / "bad.json"
    cfg_file.write_text(
        '{"theme": "neon", "opacity": 0.1, "paste_delay_ms": 9999, "close_action": "unknown"}',
        encoding="utf-8",
    )
    loaded = load_config(cfg_file)
    assert loaded.theme == "light"
    assert loaded.opacity == 0.5
    assert loaded.paste_delay_ms == 500
    assert loaded.close_action == "minimize"


def test_config_fallback_on_corrupted_json(tmp_path: Path):
    cfg_file = tmp_path / "corrupt.json"
    cfg_file.write_text("{not valid json", encoding="utf-8")
    loaded = load_config(cfg_file)
    assert loaded == AppConfig()


@pytest.mark.parametrize("theme", ["azur", "azur_blue", "islands_azur", "islands_azur_blue"])
def test_removed_theme_falls_back_to_light_without_losing_settings(tmp_path: Path, theme):
    import json

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": theme, "opacity": 0.85, "post_key": "enter"}), encoding="utf-8")
    loaded = load_config(path)
    assert loaded.theme == "light"
    assert loaded.opacity == 0.85
    assert loaded.post_key == "enter"
    assert get_stylesheet(theme) == get_stylesheet("light")
    save_config(loaded, path)
    assert load_config(path).theme == "light"


def test_custom_delimiters_splitting():
    opts = SplitOptions(comma=False, semicolon=False, space=False, newline=False, custom_delimiters="|、")
    assert split_text("苹果|香蕉、橘子|西瓜", opts) == ["苹果", "香蕉", "橘子", "西瓜"]


def test_parse_hotkey_valid_and_invalid():
    assert parse_hotkey("Ctrl+Alt+V") == (MOD_CONTROL | MOD_ALT, ord("V"))
    assert parse_hotkey("ctrl + shift + F5") == (MOD_CONTROL | MOD_SHIFT, 0x74)
    assert parse_hotkey("V") is None
    assert parse_hotkey("Ctrl+InvalidKey") is None


def test_legacy_tab_and_privacy_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"split_space":true,"persist_history":true}')
    cfg = load_config(path)
    assert cfg.split_tab and cfg.persist_history
    assert not cfg.import_system_history
    assert not AppConfig().persist_history
    cfg.split_tab = False
    save_config(cfg, path)
    assert not load_config(path).split_tab


def test_atomic_write_failure_keeps_old_file(tmp_path, monkeypatch):
    import pytest
    path = tmp_path / "settings.json"
    path.write_text("{}")

    def fail(*args):
        raise PermissionError()

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError):
        save_config(AppConfig(), path)
    assert path.read_text() == "{}"
    assert list(tmp_path.iterdir()) == [path]


def test_legacy_delimiters_and_limits():
    assert AppConfig(custom_delimiters="|/").delimiter_states() == {"|": True, "/": True}
    assert AppConfig(custom_delimiters="||", custom_literal=True, custom_enabled=False).delimiter_states() == {"||": False}
    opts = SplitOptions(text_limit=5)
    assert split_text(" a,b ", opts) == ["a", "b"]
    assert split_text("  a,b ", opts) == ["  a,b "]
    assert len(split_text(",".join(["a"] * 300))) == 300
    dense = ",".join(["a"] * 301)
    assert split_text(dense) == [dense]



def test_excel_preview_defaults_only_for_new_users(tmp_path):
    config = tmp_path / "settings.json"
    assert load_config(config).excel_preview
    config.write_text('{"post_key":"tab"}', encoding="utf-8")
    assert not load_config(config).excel_preview
    config.write_text('{"excel_preview":true}', encoding="utf-8")
    assert load_config(config).excel_preview
    save_config(AppConfig(excel_preview=False, edge_click_to_open=True), config)
    existing = load_config(config)
    assert not existing.excel_preview
    assert existing.edge_click_to_open



@pytest.mark.parametrize("field,bad", [
    ("opacity", None), ("opacity", "nan"), ("click_delay_ms", "broken"),
    ("paste_delay_ms", float("inf")), ("max_history", []), ("window_width", {}),
    ("window_height", False), ("text_limit", "null"),
    ("rotation_interval_minutes", float("inf")), ("rotation_index", None),
    ("window_x", True), ("window_y", False), ("hotkey_paste_next", None),
])
def test_bad_field_does_not_reset_valid_settings(tmp_path, field, bad):
    import json

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "dark", "auto_listen": False, "post_key": "right", field: bad}))
    notices = []
    loaded = load_config(path, notices=notices)
    assert loaded.theme == "dark"
    assert not loaded.auto_listen
    assert loaded.post_key == "right"
    assert getattr(loaded, field) == getattr(AppConfig(), field)
    assert len(notices) == 1 and field in notices[0]


def test_invalid_post_key_never_sends_native_input(monkeypatch):
    from splitpaste import win_input

    def unexpected(*_):
        raise AssertionError("Must not inject keys")

    monkeypatch.setattr(win_input, "_send_inputs", unexpected)
    assert not win_input.send_post_key("invalid")
    assert win_input.send_post_key("none")
