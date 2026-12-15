"""Exercise the Qt window without touching system input, history or clipboard."""

import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from splitpaste import app, win_input, paste_queue
from splitpaste.config import AppConfig, save_config, load_config
from splitpaste.styles import THEMES


@pytest.fixture(scope="module")
def qt():
    import gc
    instance = QApplication.instance() or QApplication([])
    yield instance
    instance.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    instance.shutdown()


@pytest.fixture
def window(qt, monkeypatch):
    clipboard = Mock()
    clipboard.ownsClipboard.return_value = True
    clipboard.setText.side_effect = lambda text: setattr(clipboard.text, "return_value", text)
    fake = SimpleNamespace(clipboard=lambda: clipboard)
    for module in (app, paste_queue):
        monkeypatch.setattr(module, "QApplication", fake)
    for module in (app, win_input):
        monkeypatch.setattr(module, "foreground_window", lambda: 43210)
        monkeypatch.setattr(module, "clipboard_sequence", lambda: 55)
    monkeypatch.setattr(win_input, "modifiers_held", lambda: False)
    monkeypatch.setattr(win_input, "send_paste", Mock(return_value=True))
    monkeypatch.setattr(win_input, "send_post_key", Mock(return_value=True))
    monkeypatch.setattr(app.SplitPasteWindow, "_setup_tray", lambda self: None)
    monkeypatch.setattr(app, "read_windows_clipboard_history", Mock(return_value=[]))
    cfg = AppConfig(enable_hotkeys=False, auto_listen=False, split_tab=True, ignore_empty=False)
    widget = app.SplitPasteWindow(cfg, persist_config=False)
    yield widget
    widget._queue.cancel()
    widget._is_exiting = True
    widget.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_serial_order_and_empty_cell(window):
    entry = window.add_clipboard_text("A\t\tC")
    q = window._queue
    for _ in range(3):
        window.paste_next_item()
    assert [j.text for j in q.jobs] == ["A", "", "C"]
    assert not entry.pasted_indices
    clipboard = app.QApplication.clipboard()
    assert clipboard.setText.call_count == 1
    q._step()
    assert not entry.pasted_indices
    q._step()
    assert entry.pasted_indices == {0}
    q._step()
    assert entry.pasted_indices == {0, 1}
    clipboard.setText.assert_called_with("C")
    q._step()
    q._step()
    assert entry.pasted_indices == {0, 1, 2}
    assert win_input.send_paste.call_count == 2
    assert win_input.send_post_key.call_count == 3
    assert not q.jobs and window._next_target is None


@pytest.mark.parametrize("failure", ["window", "clipboard", "paste", "post", "stop"])
def test_failure_stops_queue(window, failure, monkeypatch):
    entry = window.add_clipboard_text("A,B")
    window.paste_next_item()
    window.paste_next_item()
    q = window._queue
    if failure == "window":
        monkeypatch.setattr(win_input, "foreground_window", lambda: 77)
    if failure == "clipboard":
        monkeypatch.setattr(win_input, "clipboard_sequence", lambda: 56)
    if failure == "paste":
        win_input.send_paste.return_value = False
    if failure == "post":
        q._step()
        win_input.send_post_key.return_value = False
    if failure == "stop":
        window.reset_btn.click()
    else:
        q._step()
    assert not q.jobs and not q.timer.isActive()
    assert not entry.pasted_indices
    assert window._next_target == (entry.entry_id, 0)
    if failure != "post":
        win_input.send_post_key.assert_not_called()


def test_privacy_and_external_copy(window, monkeypatch):
    clipboard = app.QApplication.clipboard()
    window._sync_system_clipboard_history()
    clipboard.text.assert_not_called()
    window._config.auto_listen = True
    clipboard.text.return_value = "A,B"
    window._sync_system_clipboard_history()
    app.read_windows_clipboard_history.assert_not_called()
    window.paste_next_item()
    window._on_clipboard_changed()
    assert len(window._history.entries) == 1
    monkeypatch.setattr(app, "clipboard_sequence", lambda: 56)
    window._on_clipboard_changed()
    assert window._history.entries[0].raw_text == "A"
    assert not window._queue.jobs


def test_settings_reset_only_split_changes(window, monkeypatch):
    entry = window.add_clipboard_text("a,b")
    entry.pasted_indices.add(0)
    monkeypatch.setattr(app.SettingsDialog, "exec", lambda self: app.QDialog.Accepted)
    cfg = AppConfig(auto_listen=False, enable_hotkeys=False, split_tab=True,
                    ignore_empty=False, theme="dark")
    monkeypatch.setattr(app.SettingsDialog, "result_config", lambda self: cfg)
    window.open_settings()
    assert entry.pasted_indices == {0}
    from dataclasses import replace
    cfg = replace(cfg, split_comma=False)
    window.open_settings()
    assert not entry.pasted_indices
    assert window._next_target == (entry.entry_id, 0)


