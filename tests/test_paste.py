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
from splitpaste.themes import THEMES


@pytest.fixture(autouse=True)
def user_data(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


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
    monkeypatch.setattr(app.excel, 'is_excel_copy', lambda: False)
    clipboard = Mock()
    clipboard.ownsClipboard.return_value = True
    clipboard.setMimeData.side_effect = lambda mime: setattr(clipboard.text, "return_value", mime.text())
    monkeypatch.setattr(app, "clipboard_capture_allowed", lambda: True)
    fake = SimpleNamespace(clipboard=lambda: clipboard)
    for module in (app, paste_queue):
        monkeypatch.setattr(module, "QApplication", fake)
    for module in (app, win_input):
        monkeypatch.setattr(module, "foreground_window", lambda: 43210)
        monkeypatch.setattr(module, "clipboard_sequence", lambda: 55)
    monkeypatch.setattr(win_input, "external_window", lambda hwnd: bool(hwnd))
    monkeypatch.setattr(win_input, "window_requires_elevation", lambda hwnd: False)
    monkeypatch.setattr(win_input, "window_focus", lambda hwnd: 0)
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
    widget._ocr_pool.clear()
    widget._ocr_pool.waitForDone(2000)
    widget.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_cards_show_content_without_generated_numbers(window):
    entry = window.add_clipboard_text("00123,张三")
    for index, value in enumerate(("00123", "张三")):
        card = window._card_buttons[entry.entry_id, index]
        card.resize(240, 40)
        card.grab()
        assert card.text() == value


def test_serial_order_and_empty_cell(window):
    entry = window.add_clipboard_text("A\t\tC")
    q = window._queue
    for _ in range(3):
        window.paste_next_item()
    assert [j.text for j in q.jobs] == ["A", "", "C"]
    assert not entry.pasted_indices
    clipboard = app.QApplication.clipboard()
    assert clipboard.setMimeData.call_count == 1
    mime = clipboard.setMimeData.call_args.args[0]
    assert mime.text() == 'A'
    assert bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"')) == b'\0' * 4
    q._step()
    assert not entry.pasted_indices
    q._step()
    assert entry.pasted_indices == {0}
    q._step()
    assert entry.pasted_indices == {0, 1}
    assert clipboard.setMimeData.call_args.args[0].text() == "C"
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
    assert (q.attention is not None) == (failure in ("paste", "post"))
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
    monkeypatch.setattr(app.SettingsDialog, "_info_dialog", lambda parent, title, msg, **kw: warnings.append(title))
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


def test_batch_does_not_cross_groups_or_include_folded_items(window):
    older = window.add_clipboard_text("old,secret")
    latest = window.add_clipboard_text("one,two")
    window._toggle_group_collapsed(latest.entry_id)
    window.paste_next_item()
    assert not window._queue.jobs
    window._toggle_group_collapsed(latest.entry_id)
    window.paste_next_item()
    window.paste_next_item()
    window.paste_next_item()
    assert [job.key for job in window._queue.jobs] == [(latest.entry_id, 0), (latest.entry_id, 1)]
    for _ in range(4):
        window._queue._step()
    assert not older.pasted_indices
    assert latest.pasted_indices == {0, 1}
    assert window._next_target is None
    window.paste_next_item()
    assert not window._queue.jobs
    assert window.add_clipboard_text("one,two") is latest
    assert latest.pasted_indices == set()
    assert window._next_target == (latest.entry_id, 0)


def test_post_failure_never_resends_and_can_retry_only_navigation(window):
    entry = window.add_clipboard_text("one,two")
    window.paste_next_item()
    window.paste_next_item()
    q = window._queue
    q._step()
    win_input.send_post_key.return_value = False
    q._step()
    assert q.attention.key == (entry.entry_id, 0)
    assert win_input.send_paste.call_count == 1
    window.paste_next_item()
    window.paste_target(entry.entry_id, 0)
    assert win_input.send_paste.call_count == 1
    assert not q.jobs
    win_input.send_post_key.return_value = True
    window._attention_buttons["navigate"].click()
    q._step()
    assert not q.attention
    assert win_input.send_paste.call_count == 1
    assert win_input.send_post_key.call_count == 2
    assert entry.pasted_indices == {0}
    assert window._next_target == (entry.entry_id, 1)


def test_private_clipboard_is_not_read_even_on_manual_capture(window, monkeypatch):
    clipboard = app.QApplication.clipboard()
    monkeypatch.setattr(app, "clipboard_capture_allowed", lambda: False)
    window._config.auto_listen = True
    window._on_clipboard_changed()
    window.load_from_clipboard(force=True)
    clipboard.text.assert_not_called()
    clipboard.mimeData.assert_not_called()
    assert not window._history.entries


def test_disk_clear_honors_disabled_saving_and_does_not_clear_windows(window, tmp_path):
    window._persist_config = True
    window._config.import_system_history = True
    disk = tmp_path / "SplitPaste" / "history.json"
    disk.parent.mkdir()
    disk.write_text('[{"raw_text":"sample"}]', encoding="utf-8")
    window.add_clipboard_text("demo")
    window._clear_history()
    assert disk.exists()
    assert not window._history.entries
    window._clear_history(disk=True)
    assert not disk.exists()
    assert not load_config().import_system_history
    assert window._disk_clear_guard()
    assert "Windows 历史未清除" in window.status_label.text()
    app.read_windows_clipboard_history.assert_not_called()


def test_failed_new_hotkey_preserves_old_and_warns_separately(window, monkeypatch):
    from dataclasses import replace
    staged = replace(window._config, enable_hotkeys=True, hotkey_paste_next="Ctrl+Alt+F8")
    monkeypatch.setattr(app.SettingsDialog, "exec", lambda self: app.QDialog.Accepted)
    monkeypatch.setattr(app.SettingsDialog, "result_config", lambda self: staged)
    register = Mock(side_effect=[["Ctrl+Alt+F8"], []])
    monkeypatch.setattr(window, "_register_hotkeys_for", register)
    window._persist_config = True
    window.open_settings()
    assert register.call_count == 2
    assert not load_config().enable_hotkeys
    assert load_config().hotkey_paste_next == "Ctrl+Alt+V"
    assert "新热键不可用" in window.warning_label.text()
    assert "设置已保存" in window.status_label.text()


def test_second_launch_wakes_window(tmp_path):
    import subprocess
    import sys
    # Both child processes use an isolated lock and no real clipboard or hotkeys.
    code = """
from splitpaste import app
import sys
app.migrate_legacy_data = lambda: []
app.load_config = lambda **kwargs: app.AppConfig(auto_listen=False, enable_hotkeys=False)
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
    env = dict(os.environ, TEMP=str(tmp_path), TMP=str(tmp_path), APPDATA=str(tmp_path), QT_QPA_PLATFORM="offscreen")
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


def test_edge_geometry_and_internal_monitor_join():
    from PySide6.QtCore import QPoint, QRect, QSize
    from splitpaste.edge_dock import dock_geometry, outer_edge_at

    left = QRect(-1280, 0, 1280, 900)
    right = QRect(0, 140, 1000, 800)
    assert outer_edge_at(QPoint(-1, 300), left, [left, right]) is None
    assert outer_edge_at(QPoint(0, 300), right, [left, right]) is None
    assert outer_edge_at(QPoint(-1, 40), left, [left, right]) == "right"
    assert outer_edge_at(QPoint(-1280, 300), left, [left, right]) == "left"
    assert outer_edge_at(QPoint(998, 300), right, [left, right]) == "right"
    assert outer_edge_at(QPoint(900, 300), right, [left, right]) is None
    pos, strip = dock_geometry(left, QSize(350, 460), "right", -10, 1000)
    assert pos == QPoint(-350, 0) and strip.width() == 9 and strip.right() == -1
    assert strip.height() == 116 and strip.bottom() == 459
    assert QRect(pos, QSize(350, 460)).contains(strip)
    # A short work area still contains the whole shadow on either side.
    short = QRect(-30, -40, 8, 80)
    for side in ("left", "right"):
        pos, strip = dock_geometry(short, QSize(350, 460), side, 200, -100)
        assert pos == short.topLeft() and strip == short


@pytest.mark.parametrize("side", ["left", "right"])
def test_edge_button_shows_shadow_and_hover_peeks_without_activation(window, qt, monkeypatch, side):
    from PySide6.QtCore import QPoint, Qt
    from splitpaste import edge_dock

    native = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", native)
    timer = [0.0]
    pointer = [QPoint(-2000, -2000)]
    monkeypatch.setattr(edge_dock, "monotonic", lambda: timer[0])
    monkeypatch.setattr(edge_dock, "QCursor", SimpleNamespace(pos=lambda: pointer[0]))
    monkeypatch.setattr(edge_dock, "left_button_held", lambda: False)
    monkeypatch.setattr(edge_dock, "_motion_enabled", lambda: False)
    window._config.always_on_top = False
    window.move(140, 120)
    window.show()
    window._dock_buttons[side].click()
    dock = window._edge
    dock._timer.stop()
    assert dock.side == side and dock.collapsed and dock.handle.isVisible() and not window.isVisible()
    assert dock._motion is None
    area = window.screen().availableGeometry()
    marker = dock.handle.geometry()
    assert (marker.left() if side == "left" else marker.right()) == (area.left() if side == "left" else area.right())
    assert marker.width() == 9 and marker.height() == 116
    assert dock.handle.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

    # The added length is active, but a fleeting pass does not open it.
    outside = QPoint(-2000, -2000)
    pointer[0] = QPoint(marker.center().x(), marker.bottom())
    dock._poll()
    timer[0] = 0.029
    dock._poll()
    assert dock.collapsed
    pointer[0] = outside
    dock._poll()
    pointer[0] = QPoint(marker.center().x(), marker.top())
    timer[0] = 0.100
    dock._poll()
    timer[0] = 0.129
    dock._poll()
    assert dock.collapsed
    timer[0] = 0.131
    dock._poll()
    assert window.isVisible() and not dock.collapsed and not dock.handle.isVisible()
    assert native.call_args.kwargs == {"always_on_top": False, "no_activate": True}
    pointer[0] = outside
    timer[0] = 0.400
    dock._poll()
    timer[0] = 0.559
    dock._poll()
    assert window.isVisible()
    pointer[0] = window.frameGeometry().center()
    dock._poll()
    pointer[0] = outside
    timer[0] = 0.600
    dock._poll()
    timer[0] = 0.759
    dock._poll()
    assert window.isVisible()
    timer[0] = 0.761
    dock._poll()
    assert not window.isVisible() and dock.handle.isVisible()

    dock.handle.detach.emit()
    assert not dock.active and not dock.handle.isVisible() and window.isVisible()


def test_drag_docks_when_pointer_hits_outer_edge_not_when_panel_touches(window, qt, monkeypatch):
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from splitpaste import edge_dock

    monkeypatch.setattr(edge_dock, "_motion_enabled", lambda: False)
    monkeypatch.setattr(app, "apply_no_activate_style", Mock())
    window.show()
    area = window.screen().geometry()
    window.move(area.left() + 130, area.top() + 60)
    left = Qt.MouseButton.LeftButton
    none = Qt.MouseButton.NoButton
    mods = Qt.KeyboardModifier.NoModifier
    local = QPointF(30, 12)

    def event(kind, global_pos, button, buttons):
        return QMouseEvent(kind, local, QPointF(global_pos), button, buttons, mods)

    start = window.pos() + QPoint(30, 12)
    window.mousePressEvent(event(QEvent.Type.MouseButtonPress, start, left, left))
    panel_only = QPoint(area.left() + 30, start.y())
    window.mouseMoveEvent(event(QEvent.Type.MouseMove, panel_only, none, left))
    assert window.x() == area.left() and not window._drag_dock_timer.isActive()
    window.mouseReleaseEvent(event(QEvent.Type.MouseButtonRelease, panel_only, left, none))
    assert not window._edge.active

    start = window.pos() + QPoint(30, 12)
    window.mousePressEvent(event(QEvent.Type.MouseButtonPress, start, left, left))
    edge = QPoint(area.left(), start.y())
    window.mouseMoveEvent(event(QEvent.Type.MouseMove, edge, none, left))
    assert window._drag_dock_timer.isActive()
    window.mouseReleaseEvent(event(QEvent.Type.MouseButtonRelease, edge, left, none))
    assert window._edge.side == "left" and window._edge.collapsed and not window.isVisible()
    window._leave_edge(reveal=True)


@pytest.mark.parametrize("pinned", [False, True])
def test_settings_remains_non_topmost_and_pauses_edge_auto_hide(window, qt, monkeypatch, pinned):
    from PySide6.QtCore import QTimer, Qt
    from splitpaste import edge_dock

    monkeypatch.setattr(edge_dock, "_motion_enabled", lambda: False)
    native = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", native)
    window._config.always_on_top = pinned
    window.show()
    window._dock_buttons["right"].click()
    window._edge._timer.stop()
    window._edge._reveal()
    observed = []

    def inspect():
        dialog = window._settings_dialog
        observed.append((dialog.isVisible(), dialog.parent() is None,
                         bool(dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint),
                         native.call_args.kwargs["always_on_top"], window._edge._paused))
        window._edge._poll()
        observed.append(window.isVisible())
        dialog.reject()

    QTimer.singleShot(0, inspect)
    window.settings_btn.click()
    assert observed == [(True, True, False, False, True), True]
    assert native.call_args.kwargs == {"always_on_top": pinned, "no_activate": True}
    assert not window._edge._paused
    window._leave_edge()


@pytest.mark.parametrize("side", ["left", "right"])
def test_animated_edge_clips_to_screen_and_reverses_on_reentry(window, qt, monkeypatch, side):
    from PySide6.QtCore import QPoint
    from splitpaste import edge_dock

    native = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", native)
    tick = [0.0]
    pointer = [QPoint(-10000, -10000)]
    monkeypatch.setattr(edge_dock, "monotonic", lambda: tick[0])
    monkeypatch.setattr(edge_dock, "QCursor", SimpleNamespace(pos=lambda: pointer[0]))
    monkeypatch.setattr(edge_dock, "left_button_held", lambda: False)
    monkeypatch.setattr(edge_dock, "_motion_enabled", lambda: True)
    window._config.always_on_top = False
    window.move(140, 120)
    window.show()
    window._dock_buttons[side].click()
    dock = window._edge
    dock._timer.stop()
    assert window.isVisible() and dock._motion == "closing" and not dock.handle.isVisible()
    dock._animation.setCurrentTime(dock._animation.duration())
    assert dock.collapsed and not window.isVisible() and dock.handle.isVisible()

    pointer[0] = dock.handle.geometry().center()
    dock._poll()
    tick[0] = 0.12
    dock._poll()
    assert dock._motion == "opening" and window.isVisible()
    assert dock._animation.duration() == 115
    assert native.call_args.kwargs == {"always_on_top": False, "no_activate": True}
    dock._animation.setCurrentTime(25)
    assert 0 < window.windowOpacity() < dock._opacity
    clipped = window.mask().boundingRect()
    assert not clipped.isEmpty() and clipped.width() < window.width()
    assert dock._area.contains(clipped.translated(window.pos()))
    dock._animation.setCurrentTime(dock._animation.duration())
    assert dock._motion is None and window.mask().isEmpty() and not dock.handle.isVisible()

    pointer[0] = QPoint(-10000, -10000)
    tick[0] = 1.0
    dock._poll()
    tick[0] = 1.35
    dock._poll()
    assert dock._motion == "closing" and window.isVisible()
    assert dock._animation.duration() == 105
    dock._animation.setCurrentTime(80)
    current_pos, current_opacity = window.pos(), window.windowOpacity()
    pointer[0] = dock.handle.geometry().center()
    dock._poll()
    assert dock._motion == "opening" and window.isVisible()
    assert 45 <= dock._animation.duration() < 115
    assert window.pos() == current_pos and abs(window.windowOpacity() - current_opacity) < 0.01
    dock._animation.setCurrentTime(dock._animation.duration())
    assert not dock.collapsed and window.mask().isEmpty() and not dock.handle.isVisible()
    window._leave_edge()


def test_settings_pauses_in_flight_edge_animation(window, qt, monkeypatch):
    from PySide6.QtCore import QTimer
    from splitpaste import edge_dock

    monkeypatch.setattr(app, "apply_no_activate_style", Mock())
    monkeypatch.setattr(edge_dock, "_motion_enabled", lambda: True)
    window.show()
    window._dock_buttons["right"].click()
    dock = window._edge
    dock._timer.stop()
    dock._animation.setCurrentTime(dock._animation.duration())
    dock._reveal()
    dock._animation.setCurrentTime(45)
    assert dock._motion == "opening"
    observed = []

    def inspect():
        observed.append((dock._paused, dock._motion, window.isVisible(), window.mask().isEmpty()))
        window._settings_dialog.reject()

    QTimer.singleShot(0, inspect)
    window.settings_btn.click()
    assert observed == [(True, None, True, True)]
    assert not dock._paused and window.isVisible()
    window._leave_edge()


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
    from splitpaste import themes
    assert [dialog.theme_combo.itemData(i) for i in range(dialog.theme_combo.count())] == [*themes.BUILTINS, "custom"]
    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData(key))
    assert dialog.styleSheet() == app.get_stylesheet(key)
    dialog._on_save()
    target = tmp_path / "settings.json"
    save_config(dialog.result_config(), target)
    assert load_config(target).theme == key
    dialog.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_excel_grid_release(window, monkeypatch, qt):
    window._config.excel_preview = False  # Ensure the existing direct-write opt-out still works.
    from PySide6.QtCore import Qt, QPoint
    from PySide6.QtTest import QTest
    monkeypatch.setattr(app.excel, "is_excel_copy", lambda: True)
    write = Mock(return_value="ok")
    monkeypatch.setattr(app.excel, "paste_cells", write)
    clipboard = app.QApplication.clipboard()
    clipboard.text.return_value = 'A\tB\tC\r\nD\t\t"X\nY"\r\n'
    window._config.auto_listen = True
    window._on_clipboard_changed()
    monkeypatch.setattr(app, "apply_no_activate_style", Mock())
    window.resize(520, 620)
    window.show()
    qt.processEvents()
    grid = window.items_container.findChild(app.excel.ExcelGrid)
    view = grid.viewport()
    def point(r, c):
        return grid.visualRect(grid.model().index(r, c)).center()

    QTest.mousePress(view, Qt.LeftButton, pos=point(0, 1))
    write.assert_not_called()
    QTest.mouseRelease(view, Qt.LeftButton, pos=point(0, 1))
    write.assert_called_once_with([["B"]], 43210)
    write.reset_mock()
    QTest.mousePress(view, Qt.LeftButton, pos=point(1, 2))
    QTest.mouseMove(view, point(0, 1))
    write.assert_not_called()
    QTest.mouseRelease(view, Qt.LeftButton, pos=point(0, 1))
    write.assert_called_once_with([["B", "C"], ["", "X\nY"]], 43210)
    write.reset_mock()
    QTest.mouseClick(view, Qt.RightButton, pos=point(0, 0))
    QTest.mousePress(view, Qt.LeftButton, pos=point(0, 0))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(-10, 2))
    window.paste_next_item()
    write.assert_not_called()
    clipboard.setText.assert_not_called()
    win_input.send_paste.assert_not_called()


def test_excel_target_guard(monkeypatch):
    excel = app.excel
    monkeypatch.setattr(win_input, "IS_WINDOWS", True)
    get_window = Mock(return_value=None)
    monkeypatch.setattr(excel, "_excel_window", get_window)
    assert "请先" in excel.paste_cells([["A"]], 42)
    target = SimpleNamespace(MergeCells=False, NumberFormat="General", Value2=None)
    sheet = Mock()
    sheet.Range.return_value = target
    cell = SimpleNamespace(Row=5, Column=26, Address="$Z$5", Worksheet=sheet)
    get_window.return_value = SimpleNamespace(ActiveCell=cell)
    monkeypatch.setattr(win_input, "foreground_window", lambda: 43)
    rows = [["001", "=2+3"], ["", "'D"]]
    assert "取消" in excel.paste_cells(rows, 42)
    assert target.NumberFormat == "General"
    assert target.Value2 is None
    monkeypatch.setattr(win_input, "foreground_window", lambda: 42)
    assert "已写入" in excel.paste_cells(rows, 42)
    sheet.Range.assert_called_with("$Z$5", "AA6")
    assert target.NumberFormat == "@"
    assert target.Value2 == (("001", "=2+3"), (None, "'D"))


def test_excel_preview_declines_changed_sheet_without_writing(monkeypatch):
    excel = app.excel
    target = SimpleNamespace(MergeCells=False, Value2=None)
    sheet = Mock()
    sheet.Name = "Demo"
    sheet.Parent.FullName = "Workbook.xlsx"
    sheet.Range.return_value = target
    cell = SimpleNamespace(Row=5, Column=26, Address="$Z$5", Worksheet=sheet)
    monkeypatch.setattr(win_input, "IS_WINDOWS", True)
    monkeypatch.setattr(win_input, "foreground_window", lambda: 42)
    monkeypatch.setattr(excel, "_excel_window", lambda hwnd: SimpleNamespace(ActiveCell=cell))
    rows = [["A", ""], ["C", "D"]]
    preview = excel.preview_cells(rows, 42)
    assert preview.sheet == "Demo" and preview.last == "AA6" and preview.empty_count == 1
    assert target.Value2 is None
    sheet.Name = "Another sheet"
    assert "未写入" in excel.paste_cells(rows, 42, expected=preview)
    assert target.Value2 is None
    sheet.Name = "Demo"
    assert "已写入" in excel.paste_cells(rows, 42, expected=preview)


def test_excel_cells_and_history(tmp_path):
    from splitpaste.history import ClipboardHistory
    text = 'A\t"b\tc"\t\r\n\t"say ""hi"""\t\r\n'
    assert app.excel.parse_cells(text) == [["A", "b\tc", ""], ["", 'say "hi"', ""]]
    history = ClipboardHistory()
    history.add(text)
    history.add(text, excel=True)
    path = tmp_path / "test.json"
    history.save(path)
    history.load(path)
    assert [e.excel for e in history.entries] == [True, False]


@pytest.mark.parametrize("theme", [*THEMES, "custom"])
def test_excel_grid_layout(qt, theme):
    from PySide6.QtCore import Qt, QItemSelection, QItemSelectionModel
    rows = [["A", "B", "12", "1,200.00"]] * 10
    grid = app.excel.ExcelGrid(rows, app.palette(theme), None)
    grid.setAttribute(Qt.WA_DontShowOnScreen)
    grid.show()
    model = grid.model()
    block = QItemSelection(model.index(0, 1), model.index(2, 2))
    grid.selectionModel().select(block, QItemSelectionModel.Select)
    assert model.index(0, 3).data(Qt.TextAlignmentRole) & Qt.AlignRight
    for width in (400, 240, 400):
        grid.resize(width, grid.height())
        qt.processEvents()
        assert not grid.grab().isNull()
        assert grid.horizontalScrollBar().isVisible() == (width == 240)
        assert grid.verticalScrollBar().isVisible()
        assert grid.viewport().height() == 7 * grid.rowHeight(0)
        assert len(grid.selectedIndexes()) == 6
    grid.close()
    grid.deleteLater()


def test_custom_delimiter_settings_and_toggle(window, qt, tmp_path):
    dialog = app.SettingsDialog(window._config)
    dialog.custom_delim_edit.setText("||")
    dialog.chk_literal.setChecked(True)
    dialog._on_save()
    path = tmp_path / "settings.json"
    save_config(dialog.result_config(), path)
    window._config = load_config(path)
    window._apply_config_to_ui()
    window.add_clipboard_text("A|B||C,D")
    assert list(window._target_texts.values()) == ["A|B", "C", "D"]
    window.custom_buttons["||"].click()
    assert list(window._target_texts.values()) == ["A|B||C", "D"]
    window.custom_buttons["||"].click()
    assert list(window._target_texts.values()) == ["A|B", "C", "D"]
    dialog.deleteLater()


@pytest.mark.parametrize("kind", ["files", "image", "missing"])
def test_media_roundtrip(window, tmp_path, kind):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QImage
    clipboard = app.QApplication.clipboard()
    mime = QMimeData()
    mime.setText("do not paste this")
    if kind == "image":
        image = QImage(55, 24, QImage.Format_ARGB32)
        image.fill(0xFF55AA88)
        mime.setImageData(image)
    else:
        paths = [tmp_path / "a,b.png", tmp_path / "file two.txt"]
        for path in paths:
            path.touch()
        mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    clipboard.mimeData.return_value = mime
    window._config.auto_listen = True
    window._on_clipboard_changed()
    entry = window._history.entries[0]
    assert entry.media and len(window._flat_targets) == 1
    history = tmp_path / "saved.json"
    window._history.save(history)
    assert not history.exists()
    if kind == "missing":
        paths[0].rename(tmp_path / "renamed.png")
    window._card_buttons[window._flat_targets[0]].click()
    clipboard.setText.assert_not_called()
    if kind == "missing":
        clipboard.setMimeData.assert_not_called()
        assert not window._queue.jobs
        win_input.send_paste.assert_not_called()
        return
    output = clipboard.setMimeData.call_args.args[0]
    assert not output.hasFormat("text/plain")
    if kind == "image":
        assert output.imageData() == image
    else:
        assert output.urls() == mime.urls()
    window._queue._step()
    window._queue._step()
    win_input.send_paste.assert_called_once()
    win_input.send_post_key.assert_not_called()
    assert entry.pasted_indices == {0}


def test_denied_pipe_still_starts(tmp_path):
    import subprocess
    import sys
    code = """
from splitpaste import app
from pathlib import Path
import sys
class Denied(app.QLocalServer):
    def listen(self, name):
        return False
    def errorString(self):
        return "access denied"
app.QLocalServer = Denied
app.get_app_data_dir = lambda: Path(sys.argv[1])
app.migrate_legacy_data = lambda: []
app.load_config = lambda **kwargs: app.AppConfig(auto_listen=False, enable_hotkeys=False)
app.SplitPasteWindow._setup_tray = lambda self: None
app.SplitPasteWindow._connect_clipboard = lambda self: None
app.SplitPasteWindow._save_current_config = lambda self: None
def show(self):
    print("started", flush=True)
    app.QTimer.singleShot(0, app.QApplication.quit)
app.SplitPasteWindow.show_with_animation = show
sys.exit(app.run())
"""
    env = dict(os.environ, TEMP=str(tmp_path), TMP=str(tmp_path), APPDATA=str(tmp_path), QT_QPA_PLATFORM="offscreen")
    result = subprocess.run([sys.executable, "-B", "-c", code, str(tmp_path)],
                            env=env, capture_output=True, timeout=12, check=True)
    assert b"started" in result.stdout
    assert "QLocalServer.listen: access denied" in (tmp_path / "startup.log").read_text(encoding="utf8")


@pytest.mark.skipif(not win_input.IS_WINDOWS, reason="Win32 styles")
def test_unpin_allows_taskbar_activation(window, monkeypatch):
    styles = {win_input.GWL_STYLE: 0, win_input.GWL_EXSTYLE: 0}
    user32 = Mock()
    monkeypatch.setattr(win_input, "_GetWindowLongPtr", lambda hwnd, key: styles[key])
    monkeypatch.setattr(win_input, "_SetWindowLongPtr", lambda hwnd, key, value: styles.update({key: value}))
    monkeypatch.setattr(win_input, "user32", user32)
    for pinned in (True, False, True):
        window._on_toggle_pin(pinned)
        assert styles[win_input.GWL_STYLE] & win_input.WS_MINIMIZEBOX
        ex = styles[win_input.GWL_EXSTYLE]
        assert ex & win_input.WS_EX_TOOLWINDOW
        assert not (ex & win_input.WS_EX_APPWINDOW)
        assert bool(ex & win_input.WS_EX_NOACTIVATE) == pinned
        assert not (ex & win_input.WS_EX_TOPMOST)
        expected_after = win_input.HWND_TOPMOST if pinned else win_input.HWND_NOTOPMOST
        assert user32.SetWindowPos.call_args.args[1] == expected_after


def test_hide_without_tray_keeps_window_visible(window, monkeypatch):
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    hide = Mock()
    monkeypatch.setattr(window, "hide", hide)
    window.show()
    window._animate_hide()
    assert window.isVisible()
    assert window._anim_group is None
    assert "系统托盘不可用" in window.status_label.text()
    hide.assert_not_called()


def test_rotation_refreshes_existing_excel_grid_without_losing_batch(window):
    first = window.add_clipboard_text("A,B")
    first.pasted_indices.add(0)
    entry = window.add_clipboard_text("1\t2\n3\t4", is_excel=True)
    old_frame = window._group_frames[entry.entry_id][1]
    old_grid = old_frame.findChild(app.excel.ExcelGrid)
    assert old_grid is not None
    theme = window._config.theme
    window._config.rotation_queue = [theme, "dark"]
    window._advance_theme_rotation(save=False)
    new_frame = window._group_frames[entry.entry_id][1]
    new_grid = new_frame.findChild(app.excel.ExcelGrid)
    assert window._config.theme == "dark"
    assert new_grid is not None and new_grid is not old_grid
    assert new_grid.styleSheet() != old_grid.styleSheet()
    assert window._active_entry_id == entry.entry_id and first.pasted_indices == {0}


@pytest.mark.parametrize("pinned", [False, True])
def test_tray_reveal_raises_without_activation_then_restores_pin(window, monkeypatch, pinned):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QSystemTrayIcon

    style = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", style)
    window._config.always_on_top = pinned
    assert not window.isVisible()
    window._on_tray_activated(QSystemTrayIcon.ActivationReason.Trigger)
    assert window.isVisible()
    assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert style.call_args.kwargs == {"always_on_top": True, "no_activate": True}
    assert window._tray_reveal_timer.isActive()

    window._on_tray_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
    assert window.isVisible()
    assert not app.QApplication.clipboard().mimeData.called
    window._finish_tray_reveal()
    assert not window._tray_reveal_timer.isActive()
    assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating) == pinned
    assert style.call_args.kwargs == {"always_on_top": pinned, "no_activate": pinned}
    assert window._config.always_on_top == pinned


