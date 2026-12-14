"""Main PySide6 floating application for SplitPaste."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from splitpaste.config import AppConfig, load_config, save_config
from splitpaste.history import ClipboardHistory, HistoryEntry
from splitpaste.settings_dialog import SettingsDialog
from splitpaste.splitter import SplitOptions
from splitpaste.styles import get_stylesheet
from splitpaste.win_input import (
    IS_WINDOWS,
    MA_NOACTIVATE,
    WM_HOTKEY,
    WM_MOUSEACTIVATE,
    apply_no_activate_style,
    parse_hotkey,
    read_windows_clipboard_history,
    register_global_hotkey,
    send_paste_and_post_key,
    set_app_user_model_id,
    unregister_global_hotkey,
)

HOTKEY_PASTE_NEXT = 1001
HOTKEY_SPLIT_CLIP = 1002

TargetKey = tuple[str, int]  # (entry_id, item_index)


def _create_app_icon() -> QIcon:
    """Create a crisp programmatic icon for the window and system tray."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setBrush(QColor("#2563eb"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 14, 14)

    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(14, 16, 36, 7, 3, 3)
    painter.setBrush(QColor("#bfdbfe"))
    painter.drawRoundedRect(14, 29, 28, 7, 3, 3)
    painter.setBrush(QColor("#6ee7b7"))
    painter.drawRoundedRect(14, 42, 36, 7, 3, 3)

    painter.end()
    return QIcon(pixmap)