def test_hotkey_aliases(qt, monkeypatch):
    dialog = app.SettingsDialog(AppConfig())
    dialog.hotkey_split_edit.setText("Alt+Control+V")
    warnings = []
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, msg: warnings.append(title))
    dialog._on_save()
    assert warnings == ["快捷键冲突"]
    assert not dialog.result()
    dialog.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_real_timer_and_modifier_release(window, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    window._config.post_key = "none"
    window._config.click_delay_ms = window._config.paste_delay_ms = 10
    entry = window.add_clipboard_text("first,second")
    held = iter([True, False])
    monkeypatch.setattr(win_input, "modifiers_held", lambda: next(held, False))
    order = []
    win_input.send_paste.side_effect = lambda: order.append(app.QApplication.clipboard().text()) or True
    window._queue.changed.connect(lambda: None if window._queue.jobs else loop.quit())
    window.paste_next_item()
    window.paste_next_item()
    QTimer.singleShot(2000, loop.quit)
    loop.exec()
    assert entry.pasted_indices == {0, 1}
    assert order == ["first", "second"]
    win_input.send_post_key.assert_not_called()


def test_second_launch_wakes_window(tmp_path):
    import subprocess
    import sys
    # Both child processes use an isolated lock and no real clipboard or hotkeys.
    code = """
from splitpaste import app
import sys
app.load_config = lambda: app.AppConfig(auto_listen=False, enable_hotkeys=False)
app.SplitPasteWindow._setup_tray = lambda self: None
app.SplitPasteWindow._connect_clipboard = lambda self: None
app.SplitPasteWindow._save_current_config = lambda self: None
def show(self):
    if getattr(self, "started", False):
        print("awake", flush=True)
        app.QTimer.singleShot(0, app.QApplication.quit)
    else:
        self.started = True
        print("ready", flush=True)
        app.QTimer.singleShot(8000, app.QApplication.quit)
app.SplitPasteWindow.show_with_animation = show
sys.exit(app.run())
"""
    env = dict(os.environ, TEMP=str(tmp_path), TMP=str(tmp_path), QT_QPA_PLATFORM="offscreen")
    command = [sys.executable, "-B", "-c", code]
    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE, text=True) as first:
        assert first.stdout.readline().strip() == "ready"
        subprocess.run(command, env=env, timeout=12, check=True)
        assert first.communicate(timeout=12)[0].strip() == "awake"
        assert first.returncode == 0


def test_settings_dialog_released_on_close(window, qt):
    from PySide6.QtCore import QTimer
    from shiboken6 import isValid

    dialogs = []
    for _ in range(10):
        def close_dialog():
            dialog = window._settings_dialog
            dialogs.append(dialog)
            dialog.opacity_slider.setValue(75)
            dialog.reject()

        QTimer.singleShot(0, close_dialog)
        window.open_settings()
        qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert window._settings_dialog is None
        assert not isValid(dialogs[-1])


def test_theme_switch_keeps_card_state_and_icons(window, qt):
    entry = window.add_clipboard_text("Alpha,Beta,Gamma")
    window._toggle_item_pasted(entry.entry_id, 0)
    for theme in THEMES:
        window._config.theme = theme
        window._apply_config_to_ui()
        window._rebuild_history_view()
        window.resize(316, 480)
        assert not window.grab().isNull()
        assert all(not button.icon().isNull() for button in window._toolbar.values())
        for idx, state in enumerate(("pasted", "next", "normal")):
            card = window._card_buttons[(entry.entry_id, idx)]
            assert card.property("state") == state
            assert not card.icon().isNull()
    dialog = app.SettingsDialog(window._config)
    for theme in THEMES:
        dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData(theme))
        for index in range(dialog.tabs.count()):
            dialog.tabs.setCurrentIndex(index)
            assert not dialog.grab().isNull()
    dialog.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_windows_icon_sizes_match_qt(qt):
    from pathlib import Path
    from PySide6.QtGui import QIcon
    from splitpaste.icons import SIZES, app_icon
    asset = Path(__file__).resolve().parents[1] / "assets" / "SplitPaste.ico"
    for icon in (QIcon(str(asset)), app_icon()):
        assert sorted(size.width() for size in icon.availableSizes()) == list(SIZES)
        assert not icon.pixmap(16, 16).isNull()

@pytest.mark.parametrize("key", ["light", "dark"])
def test_default_theme_settings_roundtrip(qt, key, tmp_path):
    dialog = app.SettingsDialog(AppConfig())
    assert [dialog.theme_combo.itemData(i) for i in range(dialog.theme_combo.count())] == ["light", "dark", "custom"]
    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData(key))
    assert dialog.styleSheet() == app.get_stylesheet(key)
    dialog._on_save()
    target = tmp_path / "settings.json"
    save_config(dialog.result_config(), target)
    assert load_config(target).theme == key
    dialog.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)