def test_open_settings_cancels_tray_raise_without_covering_dialog(window, monkeypatch):
    from PySide6.QtCore import QTimer

    style = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", style)
    window._config.always_on_top = True
    window._reveal_from_tray()
    assert window._tray_revealing
    seen = []

    def check():
        seen.append((window._tray_revealing, style.call_args.kwargs["always_on_top"]))
        style.reset_mock()
        window._reveal_from_tray()
        seen.append(style.call_count)
        window._settings_dialog.reject()

    QTimer.singleShot(0, check)
    window.open_settings()
    assert seen == [(False, False), 0]
    assert style.call_args.kwargs["always_on_top"] is True


def test_closing_settings_reasserts_z_order_for_pinned_and_unpinned(window, qt, monkeypatch):
    from PySide6.QtCore import QTimer

    style = Mock()
    raise_normal = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", style)
    monkeypatch.setattr(win_input, "raise_window_without_activating", raise_normal)
    window.show()

    # Case 1: always_on_top=True -> reasserts topmost after modal dialog teardown
    window._config.always_on_top = True
    QTimer.singleShot(0, lambda: window._settings_dialog.accept())
    window.open_settings()
    style.reset_mock()
    raise_normal.reset_mock()
    qt.processEvents()
    assert style.called
    assert style.call_args.kwargs["always_on_top"] is True
    raise_normal.assert_not_called()

    # Case 2: always_on_top=False -> raises above normal windows without activating
    window._config.always_on_top = False
    QTimer.singleShot(0, lambda: window._settings_dialog.accept())
    window.open_settings()
    style.reset_mock()
    raise_normal.reset_mock()
    qt.processEvents()
    raise_normal.assert_called_once_with(int(window.winId()))