class ItemCardButton(QPushButton):
    """Clickable item card that supports left-click paste and right-click toggle."""

    right_clicked = Signal(str, int)

    def __init__(
        self,
        entry_id: str,
        index: int,
        text: str,
        state: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.entry_id = entry_id
        self.index = index
        self.full_text = text
        self.setObjectName("ItemCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip(text)
        self.set_state(state)

    def set_state(self, state: str) -> None:
        prefix = f"✓ {self.index + 1:02d}  " if state == "pasted" else f"{self.index + 1:02d}  "
        single_line = " ".join(self.full_text.splitlines())
        preview = single_line if len(single_line) <= 28 else single_line[:27] + "…"
        self.setText(f"{prefix}{preview}")
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit(self.entry_id, self.index)
            event.accept()
            return
        super().mousePressEvent(event)


class SplitPasteWindow(QWidget):
    """Always-on-top, non-activating floating clipboard history & split-paste window."""

    def __init__(self, config: AppConfig | None = None, persist_config: bool = True) -> None:
        super().__init__()
        self._config = (config or load_config()).sanitized()
        self._persist_config = persist_config
        self._syncing_ui = False

        self._history = ClipboardHistory(max_entries=self._config.max_history)
        if self._persist_config and self._config.persist_history:
            self._history.load()

        # Ordered flat index of all currently split items across history: (entry_id, item_index) -> text
        self._flat_targets: list[TargetKey] = []
        self._target_texts: dict[TargetKey, str] = {}
        self._card_buttons: dict[TargetKey, ItemCardButton] = {}
        self._next_target: TargetKey | None = None

        self._drag_offset: QPoint | None = None
        self._ignore_clipboard_until = 0.0
        self._last_internal_text: str | None = None
        self._hotkeys_registered = False
        self._post_key_buttons: dict[str, QPushButton] = {}
        self._settings_dialog: SettingsDialog | None = None
        self._anim_group: QParallelAnimationGroup | None = None
        self._is_exiting = False
        self._rest_pos: QPoint | None = None

        self._setup_window_flags()
        self._build_ui()
        self._apply_config_to_ui()
        self._rebuild_history_view()
        self._setup_tray()
        self._connect_clipboard()

        QTimer.singleShot(120, self._sync_system_clipboard_history)

    def _setup_window_flags(self) -> None:
        self.setWindowTitle("SplitPaste")
        self.setWindowIcon(_create_app_icon())
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.resize(self._config.window_width, self._config.window_height)
        self.setMinimumSize(288, 320)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.root_container = QWidget(self)
        self.root_container.setObjectName("RootContainer")
        outer.addWidget(self.root_container)

        main_layout = QVBoxLayout(self.root_container)
        main_layout.setContentsMargins(0, 0, 0, 6)
        main_layout.setSpacing(8)

        # --- Header bar (draggable) ---
        self.header_bar = QFrame(self.root_container)
        self.header_bar.setObjectName("HeaderBar")
        self.header_bar.setFixedHeight(38)
        header_layout = QHBoxLayout(self.header_bar)
        header_layout.setContentsMargins(12, 0, 8, 0)
        header_layout.setSpacing(4)

        title_lbl = QLabel("SplitPaste", self.header_bar)
        title_lbl.setObjectName("TitleLabel")
        header_layout.addWidget(title_lbl)

        self.count_badge = QLabel("0条", self.header_bar)
        self.count_badge.setObjectName("CountBadge")
        header_layout.addWidget(self.count_badge)

        header_layout.addStretch()

        self.auto_btn = QPushButton("自动", self.header_bar)
        self.auto_btn.setObjectName("HeaderIconBtn")
        self.auto_btn.setCheckable(True)
        self.auto_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.auto_btn.setToolTip("自动监听剪贴板并追加到历史")
        self.auto_btn.toggled.connect(self._on_toggle_auto_listen)
        header_layout.addWidget(self.auto_btn)

        self.pin_btn = QPushButton("置顶", self.header_bar)
        self.pin_btn.setObjectName("HeaderIconBtn")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pin_btn.setToolTip("保持窗口置顶且不抢占焦点")
        self.pin_btn.toggled.connect(self._on_toggle_pin)
        header_layout.addWidget(self.pin_btn)

        self.settings_btn = QPushButton("设置", self.header_bar)
        self.settings_btn.setObjectName("HeaderIconBtn")
        self.settings_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.settings_btn.setToolTip("打开设置面板")
        self.settings_btn.clicked.connect(self.open_settings)
        header_layout.addWidget(self.settings_btn)

        hide_btn = QPushButton("—", self.header_bar)
        hide_btn.setObjectName("HeaderIconBtn")
        hide_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        hide_btn.setToolTip("最小化到任务栏")
        hide_btn.clicked.connect(self._animate_minimize)
        header_layout.addWidget(hide_btn)

        self.close_btn = QPushButton("×", self.header_bar)
        self.close_btn.setObjectName("CloseBtn")
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.setToolTip("最小化隐藏")
        self.close_btn.clicked.connect(self._on_close_button_clicked)
        header_layout.addWidget(self.close_btn)

        main_layout.addWidget(self.header_bar)

        # --- Body container ---
        body = QVBoxLayout()
        body.setContentsMargins(10, 0, 10, 0)
        body.setSpacing(8)
        main_layout.addLayout(body, stretch=1)

        # --- Delimiters row ---
        delim_row = QHBoxLayout()
        delim_row.setSpacing(5)
        delim_lbl = QLabel("拆分:", self.root_container)
        delim_lbl.setObjectName("SectionLabel")
        delim_lbl.setFixedWidth(32)
        delim_row.addWidget(delim_lbl)

        self.btn_comma = self._make_pill("逗号 ,", checked=True)
        self.btn_semicolon = self._make_pill("分号 ;", checked=True)
        self.btn_space = self._make_pill("空格 ␣", checked=False)
        self.btn_newline = self._make_pill("换行 ↵", checked=True)

        for btn in (self.btn_comma, self.btn_semicolon, self.btn_space, self.btn_newline):
            btn.toggled.connect(self._on_delimiter_toggled)
            delim_row.addWidget(btn)
        body.addLayout(delim_row)

        # --- Post-paste key row ---
        post_row = QHBoxLayout()
        post_row.setSpacing(5)
        post_lbl = QLabel("跳格:", self.root_container)
        post_lbl.setObjectName("SectionLabel")
        post_lbl.setFixedWidth(32)
        post_row.addWidget(post_lbl)

        self.post_key_group = QButtonGroup(self)
        self.post_key_group.setExclusive(True)
        post_options = [
            ("tab", "Tab ⇥"),
            ("enter", "Enter ↵"),
            ("down", "↓ 下行"),
            ("none", "无"),
        ]
        for key_id, label in post_options:
            btn = QPushButton(label, self.root_container)
            btn.setObjectName("PostKeyBtn")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(lambda _checked, k=key_id: self._set_post_key(k))
            self.post_key_group.addButton(btn)
            self._post_key_buttons[key_id] = btn
            post_row.addWidget(btn)
        body.addLayout(post_row)

        # --- Action buttons row ---
        action_row = QHBoxLayout()
        action_row.setSpacing(5)

        self.read_btn = QPushButton("读取", self.root_container)
        self.read_btn.setObjectName("SecondaryActionBtn")
        self.read_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.read_btn.clicked.connect(lambda: self.load_from_clipboard(force=True))
        action_row.addWidget(self.read_btn)

        self.next_btn = QPushButton("粘贴下一项", self.root_container)
        self.next_btn.setObjectName("PrimaryActionBtn")
        self.next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_btn.clicked.connect(self.paste_next_item)
        action_row.addWidget(self.next_btn, stretch=1)

        self.reset_btn = QPushButton("重置", self.root_container)
        self.reset_btn.setObjectName("SecondaryActionBtn")
        self.reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.reset_btn.setToolTip("清除所有已粘贴标记")
        self.reset_btn.clicked.connect(self._reset_pasted_state)
        action_row.addWidget(self.reset_btn)

        self.clear_btn = QPushButton("清空", self.root_container)
        self.clear_btn.setObjectName("SecondaryActionBtn")
        self.clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_btn.setToolTip("清空全部历史记录")
        self.clear_btn.clicked.connect(self._clear_history)
        action_row.addWidget(self.clear_btn)

        body.addLayout(action_row)

        # --- Scrollable history groups list ---
        self.scroll_area = QScrollArea(self.root_container)
        self.scroll_area.setObjectName("ItemsScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.items_container = QWidget()
        self.items_container.setObjectName("ItemsContainer")
        self.items_layout = QVBoxLayout(self.items_container)
        self.items_layout.setContentsMargins(0, 2, 4, 2)
        self.items_layout.setSpacing(8)
        self.items_layout.addStretch()

        self.scroll_area.setWidget(self.items_container)
        body.addWidget(self.scroll_area, stretch=1)

        # --- Footer status + resize grip ---
        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(2, 0, 0, 0)
        self.status_label = QLabel("复制文本自动保留到历史 · 点击条目不抢焦点粘贴", self.root_container)
        self.status_label.setObjectName("StatusBar")
        footer_row.addWidget(self.status_label, stretch=1)

        grip = QSizeGrip(self.root_container)
        grip.setFixedSize(14, 14)
        footer_row.addWidget(grip, alignment=Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        body.addLayout(footer_row)

    def _make_pill(self, text: str, checked: bool) -> QPushButton:
        btn = QPushButton(text, self.root_container)
        btn.setObjectName("PillBtn")
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return btn

    def _apply_config_to_ui(self) -> None:
        """Synchronize UI widgets and window styling with self._config."""
        self._syncing_ui = True
        try:
            self.setStyleSheet(get_stylesheet(self._config.theme))
            self.setWindowOpacity(self._config.opacity)
            self.auto_btn.setChecked(self._config.auto_listen)
            self.pin_btn.setChecked(self._config.always_on_top)
            self.btn_comma.setChecked(self._config.split_comma)
            self.btn_semicolon.setChecked(self._config.split_semicolon)
            self.btn_space.setChecked(self._config.split_space)
            self.btn_newline.setChecked(self._config.split_newline)

            self.post_key_group.setExclusive(False)
            for key_id, btn in self._post_key_buttons.items():
                btn.setChecked(key_id == self._config.post_key)
            self.post_key_group.setExclusive(True)

            self._history.set_max_entries(self._config.max_history)

            self.read_btn.setToolTip(
                f"读取当前剪贴板并加入历史 ({self._config.hotkey_split_clip})"
            )
            self.next_btn.setToolTip(
                f"粘贴当前高亮条目并自动跳格 ({self._config.hotkey_paste_next})"
            )
            self.close_btn.setToolTip(
                "隐藏到系统托盘（关闭任务栏图标，不退出）"
                if self._config.close_action == "minimize"
                else "退出程序"
            )
        finally:
            self._syncing_ui = False

        if self.isVisible():
            apply_no_activate_style(int(self.winId()), always_on_top=self._config.always_on_top)
            self._apply_hotkeys()

    def _save_current_config(self) -> None:
        if not self._persist_config:
            return
        if self._config.remember_position:
            pos = self.pos()
            self._config.window_x = pos.x()
            self._config.window_y = pos.y()
            self._config.window_width = self.width()
            self._config.window_height = self.height()
        save_config(self._config)

    def _save_history_if_enabled(self) -> None:
        if self._persist_config and self._config.persist_history:
            self._history.save()

    def _setup_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(_create_app_icon(), self)
        self.tray_icon.setToolTip("SplitPaste - 置顶拆分剪贴板")

        menu = QMenu()
        show_action = QAction("显示 / 最小化窗口", self)
        show_action.triggered.connect(self._toggle_visibility)
        menu.addAction(show_action)

        read_action = QAction("读取剪贴板并追加", self)
        read_action.triggered.connect(lambda: self.load_from_clipboard(force=True))
        menu.addAction(read_action)

        settings_action = QAction("设置...", self)
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)

        menu.addSeparator()
        quit_action = QAction("退出 SplitPaste", self)
        quit_action.triggered.connect(self._quit_app)
        menu.addAction(quit_action)

        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _connect_clipboard(self) -> None:
        clipboard = QApplication.clipboard()
        clipboard.dataChanged.connect(self._on_clipboard_changed)

    # --- Settings dialog ---

    def open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        dialog = SettingsDialog(self._config, parent=None)
        dialog.setWindowIcon(_create_app_icon())
        self._settings_dialog = dialog
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._config = dialog.result_config()
            self._apply_config_to_ui()
            self._save_current_config()
            self._save_history_if_enabled()
            self._rebuild_history_view()
            self._set_status("设置已保存并生效")
        self._settings_dialog = None

    # --- Win32 non-activating window & global hotkey hooks ---

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        hwnd = int(self.winId())
        apply_no_activate_style(hwnd, always_on_top=self._config.always_on_top)
        self._apply_hotkeys()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._save_current_config()
        self._save_history_if_enabled()
        self._unregister_hotkeys()
        self.tray_icon.hide()
        super().closeEvent(event)

    def _apply_hotkeys(self) -> None:
        self._unregister_hotkeys()
        if not IS_WINDOWS or not self._config.enable_hotkeys:
            return
        hwnd = int(self.winId())
        ok_any = False
        parsed_next = parse_hotkey(self._config.hotkey_paste_next)
        if parsed_next is not None:
            ok_any = register_global_hotkey(hwnd, HOTKEY_PASTE_NEXT, *parsed_next) or ok_any
        parsed_split = parse_hotkey(self._config.hotkey_split_clip)
        if parsed_split is not None:
            ok_any = register_global_hotkey(hwnd, HOTKEY_SPLIT_CLIP, *parsed_split) or ok_any
        self._hotkeys_registered = ok_any

    def _unregister_hotkeys(self) -> None:
        if IS_WINDOWS and self._hotkeys_registered:
            hwnd = int(self.winId())
            unregister_global_hotkey(hwnd, HOTKEY_PASTE_NEXT)
            unregister_global_hotkey(hwnd, HOTKEY_SPLIT_CLIP)
            self._hotkeys_registered = False

    def nativeEvent(self, eventType, message):  # type: ignore[override]
        if IS_WINDOWS and eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if msg.message == WM_MOUSEACTIVATE:
                return True, MA_NOACTIVATE
            if msg.message == WM_HOTKEY:
                hotkey_id = int(msg.wParam)
                if hotkey_id == HOTKEY_PASTE_NEXT:
                    QTimer.singleShot(0, self.paste_next_item)
                    return True, 0
                if hotkey_id == HOTKEY_SPLIT_CLIP:
                    QTimer.singleShot(0, self._hotkey_split_and_show)
                    return True, 0
        return super().nativeEvent(eventType, message)

    # --- Window dragging via header bar ---

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            if self.header_bar.geometry().contains(event.position().toPoint()):
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            self._rest_pos = self.pos()
            self._save_current_config()
        super().mouseReleaseEvent(event)

    # --- Core Clipboard History & Split-Paste Logic ---

    def current_split_options(self) -> SplitOptions:
        return self._config.to_split_options()

    def _on_clipboard_changed(self) -> None:
        if not self._config.auto_listen:
            return
        if time.monotonic() < self._ignore_clipboard_until:
            return
        text = QApplication.clipboard().text()
        if not text or text == self._last_internal_text:
            return
        self.add_clipboard_text(text)

    def _hotkey_split_and_show(self) -> None:
        if self.isMinimized() or not self.isVisible():
            self.show_with_animation()
        self.load_from_clipboard(force=True)

    def _sync_system_clipboard_history(self) -> None:
        """On startup, import all text items from Windows Clipboard History (Win+V)."""
        sys_items = read_windows_clipboard_history(limit=self._config.max_history)
        if sys_items:
            self._history.merge_system_history(sys_items)

        # Also ensure the active clipboard text is captured if not already present
        current_text = QApplication.clipboard().text()
        if current_text and current_text.strip():
            if not self._history.entries or self._history.entries[0].raw_text != current_text:
                self._history.add(current_text)

        if self._history.entries:
            self._next_target = None
            self._rebuild_history_view()
            self._save_history_if_enabled()
            self._set_status(
                f"已加载系统剪贴板历史，共 {len(self._history.entries)} 条"
            )

    def load_from_clipboard(self, force: bool = True) -> None:
        text = QApplication.clipboard().text()
        if not text or not text.strip():
            if force:
                self._set_status("剪贴板中没有可读取的文本")
            return
        self.add_clipboard_text(text)

    def add_clipboard_text(self, text: str) -> HistoryEntry | None:
        """Append *text* to the top of clipboard history without overwriting older items."""
        self._last_internal_text = None
        entry = self._history.add(text)
        if entry is None:
            return None

        items = entry.split_items(self.current_split_options())
        # Point next sequential paste to the first unpasted item of the newly added entry
        self._next_target = None
        for idx in range(len(items)):
            if idx not in entry.pasted_indices:
                self._next_target = (entry.entry_id, idx)
                break

        self._rebuild_history_view()
        self.scroll_area.verticalScrollBar().setValue(0)
        self._save_history_if_enabled()
        self._set_status(
            f"已收录（拆出 {len(items)} 项，共 {len(self._history.entries)} 条历史）"
        )
        return entry

    def _on_delimiter_toggled(self) -> None:
        if self._syncing_ui:
            return
        self._config.split_comma = self.btn_comma.isChecked()
        self._config.split_semicolon = self.btn_semicolon.isChecked()
        self._config.split_space = self.btn_space.isChecked()
        self._config.split_newline = self.btn_newline.isChecked()
        self._save_current_config()
        # Reset pasted markers because item indices change when split rules change
        self._history.reset_pasted()
        self._next_target = None
        self._rebuild_history_view()
        self._set_status("已按新分隔符实时重拆全部历史记录")

    def _rebuild_history_view(self) -> None:
        self._flat_targets.clear()
        self._target_texts.clear()
        self._card_buttons.clear()

        while self.items_layout.count():
            child = self.items_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()

        if not self._history.entries:
            empty = QLabel(
                "剪贴板历史为空\n\n复制任意文本将自动追加到此处（不会覆盖旧记录）\n点击条目即可不抢焦点粘贴并自动跳格",
                self.items_container,
            )
            empty.setObjectName("EmptyHint")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            self.items_layout.addWidget(empty)
            self.items_layout.addStretch()
            self._next_target = None
            self._update_count_badge()
            return

        opts = self.current_split_options()
        entry_items_list: list[tuple[HistoryEntry, list[str]]] = []
        for entry in self._history.entries:
            items = entry.split_items(opts)
            if not items:
                continue
            entry_items_list.append((entry, items))
            for idx, item_text in enumerate(items):
                key = (entry.entry_id, idx)
                self._flat_targets.append(key)
                self._target_texts[key] = item_text

        # Ensure _next_target points to a valid unpasted item if possible
        if self._next_target not in self._target_texts or self._is_pasted(self._next_target):
            self._next_target = self._find_first_unpasted()

        for entry, items in entry_items_list:
            group_frame = QFrame(self.items_container)
            group_frame.setObjectName("HistoryGroup")
            group_layout = QVBoxLayout(group_frame)
            group_layout.setContentsMargins(6, 5, 6, 6)
            group_layout.setSpacing(4)

            # Group header row (collapse toggle + timestamp/count + delete button)
            hdr_row = QHBoxLayout()
            hdr_row.setContentsMargins(2, 0, 0, 0)
            hdr_row.setSpacing(4)

            arrow = "▸" if entry.collapsed else "▾"
            preview_raw = " ".join(entry.raw_text.splitlines())
            if len(preview_raw) > 16:
                preview_raw = preview_raw[:15] + "…"
            time_part = f"{entry.created_at} · " if entry.created_at else ""
            header_text = (
                f"{arrow} {time_part}{len(items)} 项 · {preview_raw}"
                if entry.collapsed
                else f"{arrow} {time_part}{len(items)} 项"
            )

            toggle_btn = QPushButton(header_text, group_frame)
            toggle_btn.setObjectName("GroupToggleBtn")
            toggle_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            toggle_btn.setToolTip("点击折叠 / 展开此条历史记录")
            toggle_btn.clicked.connect(lambda _c, eid=entry.entry_id: self._toggle_group_collapsed(eid))
            hdr_row.addWidget(toggle_btn, stretch=1)

            del_btn = QPushButton("×", group_frame)
            del_btn.setObjectName("GroupDeleteBtn")
            del_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            del_btn.setToolTip("删除此条历史记录")
            del_btn.clicked.connect(lambda _c, eid=entry.entry_id: self._delete_history_entry(eid))
            hdr_row.addWidget(del_btn)

            group_layout.addLayout(hdr_row)

            if not entry.collapsed:
                for idx, item_text in enumerate(items):
                    key = (entry.entry_id, idx)
                    state = self._state_for_target(key)
                    card = ItemCardButton(entry.entry_id, idx, item_text, state, group_frame)
                    card.clicked.connect(
                        lambda _c, eid=entry.entry_id, i=idx: self.paste_target(eid, i)
                    )
                    card.right_clicked.connect(self._toggle_item_pasted)
                    group_layout.addWidget(card)
                    self._card_buttons[key] = card

            self.items_layout.addWidget(group_frame)

        self.items_layout.addStretch()
        self._update_count_badge()

    def _is_pasted(self, target: TargetKey | None) -> bool:
        if target is None:
            return True
        entry = self._history.get(target[0])
        return entry is not None and target[1] in entry.pasted_indices

    def _state_for_target(self, target: TargetKey) -> str:
        if self._is_pasted(target):
            return "pasted"
        if target == self._next_target:
            return "next"
        return "normal"

    def _find_first_unpasted(self) -> TargetKey | None:
        for key in self._flat_targets:
            if not self._is_pasted(key):
                return key
        return None

    def _advance_next_target(self, from_target: TargetKey) -> None:
        if not self._flat_targets:
            self._next_target = None
            return
        try:
            start_pos = self._flat_targets.index(from_target)
        except ValueError:
            self._next_target = self._find_first_unpasted()
            return
        total = len(self._flat_targets)
        for offset in range(1, total + 1):
            candidate = self._flat_targets[(start_pos + offset) % total]
            if not self._is_pasted(candidate):
                self._next_target = candidate
                return
        self._next_target = None

    def _refresh_card_states(self) -> None:
        for key, card in self._card_buttons.items():
            card.set_state(self._state_for_target(key))
        self._update_count_badge()

    def _update_count_badge(self) -> None:
        num_entries = len(self._history.entries)
        total_items = len(self._flat_targets)
        done_items = sum(1 for key in self._flat_targets if self._is_pasted(key))
        if num_entries == 0:
            self.count_badge.setText("0条")
        else:
            self.count_badge.setText(f"{num_entries}条 · {done_items}/{total_items}")

    def paste_target(self, entry_id: str, item_index: int) -> None:
        key = (entry_id, item_index)
        text = self._target_texts.get(key)
        entry = self._history.get(entry_id)
        if text is None or entry is None:
            return

        self._ignore_clipboard_until = time.monotonic() + 0.6
        self._last_internal_text = text
        QApplication.clipboard().setText(text)

        entry.pasted_indices.add(item_index)
        self._advance_next_target(key)
        self._refresh_card_states()

        if self._next_target is not None and self._next_target in self._card_buttons:
            self.scroll_area.ensureWidgetVisible(self._card_buttons[self._next_target])

        self._set_status(f"已粘贴「{text[:14]}」→ {self._post_key_label()}")

        post_key = self._config.post_key
        click_delay = self._config.click_delay_ms
        paste_delay = self._config.paste_delay_ms
        QTimer.singleShot(
            click_delay,
            lambda: send_paste_and_post_key(post_key=post_key, paste_delay_ms=paste_delay),
        )

    def paste_next_item(self) -> None:
        if not self._flat_targets:
            self._set_status("没有可粘贴的条目，请先复制文本")
            return
        if self._next_target is None:
            self._set_status("全部条目已粘贴完成！点击「重置」可重新开始")
            return
        self.paste_target(self._next_target[0], self._next_target[1])

    def _toggle_item_pasted(self, entry_id: str, item_index: int) -> None:
        entry = self._history.get(entry_id)
        if entry is None:
            return
        key = (entry_id, item_index)
        if item_index in entry.pasted_indices:
            entry.pasted_indices.remove(item_index)
            self._next_target = key
        else:
            entry.pasted_indices.add(item_index)
            if self._next_target == key:
                self._advance_next_target(key)
        self._refresh_card_states()

    def _toggle_group_collapsed(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        if entry is None:
            return
        entry.collapsed = not entry.collapsed
        self._save_history_if_enabled()
        self._rebuild_history_view()

    def _delete_history_entry(self, entry_id: str) -> None:
        if self._history.remove(entry_id):
            if self._next_target is not None and self._next_target[0] == entry_id:
                self._next_target = None
            self._save_history_if_enabled()
            self._rebuild_history_view()
            self._set_status(f"已删除 1 条历史，剩余 {len(self._history.entries)} 条")

    def _reset_pasted_state(self) -> None:
        self._history.reset_pasted()
        self._next_target = self._find_first_unpasted()
        self._refresh_card_states()
        if self._flat_targets:
            self._set_status("已重置所有粘贴状态")

    def _clear_history(self) -> None:
        self._history.clear()
        self._next_target = None
        self._save_history_if_enabled()
        self._rebuild_history_view()
        self._set_status("已清空全部剪贴板历史")

    # --- UI toggle handlers ---

    def _on_toggle_pin(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._config.always_on_top = checked
        apply_no_activate_style(int(self.winId()), always_on_top=checked)
        self._save_current_config()
        self._set_status("窗口已置顶" if checked else "已取消置顶")

    def _on_toggle_auto_listen(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._config.auto_listen = checked
        self._save_current_config()
        self._set_status("已开启自动捕获剪贴板" if checked else "已关闭自动捕获，请手动点击读取")

    def _set_post_key(self, key_id: str) -> None:
        if self._syncing_ui:
            return
        self._config.post_key = key_id
        self._save_current_config()
        self._set_status(f"粘贴后动作：{self._post_key_label()}")

    def _post_key_label(self) -> str:
        return {
            "tab": "Tab (下一格)",
            "enter": "Enter (下一行)",
            "down": "↓ (下行)",
            "right": "→ (右格)",
            "none": "无附加按键",
        }.get(self._config.post_key, self._config.post_key)

    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)

    # --- Window animations (startup / hide / exit) ---

    def _stop_active_animation(self) -> None:
        if self._anim_group is not None:
            self._anim_group.stop()
            self._anim_group.deleteLater()
            self._anim_group = None

    def show_with_animation(self) -> None:
        """Show the window with a smooth fade-in and upward slide animation."""
        if self._is_exiting:
            return
        self._stop_active_animation()

        target_pos = self._rest_pos if self._rest_pos is not None else self.pos()
        start_pos = QPoint(target_pos.x(), target_pos.y() + 14)
        self._rest_pos = target_pos

        self.setWindowOpacity(0.0)
        self.move(start_pos)
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()

        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(self, b"windowOpacity")
        fade.setDuration(220)
        fade.setStartValue(0.0)
        fade.setEndValue(self._config.opacity)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        slide = QPropertyAnimation(self, b"pos")
        slide.setDuration(220)
        slide.setStartValue(start_pos)
        slide.setEndValue(target_pos)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        group.addAnimation(fade)
        group.addAnimation(slide)

        def _on_done() -> None:
            self.move(target_pos)
            self.setWindowOpacity(self._config.opacity)
            self._anim_group = None

        group.finished.connect(_on_done)
        self._anim_group = group
        group.start()

    def _animate_minimize(self) -> None:
        """Minimize to taskbar with a smooth fade-out and downward slide."""
        if not self.isVisible() or self.isMinimized():
            self.showMinimized()
            return
        self._stop_active_animation()

        origin_pos = self.pos()
        self._rest_pos = origin_pos
        end_pos = QPoint(origin_pos.x(), origin_pos.y() + 14)

        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(self, b"windowOpacity")
        fade.setDuration(160)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.InCubic)

        slide = QPropertyAnimation(self, b"pos")
        slide.setDuration(160)
        slide.setStartValue(origin_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.Type.InCubic)

        group.addAnimation(fade)
        group.addAnimation(slide)

        def _on_done() -> None:
            self.showMinimized()
            self.move(origin_pos)
            self.setWindowOpacity(self._config.opacity)
            self._anim_group = None

        group.finished.connect(_on_done)
        self._anim_group = group
        group.start()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        if event.type() == QEvent.Type.WindowStateChange:
            was_minimized = bool(event.oldState() & Qt.WindowState.WindowMinimized)
            now_minimized = self.isMinimized()
            if was_minimized and not now_minimized and self.isVisible() and not self._is_exiting:
                QTimer.singleShot(0, self.show_with_animation)
        super().changeEvent(event)

    def _animate_hide(self) -> None:
        """Hide the window to tray with a smooth fade-out and downward slide."""
        if not self.isVisible() or self.isMinimized():
            self.hide()
            return
        self._stop_active_animation()

        origin_pos = self.pos()
        self._rest_pos = origin_pos
        end_pos = QPoint(origin_pos.x(), origin_pos.y() + 12)

        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(self, b"windowOpacity")
        fade.setDuration(160)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.InCubic)

        slide = QPropertyAnimation(self, b"pos")
        slide.setDuration(160)
        slide.setStartValue(origin_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.Type.InCubic)

        group.addAnimation(fade)
        group.addAnimation(slide)

        def _on_done() -> None:
            self.hide()
            self.move(origin_pos)
            self.setWindowOpacity(self._config.opacity)
            self._anim_group = None

        group.finished.connect(_on_done)
        self._anim_group = group
        group.start()

    def _toggle_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self._animate_hide()
        else:
            self.show_with_animation()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._toggle_visibility()

    def _on_close_button_clicked(self) -> None:
        if self._config.close_action == "exit":
            self._quit_app()
        else:
            self._animate_hide()

    def _finalize_quit(self) -> None:
        self._unregister_hotkeys()
        self.tray_icon.hide()
        QApplication.quit()

    def _quit_app(self) -> None:
        if self._is_exiting:
            return
        self._is_exiting = True
        self._stop_active_animation()

        # Save resting geometry before exit animation shifts window position
        if self._rest_pos is not None and not self.isVisible():
            self.move(self._rest_pos)
        self._save_current_config()
        self._save_history_if_enabled()

        if not self.isVisible() or self.isMinimized():
            self._finalize_quit()
            return

        origin_pos = self.pos()
        end_pos = QPoint(origin_pos.x(), origin_pos.y() + 14)

        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(self, b"windowOpacity")
        fade.setDuration(180)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.InCubic)

        slide = QPropertyAnimation(self, b"pos")
        slide.setDuration(180)
        slide.setStartValue(origin_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.Type.InCubic)

        group.addAnimation(fade)
        group.addAnimation(slide)
        group.finished.connect(self._finalize_quit)
        self._anim_group = group
        group.start()


def run() -> int:
    """Launch the SplitPaste desktop application."""
    set_app_user_model_id("SplitPaste.App")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("SplitPaste")
    app.setWindowIcon(_create_app_icon())

    config = load_config()
    window = SplitPasteWindow(config=config, persist_config=True)

    screen = app.primaryScreen()
    if (
        config.remember_position
        and config.window_x is not None
        and config.window_y is not None
    ):
        window.move(config.window_x, config.window_y)
    elif screen is not None:
        geo = screen.availableGeometry()
        window.move(geo.right() - window.width() - 24, geo.top() + 80)

    window.show_with_animation()
    return app.exec()