def test_hide_cancels_pending_tray_raise(window, monkeypatch):
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    style = Mock()
    monkeypatch.setattr(app, "apply_no_activate_style", style)
    window._config.always_on_top = False
    window._reveal_from_tray()
    window._animate_hide()
    assert not window._tray_revealing
    assert not window._tray_reveal_timer.isActive()
    assert style.call_args.kwargs == {"always_on_top": False, "no_activate": False}
    window._anim_group.setCurrentTime(window._anim_group.duration())
    assert not window.isVisible()


def test_right_click_feedback_without_paste(window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    entry = window.add_clipboard_text("a,b")
    card = window._card_buttons[entry.entry_id, 0]
    assert "左键粘贴" in card.toolTip() and "右键" in card.toolTip()
    QTest.mouseClick(card, Qt.RightButton)
    assert entry.pasted_indices == {0}
    assert "手动标记" in window.status_label.text()
    assert "未发送粘贴" in window.status_label.text()
    QTest.mouseClick(card, Qt.RightButton)
    assert not entry.pasted_indices and "已取消" in window.status_label.text()
    assert not window._queue.jobs
    win_input.send_paste.assert_not_called()
    app.QApplication.clipboard().setText.assert_not_called()


def test_import_preview_and_save(qt, monkeypatch, tmp_path):
    from pathlib import Path
    from splitpaste import settings_dialog, themes
    source = Path(__file__).parents[1] / "assets" / "jade-coast.json"
    dialog = app.SettingsDialog(AppConfig())
    monkeypatch.setattr(settings_dialog.QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    dialog._import_theme()
    assert dialog.theme_combo.currentData() == "jade_coast"
    assert "#006E67" in dialog.styleSheet()
    assert dialog.result_config().theme == "light"
    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("custom"))
    assert dialog._paint_appearance is not None
    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("jade_coast"))
    assert dialog._paint_appearance is None
    assert "#006E67" in dialog.styleSheet()
    dialog._on_save()
    save_config(dialog.result_config())
    assert load_config().theme == "jade_coast"
    dialog.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    monkeypatch.setenv("APPDATA", str(tmp_path / "empty"))
    themes.reload_themes()


def test_multiple_delimiters_editor_toggle_and_remove(window, qt, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    dialog = app.SettingsDialog(window._config)
    dialog.tabs.setCurrentIndex(1)
    dialog.show()
    for token in ("|", "||", "-->", "*", "|"):
        dialog.custom_delim_edit.setText(token)
        QTest.keyClick(dialog.custom_delim_edit, Qt.Key_Return)
        assert dialog.isVisible()
    assert dialog.delimiter_list.count() == 4
    dialog.delimiter_list.setCurrentRow(3)
    dialog._remove_delimiter()
    dialog.chk_literal.setChecked(False)
    dialog.custom_delim_edit.setText("、/")
    dialog._add_delimiters()
    dialog.text_limit_spin.setValue(9000)
    dialog._on_save()
    save_config(dialog.result_config())
    window._config = load_config()
    window._apply_config_to_ui()
    assert window._config.text_limit == 9000
    assert list(window.custom_buttons) == ["|", "||", "-->", "、", "/"]
    window.add_clipboard_text("a||b|c-->d、e/f")
    assert list(window._target_texts.values()) == list("abcdef")
    window.custom_buttons["|"].click()
    assert list(window._target_texts.values()) == ["a", "b|c", "d", "e", "f"]
    save_config(window._config)
    assert load_config().delimiter_states() == {"|": False, "||": True, "-->": True, "、": True, "/": True}
    dialog.deleteLater()


def test_delimiter_list_uses_wrapped_horizontal_chips(window, qt):
    from PySide6.QtWidgets import QListWidget
    from splitpaste.settings_dialog import CheckIndicatorDelegate, DelimiterChipDelegate

    dialog = app.SettingsDialog(window._config)
    lst = dialog.delimiter_list
    assert lst.flow() == QListWidget.Flow.LeftToRight
    assert lst.isWrapping() is True
    assert lst.resizeMode() == QListWidget.ResizeMode.Adjust
    assert lst.movement() == QListWidget.Movement.Static
    assert isinstance(lst.itemDelegate(), DelimiterChipDelegate)

    dialog._append_delimiter("、", True)
    dialog._append_delimiter("/", False)
    assert CheckIndicatorDelegate._is_checked(lst.model().index(0, 0)) is True
    assert CheckIndicatorDelegate._is_checked(lst.model().index(1, 0)) is False
    dialog.deleteLater()


@pytest.mark.parametrize("excel_source", [False, True])
def test_large_text_one_card_exact_paste(window, monkeypatch, excel_source):
    from splitpaste import splitter
    monkeypatch.setattr(app.excel, "parse_cells", Mock(side_effect=AssertionError))
    monkeypatch.setattr(splitter, "build_delimiter_pattern", Mock(side_effect=AssertionError))
    raw = "  001,\t你好\r\n" * 100000 + "  "
    entry = window.add_clipboard_text(raw, is_excel=excel_source)
    window.btn_tab.click()
    assert len(window._card_buttons) == 1
    card = window._card_buttons[entry.entry_id, 0]
    assert len(card.toolTip()) < 600
    assert card.full_text is raw
    window.paste_next_item()
    assert app.QApplication.clipboard().setMimeData.call_args.args[0].text() == raw
    window._queue._step()
    win_input.send_paste.assert_called_once()


def test_dense_text_protection_and_page_navigation(window, qt):
    from PySide6.QtCore import QTimer
    raw = "test, " * 900
    window.add_clipboard_text(raw)
    assert list(window._target_texts.values()) == [raw]
    pages = []
    def inspect():
        dialog = qt.activeModalWidget()
        viewer = dialog.findChild(app.QPlainTextEdit)
        pages.append(viewer.toPlainText())
        next(b for b in dialog.findChildren(app.QPushButton) if b.text() == "下一页").click()
        pages.append(viewer.toPlainText())
        dialog.reject()
    QTimer.singleShot(0, inspect)
    window._view_raw(raw)
    assert pages == [raw[:4096], raw[4096:]]


def test_theme_guide_folder_and_export(qt, tmp_path, monkeypatch):
    from PySide6.QtCore import QTimer
    from splitpaste import settings_dialog
    dialog = app.SettingsDialog(AppConfig())
    opened = Mock(return_value=True)
    monkeypatch.setattr(settings_dialog.QDesktopServices, "openUrl", opened)
    dialog._open_theme_folder()
    from pathlib import Path
    assert Path(opened.call_args.args[0].toLocalFile()) == tmp_path / "SplitPaste" / "themes"
    output = tmp_path / "example.json"
    monkeypatch.setattr(settings_dialog.QFileDialog, "getSaveFileName", lambda *a: (str(output), ""))
    texts = []
    def inspect():
        guide = qt.activeModalWidget()
        texts.append(guide.findChild(settings_dialog.QTextBrowser).toPlainText())
        next(b for b in guide.findChildren(app.QPushButton) if "另存示例" in b.text()).click()
        guide.reject()
    QTimer.singleShot(0, inspect)
    dialog._show_theme_import()
    assert "色板字段" in texts[0] and "jade_coast" in texts[0]
    assert output.read_bytes() == (Path(__file__).parents[1] / "assets/jade-coast.json").read_bytes()
    dialog.deleteLater()



def test_paste_rejects_other_windows_in_this_process(window, monkeypatch):
    window.add_clipboard_text("A,B")
    monkeypatch.setattr(win_input, "external_window", lambda hwnd: False)
    window.paste_next_item()
    assert not window._queue.jobs
    app.QApplication.clipboard().setMimeData.assert_not_called()
    win_input.send_paste.assert_not_called()


@pytest.mark.parametrize("after_paste", [False, True])
def test_paste_detects_native_focus_change_inside_same_window(window, monkeypatch, after_paste):
    focus = [100]
    monkeypatch.setattr(win_input, "window_focus", lambda hwnd: focus[0])
    entry = window.add_clipboard_text("A,B")
    window.paste_next_item()
    queue = window._queue
    if after_paste:
        queue._step()
    focus[0] = 101
    queue._step()
    win_input.send_post_key.assert_not_called()
    assert not entry.pasted_indices and not queue.jobs
    assert win_input.send_paste.call_count == int(after_paste)
    if after_paste:
        assert queue.attention is not None
        assert not queue.resolve("navigate")
        assert not queue.resolve("resend")
        assert queue.resolve("confirm")
    else:
        assert queue.attention is None


def test_window_handle_kept_for_unaffected_group_on_copy_and_collapse(window):
    oldest = window.add_clipboard_text("A,B")
    current = window.add_clipboard_text("C,D")
    oldest_frame = window._group_frames[oldest.entry_id][1]
    oldest_card = window._card_buttons[oldest.entry_id, 0]
    window.add_clipboard_text("E,F")
    assert window._group_frames[oldest.entry_id][1] is oldest_frame
    assert window._card_buttons[oldest.entry_id, 0] is oldest_card
    window._toggle_group_collapsed(current.entry_id)
    assert window._group_frames[oldest.entry_id][1] is oldest_frame
    assert window._card_buttons[oldest.entry_id, 0] is oldest_card
    window._delete_history_entry(current.entry_id)
    assert current.entry_id not in window._group_frames
    assert window._history.get(current.entry_id) is None


def test_excel_bounded_grid_uses_raw_text_when_too_large(window):
    text = "\t".join("x" for _ in range(257))
    assert app.excel.parse_cells(text) == []
    assert len(app.excel.parse_cells("x\n" * 2000)) == 2000
    assert app.excel.parse_cells("x\n" * 2001) == []
    assert app.excel.parse_cells(("x\t" * 249 + "\n") * 101) == []
    entry = window.add_clipboard_text(text, is_excel=True)
    assert entry.entry_id in window._raw_ids and not entry.use_grid(window.current_split_options())
    assert window._target_texts[entry.entry_id, 0] == text


def test_excel_default_preview_shows_target_details_and_requires_confirmation(window, monkeypatch):
    assert window._config.excel_preview
    book = r"C:\fake\Workbook.xlsx"
    preview = app.excel.PastePreview(43210, book, "Example", "$B$3", "C4", 2)
    monkeypatch.setattr(app.excel, "preview_cells", Mock(return_value=preview))
    write = Mock(return_value="ok")
    monkeypatch.setattr(app.excel, "paste_cells", write)
    window._paste_excel([["A", ""], ["", "D"]])
    assert "Workbook.xlsx" in window._excel_label.text()
    assert "Example" in window._excel_label.text()
    assert "$B$3:C4" in window._excel_label.text()
    assert "2 个空单元格" in window._excel_label.text()
    write.assert_not_called()
    window._confirm_excel()
    write.assert_called_once_with([["A", ""], ["", "D"]], 43210, expected=preview)


def test_click_only_edge_and_tray_reveal_without_reading(window, monkeypatch):
    from PySide6.QtCore import QPoint
    from splitpaste import edge_dock

    t = [0.]
    cursor = [QPoint(-1200, -1200)]
    monkeypatch.setattr(edge_dock, "monotonic", lambda: t[0])
    monkeypatch.setattr(edge_dock, "QCursor", SimpleNamespace(pos=lambda: cursor[0]))
    monkeypatch.setattr(edge_dock, "left_button_held", lambda: False)
    monkeypatch.setattr(edge_dock, "_motion_enabled", lambda: False)
    monkeypatch.setattr(app, "apply_no_activate_style", Mock())
    read = Mock()
    monkeypatch.setattr(window, "load_from_clipboard", read)
    window._edge.set_click_to_open(True)
    window.show()
    window._dock_buttons["left"].click()
    dock = window._edge
    dock._timer.stop()
    assert dock.collapsed
    cursor[0] = dock.handle.geometry().center()
    dock._poll()
    t[0] = 0.2
    dock._poll()
    assert dock.collapsed
    dock.handle.reveal.emit()
    assert not dock.collapsed and dock.side == "left"
    dock._settle_closed(cursor[0])
    window._reveal_from_tray()
    assert not dock.collapsed and dock.side == "left"
    read.assert_not_called()
    dock._settle_closed(cursor[0])
    window._hotkey_split_and_show()
    assert not dock.collapsed and dock.side == "left"
    read.assert_called_once_with(force=True)
    window._leave_edge()


def test_offscreen_recovery_keeps_negative_monitor_layout():
    from PySide6.QtCore import QPoint, QRect, QSize
    from splitpaste.edge_dock import clamp_position

    left = QRect(-1280, 0, 1280, 960)
    right = QRect(0, 100, 1920, 980)
    size = QSize(316, 480)
    assert clamp_position(QPoint(-1200, 50), size, [left, right]) == QPoint(-1200, 50)
    assert clamp_position(QPoint(3800, 1100), size, [left, right]) == QPoint(1604, 600)
    assert clamp_position(QPoint(-3500, -100), size, [left, right]) == QPoint(-1280, 0)



def test_busy_clipboard_automatically_retries_only_once_ready(window, monkeypatch):
    from PySide6.QtTest import QTest

    window._config.auto_listen = True
    clipboard = app.QApplication.clipboard()
    clipboard.mimeData.return_value = None
    clipboard.text.return_value = "synthetic,clipboard"
    gate = Mock(side_effect=[win_input.ClipboardBusyError(), True])
    monkeypatch.setattr(app, "clipboard_capture_allowed", gate)
    window._on_clipboard_changed()
    assert window._clipboard_retry_timer.isActive()
    clipboard.mimeData.assert_not_called()
    clipboard.text.assert_not_called()
    QTest.qWait(40)
    assert [entry.raw_text for entry in window._history.entries] == ["synthetic,clipboard"]
    assert gate.call_count == 2
    assert not window._clipboard_retry_timer.isActive()


@pytest.mark.parametrize("reason", ["changed", "paused", "private", "still_busy"])
def test_busy_clipboard_retry_never_reads_a_new_or_private_snapshot(window, monkeypatch, reason):
    from PySide6.QtTest import QTest

    window._config.auto_listen = True
    seq = [55]
    monkeypatch.setattr(app, "clipboard_sequence", lambda: seq[0])
    gate = Mock(side_effect=(win_input.ClipboardBusyError() if reason == "still_busy" else
                             [win_input.ClipboardBusyError(), False]))
    monkeypatch.setattr(app, "clipboard_capture_allowed", gate)
    clipboard = app.QApplication.clipboard()
    window.load_from_clipboard(force=reason in ("private", "still_busy"))
    assert window._clipboard_retry is not None
    if reason == "changed":
        seq[0] = 56
    elif reason == "paused":
        window._config.auto_listen = False
    QTest.qWait(120)
    assert not window._history.entries and not window._clipboard_retry_timer.isActive()
    assert gate.call_count == {"changed": 1, "paused": 1, "private": 2, "still_busy": 4}[reason]
    clipboard.mimeData.assert_not_called()
    clipboard.text.assert_not_called()


def test_next_button_survives_deleted_group(window):
    window._next_target = ("removed", 0)
    window._update_next_button()
    assert "0/0" not in window.next_btn.text()



@pytest.mark.parametrize("row,col,rows", [(1_048_576, 1, [["A"], ["B"]]), (1, 16_384, [["A", "B"]])])
def test_excel_overflow_is_rejected_before_range_lookup(monkeypatch, row, col, rows):
    from splitpaste import excel

    lookup = Mock()
    sheet = SimpleNamespace(Range=lookup)
    cell = SimpleNamespace(Row=row, Column=col, Worksheet=sheet, Address="$A$1")
    monkeypatch.setattr(excel, "_excel_window", lambda _: SimpleNamespace(ActiveCell=cell))
    monkeypatch.setattr(excel.win_input, "IS_WINDOWS", True)
    monkeypatch.setattr(excel.win_input, "foreground_window", lambda: 42)
    assert excel.preview_cells(rows, 42) == excel._EXCEL_BOUNDS_MESSAGE
    assert excel.paste_cells(rows, 42) == excel._EXCEL_BOUNDS_MESSAGE
    lookup.assert_not_called()


def test_excel_allows_last_cell_and_empty_grid_model(window):
    from splitpaste import excel

    lookup = Mock()
    sheet = SimpleNamespace(Range=lookup)
    cell = SimpleNamespace(Row=1_048_576, Column=16_384, Worksheet=sheet, Address="$XFD$1048576")
    assert excel._target_range(SimpleNamespace(ActiveCell=cell), [["A"]])[2] == "XFD1048576"
    lookup.assert_called_once_with("$XFD$1048576", "XFD1048576")
    assert excel.CellModel([], window).columnCount() == 0


def test_clearing_history_discards_delayed_clipboard_snapshot(window, monkeypatch):
    from PySide6.QtTest import QTest

    gate = Mock(side_effect=[win_input.ClipboardBusyError(), True])
    monkeypatch.setattr(app, "clipboard_capture_allowed", gate)
    window.load_from_clipboard(force=True)
    assert window._clipboard_retry is not None
    window._clear_history()
    QTest.qWait(60)
    assert not window._history.entries and window._clipboard_retry is None
    gate.assert_called_once()



def test_alt_click_edits_card_without_injecting_or_altering_origins(window, monkeypatch):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest

    entry = window.add_clipboard_text("first,second")
    key = entry.entry_id, 1
    entry.pasted_indices.add(1)
    card = window._card_buttons[key]

    def edit():
        dialog = window._settings_dialog
        assert dialog is not None
        dialog.findChild(app.QPlainTextEdit).setPlainText("edited")
        dialog.accept()

    QTimer.singleShot(0, edit)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier)
    assert window._target_texts[key] == "edited"
    assert entry.raw_text == "first,second" and 1 not in entry.pasted_indices
    win_input.send_paste.assert_not_called()
    app.QApplication.clipboard().setMimeData.assert_not_called()
    window.add_clipboard_text("first,second")
    assert window._target_texts[key] == "second"


def test_history_search_does_not_change_paste_batch(window):
    from PySide6.QtCore import Qt, QTimer

    older = window.add_clipboard_text("older,Rare-NAME")
    active = window.add_clipboard_text("new,active")
    before = window._next_target
    selected = []

    def lookup():
        dialog = window._settings_dialog
        dialog.findChild(app.QLineEdit).setText("rare-name")
        results = dialog.findChild(app.QListWidget)
        selected.extend(results.item(i).data(Qt.ItemDataRole.UserRole) for i in range(results.count()))
        dialog.accept()

    QTimer.singleShot(0, lookup)
    window._search_history()
    assert selected == [older.entry_id]
    assert window._active_entry_id == active.entry_id and window._next_target == before
    win_input.send_paste.assert_not_called()


def test_recording_suspends_and_resumes_original_global_shortcuts(window, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    unregister = Mock()
    resume = Mock()
    monkeypatch.setattr(window, "_unregister_hotkeys", unregister)
    monkeypatch.setattr(window, "_apply_hotkeys", resume)

    def record(dialog):
        editor = dialog.hotkey_next_edit
        editor.setEnabled(True)
        editor.begin_recording()
        unregister.assert_called_once()
        QTest.keyClick(editor, Qt.Key.Key_F6, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        assert editor.text() == "Ctrl+Shift+F6"
        resume.assert_called_once()
        return app.QDialog.DialogCode.Rejected

    monkeypatch.setattr(app.SettingsDialog, "exec", record)
    window.open_settings()
    assert not window._config.enable_hotkeys


def test_key_value_preset_uses_newlines_and_leaves_excel_grid_intact(window):
    dialog = app.SettingsDialog(AppConfig(auto_listen=False, enable_hotkeys=False, custom_delimiters={":": True}))
    try:
        dialog.split_preset_combo.activated.emit(dialog.split_preset_combo.findData("key_value"))
        assert dialog.chk_key_value.isChecked() and dialog.chk_newline.isChecked()
        assert not dialog.chk_comma.isChecked()
        dialog._on_save()
        options = dialog.result_config().to_split_options()
        assert options.key_value and not options.custom_delimiters
        excel_entry = window.add_clipboard_text("Key: value\t0001", is_excel=True)
        assert excel_entry.grid_rows(options) == [["Key: value", "0001"]]
    finally:
        dialog.deleteLater()


def test_quit_forces_exit_when_ocr_thread_exceeds_timeout(window, qt, monkeypatch):
    import time

    quit_mock = Mock()
    monkeypatch.setattr(app, "QUIT_OCR_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(window._ocr_pool, "activeThreadCount", lambda: 1)
    monkeypatch.setattr(app.QApplication, "quit", quit_mock, raising=False)

    window._finalize_quit()
    quit_mock.assert_not_called()
    deadline = time.monotonic() + 0.5
    while not quit_mock.called and time.monotonic() < deadline:
        qt.processEvents()
        time.sleep(0.01)
    quit_mock.assert_called_once()


def test_shortcut_record_buttons_follow_initial_hotkey_toggle(window):
    dialog = app.SettingsDialog(AppConfig(auto_listen=False, enable_hotkeys=False))
    try:
        assert len(dialog._shortcut_buttons) == 2
        assert all(not btn.isEnabled() for btn in dialog._shortcut_buttons)
        dialog.chk_enable_hotkeys.setChecked(True)
        assert all(btn.isEnabled() for btn in dialog._shortcut_buttons)
        dialog.chk_enable_hotkeys.setChecked(False)
        assert all(not btn.isEnabled() for btn in dialog._shortcut_buttons)
    finally:
        dialog.deleteLater()


def test_recording_resumes_hotkeys_if_settings_closes_abnormally(window, monkeypatch):
    unregister = Mock()
    resume = Mock()
    monkeypatch.setattr(window, "_unregister_hotkeys", unregister)
    monkeypatch.setattr(window, "_apply_hotkeys", resume)

    def abrupt_close(dialog):
        editor = dialog.hotkey_next_edit
        editor.setEnabled(True)
        editor.begin_recording()
        unregister.assert_called_once()
        # Simulate dialog closing without focusOutEvent/hideEvent firing recording_changed(False).
        return app.QDialog.DialogCode.Rejected

    monkeypatch.setattr(app.SettingsDialog, "exec", abrupt_close)
    window.open_settings()
    assert not window._shortcut_recording
    resume.assert_called_once()


def test_toggling_delimiter_pill_clears_stale_card_edits(window):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest

    entry = window.add_clipboard_text("alpha,beta")
    key = (entry.entry_id, 0)

    def edit():
        dialog = window._settings_dialog
        assert dialog is not None
        dialog.findChild(app.QPlainTextEdit).setPlainText("edited-alpha")
        dialog.accept()

    QTimer.singleShot(0, edit)
    QTest.mouseClick(window._card_buttons[key], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier)
    assert window._target_texts[key] == "edited-alpha"

    window.btn_comma.setChecked(False)
    assert entry.entry_id not in window._card_edits
    assert window._target_texts[key] == "alpha,beta"


def test_empty_hint_preserves_selected_language_after_clear(window):
    from splitpaste.i18n import tr

    window._config.language = "en_US"
    window._apply_config_to_ui()
    window.add_clipboard_text("one,two")
    assert window._empty_hint is None

    window._clear_history()
    assert window._empty_hint is not None
    assert window._empty_hint.text() == tr("empty_hint", "en_US")


def test_history_search_matches_file_paths_and_reports_empty_query_results(window):
    from PySide6.QtCore import Qt, QTimer
    from splitpaste.media import Media

    files = Media(paths=(r"C:\Work\Quarterly\report.pdf",))
    file_entry = window.add_clipboard_text(files.label, media=files)
    window.add_clipboard_text("plain,entry")
    seen = {}

    def lookup():
        dialog = window._settings_dialog
        assert dialog is not None
        field = dialog.findChild(app.QLineEdit)
        results = dialog.findChild(app.QListWidget)
        field.setText("quarterly")
        seen["matched"] = [results.item(i).data(Qt.ItemDataRole.UserRole) for i in range(results.count())]
        field.setText("definitely-not-present")
        seen["empty_count"] = results.count()
        seen["empty_hint"] = [lbl.text() for lbl in dialog.findChildren(app.QLabel)]
        dialog.reject()

    QTimer.singleShot(0, lookup)
    window._search_history()
    assert seen["matched"] == [file_entry.entry_id]
    assert seen["empty_count"] == 0
    assert any("未找到匹配的历史记录" in text for text in seen["empty_hint"])


def test_view_raw_uses_panel_modal_and_pauses_edge_dock(window, monkeypatch):
    from PySide6.QtCore import QTimer

    pause_calls = []
    monkeypatch.setattr(window._edge, "pause", lambda paused: pause_calls.append(paused))
    observed = {}

    def inspect():
        dialog = window._settings_dialog
        assert dialog is not None
        observed["parent"] = dialog.parent()
        observed["labels"] = [lbl.text() for lbl in dialog.findChildren(app.QLabel)]
        dialog.reject()

    QTimer.singleShot(0, inspect)
    window._view_raw("")
    assert observed["parent"] is None
    assert "1 / 1" in observed["labels"]
    assert pause_calls == [True, False]
    assert window._settings_dialog is None


def test_inline_search_hover_animation_and_clear_button(window):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent
    from PySide6.QtTest import QTest

    sw = window.search_widget
    collapsed_width = sw.width()
    assert not sw.expanded
    assert sw._stack.currentWidget() is sw.search_btn

    sw.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    assert sw.expanded
    assert sw._stack.currentWidget() is sw.input_box
    QTest.qWait(230)
    assert sw.width() > collapsed_width

    sw.line_edit.setText("alpha")
    sw.leaveEvent(QEvent(QEvent.Type.Leave))
    QTest.qWait(220)
    assert sw.expanded and sw.text() == "alpha"

    sw.clear_btn.click()
    assert sw.text() == ""
    sw.clear_btn.click()
    QTest.qWait(220)
    assert not sw.expanded
    assert sw._stack.currentWidget() is sw.search_btn
    assert sw.width() == collapsed_width


def test_inline_search_filters_candidates_and_restores_on_clear(window):
    from splitpaste.media import Media

    older = window.add_clipboard_text("alpha,target-item,omega")
    older.collapsed = True
    files = Media(paths=(r"C:\Projects\Budget\q4.xlsx",))
    file_entry = window.add_clipboard_text(files.label, media=files)
    latest = window.add_clipboard_text("hello,world")
    window._rebuild_history_view()
    assert (older.entry_id, 1) not in window._card_buttons

    window.search_widget.line_edit.setText("target")
    assert set(window._card_buttons.keys()) == {(older.entry_id, 1)}
    assert older.collapsed is True
    assert window._no_match_hint is None

    window.paste_target(older.entry_id, 1)
    assert len(window._queue.jobs) == 1
    assert window._queue.jobs[0].text == "target-item"
    window._queue.cancel()

    window.search_widget.line_edit.setText("budget")
    assert set(window._card_buttons.keys()) == {(file_entry.entry_id, 0)}

    window.search_widget.line_edit.setText("no-such-match")
    assert not window._card_buttons
    assert window._no_match_hint is not None

    window.search_widget.clear_btn.click()
    assert window._no_match_hint is None
    assert (latest.entry_id, 0) in window._card_buttons
    assert (older.entry_id, 1) not in window._card_buttons


def test_inline_search_focus_toggles_activation_and_edge_pause(window, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    pause_calls = []
    activated = []
    monkeypatch.setattr(window._edge, "pause", lambda paused: pause_calls.append(paused))
    monkeypatch.setattr(win_input, "activate_window", lambda hwnd: activated.append(hwnd) or True)

    window.search_widget.expand(focus=False)
    assert window._search_focus_active is False
    assert not activated

    QTest.mouseClick(window.search_widget.line_edit, Qt.MouseButton.LeftButton)
    assert window._search_focus_active is True
    assert len(activated) == 1
    assert pause_calls == [True]

    window._on_search_focus_changed(False)
    assert window._search_focus_active is False
    assert pause_calls == [True, False]


def test_truncated_card_hover_shows_full_preview_popup(window):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent

    long_text = "https://example.com/" + "segment-" * 30 + "end"
    entry = window.add_clipboard_text(f"short,{long_text}")
    window.resize(350, 480)
    window.show()
    app.QApplication.processEvents() if hasattr(app.QApplication, "processEvents") else None

    short_card = window._card_buttons[(entry.entry_id, 0)]
    long_card = window._card_buttons[(entry.entry_id, 1)]
    short_card.resize(260, 36)
    long_card.resize(260, 36)

    assert not short_card.is_truncated
    assert long_card.is_truncated

    enter = QEnterEvent(QPointF(10, 10), QPointF(10, 10), QPointF(10, 10))
    short_card.enterEvent(enter)
    assert not window._preview_timer.isActive()
    assert not window._card_preview.isVisible()

    long_card.enterEvent(enter)
    assert window._preview_timer.isActive()
    window._show_card_preview()
    assert window._card_preview.isVisible()
    assert window._card_preview.text_view.toPlainText() == long_text

    long_card.leaveEvent(QEvent(QEvent.Type.Leave))
    assert not window._card_preview.isVisible()


def test_multiline_and_oversized_card_preview(window):
    window._config.split_newline = False
    window._config.split_comma = True
    multiline = "第一行内容\n第二行内容\n第三行内容\n第四行内容"
    entry = window.add_clipboard_text(multiline)
    window.show()

    card = window._card_buttons[(entry.entry_id, 0)]
    card.resize(260, 36)
    assert card.is_truncated

    window._preview_card = card
    window._show_card_preview()
    assert window._card_preview.isVisible()
    assert window._card_preview.text_view.toPlainText() == multiline
    line_h = window._card_preview.text_view.fontMetrics().lineSpacing()
    assert window._card_preview.height() >= 4 * line_h
    window._hide_card_preview()

    huge = "x" * (app.MAX_CARD_PREVIEW_CHARS + 50)
    window._card_preview.show_for_card(huge, card, window, "")
    shown = window._card_preview.text_view.toPlainText()
    assert shown.startswith("x" * app.MAX_CARD_PREVIEW_CHARS)
    assert "查看原文" in shown
    window._hide_card_preview()


def test_card_edit_button_opens_styled_dialog_and_matches_alt_click(window):
    from PySide6.QtCore import QTimer
    from splitpaste.media import Media

    entry = window.add_clipboard_text("alpha,beta")
    file_entry = window.add_clipboard_text("report.pdf", media=Media(paths=(r"C:\report.pdf",)))

    text_card = window._card_buttons[(entry.entry_id, 1)]
    file_card = window._card_buttons[(file_entry.entry_id, 0)]
    assert text_card.edit_btn is not None
    assert text_card.edit_btn.objectName() == "CardEditBtn"
    assert file_card.edit_btn is None

    seen = {}

    def edit():
        dialog = window._settings_dialog
        assert dialog is not None
        box = dialog.findChild(app.QDialogButtonBox)
        ok_btn = box.button(app.QDialogButtonBox.StandardButton.Ok)
        cancel_btn = box.button(app.QDialogButtonBox.StandardButton.Cancel)
        seen["ok"] = (ok_btn.text(), ok_btn.objectName())
        seen["cancel"] = (cancel_btn.text(), cancel_btn.objectName())
        dialog.findChild(app.QPlainTextEdit).setPlainText("beta-updated")
        dialog.accept()

    QTimer.singleShot(0, edit)
    text_card.edit_btn.click()
    assert seen["ok"] == ("保存", "PrimaryActionBtn")
    assert seen["cancel"] == ("取消", "SecondaryActionBtn")
    assert window._target_texts[(entry.entry_id, 1)] == "beta-updated"
    assert entry.raw_text == "alpha,beta"
    win_input.send_paste.assert_not_called()


def test_elevated_target_shows_permission_status_and_copies_to_clipboard(window, monkeypatch):
    monkeypatch.setattr(win_input, "window_requires_elevation", lambda hwnd: True)
    entry = window.add_clipboard_text("secret-token,second")

    window.paste_next_item()

    clipboard = app.QApplication.clipboard()
    assert clipboard.setMimeData.call_count == 1
    assert clipboard.setMimeData.call_args.args[0].text() == "secret-token"
    assert not window._queue.jobs
    assert window._queue.attention is None
    assert not entry.pasted_indices
    win_input.send_paste.assert_not_called()
    win_input.send_post_key.assert_not_called()
    assert "权限不足" in window.status_label.text()
    assert "管理员" in window.status_label.text()
    assert "Ctrl+V" in window.status_label.toolTip()


def test_window_requires_elevation_detection(monkeypatch):
    monkeypatch.setattr(win_input, "IS_WINDOWS", True)
    monkeypatch.setattr(win_input, "is_current_process_elevated", lambda: False)

    def fake_get_pid(hwnd, pid_ptr):
        pid_ptr._obj.value = 99999
        return 1

    monkeypatch.setattr(win_input.user32, "GetWindowThreadProcessId", fake_get_pid)
    monkeypatch.setattr(win_input.kernel32, "CloseHandle", lambda h: True)

    # Case 1: OpenProcess denied (protected / SYSTEM / elevated process)
    monkeypatch.setattr(win_input.kernel32, "OpenProcess", lambda access, inherit, pid: 0)
    monkeypatch.setattr(win_input.ctypes, "get_last_error", lambda: win_input.ERROR_ACCESS_DENIED)
    assert win_input.window_requires_elevation(1234) is True

    # Case 2: OpenProcess succeeds, token query returns elevated=True
    monkeypatch.setattr(win_input.kernel32, "OpenProcess", lambda access, inherit, pid: 777)
    monkeypatch.setattr(win_input, "_process_elevation_state", lambda h: (True, 0))
    assert win_input.window_requires_elevation(1234) is True

    # Case 3: OpenProcess succeeds, OpenProcessToken denied with ERROR_ACCESS_DENIED
    monkeypatch.setattr(win_input, "_process_elevation_state", lambda h: (None, win_input.ERROR_ACCESS_DENIED))
    assert win_input.window_requires_elevation(1234) is True

    # Case 4: Normal non-elevated target process
    monkeypatch.setattr(win_input, "_process_elevation_state", lambda h: (False, 0))
    assert win_input.window_requires_elevation(1234) is False

    # Case 5: Current SplitPaste process is already elevated
    monkeypatch.setattr(win_input, "is_current_process_elevated", lambda: True)
    assert win_input.window_requires_elevation(1234) is False


def test_custom_appearance_change_refreshes_cached_group_icons(window):
    from splitpaste.appearance import Appearance

    window._config.theme = "custom"
    window._config.main_appearance = Appearance(font_color="#20243a")
    window._apply_config_to_ui()
    entry = window.add_clipboard_text("alpha,beta")

    old_frame = window._group_frames[entry.entry_id][1]
    old_edit_img = window._card_buttons[(entry.entry_id, 0)].edit_btn.icon().pixmap(14, 14).toImage()

    window._config.main_appearance = Appearance(font_color="#f2f3fc")
    window._apply_config_to_ui()
    window._rebuild_history_view()

    new_frame = window._group_frames[entry.entry_id][1]
    new_edit_img = window._card_buttons[(entry.entry_id, 0)].edit_btn.icon().pixmap(14, 14).toImage()
    assert new_frame is not old_frame
    assert new_edit_img != old_edit_img


def test_english_language_persists_on_next_and_reset_buttons_across_paste_cycle(window):
    window._config.language = "en_US"
    window._apply_config_to_ui()
    window.add_clipboard_text("one,two")

    assert window.next_btn.text() == "Paste Next · 1/2"
    assert window.reset_btn.text() == "Reset"

    window.paste_next_item()
    assert window.reset_btn.text() == "Stop"
    assert window.next_btn.text() == "Paste Next · 2/2"

    window._queue._step()
    window._queue._step()
    assert window.reset_btn.text() == "Reset"
    assert window.next_btn.text() == "Paste Next · 2/2"

    window.paste_next_item()
    window._queue._step()
    window._queue._step()
    assert window.reset_btn.text() == "Reset"
    assert window.next_btn.text() == "Paste Next"


def test_all_empty_split_shows_no_items_hint_and_clears_when_items_appear(window):
    from splitpaste.i18n import tr

    window._config.ignore_empty = True
    entry = window.add_clipboard_text(",,,")
    assert window._empty_hint is None
    assert window._no_match_hint is None
    assert window._no_items_hint is not None
    assert window._no_items_hint.text() == tr("split_no_items", "zh_CN")

    window.btn_comma.setChecked(False)
    assert window._no_items_hint is None
    assert (entry.entry_id, 0) in window._card_buttons


def test_thumbnail_cache_pruned_when_filtered_image_deleted(window):
    from PySide6.QtGui import QImage
    from splitpaste.media import Media

    img = QImage(16, 16, QImage.Format.Format_ARGB32)
    img.fill(0xFF336699)
    entry = window.add_clipboard_text("图片", media=Media(image=img))
    assert entry.entry_id in window._thumbnails

    window.search_widget.line_edit.setText("no-match-query")
    assert entry.entry_id not in window._group_frames

    window._delete_history_entry(entry.entry_id)
    assert entry.entry_id not in window._thumbnails


def test_pin_single_split_cards_survives_clear_and_delimiter_change_and_persists_independently(window, tmp_path):
    window._persist_config = True
    window._config.persist_history = False
    entry = window.add_clipboard_text("alpha,beta,gamma")

    card_alpha = window._card_buttons[(entry.entry_id, 0)]
    card_gamma = window._card_buttons[(entry.entry_id, 2)]
    assert card_alpha.pin_btn is not None
    assert card_gamma.pin_btn is not None

    # Pin only the two selected split cards, not the whole group.
    card_alpha.pin_btn.click()
    card_gamma.pin_btn.click()
    assert [item.text for item in window._pinned.items] == ["alpha", "gamma"]
    assert (tmp_path / "SplitPaste" / "pinned.json").exists()
    assert not (tmp_path / "SplitPaste" / "history.json").exists()

    # Duplicate pin is ignored cleanly.
    window._card_buttons[(entry.entry_id, 0)].pin_btn.click()
    assert [item.text for item in window._pinned.items] == ["alpha", "gamma"]
    assert "已在置顶" in window.status_label.text()

    # Changing delimiters does not affect pinned split snapshots.
    window.btn_comma.setChecked(False)
    assert [item.text for item in window._pinned.items] == ["alpha", "gamma"]

    # Clearing history (both memory and disk) preserves pinned items.
    window._clear_history(disk=True)
    assert not window._history.entries
    assert [item.text for item in window._pinned.items] == ["alpha", "gamma"]
    assert window._empty_hint is None
    assert (app.PINNED_ENTRY_ID, 0) in window._card_buttons
    assert "保留 2 条置顶" in window.status_label.text()

    # Manual single delete removes only that pinned item.
    rm_btn = window._card_buttons[(app.PINNED_ENTRY_ID, 0)].remove_btn
    assert rm_btn is not None
    rm_btn.click()
    assert [item.text for item in window._pinned.items] == ["gamma"]


def test_pinned_drag_reorder_paste_and_edit(window):
    from PySide6.QtCore import QTimer

    entry = window.add_clipboard_text("one,two,three")
    window._pin_card(entry.entry_id, 0)
    window._pin_card(entry.entry_id, 1)
    window._pin_card(entry.entry_id, 2)
    assert [i.text for i in window._pinned.items] == ["one", "two", "three"]

    # Drag-reorder moves "three" (index 2) to top (index 0).
    window._reorder_pinned(2, 0)
    assert [i.text for i in window._pinned.items] == ["three", "one", "two"]

    # Set pinned section as active batch and paste sequentially in the reordered sequence.
    window._select_batch(app.PINNED_ENTRY_ID)
    window.paste_next_item()
    assert window._queue.jobs[0].text == "three"
    window._queue._step()
    window._queue._step()
    assert window._pinned.pasted_indices == {0}

    # Edit a pinned card updates its text directly.
    def edit():
        dialog = window._settings_dialog
        assert dialog is not None
        dialog.findChild(app.QPlainTextEdit).setPlainText("one-updated")
        dialog.accept()

    QTimer.singleShot(0, edit)
    window._card_buttons[(app.PINNED_ENTRY_ID, 1)].edit_btn.click()
    assert [i.text for i in window._pinned.items] == ["three", "one-updated", "two"]


def test_settings_clear_all_pinned_button_clears_pinned_after_confirm(window, tmp_path, monkeypatch):
    window._persist_config = True
    entry = window.add_clipboard_text("foo,bar")
    window._pin_card(entry.entry_id, 0)
    window._pin_card(entry.entry_id, 1)
    pinned_file = tmp_path / "SplitPaste" / "pinned.json"
    assert pinned_file.exists()

    dialog = app.SettingsDialog(
        window._config,
        pinned_count=len(window._pinned.items),
        on_clear_pinned=window._clear_all_pinned,
    )
    try:
        assert dialog.clear_pinned_btn.isEnabled()
        monkeypatch.setattr(dialog, "_confirm_dialog", lambda *a, **kw: True)
        dialog.clear_pinned_btn.click()
        assert not dialog.clear_pinned_btn.isEnabled()
        assert window._pinned.items == []
        assert not pinned_file.exists()
    finally:
        dialog.deleteLater()


def test_inline_search_filters_pinned_items(window):
    entry = window.add_clipboard_text("alpha,beta")
    window._pin_card(entry.entry_id, 0)
    window._pin_card(entry.entry_id, 1)
    window._clear_history()

    window.search_widget.line_edit.setText("beta")
    assert set(window._card_buttons.keys()) == {(app.PINNED_ENTRY_ID, 1)}
    assert window._no_match_hint is None

    window.search_widget.line_edit.setText("missing-item")
    assert not window._card_buttons
    assert window._no_match_hint is not None

    window.search_widget.clear_btn.click()
    assert set(window._card_buttons.keys()) == {(app.PINNED_ENTRY_ID, 0), (app.PINNED_ENTRY_ID, 1)}


def test_removing_pinned_item_before_batch_start_keeps_next_target_aligned(window):
    entry = window.add_clipboard_text("A,B,C")
    for idx in range(3):
        window._pin_card(entry.entry_id, idx)
    window._select_batch(app.PINNED_ENTRY_ID)

    for expected in ("A", "B"):
        window.paste_next_item()
        assert window._queue.jobs[0].text == expected
        window._queue._step()
        window._queue._step()

    assert window._batch_start == 2
    assert window._next_target == (app.PINNED_ENTRY_ID, 2)

    window._card_buttons[(app.PINNED_ENTRY_ID, 0)].remove_btn.click()
    assert [item.text for item in window._pinned.items] == ["B", "C"]
    assert window._batch_start == 1
    assert window._next_target == (app.PINNED_ENTRY_ID, 1)

    window.paste_next_item()
    assert window._queue.jobs[0].text == "C"


def test_toggling_delimiter_preserves_active_pinned_batch_progress(window):
    entry = window.add_clipboard_text("A,B,C")
    for idx in range(3):
        window._pin_card(entry.entry_id, idx)
    window._select_batch(app.PINNED_ENTRY_ID)

    window.paste_target(app.PINNED_ENTRY_ID, 1)
    window._queue._step()
    window._queue._step()
    assert window._batch_start == 2
    assert window._next_target == (app.PINNED_ENTRY_ID, 2)

    window.btn_comma.setChecked(False)
    assert window._active_entry_id == app.PINNED_ENTRY_ID
    assert window._batch_start == 2
    assert window._next_target == (app.PINNED_ENTRY_ID, 2)

    window.paste_next_item()
    assert window._queue.jobs[0].text == "C"


def test_add_pinned_item_button_validates_and_persists_without_touching_history(window, tmp_path):
    from PySide6.QtCore import QTimer

    window._persist_config = True
    entry = window.add_clipboard_text("first")
    window._pin_card(entry.entry_id, 0)
    window._clear_history()

    _, pframe = window._pinned_frame
    add_btn = next(b for b in pframe.findChildren(app.QPushButton) if b.text() == "＋")

    def submit(text: str):
        def _act():
            dialog = window._settings_dialog
            assert dialog is not None
            dialog.findChild(app.QPlainTextEdit).setPlainText(text)
            dialog.accept()

        return _act

    QTimer.singleShot(0, submit("   "))
    add_btn.click()
    assert [i.text for i in window._pinned.items] == ["first"]
    assert "不能为空" in window.status_label.text()

    QTimer.singleShot(0, submit("first"))
    add_btn.click()
    assert [i.text for i in window._pinned.items] == ["first"]
    assert "已存在" in window.status_label.text()

    QTimer.singleShot(0, submit("second"))
    add_btn.click()
    assert [i.text for i in window._pinned.items] == ["first", "second"]
    assert not window._history.entries
    assert (tmp_path / "SplitPaste" / "pinned.json").exists()
    app.QApplication.clipboard().setMimeData.assert_not_called()


def test_ctrl_f_shortcut_expands_and_focuses_inline_search(window, monkeypatch):
    activated = []
    monkeypatch.setattr(win_input, "activate_window", lambda hwnd: activated.append(hwnd) or True)

    window._shortcut_open_search()
    assert window.search_widget.expanded is True
    assert window._search_focus_active is True
    assert len(activated) == 1

    window.search_widget.line_edit.setText("needle")
    window._shortcut_open_search()
    assert window.search_widget.line_edit.selectedText() == "needle"

    window._is_exiting = True
    window.search_widget.clear_search(collapse=True)
    window._shortcut_open_search()
    assert window.search_widget.expanded is False


def test_english_localization_covers_count_badge_and_group_headers(window):
    window._config.language = "en_US"
    window._config.text_limit = 4
    window._apply_config_to_ui()
    assert window.count_badge.text() == "0 items"

    raw_entry = window.add_clipboard_text("12345")
    normal_entry = window.add_clipboard_text("a,b")
    window._pin_card(normal_entry.entry_id, 0)

    _, pframe = window._pinned_frame
    pinned_texts = [b.text() for b in pframe.findChildren(app.QPushButton)]
    assert any("Pinned · 1 item" in t for t in pinned_texts)
    assert "Use" in pinned_texts

    _, normal_frame = window._group_frames[normal_entry.entry_id]
    normal_texts = [b.text() for b in normal_frame.findChildren(app.QPushButton)]
    assert any(t.startswith("Active · ") and "2 items" in t for t in normal_texts)

    _, raw_frame = window._group_frames[raw_entry.entry_id]
    raw_texts = [b.text() for b in raw_frame.findChildren(app.QPushButton)]
    assert "View Raw" in raw_texts
    assert "Use" in raw_texts


def test_inline_search_multi_keyword_and_localized_match_count_badge(window):
    entry = window.add_clipboard_text("Order #1024 - Alice Smith, Order #2048 - Bob Chen, Invoice 1024 - Carol")
    assert entry is not None
    window._pinned.add("VIP Alice 1024")
    window._rebuild_history_view()
    assert window.count_badge.text() == "0/4"

    # Space-separated keywords match regardless of token order across pinned and history cards.
    window.search_widget.line_edit.setText("1024 alice")
    assert set(window._card_buttons.keys()) == {(app.PINNED_ENTRY_ID, 0), (entry.entry_id, 0)}
    assert window.count_badge.text() == "匹配 2"
    assert "2 项" in window.count_badge.toolTip() and "4 项" in window.count_badge.toolTip()

    # English locale updates the filtered badge and tooltip.
    window._config.language = "en_US"
    window._apply_config_to_ui()
    assert window.count_badge.text() == "2 found"
    assert window.count_badge.toolTip() == "Filtered: 2 of 4 items"

    # Group-level multi-keyword match finds a batch whose raw text contains all tokens across cards.
    window.search_widget.line_edit.setText("alice 2048")
    assert set(window._card_buttons.keys()) == {(entry.entry_id, 0), (entry.entry_id, 1), (entry.entry_id, 2)}
    assert window.count_badge.text() == "3 found"

    # Non-matching multi-keyword query reports 0 found.
    window.search_widget.line_edit.setText("alice 9999")
    assert not window._card_buttons
    assert window.count_badge.text() == "0 found"

    # Clearing search restores the normal done/total progress badge.
    window.search_widget.clear_search(collapse=True)
    assert window.count_badge.text() == "0/4"


def test_hide_event_clears_search_focus_mode(window, qt, monkeypatch):
    pause_calls = []
    monkeypatch.setattr(window._edge, "pause", lambda paused: pause_calls.append(paused))
    monkeypatch.setattr(win_input, "activate_window", lambda _hwnd: True)
    window.show()
    qt.processEvents()

    window._shortcut_open_search()
    assert window._search_focus_active is True
    assert pause_calls[-1] is True

    window.hide()
    qt.processEvents()
    assert window._search_focus_active is False
    assert pause_calls[-1] is False


def test_ctrl_click_card_copies_without_pasting_or_marking_done(window, monkeypatch):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    entry = window.add_clipboard_text("alpha,beta")
    window._pin_card(entry.entry_id, 1)
    # Even with no external foreground window, copy-only should succeed.
    monkeypatch.setattr(app, "foreground_window", lambda: 0)
    monkeypatch.setattr(win_input, "foreground_window", lambda: 0)
    window._config.auto_listen = True

    card = window._card_buttons[(entry.entry_id, 0)]
    assert "Ctrl+单击仅复制" in card.toolTip()

    press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(5, 5),
        QPointF(5, 5),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
    )
    card.mousePressEvent(press)

    clipboard = app.QApplication.clipboard()
    assert clipboard.setMimeData.call_count == 1
    mime = clipboard.setMimeData.call_args.args[0]
    assert mime.text() == "alpha"
    assert bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"')) == b"\0" * 4
    assert window._queue.internal_sequence == 55
    assert not window._queue.jobs
    assert not entry.pasted_indices
    assert window._batch_start == 0
    win_input.send_paste.assert_not_called()
    win_input.send_post_key.assert_not_called()
    assert "已复制到剪贴板" in window.status_label.text()

    # Auto-listen ignores the internal clipboard change triggered by copy_target.
    window._on_clipboard_changed()
    assert len(window._history.entries) == 1

    # Ctrl+Click on a pinned card also copies without pasting or marking done.
    pinned_card = window._card_buttons[(app.PINNED_ENTRY_ID, 0)]
    pinned_card.mousePressEvent(press)
    assert clipboard.setMimeData.call_count == 2
    assert clipboard.setMimeData.call_args.args[0].text() == "beta"
    assert not window._pinned.pasted_indices
    win_input.send_paste.assert_not_called()


def test_copy_target_guards_empty_busy_write_failure_and_english_i18n(window, monkeypatch):
    window._config.language = "en_US"
    window._apply_config_to_ui()

    entry = window.add_clipboard_text("A\t\tC")
    card = window._card_buttons[(entry.entry_id, 0)]
    assert "Ctrl+Click to copy only" in card.toolTip()

    # Empty item is not written to clipboard.
    assert window.copy_target(entry.entry_id, 1) is False
    assert window.status_label.text() == "Empty item cannot be copied"
    app.QApplication.clipboard().setMimeData.assert_not_called()

    # Successful copy reports localized status.
    assert window.copy_target(entry.entry_id, 0) is True
    assert window.status_label.text() == "Copied to clipboard (not pasted)"

    # Clipboard ownership failure reports error.
    clipboard = app.QApplication.clipboard()
    clipboard.ownsClipboard.return_value = False
    assert window.copy_target(entry.entry_id, 2) is False
    assert window.status_label.text() == "Failed to write to clipboard"
    clipboard.ownsClipboard.return_value = True

    # Active paste queue blocks copy_target so clipboard is not corrupted mid-paste.
    window.paste_next_item()
    assert window._queue.jobs
    calls_before = clipboard.setMimeData.call_count
    assert window.copy_target(entry.entry_id, 2) is False
    assert clipboard.setMimeData.call_count == calls_before
    assert window.status_label.text() == "Finish or stop the current paste queue before copying"


def test_copy_target_handles_missing_media_file(window):
    from splitpaste.media import Media

    missing = Media(paths=("C:/nonexistent-splitpaste-file.txt",))
    entry = window.add_clipboard_text(missing.label, media=missing)
    assert entry is not None

    assert window.copy_target(entry.entry_id, 0) is False
    assert "无法访问" in window.status_label.text()
    app.QApplication.clipboard().setMimeData.assert_not_called()


def test_ctrl_click_group_header_copies_raw_without_toggling_collapse(window, monkeypatch):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    raw = "alpha, beta, gamma"
    entry = window.add_clipboard_text(raw)
    assert entry is not None
    window._pin_card(entry.entry_id, 0)
    window._pin_card(entry.entry_id, 2)
    monkeypatch.setattr(app, "foreground_window", lambda: 0)
    monkeypatch.setattr(win_input, "foreground_window", lambda: 0)
    window._config.auto_listen = True

    _, group_frame = window._group_frames[entry.entry_id]
    toggle_btn = group_frame.findChild(app._GroupToggleButton)
    assert toggle_btn is not None
    assert "Ctrl+单击复制整组原文" in toggle_btn.toolTip()

    ctrl_press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(5, 5),
        QPointF(5, 5),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
    )
    toggle_btn.mousePressEvent(ctrl_press)

    clipboard = app.QApplication.clipboard()
    assert clipboard.setMimeData.call_count == 1
    mime = clipboard.setMimeData.call_args.args[0]
    assert mime.text() == raw
    assert bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"')) == b"\0" * 4
    assert window._queue.internal_sequence == 55
    assert entry.collapsed is False
    assert not entry.pasted_indices
    win_input.send_paste.assert_not_called()
    assert "已复制整组原文" in window.status_label.text()

    # Auto-listen ignores the internal clipboard change triggered by copy_group.
    window._on_clipboard_changed()
    assert len(window._history.entries) == 1

    # Normal click still collapses the group, and Ctrl+Click on a collapsed group still copies without expanding.
    toggle_btn.click()
    assert entry.collapsed is True
    _, collapsed_frame = window._group_frames[entry.entry_id]
    collapsed_toggle = collapsed_frame.findChild(app._GroupToggleButton)
    assert collapsed_toggle is not None
    collapsed_toggle.mousePressEvent(ctrl_press)
    assert clipboard.setMimeData.call_count == 2
    assert clipboard.setMimeData.call_args.args[0].text() == raw
    assert entry.collapsed is True

    # Ctrl+Click on the pinned header copies all pinned items joined by newline without collapsing.
    assert window._pinned_frame is not None
    _, pframe = window._pinned_frame
    ptoggle = pframe.findChild(app._GroupToggleButton)
    assert ptoggle is not None
    assert "Ctrl+单击复制全部置顶" in ptoggle.toolTip()
    ptoggle.mousePressEvent(ctrl_press)
    assert clipboard.setMimeData.call_count == 3
    assert clipboard.setMimeData.call_args.args[0].text() == "alpha\ngamma"
    assert window._pinned.collapsed is False
    assert "已复制全部 2 条置顶" in window.status_label.text()


def test_copy_group_guards_media_excel_busy_and_english_i18n(window, tmp_path):
    from splitpaste.media import Media

    window._config.language = "en_US"
    window._apply_config_to_ui()

    entry = window.add_clipboard_text("one, two")
    assert entry is not None
    window._pin_card(entry.entry_id, 0)

    _, group_frame = window._group_frames[entry.entry_id]
    toggle_btn = group_frame.findChild(app._GroupToggleButton)
    assert toggle_btn is not None
    assert "Ctrl+Click to copy full original content" in toggle_btn.toolTip()

    assert window._pinned_frame is not None
    _, pframe = window._pinned_frame
    ptoggle = pframe.findChild(app._GroupToggleButton)
    assert ptoggle is not None
    assert "Ctrl+Click to copy all pinned" in ptoggle.toolTip()

    assert window.copy_group(entry.entry_id) is True
    assert window.status_label.text() == "Copied full group to clipboard (not pasted)"
    assert window.copy_group(app.PINNED_ENTRY_ID) is True
    assert window.status_label.text() == "Copied 1 pinned item to clipboard (not pasted)"

    window._pin_card(entry.entry_id, 1)
    assert window.copy_group(app.PINNED_ENTRY_ID) is True
    assert window.status_label.text() == "Copied all 2 pinned items to clipboard (not pasted)"
    assert app.QApplication.clipboard().setMimeData.call_args.args[0].text() == "one\ntwo"

    # Excel entry copies its original TSV text.
    excel_entry = window.add_clipboard_text("A\tB\n1\t2", is_excel=True)
    assert excel_entry is not None
    assert window.copy_group(excel_entry.entry_id) is True
    assert app.QApplication.clipboard().setMimeData.call_args.args[0].text() == "A\tB\n1\t2"

    # Media entry copies valid file URLs and handles missing files gracefully.
    real_file = tmp_path / "sample.txt"
    real_file.write_text("hello", encoding="utf-8")
    media_entry = window.add_clipboard_text(Media(paths=(str(real_file),)).label, media=Media(paths=(str(real_file),)))
    assert media_entry is not None
    assert window.copy_group(media_entry.entry_id) is True
    assert app.QApplication.clipboard().setMimeData.call_args.args[0].hasUrls()

    missing_entry = window.add_clipboard_text(
        Media(paths=("C:/nonexistent-splitpaste-group-file.txt",)).label,
        media=Media(paths=("C:/nonexistent-splitpaste-group-file.txt",)),
    )
    assert missing_entry is not None
    assert window.copy_group(missing_entry.entry_id) is False
    assert window.status_label.text() == "File was moved, deleted, or is inaccessible"

    # Non-existent entry returns False silently.
    assert window.copy_group("missing-id") is False

    # Active paste queue blocks copy_group.
    window._select_batch(entry.entry_id)
    window.paste_next_item()
    assert window._queue.jobs
    calls_before = app.QApplication.clipboard().setMimeData.call_count
    assert window.copy_group(entry.entry_id) is False
    assert app.QApplication.clipboard().setMimeData.call_count == calls_before
    assert window.status_label.text() == "Finish or stop the current paste queue before copying"


def test_inline_search_enter_copies_first_match_and_localizes_tooltips(window):
    older = window.add_clipboard_text("alpha, target-card")
    latest = window.add_clipboard_text("shared-token, beta")
    assert older is not None and latest is not None
    window._toggle_group_collapsed(older.entry_id)
    window._pin_card(latest.entry_id, 0)
    window._config.auto_listen = True

    # Default Chinese tooltips mention Ctrl+F and Enter quick-copy.
    assert "Ctrl+F" in window.search_widget.search_btn.toolTip()
    assert "Enter" in window.search_widget.line_edit.toolTip()

    clipboard = app.QApplication.clipboard()

    # Pressing Enter with empty/whitespace query is a no-op.
    window.search_widget.line_edit.setText("   ")
    window.search_widget.line_edit.returnPressed.emit()
    clipboard.setMimeData.assert_not_called()

    # Pinned match comes first in display order and is copied without pasting or marking done.
    window.search_widget.line_edit.setText("shared-token")
    window.search_widget.line_edit.returnPressed.emit()
    assert clipboard.setMimeData.call_count == 1
    mime = clipboard.setMimeData.call_args.args[0]
    assert mime.text() == "shared-token"
    assert bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"')) == b"\0" * 4
    assert not window._pinned.pasted_indices
    assert not latest.pasted_indices
    win_input.send_paste.assert_not_called()
    assert "已复制到剪贴板" in window.status_label.text()

    # Auto-listen ignores the internal clipboard write from Enter quick-copy.
    window._on_clipboard_changed()
    assert len(window._history.entries) == 2

    # History match inside a collapsed group is copied when Enter is pressed.
    window.search_widget.line_edit.setText("target-card")
    window.search_widget.line_edit.returnPressed.emit()
    assert clipboard.setMimeData.call_count == 2
    assert clipboard.setMimeData.call_args.args[0].text() == "target-card"
    assert older.collapsed is True

    # Non-matching query reports localized no-match status and does not write clipboard.
    window.search_widget.line_edit.setText("nonexistent-xyz")
    window.search_widget.line_edit.returnPressed.emit()
    assert clipboard.setMimeData.call_count == 2
    assert window.status_label.text() == "未找到匹配的历史记录"

    # Switching to English localizes search tooltips and no-match feedback.
    window._config.language = "en_US"
    window._apply_config_to_ui()
    assert "Ctrl+F" in window.search_widget.search_btn.toolTip()
    assert "Enter to copy first match" in window.search_widget.line_edit.toolTip()
    window.search_widget.line_edit.returnPressed.emit()
    assert window.status_label.text() == "No matching history"


def test_inline_search_enter_skips_empty_card_falls_back_to_excel_and_respects_busy(window):
    # Leading empty card (ignore_empty=False) is skipped in favor of first non-empty match.
    tab_entry = window.add_clipboard_text("\tsecond-val\tthird-val")
    excel_entry = window.add_clipboard_text("Item\tQty\nWidget\t42", is_excel=True)
    assert tab_entry is not None and excel_entry is not None

    clipboard = app.QApplication.clipboard()

    # Multi-keyword group match includes empty index 0, so Enter skips empty and copies "second-val".
    window.search_widget.line_edit.setText("second-val third-val")
    window.search_widget.line_edit.returnPressed.emit()
    assert clipboard.setMimeData.call_count == 1
    assert clipboard.setMimeData.call_args.args[0].text() == "second-val"

    # Excel grid entry has no card buttons; Enter falls back to copying the group's TSV text.
    window.search_widget.line_edit.setText("Widget")
    window.search_widget.line_edit.returnPressed.emit()
    assert clipboard.setMimeData.call_count == 2
    assert clipboard.setMimeData.call_args.args[0].text() == "Item\tQty\nWidget\t42"

    # Active paste queue blocks Enter quick-copy.
    window._select_batch(tab_entry.entry_id)
    window.paste_next_item()
    assert window._queue.jobs
    calls_before = clipboard.setMimeData.call_count
    window.search_widget.line_edit.setText("second-val")
    window.search_widget.line_edit.returnPressed.emit()
    assert clipboard.setMimeData.call_count == calls_before
    assert "粘贴队列" in window.status_label.text()


def test_format_cells_tsv_single_and_multiline():
    assert app.excel.format_cells_tsv([]) == ""
    assert app.excel.format_cells_tsv([[]]) == ""
    assert app.excel.format_cells_tsv([["hello"]]) == "hello"
    assert app.excel.format_cells_tsv([['a\nb\t"c"']]) == 'a\nb\t"c"'

    rows = [["A", "b\tc", ""], ["", 'say "hi"', "X\nY"]]
    tsv = app.excel.format_cells_tsv(rows)
    assert app.excel.parse_cells(tsv) == rows
    assert not tsv.endswith("\n")


def test_excel_grid_ctrl_drag_copies_selection_without_pasting(window, qt, monkeypatch):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    monkeypatch.setattr(app.excel, "is_excel_copy", lambda: True)
    write = Mock(return_value="ok")
    monkeypatch.setattr(app.excel, "paste_cells", write)
    clipboard = app.QApplication.clipboard()
    clipboard.text.return_value = 'A\tB\tC\r\nD\t\t"X\nY"\r\n'
    window._config.auto_listen = True
    window._on_clipboard_changed()
    monkeypatch.setattr(app, "apply_no_activate_style", Mock())
    window.resize(520, 620)
    window.show()
    qt.processEvents()

    grid = window.items_container.findChild(app.excel.ExcelGrid)
    assert grid is not None
    assert "Ctrl+拖选" in grid.toolTip()
    view = grid.viewport()

    def point(r, c):
        return grid.visualRect(grid.model().index(r, c)).center()

    # Ctrl+Click single cell copies raw cell text privately without pasting.
    QTest.mousePress(view, Qt.LeftButton, Qt.ControlModifier, pos=point(0, 1))
    assert "复制选区" in window.status_label.text()
    QTest.mouseRelease(view, Qt.LeftButton, Qt.ControlModifier, pos=point(0, 1))
    write.assert_not_called()
    win_input.send_paste.assert_not_called()
    assert clipboard.setMimeData.call_count == 1
    mime = clipboard.setMimeData.call_args.args[0]
    assert mime.text() == "B"
    assert bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"')) == b"\0" * 4
    assert "已复制 Excel 单元格" in window.status_label.text()

    # Auto-listen ignores internal clipboard write from Excel copy-only.
    window._on_clipboard_changed()
    assert len(window._history.entries) == 1

    # Ctrl+Drag multi-cell range copies TSV even if foreground window changes mid-drag.
    QTest.mousePress(view, Qt.LeftButton, Qt.ControlModifier, pos=point(1, 2))
    QTest.mouseMove(view, point(0, 1))
    monkeypatch.setattr(win_input, "foreground_window", lambda: 99999)
    QTest.mouseRelease(view, Qt.LeftButton, Qt.ControlModifier, pos=point(0, 1))
    write.assert_not_called()
    assert clipboard.setMimeData.call_count == 2
    tsv = clipboard.setMimeData.call_args.args[0].text()
    assert app.excel.parse_cells(tsv) == [["B", "C"], ["", "X\nY"]]
    assert "2 行 × 2 列" in window.status_label.text()

    # Ctrl+Click on an empty cell reports empty status without writing clipboard.
    QTest.mousePress(view, Qt.LeftButton, Qt.ControlModifier, pos=point(1, 1))
    QTest.mouseRelease(view, Qt.LeftButton, Qt.ControlModifier, pos=point(1, 1))
    assert clipboard.setMimeData.call_count == 2
    assert window.status_label.text() == "空条目无需复制"

    # Releasing outside the grid cancels copy-only.
    QTest.mousePress(view, Qt.LeftButton, Qt.ControlModifier, pos=point(0, 0))
    QTest.mouseRelease(view, Qt.LeftButton, Qt.ControlModifier, pos=QPoint(-10, 2))
    assert clipboard.setMimeData.call_count == 2

    # Switching to English localizes Excel grid hints, tooltips, and copy status.
    window._config.language = "en_US"
    window._apply_config_to_ui()
    window._rebuild_history_view()
    qt.processEvents()
    excel_entry_id = window._history.entries[0].entry_id
    en_frame = window._group_frames[excel_entry_id][1]
    en_grid = en_frame.findChild(app.excel.ExcelGrid)
    assert en_grid is not None
    assert "Ctrl+Drag to copy only" in en_grid.toolTip()
    en_view = en_grid.viewport()
    QTest.mousePress(en_view, Qt.LeftButton, Qt.ControlModifier, pos=en_grid.visualRect(en_grid.model().index(0, 0)).center())
    assert "Release to copy selection" in window.status_label.text()
    QTest.mouseRelease(en_view, Qt.LeftButton, Qt.ControlModifier, pos=en_grid.visualRect(en_grid.model().index(0, 0)).center())
    assert window.status_label.text() == "Copied Excel cell to clipboard (not pasted)"
    assert window._copy_excel([["A", "B"], ["C", "D"]]) is True
    assert window.status_label.text() == "Copied Excel selection to clipboard · 2×2 (not pasted)"

    # Active paste queue blocks Excel copy-only.
    text_entry = window.add_clipboard_text("alpha, beta")
    assert text_entry is not None
    monkeypatch.setattr(win_input, "foreground_window", lambda: 43210)
    window._select_batch(text_entry.entry_id)
    window.paste_next_item()
    assert window._queue.jobs
    assert window._copy_excel([["A"]]) is False
    assert "paste queue" in window.status_label.text().lower()


def test_group_and_pinned_header_right_click_toggles_all_done(window):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    older = window.add_clipboard_text("one, two")
    latest = window.add_clipboard_text("alpha, beta, gamma")
    assert older is not None and latest is not None
    window._pin_card(latest.entry_id, 0)
    window._pin_card(latest.entry_id, 2)

    right_press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(8, 8),
        QPointF(8, 8),
        Qt.MouseButton.RightButton,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier,
    )

    # Mark one item done first, then right-click group header to mark all 3 done.
    window._toggle_item_pasted(latest.entry_id, 1)
    _, group_frame = window._group_frames[latest.entry_id]
    toggle_btn = group_frame.findChild(app._GroupToggleButton)
    assert toggle_btn is not None
    assert "右键切换整组完成状态" in toggle_btn.toolTip()

    toggle_btn.mousePressEvent(right_press)
    assert latest.pasted_indices == {0, 1, 2}
    assert latest.collapsed is False
    assert window._next_target is None
    assert all(
        window._card_buttons[(latest.entry_id, i)].property("state") == "pasted"
        for i in range(3)
    )
    assert "已将整组 3 项标记为完成" in window.status_label.text()
    win_input.send_paste.assert_not_called()

    # Right-click again clears all done markers and resets active batch cursor to item 0.
    window._batch_start = 2
    toggle_btn.mousePressEvent(right_press)
    assert latest.pasted_indices == set()
    assert window._batch_start == 0
    assert window._next_target == (latest.entry_id, 0)
    assert window._card_buttons[(latest.entry_id, 0)].property("state") == "next"
    assert "已取消整组 3 项的处理标记" in window.status_label.text()

    # Right-click on a collapsed non-active group works without expanding or switching active batch.
    window._toggle_group_collapsed(older.entry_id)
    assert older.collapsed is True
    _, older_frame = window._group_frames[older.entry_id]
    older_toggle = older_frame.findChild(app._GroupToggleButton)
    assert older_toggle is not None
    older_toggle.mousePressEvent(right_press)
    assert older.pasted_indices == {0, 1}
    assert older.collapsed is True
    assert window._active_entry_id == latest.entry_id
    assert window.count_badge.text() == "2/7"

    # Right-click on pinned header toggles all pinned items done/undone without collapsing.
    window._select_batch(app.PINNED_ENTRY_ID)
    assert window._pinned_frame is not None
    _, pframe = window._pinned_frame
    ptoggle = pframe.findChild(app._GroupToggleButton)
    assert ptoggle is not None
    assert "右键切换全部完成状态" in ptoggle.toolTip()

    ptoggle.mousePressEvent(right_press)
    assert window._pinned.pasted_indices == {0, 1}
    assert window._pinned.collapsed is False
    assert window._next_target is None
    assert "已将全部 2 条置顶标记为完成" in window.status_label.text()

    window._batch_start = 1
    ptoggle.mousePressEvent(right_press)
    assert window._pinned.pasted_indices == set()
    assert window._batch_start == 0
    assert window._next_target == (app.PINNED_ENTRY_ID, 0)
    assert "已取消全部 2 条置顶的处理标记" in window.status_label.text()


def test_toggle_group_pasted_guards_excel_attention_and_english_i18n(window):
    window._config.language = "en_US"
    window._apply_config_to_ui()

    single = window.add_clipboard_text("solo")
    excel_entry = window.add_clipboard_text("A\tB\n1\t2", is_excel=True)
    assert single is not None and excel_entry is not None
    window._pin_card(single.entry_id, 0)

    # Tooltips localize in English; Excel grid header omits right-click done hint.
    _, single_frame = window._group_frames[single.entry_id]
    single_toggle = single_frame.findChild(app._GroupToggleButton)
    assert single_toggle is not None
    assert "Right-click to toggle all done" in single_toggle.toolTip()

    _, excel_frame = window._group_frames[excel_entry.entry_id]
    excel_toggle = excel_frame.findChild(app._GroupToggleButton)
    assert excel_toggle is not None
    assert "Right-click" not in excel_toggle.toolTip()

    assert window._pinned_frame is not None
    _, pframe = window._pinned_frame
    ptoggle = pframe.findChild(app._GroupToggleButton)
    assert ptoggle is not None
    assert "Right-click to toggle all done" in ptoggle.toolTip()

    # Excel grid entry and missing entry are clean no-ops.
    assert window.toggle_group_pasted(excel_entry.entry_id) is False
    assert window.toggle_group_pasted("missing-id") is False

    # Singular English status messages for 1-item group and 1-item pinned section.
    assert window.toggle_group_pasted(single.entry_id) is True
    assert window.status_label.text() == "Marked 1 item in group as done (not pasted)"
    assert window.toggle_group_pasted(single.entry_id) is True
    assert window.status_label.text() == "Cleared done marker for 1 item in group (not pasted)"

    assert window.toggle_group_pasted(app.PINNED_ENTRY_ID) is True
    assert window.status_label.text() == "Marked 1 pinned item as done (not pasted)"
    assert window.toggle_group_pasted(app.PINNED_ENTRY_ID) is True
    assert window.status_label.text() == "Cleared done marker for 1 pinned item (not pasted)"

    # Plural English status messages.
    multi = window.add_clipboard_text("x, y")
    assert multi is not None
    window._pin_card(multi.entry_id, 0)
    assert window.toggle_group_pasted(multi.entry_id) is True
    assert window.status_label.text() == "Marked all 2 items in group as done (not pasted)"
    assert window.toggle_group_pasted(multi.entry_id) is True
    assert window.status_label.text() == "Cleared done markers for all 2 items in group (not pasted)"
    assert window.toggle_group_pasted(app.PINNED_ENTRY_ID) is True
    assert window.status_label.text() == "Marked all 2 pinned items as done (not pasted)"
    assert window.toggle_group_pasted(app.PINNED_ENTRY_ID) is True
    assert window.status_label.text() == "Cleared done markers for all 2 pinned items (not pasted)"

    # Pending attention state blocks toggling and reports localized status.
    window._queue.attention = paste_queue.PasteJob(
        key=(multi.entry_id, 0),
        text="x",
        hwnd=43210,
        post_key="tab",
        click_delay=0,
        post_delay=0,
    )
    assert window.toggle_group_pasted(multi.entry_id) is False
    assert multi.pasted_indices == set()
    assert window.status_label.text() == "Resolve the pending item before changing done markers"
    window._queue.dismiss_attention()









