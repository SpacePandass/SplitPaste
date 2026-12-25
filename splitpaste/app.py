"""Main PySide6 floating application for SplitPaste."""

from __future__ import annotations

import ctypes
import math
import random
import sys
import threading
import time
import zlib
from datetime import datetime
from ctypes import wintypes
from contextlib import contextmanager
from dataclasses import astuple, replace
from pathlib import Path

from PySide6.QtCore import (
    QDir,
    QLockFile,
    QEasingCurve,
    QEvent,
    QMimeData,
    QParallelAnimationGroup,
    QPoint,
    QSize,
    QPropertyAnimation,
    QVariantAnimation,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QAction, QCursor, QDrag, QGuiApplication, QIcon, QKeySequence, QPixmap, QShortcut, QTextDocument, QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPlainTextEdit,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QStackedLayout,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from splitpaste.config import AppConfig, load_config, save_config
from splitpaste.background import BackgroundWidget
from splitpaste.edge_dock import EdgeDock, clamp_position, drag_target, left_button_held
from splitpaste.storage import get_app_data_dir, legacy_history_marker, migrate_legacy_data, read_legacy_history, write_json
from splitpaste.ocr_pack import trust_available
from splitpaste.themes import CUSTOM_THEME, THEMES, builtin_appearance, reload_themes
from splitpaste import __version__, excel, ocr, win_input
from splitpaste.logging_setup import get_logger, install_exception_hooks, setup_error_logging
from splitpaste.media import Media
from splitpaste.history import ClipboardHistory, HistoryEntry
from splitpaste.pinned import PinnedStore
from splitpaste.paste_queue import PasteJob, PasteQueue
from splitpaste.settings_dialog import SettingsDialog
from splitpaste.splitter import SplitOptions
from splitpaste.icons import app_icon, glyph
from splitpaste.i18n import (
    format_copy_excel_status,
    format_copy_pinned_status,
    format_count,
    format_search_count,
    format_toggle_group_done_status,
    tr,
)
from splitpaste.styles import get_stylesheet, palette
from splitpaste.win_input import (
    IS_WINDOWS,
    MA_ACTIVATE,
    MA_NOACTIVATE,
    WM_HOTKEY,
    WM_MOUSEACTIVATE,
    apply_no_activate_style,
    parse_hotkey,
    read_windows_clipboard_history,
    register_global_hotkey,
    clipboard_capture_allowed,
    ClipboardBusyError,
    clipboard_sequence,
    foreground_window,
    set_app_user_model_id,
    unregister_global_hotkey,
)

HOTKEY_PASTE_NEXT = 1001
HOTKEY_SPLIT_CLIP = 1002

OCR_MAX_SIDE = 4096
OCR_MAX_IMAGE_BYTES = 16 * 1024 * 1024
OCR_MAX_PENDING_BYTES = 48 * 1024 * 1024
OCR_MAX_PENDING = 4
QUIT_OCR_WAIT_SECONDS = 2.5

TargetKey = tuple[str, int]  # (entry_id, item_index)
PINNED_ENTRY_ID = "__pinned__"
PINNED_DRAG_MIME = "application/x-splitpaste-pinned-index"
MAX_CARD_PREVIEW_CHARS = 4000


class CardPreviewPopup(QFrame):
    """Non-activating floating preview for truncated candidate card text."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setObjectName("CardPreviewPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(0)
        self.text_view = QPlainTextEdit(self)
        self.text_view.setObjectName("CardPreviewText")
        self.text_view.setReadOnly(True)
        self.text_view.setFrameShape(QFrame.Shape.NoFrame)
        self.text_view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.text_view.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.text_view.document().setDocumentMargin(0)
        layout.addWidget(self.text_view)

    def show_for_card(self, text: str, card: QWidget, host: QWidget, stylesheet: str) -> None:
        display = text
        if len(display) > MAX_CARD_PREVIEW_CHARS:
            display = f"{display[:MAX_CARD_PREVIEW_CHARS]}\n…（共 {len(text):,} 字符，点击「查看原文」浏览全部）"
        self.setStyleSheet(stylesheet)
        self.ensurePolished()
        self.text_view.ensurePolished()
        self.text_view.setPlainText(display)

        card_top_left = card.mapToGlobal(QPoint(0, 0))
        card_center = card.mapToGlobal(card.rect().center())
        screen = QGuiApplication.screenAt(card_center) or host.screen() or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else host.frameGeometry()

        max_popup_w = min(460, max(280, area.width() // 3))
        max_popup_h = min(420, max(160, int(area.height() * 0.6)))

        measure = QTextDocument()
        measure.setDefaultFont(self.text_view.font())
        measure.setDocumentMargin(0)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        measure.setDefaultTextOption(opt)
        measure.setPlainText(display)
        measure.setTextWidth(-1)
        ideal_w = math.ceil(measure.idealWidth()) + 12
        content_w = min(max_popup_w - 24, max(220, ideal_w))
        measure.setTextWidth(content_w)
        line_h = max(18, self.text_view.fontMetrics().lineSpacing())
        doc_h = math.ceil(measure.size().height())
        content_h = min(max_popup_h - 18, max(line_h, doc_h + 10))

        popup_w = content_w + 24
        popup_h = content_h + 18
        self.resize(popup_w, popup_h)

        host_rect = host.frameGeometry()
        gap = 8
        if host_rect.left() - gap - popup_w >= area.left():
            x = host_rect.left() - gap - popup_w
            y = card_top_left.y()
        elif host_rect.right() + gap + popup_w <= area.right():
            x = host_rect.right() + gap
            y = card_top_left.y()
        else:
            x = max(area.left(), min(card_top_left.x(), area.right() - popup_w + 1))
            below_y = card_top_left.y() + card.height() + 6
            if below_y + popup_h <= area.bottom():
                y = below_y
            else:
                y = card_top_left.y() - popup_h - 6
        y = max(area.top(), min(y, area.bottom() - popup_h + 1))
        self.move(x, y)
        self.show()


class ItemCardButton(QPushButton):
    """Clickable item card that supports left-click paste, Ctrl+click copy, and right-click toggle."""

    right_clicked = Signal(str, int)
    edit_requested = Signal(str, int)
    copy_requested = Signal(str, int)
    hover_entered = Signal(object)
    hover_left = Signal(object)

    def __init__(
        self,
        entry_id: str,
        index: int,
        text: str,
        state: str,
        icons: dict[str, QIcon],
        parent: QWidget | None = None,
        media: Media | None = None,
        thumbnail: QPixmap | None = None,
        *,
        editable: bool = False,
        language: str = "zh_CN",
    ) -> None:
        super().__init__(parent)
        self.entry_id = entry_id
        self.index = index
        self.full_text = text
        self._editable = editable
        self._icons = icons
        self.edit_btn: QPushButton | None = None
        self.pin_btn: QPushButton | None = None
        self.remove_btn: QPushButton | None = None
        self._is_truncated = False
        self._preview_text = "" if thumbnail is not None else ("\n".join(media.paths) if media else text)
        self._has_multi_media = bool(media and thumbnail is None and len(media.paths) > 1)
        self.setIconSize(QSize(15, 15))
        self.setObjectName("ItemCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        hint = tr("card_tip", language)
        if editable:
            hint += tr("card_tip_edit_suffix", language)
        self.setToolTip(hint + "\n" + text[:500] + ("…" if len(text) > 500 else ""))
        if thumbnail is not None:
            self._icons = dict.fromkeys(icons, QIcon(thumbnail))
            self.setIconSize(thumbnail.size())
            self.setMinimumHeight(thumbnail.height() + 18)
        elif media:
            self.setToolTip("\n".join((hint, *media.paths)))
        self.set_state(state)

    @property
    def is_truncated(self) -> bool:
        return self._is_truncated

    @property
    def preview_text(self) -> str:
        return self._preview_text

    def set_state(self, state: str) -> None:
        if self.property("state") == state:
            return
        self.setProperty("state", state)
        self.setIcon(self._icons[state])
        self.style().unpolish(self)
        self.style().polish(self)
        self._update_preview()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_preview()

    def _update_preview(self) -> None:
        inset = 29 + self.iconSize().width()
        available = max(1, self.width() - inset)
        text = " ".join(self.full_text[:256].splitlines()) or "（空项，仅执行跳格动作）"
        preview = self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, available)
        self._is_truncated = bool(self._preview_text) and (
            preview != text
            or len(self.full_text) > 256
            or "\n" in self.full_text
            or "\r" in self.full_text
            or self._has_multi_media
        )
        self.setText(preview.replace("&", "&&"))

    def event(self, event) -> bool:  # type: ignore[override]
        if event.type() == QEvent.Type.ToolTip and self._is_truncated and self._preview_text:
            event.accept()
            return True
        return super().event(event)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        super().enterEvent(event)
        self.hover_entered.emit(self)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        super().leaveEvent(event)
        self.hover_left.emit(self)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self.hover_left.emit(self)
        if event.button() == Qt.MouseButton.LeftButton:
            mods = event.modifiers()
            if self._editable and (mods & Qt.KeyboardModifier.AltModifier):
                event.accept()
                self.edit_requested.emit(self.entry_id, self.index)
                return
            if mods & Qt.KeyboardModifier.ControlModifier:
                event.accept()
                self.copy_requested.emit(self.entry_id, self.index)
                return
        if event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit(self.entry_id, self.index)
            event.accept()
            return
        super().mousePressEvent(event)


class _GroupToggleButton(QPushButton):
    """Group header button: left-click toggles collapse, Ctrl+click copies, right-click toggles all done."""

    copy_requested = Signal()
    right_clicked = Signal()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if (
            event.button() == Qt.MouseButton.LeftButton
            and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        ):
            event.accept()
            self.copy_requested.emit()
            return
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self.right_clicked.emit()
            return
        super().mousePressEvent(event)


class _PinnedDragHandle(QLabel):
    """Drag handle for reordering pinned cards without triggering click-to-paste."""

    def __init__(self, index: int, icon: QIcon, parent: QWidget | None = None, *, enabled: bool = True) -> None:
        super().__init__(parent)
        self.pinned_index = index
        self._drag_enabled = enabled
        self._drag_start: QPoint | None = None
        self.setObjectName("DragHandle")
        self.setFixedSize(18, 26)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setPixmap(icon.pixmap(QSize(14, 14)))
        if enabled:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_enabled and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if (
            self._drag_enabled
            and self._drag_start is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and (event.position().toPoint() - self._drag_start).manhattanLength() >= QApplication.startDragDistance()
        ):
            self._drag_start = None
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(PINNED_DRAG_MIME, str(self.pinned_index).encode("ascii"))
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.MoveAction)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._drag_start = None
        super().mouseReleaseEvent(event)


class _PinnedListContainer(QWidget):
    """Drop target container for drag-reordering pinned cards."""

    reordered = Signal(int, int)

    def __init__(self, parent: QWidget | None = None, *, accept_drops: bool = True) -> None:
        super().__init__(parent)
        self._rows: list[QWidget] = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)
        self._indicator = QFrame(self)
        self._indicator.setObjectName("PinnedDropIndicator")
        self._indicator.setFixedHeight(2)
        self._indicator.hide()
        self.setAcceptDrops(accept_drops)

    def add_row(self, row_widget: QWidget) -> None:
        self._rows.append(row_widget)
        self._layout.addWidget(row_widget)

    def _drop_slot(self, y: float) -> int:
        for idx, row in enumerate(self._rows):
            if y < row.geometry().center().y():
                return idx
        return len(self._rows)

    def _show_indicator(self, slot: int) -> None:
        if not self._rows:
            self._indicator.hide()
            return
        if slot <= 0:
            y = 0
        elif slot >= len(self._rows):
            y = self._rows[-1].geometry().bottom()
        else:
            y = (self._rows[slot - 1].geometry().bottom() + self._rows[slot].geometry().top()) // 2
        self._indicator.setGeometry(0, max(0, y - 1), self.width(), 2)
        self._indicator.raise_()
        self._indicator.show()

    def dragEnterEvent(self, event) -> None:  # type: ignore[override]
        if event.mimeData().hasFormat(PINNED_DRAG_MIME):
            event.acceptProposedAction()
            self._show_indicator(self._drop_slot(event.position().y()))
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # type: ignore[override]
        if event.mimeData().hasFormat(PINNED_DRAG_MIME):
            event.acceptProposedAction()
            self._show_indicator(self._drop_slot(event.position().y()))
            return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:  # type: ignore[override]
        self._indicator.hide()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # type: ignore[override]
        self._indicator.hide()
        if not event.mimeData().hasFormat(PINNED_DRAG_MIME):
            event.ignore()
            return
        try:
            from_index = int(bytes(event.mimeData().data(PINNED_DRAG_MIME)).decode("ascii"))
        except (ValueError, UnicodeDecodeError):
            event.ignore()
            return
        slot = self._drop_slot(event.position().y())
        target_index = slot - 1 if slot > from_index else slot
        target_index = max(0, min(len(self._rows) - 1, target_index))
        event.acceptProposedAction()
        if target_index != from_index:
            self.reordered.emit(from_index, target_index)


class _SearchLineEdit(QLineEdit):
    """Line edit that reports focus transitions, clicks, and Escape key to its container."""

    focus_changed = Signal(bool)
    escape_pressed = Signal()
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self.clicked.emit()
        super().mousePressEvent(event)

    def focusInEvent(self, event) -> None:  # type: ignore[override]
        super().focusInEvent(event)
        self.focus_changed.emit(True)

    def focusOutEvent(self, event) -> None:  # type: ignore[override]
        super().focusOutEvent(event)
        self.focus_changed.emit(False)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self.escape_pressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class InlineSearchWidget(QWidget):
    """Footer search button that smoothly expands into an inline filter box on hover."""

    query_changed = Signal(str)
    focus_changed = Signal(bool)
    focus_requested = Signal()
    submit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = False
        self._expanded_width = 176

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.setSpacing(0)

        self.search_btn = QPushButton("查找", self)
        self.search_btn.setObjectName("SecondaryActionBtn")
        self.search_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.setToolTip(tr("search_btn_tip"))
        self.search_btn.clicked.connect(lambda: self.expand(focus=True))
        self._stack.addWidget(self.search_btn)

        self.input_box = QFrame(self)
        self.input_box.setObjectName("InlineSearchBox")
        box_layout = QHBoxLayout(self.input_box)
        box_layout.setContentsMargins(0, 0, 2, 0)
        box_layout.setSpacing(2)

        self.line_edit = _SearchLineEdit(self.input_box)
        self.line_edit.setObjectName("InlineSearchInput")
        self.line_edit.setMaxLength(128)
        self.line_edit.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.line_edit.setPlaceholderText(tr("search_placeholder"))
        self.line_edit.setToolTip(tr("search_input_tip"))
        self.line_edit.textChanged.connect(self.query_changed.emit)
        self.line_edit.returnPressed.connect(self.submit_requested.emit)
        self.line_edit.focus_changed.connect(self._on_input_focus_changed)
        self.line_edit.escape_pressed.connect(lambda: self.clear_search(collapse=True))
        self.line_edit.clicked.connect(self.focus_requested.emit)
        box_layout.addWidget(self.line_edit, stretch=1)

        self.clear_btn = QPushButton("×", self.input_box)
        self.clear_btn.setObjectName("InlineSearchClearBtn")
        self.clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_btn.setFixedSize(22, 22)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setToolTip("清空搜索")
        self.clear_btn.clicked.connect(self._on_clear_clicked)
        box_layout.addWidget(self.clear_btn)

        self._stack.addWidget(self.input_box)
        self._stack.setCurrentWidget(self.search_btn)

        self._collapsed_width = max(48, self.search_btn.sizeHint().width())
        self.setFixedHeight(28)
        self.setFixedWidth(self._collapsed_width)

        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda value: self.setFixedWidth(int(round(value))))
        self._anim.finished.connect(self._on_anim_finished)

        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.setInterval(160)
        self._collapse_timer.timeout.connect(self.collapse)

    @property
    def expanded(self) -> bool:
        return self._expanded

    def text(self) -> str:
        return self.line_edit.text()

    def apply_language(self, lang: str) -> None:
        self.search_btn.setText(tr("search_btn", lang))
        self.search_btn.setToolTip(tr("search_btn_tip", lang))
        self.line_edit.setPlaceholderText(tr("search_placeholder", lang))
        self.line_edit.setToolTip(tr("search_input_tip", lang))
        self.clear_btn.setToolTip(tr("search_clear_tip", lang))
        self._collapsed_width = max(48, self.search_btn.sizeHint().width())
        if not self._expanded and self._anim.state() != QVariantAnimation.State.Running:
            self.setFixedWidth(self._collapsed_width)

    def set_expanded_width(self, width: int) -> None:
        self._expanded_width = max(136, int(width))
        if self._expanded and self._anim.state() != QVariantAnimation.State.Running:
            self.setFixedWidth(self._expanded_width)

    def input_contains_global(self, global_pos: QPoint) -> bool:
        if not self._expanded or not self.line_edit.isVisible():
            return False
        return self.line_edit.rect().contains(self.line_edit.mapFromGlobal(global_pos))

    def _animate_to(self, target_width: int, duration: int) -> None:
        self._anim.stop()
        start = self.width()
        if start == target_width:
            self._on_anim_finished()
            return
        self._anim.setDuration(duration)
        self._anim.setStartValue(float(start))
        self._anim.setEndValue(float(target_width))
        self._anim.start()

    def _on_anim_finished(self) -> None:
        if not self._expanded:
            self._stack.setCurrentWidget(self.search_btn)
            self.setFixedWidth(self._collapsed_width)

    def expand(self, *, focus: bool = False) -> None:
        self._collapse_timer.stop()
        if not self._expanded:
            self._expanded = True
            self._stack.setCurrentWidget(self.input_box)
            self._animate_to(self._expanded_width, duration=180)
        if focus:
            self.focus_requested.emit()

    def collapse(self, *, force: bool = False) -> None:
        self._collapse_timer.stop()
        if not force and (self.line_edit.text() or self.line_edit.hasFocus()):
            return
        if not self._expanded:
            return
        self._expanded = False
        self._animate_to(self._collapsed_width, duration=160)

    def clear_focus(self) -> None:
        if self.line_edit.hasFocus():
            self.line_edit.clearFocus()

    def clear_search(self, *, collapse: bool = False) -> None:
        if self.line_edit.text():
            self.line_edit.clear()
        self.clear_focus()
        if collapse:
            self.collapse(force=True)

    def _on_clear_clicked(self) -> None:
        had_text = bool(self.line_edit.text())
        self.clear_search(collapse=not had_text)

    def _on_input_focus_changed(self, focused: bool) -> None:
        self.input_box.setProperty("focused", focused)
        self.input_box.style().unpolish(self.input_box)
        self.input_box.style().polish(self.input_box)
        self.focus_changed.emit(focused)
        if not focused and not self.line_edit.text() and not self.underMouse():
            self._collapse_timer.start()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        super().enterEvent(event)
        self.expand(focus=False)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        super().leaveEvent(event)
        if not self.line_edit.text() and not self.line_edit.hasFocus():
            self._collapse_timer.start()


class SplitPasteWindow(QWidget):
    """Always-on-top, non-activating floating clipboard history & split-paste window."""

    def __init__(self, config: AppConfig | None = None, persist_config: bool = True) -> None:
        super().__init__()
        self._config = (config or load_config()).sanitized()
        self._persist_config = persist_config
        if self._persist_config and self._disk_clear_guard():
            self._config.import_system_history = False
        self._syncing_ui = False

        self._history = ClipboardHistory(max_entries=self._config.max_history)
        if self._persist_config and self._config.persist_history:
            self._history.load()
        self._pinned = PinnedStore()
        if self._persist_config:
            self._pinned.load()

        # Ordered flat index of all currently split items across history: (entry_id, item_index) -> text
        self._flat_targets: list[TargetKey] = []
        self._target_texts: dict[TargetKey, str] = {}
        self._card_edits: dict[str, dict[int, str]] = {}
        self._card_buttons: dict[TargetKey, ItemCardButton] = {}
        self._entry_counts: dict[str, int] = {}
        self._group_frames: dict[str, tuple[tuple, QFrame]] = {}
        self._pinned_frame: tuple[tuple, QFrame] | None = None
        self._thumbnails: dict[str, QPixmap] = {}
        self._empty_hint: QLabel | None = None
        self._no_match_hint: QLabel | None = None
        self._no_items_hint: QLabel | None = None
        self._search_query = ""
        self._search_match_count = 0
        self._search_visible_targets: list[TargetKey] = []
        self._search_visible_groups: list[str] = []
        self._search_focus_active = False
        self._special_card_keys: set[TargetKey] = set()
        self._next_target: TargetKey | None = None
        self._active_entry_id: str | None = self._history.entries[0].entry_id if self._history.entries else None
        self._batch_start = 0

        self._drag_offset: QPoint | None = None
        self._drag_origin: QPoint | None = None
        self._drag_edge = None
        self._drag_dock_timer = QTimer(self)
        self._drag_dock_timer.setSingleShot(True)
        self._drag_dock_timer.setInterval(135)
        self._drag_dock_timer.timeout.connect(self._finish_drag_dock)
        self._clipboard_retry = None
        self._clipboard_retry_timer = QTimer(self)
        self._clipboard_retry_timer.setSingleShot(True)
        self._clipboard_retry_timer.setInterval(16)
        self._clipboard_retry_timer.timeout.connect(self._retry_clipboard_read)
        self._queue = PasteQueue(self)
        self._queue.completed.connect(self._paste_completed)
        self._queue.stopped.connect(self._paste_stopped)
        self._queue.changed.connect(self._queue_changed)
        self._hotkey_error = ""
        self._storage_errors: set[str] = set()
        self._hotkeys_registered = False
        self._shortcut_recording = False
        self._post_key_buttons: dict[str, QPushButton] = {}
        self._settings_dialog: QDialog | None = None
        self._excel_preview_data: tuple[list[list[str]], excel.PastePreview] | None = None
        self._anim_group: QParallelAnimationGroup | None = None
        self._is_exiting = False
        self._quit_ocr_deadline: float | None = None
        self._rest_pos: QPoint | None = None
        self._ocr_jobs: dict[str, tuple[threading.Event, int]] = {}
        self._ocr_running: str | None = None
        self._ocr_pool = QThreadPool(self)
        self._ocr_pool.setMaxThreadCount(1)
        self._initial_show_done = False
        self._rotation_timer = QTimer(self)
        self._rotation_timer.timeout.connect(self._advance_theme_rotation)
        self._tray_revealing = False
        self._tray_reveal_timer = QTimer(self)
        self._tray_reveal_timer.setSingleShot(True)
        self._tray_reveal_timer.setInterval(250)  # Cover the existing 220 ms show animation.
        self._tray_reveal_timer.timeout.connect(self._finish_tray_reveal)

        self._edge = EdgeDock(self)
        self._edge.handle.detach.connect(lambda: self._leave_edge(reveal=True))
        self._card_preview = CardPreviewPopup()
        self.destroyed.connect(self._card_preview.deleteLater)
        self._preview_card: ItemCardButton | None = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(260)
        self._preview_timer.timeout.connect(self._show_card_preview)
        self._setup_window_flags()
        self._build_ui()
        self._apply_config_to_ui()
        self._rebuild_history_view()
        self._setup_tray()
        self._connect_clipboard()

        if self._config.auto_listen:
            QTimer.singleShot(120, self._sync_system_clipboard_history)

    def _setup_window_flags(self) -> None:
        self.setWindowTitle("SplitPaste")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, self._config.always_on_top)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.resize(self._config.window_width, self._config.window_height)
        self.setMinimumSize(350, 320)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.root_container = BackgroundWidget(self)
        self.root_container.setObjectName("RootContainer")
        outer.addWidget(self.root_container)

        main_layout = QVBoxLayout(self.root_container)
        main_layout.setContentsMargins(0, 0, 0, 6)
        main_layout.setSpacing(8)

        # --- Header bar (draggable) ---
        self.header_bar = QFrame(self.root_container)
        self.header_bar.setObjectName("HeaderBar")
        self.header_bar.setFixedHeight(44)
        header_layout = QHBoxLayout(self.header_bar)
        header_layout.setContentsMargins(10, 0, 6, 0)
        header_layout.setSpacing(2)
        logo = QLabel(self.header_bar)
        logo.setPixmap(self.windowIcon().pixmap(QSize(20, 20), self.devicePixelRatioF()))
        header_layout.addWidget(logo)
        header_layout.addSpacing(2)

        title_lbl = QLabel("SplitPaste", self.header_bar)
        title_lbl.setObjectName("TitleLabel")
        header_layout.addWidget(title_lbl)

        self.count_badge = QLabel("0条", self.header_bar)
        self.count_badge.setObjectName("CountBadge")
        self.count_badge.setFixedHeight(20)
        self.count_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_badge.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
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

        self._dock_buttons = {}
        for side, label in (("left", "左"), ("right", "右")):
            button = QPushButton(self.header_bar)
            button.setObjectName("HeaderIconBtn")
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolTip(f"{label}侧贴边隐藏；再次点击解除")
            button.clicked.connect(lambda _checked, value=side: self._toggle_edge(value))
            self._dock_buttons[side] = button
            header_layout.addWidget(button)

        hide_btn = QPushButton("—", self.header_bar)
        hide_btn.setObjectName("HeaderIconBtn")
        hide_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        hide_btn.setToolTip("收起到系统托盘")
        hide_btn.clicked.connect(self._animate_hide)
        header_layout.addWidget(hide_btn)

        self.close_btn = QPushButton("×", self.header_bar)
        self.close_btn.setObjectName("CloseBtn")
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.setToolTip("最小化隐藏")
        self.close_btn.clicked.connect(self._on_close_button_clicked)
        header_layout.addWidget(self.close_btn)

        self._toolbar = {
            "listen": self.auto_btn, "pin": self.pin_btn, "settings": self.settings_btn,
            "dock-left": self._dock_buttons["left"], "dock-right": self._dock_buttons["right"],
            "minimize": hide_btn, "close": self.close_btn,
        }
        self.auto_btn.setProperty("listen", True)
        for button in self._toolbar.values():
            button.setAccessibleName(button.toolTip())
            button.setText("")
            button.setFixedSize(24, 24)
            button.setIconSize(QSize(16, 16))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        main_layout.addWidget(self.header_bar)

        # --- Body container ---
        body = QVBoxLayout()
        body.setContentsMargins(10, 0, 10, 0)
        body.setSpacing(8)
        main_layout.addLayout(body, stretch=1)

        # --- Delimiters row ---
        delim_row = QHBoxLayout()
        delim_row.setSpacing(5)
        self._delim_lbl = QLabel("拆分", self.root_container)
        self._delim_lbl.setObjectName("SectionLabel")
        self._delim_lbl.setFixedWidth(32)
        delim_row.addWidget(self._delim_lbl)

        self.btn_comma = self._make_pill("逗号", checked=True)
        self.btn_semicolon = self._make_pill("分号", checked=True)
        self.btn_space = self._make_pill("空格", checked=False)
        self.btn_tab = self._make_pill("Tab", checked=False)
        self.btn_newline = self._make_pill("换行", checked=True)

        for btn in (self.btn_comma, self.btn_semicolon, self.btn_space, self.btn_tab, self.btn_newline):
            btn.toggled.connect(self._on_delimiter_toggled)
            delim_row.addWidget(btn, 1)
        manage_btn = self._make_pill("＋", False)
        manage_btn.setCheckable(False)
        manage_btn.setToolTip("添加或删除自定义分隔符")
        manage_btn.setFixedWidth(26)
        manage_btn.clicked.connect(lambda: self.open_settings(edit_custom=True))
        delim_row.addWidget(manage_btn)
        body.addLayout(delim_row)
        self.custom_area = QScrollArea(self.root_container)
        self.custom_area.setObjectName("ItemsScroll")
        self.custom_area.setWidgetResizable(True)
        self.custom_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.custom_area.setFocusPolicy(Qt.NoFocus)
        body.addWidget(self.custom_area)

        # --- Post-paste key row ---
        post_row = QHBoxLayout()
        post_row.setSpacing(5)
        self._post_lbl = QLabel("跳格", self.root_container)
        self._post_lbl.setObjectName("SectionLabel")
        self._post_lbl.setFixedWidth(32)
        post_row.addWidget(self._post_lbl)

        self.post_key_group = QButtonGroup(self)
        self.post_key_group.setExclusive(True)
        post_options = [
            ("tab", "Tab"),
            ("enter", "Enter"),
            ("down", "下行"),
            ("right", "右移"),
            ("none", "无"),
        ]
        for key_id, label in post_options:
            btn = QPushButton(label, self.root_container)
            btn.setObjectName("PostKeyBtn")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, k=key_id: self._set_post_key(k))
            self.post_key_group.addButton(btn)
            self._post_key_buttons[key_id] = btn
            post_row.addWidget(btn, 1)
        body.addLayout(post_row)

        # --- Action buttons row ---
        action_row = QHBoxLayout()
        action_row.setSpacing(6)

        self.read_btn = QPushButton("读取", self.root_container)
        self.read_btn.setObjectName("SecondaryActionBtn")
        self.read_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.read_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.read_btn.clicked.connect(lambda: self.load_from_clipboard(force=True))
        action_row.addWidget(self.read_btn)

        self.next_btn = QPushButton("粘贴下一项", self.root_container)
        self.next_btn.setObjectName("PrimaryActionBtn")
        self.next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_btn.setMinimumWidth(96)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.clicked.connect(self.paste_next_item)
        action_row.addWidget(self.next_btn, stretch=1)

        self.reset_btn = QPushButton("重置", self.root_container)
        self.reset_btn.setObjectName("SecondaryActionBtn")
        self.reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.setToolTip("清除当前批次的处理标记")
        self.reset_btn.clicked.connect(self._reset_pasted_state)
        action_row.addWidget(self.reset_btn)

        self.clear_btn = QPushButton("清空", self.root_container)
        self.clear_btn.setObjectName("SecondaryActionBtn")
        self.clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setToolTip("清理 SplitPaste 历史，不影响 Win+V")
        self.clear_btn.clicked.connect(lambda: self._request_clear_history(self._config.persist_history))
        action_row.addWidget(self.clear_btn)

        body.addLayout(action_row)

        self._attention_panel = QWidget(self.root_container)
        attention_layout = QVBoxLayout(self._attention_panel)
        attention_layout.setContentsMargins(0, 0, 0, 0)
        self._attention_label = QLabel("本项可能已填入。请核对原目标后选择：", self._attention_panel)
        self._attention_label.setObjectName("HintText")
        self._attention_label.setWordWrap(True)
        attention_layout.addWidget(self._attention_label)
        options = QHBoxLayout()
        self._attention_buttons = {}
        for action, title, hint in (
            ("confirm", "已填，继续", "已核对目标；只标记，不再次发送"),
            ("navigate", "仅补跳格", "确认本项已填入，在原目标补发跳格键"),
            ("resend", "重发本项", "确认原目标未填入，再明确重发本项"),
        ):
            button = QPushButton(title, self._attention_panel)
            button.setObjectName("SecondaryActionBtn")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(hint)
            button.clicked.connect(lambda _, decision=action: self._resolve_paste(decision))
            self._attention_buttons[action] = button
            options.addWidget(button)
        attention_layout.addLayout(options)
        self._attention_panel.hide()
        body.addWidget(self._attention_panel)

        self._excel_panel = QWidget(self.root_container)
        preview_layout = QVBoxLayout(self._excel_panel)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        self._excel_label = QLabel(self._excel_panel)
        self._excel_label.setObjectName("HintText")
        self._excel_label.setTextFormat(Qt.TextFormat.PlainText)
        self._excel_label.setWordWrap(True)
        preview_layout.addWidget(self._excel_label)
        preview_actions = QHBoxLayout()
        for label, callback in (("确认覆盖", self._confirm_excel), ("取消", self._cancel_excel)):
            button = QPushButton(label, self._excel_panel)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setObjectName("SecondaryActionBtn")
            button.clicked.connect(callback)
            preview_actions.addWidget(button)
        preview_layout.addLayout(preview_actions)
        self._excel_panel.hide()
        body.addWidget(self._excel_panel)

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
        self.scroll_area.verticalScrollBar().valueChanged.connect(lambda _v: self._hide_card_preview())
        body.addWidget(self.scroll_area, stretch=1)

        # --- Footer status + resize grip ---
        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(2, 0, 0, 0)
        self.status_label = QLabel("点击条目粘贴 · 右键切换完成状态", self.root_container)
        self.status_label.setObjectName("StatusBar")
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setMinimumWidth(1)
        self.status_label.setWordWrap(False)
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_label.setToolTip(self.status_label.text())
        footer_row.addWidget(self.status_label, stretch=1)
        self.search_widget = InlineSearchWidget(self.root_container)
        self.search_widget.query_changed.connect(self._on_search_query_changed)
        self.search_widget.focus_changed.connect(self._on_search_focus_changed)
        self.search_widget.focus_requested.connect(self._focus_search_input)
        self.search_widget.submit_requested.connect(self._copy_first_search_match)
        footer_row.addWidget(self.search_widget)

        grip = QSizeGrip(self.root_container)
        grip.setFixedSize(14, 14)
        footer_row.addWidget(grip, alignment=Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        body.addLayout(footer_row)
        self._search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._search_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._search_shortcut.activated.connect(self._shortcut_open_search)
        self.warning_label = QLabel(self.root_container)
        self.warning_label.setObjectName("HintText")
        self.warning_label.setTextFormat(Qt.TextFormat.PlainText)
        self.warning_label.setWordWrap(True)
        self.warning_label.hide()
        body.addWidget(self.warning_label)

    def _make_pill(self, text: str, checked: bool) -> QPushButton:
        btn = QPushButton(text, self.root_container)
        btn.setObjectName("PillBtn")
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setMinimumWidth(0)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _apply_config_to_ui(self) -> None:
        """Synchronize UI widgets and window styling with self._config."""
        self._syncing_ui = True
        try:
            is_custom = self._config.is_custom_theme()
            appearance = self._config.appearance_for('main') if is_custom else builtin_appearance(self._config.theme)
            self.root_container.set_appearance(appearance)
            self.setStyleSheet(get_stylesheet(self._config.theme, appearance))
            colors = palette(self._config.theme, appearance)
            self._edge.set_color(colors["muted"])
            for name, button in self._toolbar.items():
                button.setIcon(glyph(name, colors["muted"], colors["done" if name == "listen" else "active"]))
            self._card_icons = {
                "normal": glyph("normal", colors["muted"]),
                "pasted": glyph("check", colors["done"]),
                "next": glyph("paste", colors["active"]),
                "pending": glyph("pending", colors["queued"]),
            }
            self._edit_card_icon = glyph("edit", colors["muted"])
            self._pin_card_icon = glyph("pin", colors["muted"])
            self._pin_card_active_icon = glyph("pin", colors["active"])
            self._grip_icon = glyph("grip", colors["muted"])
            self.next_btn.setIcon(glyph("paste", colors["on"]))
            self.read_btn.setIcon(glyph("read", colors["muted"]))
            self._edge.set_opacity(self._config.opacity)
            self._edge.set_click_to_open(self._config.edge_click_to_open)
            self.auto_btn.setChecked(self._config.auto_listen)
            self._sync_listen_action()
            self.pin_btn.setChecked(self._config.always_on_top)
            self.btn_comma.setChecked(self._config.split_comma)
            self.btn_semicolon.setChecked(self._config.split_semicolon)
            self.btn_tab.setChecked(self._config.split_tab)
            self.btn_space.setChecked(self._config.split_space)
            self.btn_newline.setChecked(self._config.split_newline)
            self._refresh_delimiters()

            self.post_key_group.setExclusive(False)
            for key_id, btn in self._post_key_buttons.items():
                btn.setChecked(key_id == self._config.post_key)
            self.post_key_group.setExclusive(True)

            self._history.set_max_entries(self._config.max_history)

            lang = self._config.language
            self._delim_lbl.setText(tr("split_lbl", lang))
            self._post_lbl.setText(tr("post_lbl", lang))
            self.btn_comma.setText(tr("comma", lang))
            self.btn_semicolon.setText(tr("semicolon", lang))
            self.btn_space.setText(tr("space", lang))
            self.btn_tab.setText(tr("tab", lang))
            self.btn_newline.setText(tr("newline", lang))
            self._post_key_buttons["down"].setText(tr("post_down", lang))
            self._post_key_buttons["right"].setText(tr("post_right", lang))
            self._post_key_buttons["none"].setText(tr("post_none", lang))
            self.read_btn.setText(tr("read_btn", lang))
            if not self._queue.jobs:
                self.reset_btn.setText(tr("reset_btn", lang))
                self.reset_btn.setToolTip(tr("reset_tip", lang))
            self.clear_btn.setText(tr("clear_btn", lang))
            if not (self._queue.jobs or self._queue.timer.isActive() or self._queue.attention is not None):
                self._update_next_button()
                self.status_label.setText(tr("status_ready", lang))
            if self._empty_hint is not None:
                self._empty_hint.setText(tr("empty_hint", lang))
            if self._no_match_hint is not None:
                self._no_match_hint.setText(tr("search_no_match", lang))
            if self._no_items_hint is not None:
                self._no_items_hint.setText(tr("split_no_items", lang))
            self.search_widget.apply_language(lang)
            self._sync_search_width()
            self._update_count_badge()

            self.read_btn.setToolTip(
                f"读取当前剪贴板并加入历史 ({self._config.hotkey_split_clip})"
            )
            self.next_btn.setToolTip(
                f"只粘贴当前批次的下一项文本 ({self._config.hotkey_paste_next})"
            )
            self.close_btn.setToolTip(
                "隐藏到系统托盘（关闭任务栏图标，不退出）"
                if self._config.close_action == "minimize"
                else "退出程序"
            )
        finally:
            self._syncing_ui = False

        self._apply_window_style()
        self._sync_rotation_timer()

    def _valid_rotation_queue(self) -> list[str]:
        return [
            key for key in self._config.rotation_queue
            if key in THEMES or self._config.is_custom_theme(key)
        ]

    def _sync_rotation_timer(self) -> None:
        if not hasattr(self, "_rotation_timer"):
            return
        if (
            self._config.rotation_enabled
            and self._config.rotation_trigger == "interval"
            and len(self._valid_rotation_queue()) >= 2
        ):
            interval_ms = max(1, int(self._config.rotation_interval_minutes)) * 60_000
            if self._rotation_timer.interval() != interval_ms or not self._rotation_timer.isActive():
                self._rotation_timer.start(interval_ms)
        else:
            self._rotation_timer.stop()

    def _advance_theme_rotation(self, save: bool = True) -> None:
        queue = self._valid_rotation_queue()
        if not queue:
            return
        if len(queue) == 1:
            next_theme = queue[0]
            self._config.rotation_index = 0
        elif self._config.rotation_mode == "random":
            choices = [item for item in queue if item != self._config.theme] or queue
            next_theme = random.choice(choices)
            if next_theme in queue:
                self._config.rotation_index = queue.index(next_theme)
        else:
            if self._config.theme in queue:
                idx = (queue.index(self._config.theme) + 1) % len(queue)
            else:
                idx = (self._config.rotation_index + 1) % len(queue)
            self._config.rotation_index = idx
            next_theme = queue[idx]
        if next_theme == self._config.theme:
            return
        self._config.theme = next_theme
        self._apply_config_to_ui()
        self._rebuild_history_view()
        if save:
            self._save_current_config()

    def _save_current_config(self) -> None:
        if not self._persist_config:
            return
        if self._config.remember_position:
            normal = self._edge.normal_position
            pos = normal if normal is not None else self.pos()
            self._config.window_x = pos.x()
            self._config.window_y = pos.y()
            self._config.window_width = self.width()
            self._config.window_height = self.height()
        try:
            save_config(self._config)
            self._storage_errors.discard("设置")
        except OSError as exc:
            get_logger(__name__).error("Failed to save config: %s", exc)
            self._storage_errors.add("设置")
        self._refresh_warnings()

    def _save_history_if_enabled(self) -> None:
        if self._persist_config and self._config.persist_history:
            try:
                self._history.save()
                self._storage_errors.discard("历史")
            except OSError as exc:
                get_logger(__name__).error("Failed to save history: %s", exc)
                self._storage_errors.add("历史")
            self._refresh_warnings()

    def _save_pinned(self) -> None:
        if self._persist_config:
            try:
                self._pinned.save()
                self._storage_errors.discard("置顶")
            except OSError as exc:
                get_logger(__name__).error("Failed to save pinned items: %s", exc)
                self._storage_errors.add("置顶")
            self._refresh_warnings()

    def _pin_card(self, entry_id: str, index: int) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            return
        text = self._target_texts.get((entry_id, index))
        if text is None:
            return
        item, reason = self._pinned.add(text)
        if item is None:
            if reason == "duplicate":
                self._set_status("该条目已在置顶中")
            elif reason == "limit":
                self._set_status(f"置顶数量已达上限（最多 {self._pinned.max_items} 条）")
            else:
                self._set_status("空条目无法置顶")
            return
        self._pinned.collapsed = False
        self._save_pinned()
        self._rebuild_history_view()
        self._set_status(f"已置顶 1 条记录（共 {len(self._pinned.items)} 条）")

    def _add_pinned_item(self) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            return
        if len(self._pinned.items) >= self._pinned.max_items:
            self._set_status(f"置顶数量已达上限（最多 {self._pinned.max_items} 条）")
            return
        self._queue.cancel()
        if self._queue.attention is not None:
            self._set_status("请先核对已发送的条目，再新增置顶")
            return
        lang = self._config.language
        text = self._prompt_card_text(
            tr("add_pinned_title", lang),
            tr("add_pinned_hint", lang),
        )
        if text is None:
            return
        if len(text) > self._config.text_limit:
            self._set_status("置顶内容超长，未保存")
            return
        item, reason = self._pinned.add(text)
        if item is None:
            if reason == "empty":
                self._set_status("置顶内容不能为空，未保存")
            elif reason == "duplicate":
                self._set_status("置顶区已存在相同内容，未保存")
            elif reason == "limit":
                self._set_status(f"置顶数量已达上限（最多 {self._pinned.max_items} 条）")
            return
        self._pinned.collapsed = False
        self._save_pinned()
        self._rebuild_history_view()
        self._set_status(f"已新增 1 条置顶（共 {len(self._pinned.items)} 条）")

    def _remove_pinned_item(self, item_id: str) -> None:
        self._queue.cancel()
        if self._queue.attention is not None and self._queue.attention.key[0] == PINNED_ENTRY_ID:
            self._set_status("请先核对置顶区的待确认项，再删除")
            return
        removed_idx = self._pinned.index_of(item_id)
        if self._pinned.remove(item_id):
            if self._active_entry_id == PINNED_ENTRY_ID:
                if not self._pinned.items:
                    self._active_entry_id = None
                    self._batch_start = 0
                elif removed_idx is not None and removed_idx < self._batch_start:
                    self._batch_start = max(0, self._batch_start - 1)
            self._save_pinned()
            self._rebuild_history_view()
            self._set_status(f"已删除 1 条置顶，剩余 {len(self._pinned.items)} 条")

    def _reorder_pinned(self, from_index: int, to_index: int) -> None:
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status("请先处理完当前粘贴队列，再调整置顶顺序")
            return
        if self._pinned.move(from_index, to_index):
            if self._active_entry_id == PINNED_ENTRY_ID:
                self._batch_start = 0
            self._save_pinned()
            self._rebuild_history_view()
            self._set_status("已调整置顶顺序")

    def _toggle_pinned_collapsed(self) -> None:
        if self._queue.jobs and self._queue.jobs[0].key[0] == PINNED_ENTRY_ID:
            self._queue.cancel("当前列表的显示状态已改变")
        self._pinned.collapsed = not self._pinned.collapsed
        self._save_pinned()
        self._rebuild_history_view()

    def _clear_all_pinned(self) -> bool:
        self._queue.cancel()
        if self._queue.attention is not None and self._queue.attention.key[0] == PINNED_ENTRY_ID:
            self._set_status("请先核对置顶区的待确认项，再删除")
            return False
        removed = self._pinned.clear()
        if self._active_entry_id == PINNED_ENTRY_ID:
            self._active_entry_id = None
            self._batch_start = 0
        self._save_pinned()
        self._rebuild_history_view()
        self._set_status(f"已删除全部 {removed} 条置顶记录" if removed else "当前没有置顶记录")
        return True

    def _setup_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(self.windowIcon(), self)
        self.tray_icon.setToolTip("SplitPaste - 置顶拆分剪贴板")

        menu = QMenu(self)
        show_action = QAction("显示窗口（不读取剪贴板）", self)
        show_action.triggered.connect(self._reveal_from_tray)
        menu.addAction(show_action)
        self._tray_listen_action = QAction(self)
        self._tray_listen_action.triggered.connect(lambda: self.auto_btn.setChecked(not self._config.auto_listen))
        menu.addAction(self._tray_listen_action)
        self._sync_listen_action()

        read_action = QAction("读取剪贴板并追加", self)
        read_action.triggered.connect(lambda: self.load_from_clipboard(force=True))
        menu.addAction(read_action)

        settings_action = QAction("设置...", self)
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)

        clear_disk = QAction("清除本工具本机历史…", self)
        clear_disk.triggered.connect(lambda: self._request_clear_history(True))
        menu.addAction(clear_disk)
        import_legacy = QAction("导入旧版历史文件…", self)
        import_legacy.triggered.connect(self._import_legacy_history)
        menu.addAction(import_legacy)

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

    def open_settings(self, checked=False, *, edit_custom=False) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        self._hide_card_preview()
        self._cancel_excel()
        self._queue.cancel()
        if self._queue.attention is not None:
            self._set_status("请先核对待确认项，再更改设置")
            return
        dialog = SettingsDialog(
            self._config,
            parent=None,
            pinned_count=len(self._pinned.items),
            on_clear_pinned=self._clear_all_pinned,
        )
        for name in ("hotkey_next_edit", "hotkey_split_edit"):
            editor = getattr(dialog, name, None)
            if editor is not None:
                editor.recording_changed.connect(self._toggle_shortcut_recording)
        if self._persist_config:
            dialog.sync_auto_start(win_input.auto_start_registration())
        dialog.main_preview.set_target_size(self.size())
        dialog.setWindowIcon(self.windowIcon())
        if edit_custom:
            dialog.tabs.setCurrentIndex(1)
            dialog.custom_delim_edit.setFocus()
        self._settings_dialog = dialog
        self._finish_tray_reveal()
        # An independent, ordinary dialog must not inherit the panel's topmost HWND.
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            dialog.move(max(area.left(), area.center().x() - dialog.width() // 2),
                        max(area.top(), area.center().y() - dialog.height() // 2))
        self._edge.pause(True)
        self._apply_window_style()  # Temporarily demote only our panel to expose Settings.
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                previous = self.current_split_options()
                old_config = self._config
                candidate = dialog.result_config()
                if self._hotkey_settings(candidate) != self._hotkey_settings(old_config):
                    failed = self._register_hotkeys_for(candidate)
                    if failed:
                        unrecovered = self._register_hotkeys_for(old_config)
                        candidate = replace(
                            candidate,
                            enable_hotkeys=old_config.enable_hotkeys,
                            hotkey_paste_next=old_config.hotkey_paste_next,
                            hotkey_split_clip=old_config.hotkey_split_clip,
                        )
                        self._hotkey_error = "新热键不可用，已保留原配置：" + "、".join(failed)
                        if unrecovered:
                            self._hotkey_error += "；当前未能恢复：" + "、".join(unrecovered)
                    else:
                        self._hotkey_error = ""
                self._config = candidate
                if self._persist_config and candidate.import_system_history:
                    # Only an explicit opt-in after clearing may lift the restart guard.
                    try:
                        (get_app_data_dir() / "history-cleared.json").unlink(missing_ok=True)
                        self._storage_errors.discard("Win+V 导入开关")
                    except OSError:
                        self._storage_errors.add("Win+V 导入开关")
                if previous != self.current_split_options():
                    self._card_edits.clear()
                    self._history.reset_pasted()
                    if self._active_entry_id != PINNED_ENTRY_ID:
                        self._batch_start = 0
                        self._next_target = None
                if not self._config.persist_history:
                    self._storage_errors.discard("历史")
                self._apply_config_to_ui()
                self._save_current_config()
                self._save_history_if_enabled()
                self._rebuild_history_view()
                self._set_status("设置已应用" if "设置" in self._storage_errors else "设置已保存并应用")
        finally:
            if self._shortcut_recording:
                self._shortcut_recording = False
                if not self._is_exiting:
                    self._apply_hotkeys()
            self._settings_dialog = None
            dialog.deleteLater()
            self._apply_window_style()
            self._edge.pause(False)
            QTimer.singleShot(0, self._reassert_window_z_order)

    # --- Win32 non-activating window & global hotkey hooks ---

    def _set_search_focus_mode(self, active: bool) -> None:
        if self._search_focus_active == active:
            return
        self._search_focus_active = active
        self._apply_window_style()
        if self._settings_dialog is None:
            self._edge.pause(active)

    def _shortcut_open_search(self) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            return
        self.search_widget.expand(focus=True)
        if self.search_widget.line_edit.text():
            self.search_widget.line_edit.selectAll()

    def _focus_search_input(self) -> None:
        self._set_search_focus_mode(True)
        win_input.activate_window(int(self.winId()))
        self.activateWindow()
        self.search_widget.line_edit.setFocus(Qt.FocusReason.MouseFocusReason)

    def _on_search_focus_changed(self, focused: bool) -> None:
        self._set_search_focus_mode(focused)

    def _on_search_query_changed(self, query: str) -> None:
        if query == self._search_query:
            return
        self._search_query = query
        self._rebuild_history_view()

    def _sync_search_width(self) -> None:
        if hasattr(self, "search_widget"):
            self.search_widget.set_expanded_width(min(220, max(144, self.width() - 120)))

    def _reassert_window_z_order(self) -> None:
        """Restore panel Z-order after a modal dialog closes and Windows finishes activation handoff."""
        if self._is_exiting or self._settings_dialog is not None or not self.isVisible():
            return
        if self._config.always_on_top or self._tray_revealing:
            self._apply_window_style(force=True)
        else:
            win_input.raise_window_without_activating(int(self.winId()))

    def _apply_window_style(self, *, force=False) -> None:
        pinned = self._config.always_on_top
        no_activate = (pinned or self._edge.active or self._tray_revealing) and not self._search_focus_active
        topmost = (pinned or self._tray_revealing) and self._settings_dialog is None
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, no_activate)
        if force or self.isVisible():
            apply_no_activate_style(int(self.winId()), always_on_top=topmost, no_activate=no_activate)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._apply_window_style()
        self._apply_hotkeys()

    def hideEvent(self, event) -> None:  # type: ignore[override]
        self._hide_card_preview()
        if self._search_focus_active:
            self.search_widget.clear_focus()
            self._set_search_focus_mode(False)
        super().hideEvent(event)

    def moveEvent(self, event) -> None:  # type: ignore[override]
        self._hide_card_preview()
        super().moveEvent(event)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._is_exiting:
            event.accept()
            return
        event.ignore()
        self._on_close_button_clicked()

    @staticmethod
    def _hotkey_settings(config: AppConfig) -> tuple[bool, str, str]:
        return config.enable_hotkeys, config.hotkey_paste_next, config.hotkey_split_clip

    def _register_hotkeys_for(self, config: AppConfig) -> list[str]:
        self._unregister_hotkeys()
        if not IS_WINDOWS or not config.enable_hotkeys:
            return []
        failed = []
        hwnd = int(self.winId())
        for code, shortcut in (
            (HOTKEY_PASTE_NEXT, config.hotkey_paste_next),
            (HOTKEY_SPLIT_CLIP, config.hotkey_split_clip),
        ):
            parsed = parse_hotkey(shortcut)
            if parsed and register_global_hotkey(hwnd, code, *parsed):
                self._hotkeys_registered = True
            else:
                failed.append(shortcut)
        return failed

    def _apply_hotkeys(self) -> None:
        if self._hotkeys_registered:
            return
        failed = self._register_hotkeys_for(self._config)
        self._hotkey_error = "热键不可用：" + "、".join(failed) if failed else ""
        self._refresh_warnings()

    def _toggle_shortcut_recording(self, active: bool) -> None:
        self._shortcut_recording = active
        if active:
            self._unregister_hotkeys()
        elif not self._is_exiting:
            self._apply_hotkeys()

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
                if hasattr(self, "search_widget") and self.search_widget.input_contains_global(QCursor.pos()):
                    self._set_search_focus_mode(True)
                    win_input.activate_window(int(self.winId()))
                    return True, MA_ACTIVATE
                if self._search_focus_active:
                    self.search_widget.clear_focus()
                    self._set_search_focus_mode(False)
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

    # --- Edge docking and dragging ---
    def _sync_dock_buttons(self) -> None:
        for side, button in self._dock_buttons.items():
            button.setChecked(side == self._edge.side)

    def _toggle_edge(self, side: str) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            self._sync_dock_buttons()
            return
        if self._edge.side == side:
            self._leave_edge(reveal=True)
            return
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or self.screen()
        if screen is not None:
            self._set_edge(side, screen, self.frameGeometry().center().y())
        else:
            self._sync_dock_buttons()

    def _set_edge(self, side: str, screen, anchor: int, normal: QPoint | None = None) -> None:
        self._stop_active_animation()
        self._edge.set_opacity(self._config.opacity)
        before = self._edge.normal_position
        if normal is None:
            normal = before if before is not None else self.pos()
        self._edge.dock(side, screen, anchor, normal)
        self._sync_dock_buttons()

    def _leave_edge(self, *, restore=True, reveal=False) -> QPoint | None:
        if not self._edge.active:
            return None
        normal = self._edge.clear()
        self._sync_dock_buttons()
        if normal is not None:
            normal = self._visible_position(normal)
            self._rest_pos = QPoint(normal)
            if restore:
                self.move(normal)
        if reveal and not self.isVisible():
            self.show()
        self._apply_window_style()
        return normal

    def _stop_drag_candidate(self) -> None:
        self._drag_dock_timer.stop()
        self._drag_edge = None

    def _dock_from_drag(self, pointer: QPoint, target) -> None:
        screen, side = target
        normal = self._drag_origin
        self._drag_offset = self._drag_origin = None
        self._stop_drag_candidate()
        self._set_edge(side, screen, pointer.y(), normal)
        self._save_current_config()

    def _finish_drag_dock(self) -> None:
        if self._drag_offset is not None and self._drag_edge and left_button_held():
            pointer = QCursor.pos()
            if drag_target(pointer) == self._drag_edge:
                self._dock_from_drag(pointer, self._drag_edge)
                return
        self._stop_drag_candidate()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            if self.header_bar.geometry().contains(event.position().toPoint()):
                self._drag_origin = self.pos()
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            pointer = event.globalPosition().toPoint()
            new_position = pointer - self._drag_offset
            if self._edge.active:
                if (new_position - self.pos()).manhattanLength() < 5:
                    return
                self._leave_edge(restore=False)
            self.move(new_position)
            target = drag_target(pointer)
            if target != self._drag_edge:
                self._stop_drag_candidate()
                if target is not None:
                    self._drag_edge = target
                    self._drag_dock_timer.start()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            pointer = event.globalPosition().toPoint()
            moved = self._drag_origin is not None and (self.pos() - self._drag_origin).manhattanLength() >= 5
            target = drag_target(pointer) if moved else None
            if target is not None:
                self._dock_from_drag(pointer, target)
                event.accept()
                return
            self._drag_offset = self._drag_origin = None
            self._stop_drag_candidate()
            self._rest_pos = self.pos()
            self._save_current_config()
        super().mouseReleaseEvent(event)

    # --- Core Clipboard History & Split-Paste Logic ---

    def current_split_options(self) -> SplitOptions:
        return self._config.to_split_options()

    def _on_clipboard_changed(self) -> None:
        if self._queue.writing or self._is_exiting:
            return
        sequence = clipboard_sequence()
        if sequence and sequence == self._queue.internal_sequence:
            return
        busy = bool(self._queue.jobs)
        self._queue.cancel("剪贴板已改变")
        if self._config.auto_listen:
            self.load_from_clipboard(force=False, interrupted=busy)

    def _hotkey_split_and_show(self) -> None:
        if self._settings_dialog is not None:
            return
        if self._edge.active or self.isMinimized() or not self.isVisible():
            self.show_with_animation()
        self.load_from_clipboard(force=True)

    @staticmethod
    def _disk_clear_guard() -> bool:
        # If clearing succeeded but settings failed to save, a restart must not import Win+V.
        return (get_app_data_dir() / "history-cleared.json").exists()

    def _sync_system_clipboard_history(self) -> None:
        """Load permitted clipboard content, optionally including Win+V history."""
        if not self._config.auto_listen or self._queue.jobs or self._is_exiting:
            return
        if self._queue.internal_sequence or self._disk_clear_guard():
            return
        if self._config.import_system_history:
            sys_items = read_windows_clipboard_history(limit=self._config.max_history)
            self._history.merge_system_history(sys_items)

        # Also ensure the active clipboard text is captured if not already present
        startup_sequence = clipboard_sequence()
        try:
            snapshot = self._clipboard_content()
        except ClipboardBusyError:
            self._schedule_clipboard_read(startup_sequence, False, 3, False)
            snapshot = None
        current_text, source, media = snapshot or ("", False, None)
        if current_text:
            first = self._history.entries[0] if self._history.entries else None
            if not first or first.raw_text != current_text or first.excel != source or first.media != media:
                entry = self._history.add(current_text, excel=source, media=media)
                if entry and entry.media and entry.media.image is not None and self._config.ocr_clipboard_image:
                    self._start_image_ocr(entry)

        if self._history.entries:
            self._active_entry_id = self._history.entries[0].entry_id
            self._batch_start = 0
            self._next_target = None
            self._rebuild_history_view()
            self._save_history_if_enabled()
            self._set_status(
                f"已加载剪贴板记录，共 {len(self._history.entries)} 条"
            )

    @staticmethod
    def _clipboard_content() -> tuple[str, bool, Media | None] | None:
        sequence = clipboard_sequence()
        if not clipboard_capture_allowed():
            return None
        clipboard = QApplication.clipboard()
        # Excel ranges can include a bitmap preview, but the cell grid comes first.
        if excel.is_excel_copy():
            content = clipboard.text(), True, None
        else:
            media = Media.capture(clipboard.mimeData())
            content = (media.label, False, media) if media else (clipboard.text(), False, None)
        return content if clipboard_sequence() == sequence else None

    def load_from_clipboard(self, force: bool = True, *, interrupted: bool = False) -> HistoryEntry | None:
        self._clipboard_retry_timer.stop()
        self._clipboard_retry = None
        return self._capture_clipboard(clipboard_sequence(), force, 3, interrupted)

    def _schedule_clipboard_read(self, sequence: int, force: bool, retries: int, interrupted: bool) -> bool:
        if not sequence or not retries or self._clipboard_retry is not None:
            return False
        self._clipboard_retry = sequence, force, retries - 1, interrupted
        self._clipboard_retry_timer.start()
        return True

    def _retry_clipboard_read(self) -> None:
        if pending := self._clipboard_retry:
            self._clipboard_retry = None
            self._capture_clipboard(*pending)

    def _capture_clipboard(self, sequence: int, force: bool, retries: int, interrupted: bool) -> HistoryEntry | None:
        if self._is_exiting or (not force and (not self._config.auto_listen or self._queue.writing)):
            return None
        if sequence != clipboard_sequence() or (sequence and sequence == self._queue.internal_sequence):
            return None
        try:
            snapshot = self._clipboard_content()
        except ClipboardBusyError:
            if not self._schedule_clipboard_read(sequence, force, retries, interrupted) and force:
                self._set_status("\u526a\u8d34\u677f\u6682\u88ab\u5360\u7528\uff0c\u8bf7\u91cd\u8bd5")
            return None
        if sequence != clipboard_sequence():
            return None
        if snapshot is None:
            if force:
                self._set_status("未读取剪贴板：来源限制保存，或内容正被占用或替换")
            return None
        text, source, media = snapshot
        if not text or (not source and text.isspace()):
            if force:
                self._set_status("剪贴板中没有可读取的文本、图片或文件")
            return None
        entry = self.add_clipboard_text(text, is_excel=source, media=media)
        if entry is not None and interrupted:
            self._set_status("新复制已收录，队列停止，请核对进度")
        return entry

    def add_clipboard_text(self, text: str, *, is_excel: bool = False, media: Media | None = None) -> HistoryEntry | None:
        """Append *text* to the top of clipboard history without overwriting older items."""
        self._queue.cancel()
        entry = self._history.add(text, excel=is_excel, media=media)
        if entry is None:
            return None
        self._card_edits.pop(entry.entry_id, None)

        ocr_started = False
        if (
            entry.media
            and entry.media.image is not None
            and self._config.ocr_clipboard_image
            and entry.ocr_status == ""
        ):
            ocr_started = self._start_image_ocr(entry)

        self._active_entry_id = entry.entry_id
        self._batch_start = 0
        self._next_target = None
        self._rebuild_history_view()
        self._save_history_if_enabled()
        if entry.media:
            if ocr_started:
                self._set_status("已收录图片 · 正在识别或等待识别…")
            elif entry.ocr_error:
                self._set_status(f"已收录图片 · {entry.ocr_error}")
            elif entry.ocr_text:
                ocr_count = max(0, self._entry_counts.get(entry.entry_id, 0) - 1)
                self._set_status(f"已收录图片（已识别 {ocr_count} 项）")
            else:
                self._set_status("已收录 · 点击粘贴，仅本次会话可用")
            return entry
        if entry.entry_id in self._raw_ids:
            self._set_status(f"已保留原文 · {len(text):,} 字符，点击整段粘贴")
            return entry
        if entry.use_grid(self.current_split_options()):
            self._set_status("先选 Excel 目标格，再单击或拖选网格")
            return entry
        count = self._entry_counts.get(entry.entry_id, 0)
        self._set_status(f"当前批次 · {count} 项文本，从第一项开始")
        return entry

    def _prune_ocr_jobs(self, *, all_jobs: bool = False) -> None:
        for entry_id, (cancel, _) in list(self._ocr_jobs.items()):
            if all_jobs or self._history.get(entry_id) is None:
                cancel.set()
                if entry_id != self._ocr_running:
                    del self._ocr_jobs[entry_id]

    def _start_image_ocr(self, entry: HistoryEntry) -> bool:
        if self._is_exiting or entry.entry_id in self._ocr_jobs or not entry.media or entry.media.image is None:
            return False
        self._prune_ocr_jobs()
        image = entry.media.image
        size = image.sizeInBytes()
        if max(image.width(), image.height()) > OCR_MAX_SIDE or not 0 < size <= OCR_MAX_IMAGE_BYTES:
            entry.ocr_error = "图片超过识别上限（最长边 4096 像素、解码后 16 MiB），请裁剪后重试"
        elif (len(self._ocr_jobs) >= OCR_MAX_PENDING
              or sum(item[1] for item in self._ocr_jobs.values()) + size > OCR_MAX_PENDING_BYTES):
            entry.ocr_error = "识别队列已满，稍后可在图片卡片重试"
        else:
            entry.ocr_status = "pending"
            entry.ocr_error = ""
            self._ocr_jobs[entry.entry_id] = (threading.Event(), size)
            self._pump_image_ocr()
            return True
        entry.ocr_status = "error"
        return False

    def _pump_image_ocr(self) -> None:
        if self._is_exiting or self._ocr_running is not None:
            return
        self._prune_ocr_jobs()
        entry_id = next(iter(self._ocr_jobs), None)
        if entry_id is None:
            return
        entry = self._history.get(entry_id)
        if entry is None or entry.media is None or entry.media.image is None:
            self._ocr_jobs.pop(entry_id)[0].set()
            self._pump_image_ocr()
            return
        engine = self._config.ocr_engine
        if engine == "off" or (engine == "rapidocr" and not trust_available()):
            engine = "windows"
        self._ocr_running = entry_id
        task = ocr.OcrTask(entry_id, entry.media.image, engine=engine,
                           recognizer=ocr.recognize_image, cancel_event=self._ocr_jobs[entry_id][0])
        task.signals.finished.connect(self._on_ocr_finished)
        self._ocr_pool.start(task)

    def _trigger_image_ocr(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        if entry is None or not entry.media or entry.media.image is None:
            return
        started = self._start_image_ocr(entry)
        self._rebuild_history_view()
        self._set_status(("正在识别或等待识别…" if started else entry.ocr_error) or "该图片已在识别队列中")

    def _on_ocr_finished(self, entry_id: str, outcome: ocr.OcrOutcome) -> None:
        if entry_id != self._ocr_running:
            return
        cancel, _ = self._ocr_jobs.pop(entry_id)
        self._ocr_running = None
        self._pump_image_ocr()
        entry = self._history.get(entry_id)
        if self._is_exiting or cancel.is_set() or entry is None:
            return
        if outcome.error:
            entry.ocr_status = "error"
            entry.ocr_error = outcome.error
            get_logger(__name__).error("Image OCR failed (%s): %s", self._config.ocr_engine, outcome.error)
            self._rebuild_history_view()
            self._set_status(f"图片已收录 · {outcome.error}")
            return
        if not outcome.text.strip():
            entry.ocr_status = "empty"
            self._rebuild_history_view()
            self._set_status("图片已收录 · 未识别到文字，可手动重试")
            return

        entry.ocr_text = outcome.text
        entry.ocr_status = "done"
        self._rebuild_history_view()
        if entry.entry_id in self._raw_ids:
            self._set_status(f"图片已识别 · 保留原文 {len(entry.ocr_text):,} 字符")
        else:
            ocr_count = max(0, self._entry_counts.get(entry.entry_id, 0) - 1)
            self._set_status(f"图片已识别（拆出 {ocr_count} 项，点击条目即可粘贴）")

    def _delimiter_cols(self) -> int:
        return max(4, min(8, (self.width() - 57) // 68))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._hide_card_preview()
        self._sync_search_width()
        if hasattr(self, "custom_buttons") and self.custom_buttons:
            cols = self._delimiter_cols()
            if cols != getattr(self, "_last_delim_cols", 4):
                self._refresh_delimiters()

    def _refresh_delimiters(self) -> None:
        container = QWidget()
        container.setObjectName("ItemsContainer")
        grid = QGridLayout(container)
        grid.setContentsMargins(37, 0, 0, 0)
        grid.setSpacing(5)
        cols = self._delimiter_cols()
        self._last_delim_cols = cols
        self.custom_buttons = {}
        for i, (token, enabled) in enumerate(self._config.delimiter_states().items()):
            label = token.replace(" ", "␣")
            short = label if len(label) <= 6 else label[:5] + "…"
            button = self._make_pill(short.replace("&", "&&"), enabled)
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            button.setFixedHeight(26)
            button.setToolTip(f"自定义分隔符「{label}」")
            button.toggled.connect(self._on_delimiter_toggled)
            grid.addWidget(button, i // cols, i % cols)
            self.custom_buttons[token] = button
        for column in range(cols):
            grid.setColumnStretch(column, 1)
        self.custom_area.setWidget(container)
        rows = (len(self.custom_buttons) + cols - 1) // cols
        self.custom_area.setFixedHeight(max(0, min(2, rows) * 31 - 5))
        self.custom_area.setVisible(bool(rows))

    def _on_delimiter_toggled(self) -> None:
        if self._syncing_ui:
            return
        self._queue.cancel()
        if self._queue.attention is not None:
            self._apply_config_to_ui()
            self._set_status("请先核对待确认项，再更改拆分规则")
            return
        previous = self.current_split_options()
        self._config.custom_delimiters = {k: b.isChecked() for k, b in self.custom_buttons.items()}
        self._config.split_comma = self.btn_comma.isChecked()
        self._config.split_semicolon = self.btn_semicolon.isChecked()
        self._config.split_tab = self.btn_tab.isChecked()
        self._config.split_space = self.btn_space.isChecked()
        self._config.split_newline = self.btn_newline.isChecked()
        self._save_current_config()
        if previous != self.current_split_options():
            self._card_edits.clear()
        # Reset markers since item indices change when split rules change.
        self._history.reset_pasted()
        if self._active_entry_id != PINNED_ENTRY_ID:
            self._batch_start = 0
            self._next_target = None
        self._rebuild_history_view()
        self._set_status("已更新拆分规则，超限文本保留原文")

    def _on_card_hover_entered(self, card: ItemCardButton) -> None:
        if self._is_exiting or self._settings_dialog is not None or not self.isVisible():
            self._hide_card_preview()
            return
        if card.is_truncated and card.preview_text:
            self._preview_card = card
            self._preview_timer.start()
        else:
            self._hide_card_preview()

    def _on_card_hover_left(self, card: ItemCardButton) -> None:
        if self._preview_card is card:
            self._hide_card_preview()

    def _show_card_preview(self) -> None:
        card = self._preview_card
        if (
            card is None
            or self._is_exiting
            or self._settings_dialog is not None
            or not self.isVisible()
            or not card.isVisible()
            or not card.is_truncated
            or not card.preview_text
        ):
            self._hide_card_preview()
            return
        self._card_preview.show_for_card(card.preview_text, card, self, self.styleSheet())

    def _hide_card_preview(self) -> None:
        self._preview_timer.stop()
        self._preview_card = None
        if hasattr(self, "_card_preview") and self._card_preview.isVisible():
            self._card_preview.hide()

    def _set_hint_label(self, attr: str, text: str | None, *, insert_index: int = 0) -> None:
        label: QLabel | None = getattr(self, attr)
        if text is None:
            if label is not None:
                self.items_layout.removeWidget(label)
                label.hide()
                label.deleteLater()
                setattr(self, attr, None)
            return
        if label is None:
            label = QLabel(text, self.items_container)
            label.setObjectName("EmptyHint")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
            self.items_layout.insertWidget(insert_index, label)
            setattr(self, attr, label)
        else:
            label.setText(text)

    def _rebuild_history_view(self) -> None:
        self._hide_card_preview()
        is_custom = self._config.is_custom_theme()
        main_appearance = self._config.appearance_for("main") if is_custom else None
        colors = palette(self._config.theme, main_appearance)
        appearance_key = astuple(main_appearance) if main_appearance is not None else None
        self._prune_ocr_jobs()
        self._search_match_count = 0
        self._search_visible_targets = []
        self._search_visible_groups = []
        self._raw_ids = set()
        self._flat_targets.clear()
        self._target_texts.clear()
        self._entry_counts.clear()
        self._special_card_keys.clear()
        old_cards, self._card_buttons = self._card_buttons, {}
        live = {entry.entry_id for entry in self._history.entries}
        for entry_id in self._group_frames.keys() - live:
            _, frame = self._group_frames.pop(entry_id)
            self.items_layout.removeWidget(frame)
            frame.hide()
            frame.deleteLater()
        for entry_id in list(self._thumbnails):
            if entry_id not in live:
                self._thumbnails.pop(entry_id, None)

        has_pinned = bool(self._pinned.items)
        if not live and not has_pinned:
            if self._pinned_frame is not None:
                _, pframe = self._pinned_frame
                self._pinned_frame = None
                self.items_layout.removeWidget(pframe)
                pframe.hide()
                pframe.deleteLater()
            self._set_hint_label("_no_match_hint", None)
            self._set_hint_label("_no_items_hint", None)
            self._set_hint_label("_empty_hint", tr("empty_hint", self._config.language), insert_index=1)
            self._next_target = None
            self._update_count_badge()
            self._update_next_button()
            return
        self._set_hint_label("_empty_hint", None)
        scroll = self.scroll_area.verticalScrollBar()
        scroll_value = scroll.value()

        if has_pinned:
            self._entry_counts[PINNED_ENTRY_ID] = len(self._pinned.items)
            for idx, pitem in enumerate(self._pinned.items):
                key = (PINNED_ENTRY_ID, idx)
                self._flat_targets.append(key)
                self._target_texts[key] = pitem.text

        self._card_edits = {eid: edits for eid, edits in self._card_edits.items()
                            if self._history.get(eid) is not None}
        opts = self.current_split_options()
        entry_items_list: list[tuple[HistoryEntry, list[str]]] = []
        for entry in self._history.entries:
            items = entry.split_items(opts)
            if items is None:
                self._raw_ids.add(entry.entry_id)
                items = [entry.media.label, entry.ocr_text] if (entry.media and entry.ocr_text) else [entry.raw_text]
            edits = self._card_edits.get(entry.entry_id, {})
            if edits:
                items = [edits.get(index, text) for index, text in enumerate(items)]
            if not items and not entry.excel:
                if cached := self._group_frames.pop(entry.entry_id, None):
                    self.items_layout.removeWidget(cached[1])
                    cached[1].hide()
                    cached[1].deleteLater()
                continue
            entry_items_list.append((entry, items))
            self._entry_counts[entry.entry_id] = len(items)
            for idx, item_text in enumerate(items):
                key = (entry.entry_id, idx)
                self._flat_targets.append(key)
                self._target_texts[key] = item_text

        self._next_target = self._find_first_unpasted()

        query = self._search_query.casefold().strip()
        terms = tuple(query.split())

        def _matches(text: str) -> bool:
            haystack = text.casefold()
            return all(term in haystack for term in terms)

        if has_pinned:
            visible_pinned_indices = (
                [idx for idx, pitem in enumerate(self._pinned.items) if _matches(pitem.text)]
                if terms
                else list(range(len(self._pinned.items)))
            )
            pinned_collapsed = False if terms else self._pinned.collapsed
        else:
            visible_pinned_indices = []
            pinned_collapsed = False

        visible_entries: list[tuple[HistoryEntry, list[str], list[int], bool]] = []
        for entry, items in entry_items_list:
            if not terms:
                visible_entries.append((entry, items, list(range(len(items))), entry.collapsed))
                continue
            matched_indices = [idx for idx, text in enumerate(items) if _matches(text)]
            media_paths = entry.media.paths if entry.media else ()
            group_match = any(
                _matches(s[:32768])
                for s in (entry.raw_text, entry.ocr_text, *media_paths)
            )
            if not matched_indices and not group_match:
                if cached := self._group_frames.pop(entry.entry_id, None):
                    self.items_layout.removeWidget(cached[1])
                    cached[1].hide()
                    cached[1].deleteLater()
                continue
            visible_indices = matched_indices if matched_indices else list(range(len(items)))
            visible_entries.append((entry, items, visible_indices, False))

        if terms:
            self._search_match_count = len(visible_pinned_indices) + sum(
                len(visible_indices) if visible_indices else 1
                for _, _, visible_indices, _ in visible_entries
            )
            self._search_visible_targets = [
                *((PINNED_ENTRY_ID, idx) for idx in visible_pinned_indices),
                *(
                    (entry.entry_id, idx)
                    for entry, _, visible_indices, _ in visible_entries
                    for idx in visible_indices
                ),
            ]
            self._search_visible_groups = [entry.entry_id for entry, _, _, _ in visible_entries]

        has_any_visible = bool(visible_pinned_indices) or bool(visible_entries)
        self._set_hint_label("_no_match_hint", tr("search_no_match", self._config.language) if (query and not has_any_visible) else None)
        self._set_hint_label("_no_items_hint", tr("split_no_items", self._config.language) if (not query and not has_any_visible) else None)

        pending = self._pending_keys()
        pinned_texts = {pitem.text for pitem in self._pinned.items}
        group_offset = 0

        if visible_pinned_indices:
            group_offset = 1
            lang = self._config.language
            pinned_sig = (
                self._config.theme,
                appearance_key,
                lang,
                PINNED_ENTRY_ID == self._active_entry_id,
                pinned_collapsed,
                tuple((pitem.item_id, pitem.text) for pitem in self._pinned.items),
                query,
                tuple(visible_pinned_indices),
            )
            reused_pinned = False
            if self._pinned_frame is not None:
                prev_sig, pframe = self._pinned_frame
                if prev_sig == pinned_sig:
                    if self.items_layout.indexOf(pframe) != 0:
                        self.items_layout.removeWidget(pframe)
                        self.items_layout.insertWidget(0, pframe)
                    if not pinned_collapsed:
                        for idx in visible_pinned_indices:
                            key = (PINNED_ENTRY_ID, idx)
                            card = old_cards[key]
                            card.set_state(self._state_for_target(key, pending))
                            self._card_buttons[key] = card
                    reused_pinned = True
                else:
                    self.items_layout.removeWidget(pframe)
                    pframe.hide()
                    pframe.deleteLater()
                    self._pinned_frame = None
            if not reused_pinned:
                pframe = QFrame(self.items_container)
                self._pinned_frame = (pinned_sig, pframe)
                pframe.setObjectName("PinnedGroup")
                playout = QVBoxLayout(pframe)
                playout.setContentsMargins(6, 5, 6, 6)
                playout.setSpacing(4)

                phdr = QHBoxLayout()
                phdr.setContentsMargins(2, 0, 0, 0)
                phdr.setSpacing(4)
                pheader = f"{tr('pinned_header', lang)} · {format_count(len(self._pinned.items), 'items', lang)}"
                if self._active_entry_id == PINNED_ENTRY_ID:
                    pheader = tr("current_prefix", lang) + pheader
                ptoggle = _GroupToggleButton(pheader.replace("&", "&&"), pframe)
                ptoggle.setIcon(glyph("right" if pinned_collapsed else "down", colors["active"]))
                ptoggle.setIconSize(QSize(14, 14))
                ptoggle.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                ptoggle.setObjectName("GroupToggleBtn")
                ptoggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                ptoggle.setCursor(Qt.CursorShape.PointingHandCursor)
                ptoggle.setToolTip(tr("pinned_toggle_tip", lang))
                ptoggle.copy_requested.connect(lambda: self.copy_group(PINNED_ENTRY_ID))
                ptoggle.right_clicked.connect(lambda: self.toggle_group_pasted(PINNED_ENTRY_ID))
                ptoggle.clicked.connect(self._toggle_pinned_collapsed)
                phdr.addWidget(ptoggle, stretch=1)

                padd = QPushButton("＋", pframe)
                padd.setObjectName("GroupToggleBtn")
                padd.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                padd.setCursor(Qt.CursorShape.PointingHandCursor)
                padd.setToolTip(tr("add_pinned_tip", lang))
                padd.clicked.connect(lambda _c: self._add_pinned_item())
                phdr.addWidget(padd)

                if self._active_entry_id != PINNED_ENTRY_ID:
                    puse = QPushButton(tr("set_current_btn", lang), pframe)
                    puse.setObjectName("GroupToggleBtn")
                    puse.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    puse.setCursor(Qt.CursorShape.PointingHandCursor)
                    puse.clicked.connect(lambda _c: self._select_batch(PINNED_ENTRY_ID))
                    phdr.addWidget(puse)
                playout.addLayout(phdr)

                if not pinned_collapsed:
                    drag_enabled = not query and len(self._pinned.items) > 1
                    plist = _PinnedListContainer(pframe, accept_drops=drag_enabled)
                    plist.reordered.connect(self._reorder_pinned)
                    for idx in visible_pinned_indices:
                        pitem = self._pinned.items[idx]
                        key = (PINNED_ENTRY_ID, idx)
                        state = self._state_for_target(key, pending)
                        row_widget = QWidget(plist)
                        row_layout = QHBoxLayout(row_widget)
                        row_layout.setContentsMargins(0, 0, 0, 0)
                        row_layout.setSpacing(4)

                        handle = _PinnedDragHandle(idx, self._grip_icon, row_widget, enabled=drag_enabled)
                        handle.setToolTip(
                            tr("drag_reorder_tip", lang)
                            if drag_enabled
                            else "搜索筛选中暂不支持拖动排序" if query else "置顶条目"
                        )
                        row_layout.addWidget(handle, alignment=Qt.AlignmentFlag.AlignVCenter)

                        card = ItemCardButton(
                            PINNED_ENTRY_ID, idx, pitem.text, state, self._card_icons,
                            row_widget, editable=True, language=lang,
                        )
                        card.edit_requested.connect(self._edit_card)
                        card.copy_requested.connect(self.copy_target)
                        card.clicked.connect(lambda _c, i=idx: self.paste_target(PINNED_ENTRY_ID, i))
                        card.right_clicked.connect(self._toggle_item_pasted)
                        card.hover_entered.connect(self._on_card_hover_entered)
                        card.hover_left.connect(self._on_card_hover_left)
                        row_layout.addWidget(card, stretch=1)

                        edit_btn = QPushButton(row_widget)
                        edit_btn.setObjectName("CardEditBtn")
                        edit_btn.setIcon(self._edit_card_icon)
                        edit_btn.setIconSize(QSize(14, 14))
                        edit_btn.setFixedSize(26, 26)
                        edit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                        edit_btn.setToolTip("编辑此条置顶内容（不会粘贴，也可 Alt+单击）")
                        edit_btn.clicked.connect(lambda _c, i=idx: self._edit_card(PINNED_ENTRY_ID, i))
                        card.edit_btn = edit_btn
                        row_layout.addWidget(edit_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

                        rm_btn = QPushButton("×", row_widget)
                        rm_btn.setObjectName("CardRemoveBtn")
                        rm_btn.setFixedSize(24, 26)
                        rm_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                        rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                        rm_btn.setToolTip(tr("unpin_card_tip", lang))
                        rm_btn.clicked.connect(lambda _c, iid=pitem.item_id: self._remove_pinned_item(iid))
                        card.remove_btn = rm_btn
                        row_layout.addWidget(rm_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

                        plist.add_row(row_widget)
                        self._card_buttons[key] = card
                    playout.addWidget(plist)
                self.items_layout.insertWidget(0, pframe)
        elif self._pinned_frame is not None:
            _, pframe = self._pinned_frame
            self._pinned_frame = None
            self.items_layout.removeWidget(pframe)
            pframe.hide()
            pframe.deleteLater()

        for index, (entry, items, visible_indices, effective_collapsed) in enumerate(visible_entries):
            entry_id = entry.entry_id
            layout_index = index + group_offset
            signature = (id(entry), opts, self._config.theme, appearance_key, self._config.language,
                         self._config.excel_preview, entry_id == self._active_entry_id,
                         entry.created_at, effective_collapsed, entry.ocr_status,
                         entry.ocr_text, entry.ocr_error,
                         tuple(self._card_edits.get(entry_id, {}).items()),
                         tuple(text in pinned_texts for text in items),
                         query, tuple(visible_indices))
            cached = self._group_frames.get(entry_id)
            if cached is not None:
                previous, frame = cached
                if previous == signature:
                    if self.items_layout.indexOf(frame) != layout_index:
                        self.items_layout.removeWidget(frame)
                        self.items_layout.insertWidget(layout_index, frame)
                    if not effective_collapsed:
                        for idx in visible_indices:
                            key = (entry_id, idx)
                            card = old_cards[key]
                            card.set_state(self._state_for_target(key, pending))
                            self._card_buttons[key] = card
                    continue
                self.items_layout.removeWidget(frame)
                frame.hide()
                frame.deleteLater()
            group_frame = QFrame(self.items_container)
            self._group_frames[entry_id] = (signature, group_frame)
            group_frame.setObjectName("HistoryGroup")
            group_layout = QVBoxLayout(group_frame)
            group_layout.setContentsMargins(6, 5, 6, 6)
            group_layout.setSpacing(4)

            # Group header row (collapse toggle + timestamp/count + delete button)
            hdr_row = QHBoxLayout()
            hdr_row.setContentsMargins(2, 0, 0, 0)
            hdr_row.setSpacing(4)

            preview_raw = " ".join(entry.raw_text[:32].splitlines())
            if len(preview_raw) > 16:
                preview_raw = preview_raw[:15] + "…"
            time_part = f"{entry.created_at} · " if entry.created_at else ""
            rows = entry.grid_rows(opts)
            lang = self._config.language
            summary = f"Excel · {len(rows)} 行 × {len(rows[0])} 列" if rows else format_count(len(items), "items", lang)
            if entry.media:
                if entry.media.image is not None:
                    if entry.ocr_status == "pending":
                        summary = "图片 · 识别中…"
                    elif entry.ocr_status == "done":
                        if entry.entry_id in self._raw_ids:
                            summary = f"图片 · 原文 {len(entry.ocr_text):,} 字符"
                        else:
                            summary = f"图片 · 识别 {max(0, len(items) - 1)} 项"
                    elif entry.ocr_status == "empty":
                        summary = "图片 · 无文字"
                    elif entry.ocr_status == "error":
                        summary = "图片 · 识别失败"
                    else:
                        summary = "图片"
                else:
                    summary = f"文件 · {len(entry.media.paths)} 项"
            elif entry.entry_id in self._raw_ids:
                summary = f"原文 · {len(entry.raw_text):,} 字符"
                if entry.excel:
                    summary = "Excel 超出网格限制 · " + summary
            header_text = time_part + summary
            if entry.entry_id == self._active_entry_id:
                header_text = tr("current_prefix", lang) + header_text
            if effective_collapsed:
                header_text += f" · {preview_raw}"

            toggle_btn = _GroupToggleButton(header_text.replace("&", "&&"), group_frame)
            toggle_btn.setIcon(glyph("right" if effective_collapsed else "down", colors["muted"]))
            toggle_btn.setIconSize(QSize(14, 14))
            toggle_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            toggle_btn.setObjectName("GroupToggleBtn")
            toggle_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            toggle_btn.setToolTip(tr("excel_group_toggle_tip" if rows else "group_toggle_tip", lang))
            toggle_btn.copy_requested.connect(lambda eid=entry.entry_id: self.copy_group(eid))
            toggle_btn.right_clicked.connect(lambda eid=entry.entry_id: self.toggle_group_pasted(eid))
            toggle_btn.clicked.connect(lambda _c, eid=entry.entry_id: self._toggle_group_collapsed(eid))
            hdr_row.addWidget(toggle_btn, stretch=1)

            if entry.entry_id != self._active_entry_id and any(
                not entry.media or index > 0 for index in range(len(items))
            ):
                use_btn = QPushButton(tr("set_current_btn", lang), group_frame)
                use_btn.setObjectName("GroupToggleBtn")
                use_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                use_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                use_btn.clicked.connect(lambda _, eid=entry.entry_id: self._select_batch(eid))
                hdr_row.addWidget(use_btn)

            if (
                entry.media
                and entry.media.image is not None
                and entry.ocr_status in ("", "error", "empty")
            ):
                ocr_btn = QPushButton(tr("ocr_btn" if not entry.ocr_status else "ocr_retry_btn", lang), group_frame)
                ocr_btn.setObjectName("GroupToggleBtn")
                ocr_btn.setFocusPolicy(Qt.NoFocus)
                ocr_btn.setToolTip(entry.ocr_error or "仅识别此图片，关闭自动识别也可使用")
                ocr_btn.clicked.connect(lambda _, eid=entry.entry_id: self._trigger_image_ocr(eid))
                hdr_row.addWidget(ocr_btn)
            if entry.media and entry.ocr_text:
                edit_btn = QPushButton(tr("ocr_edit_btn", lang), group_frame)
                edit_btn.setObjectName("GroupToggleBtn")
                edit_btn.setFocusPolicy(Qt.NoFocus)
                edit_btn.clicked.connect(lambda _, eid=entry.entry_id: self._edit_ocr_text(eid))
                hdr_row.addWidget(edit_btn)
            elif entry.entry_id in self._raw_ids:
                raw_source = entry.raw_text
                view_btn = QPushButton(tr("view_raw_btn", lang), group_frame)
                view_btn.setObjectName("GroupToggleBtn")
                view_btn.setFocusPolicy(Qt.NoFocus)
                view_btn.clicked.connect(lambda _, raw=raw_source: self._view_raw(raw))
                hdr_row.addWidget(view_btn)
            del_btn = QPushButton("×", group_frame)
            del_btn.setObjectName("GroupDeleteBtn")
            del_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            del_btn.setToolTip("删除此条历史记录")
            del_btn.clicked.connect(lambda _c, eid=entry.entry_id: self._delete_history_entry(eid))
            hdr_row.addWidget(del_btn)

            group_layout.addLayout(hdr_row)

            if not effective_collapsed:
                if rows:
                    hint = QLabel(
                        tr("excel_hint_preview" if self._config.excel_preview else "excel_hint_overwrite", lang),
                        group_frame,
                    )
                    hint.setObjectName("HintText")
                    hint.setWordWrap(True)
                    hint.setToolTip(
                        tr("excel_notice_preview" if self._config.excel_preview else "excel_notice_overwrite", lang)
                    )
                    group_layout.addWidget(hint)
                    grid = excel.ExcelGrid(
                        rows,
                        colors,
                        group_frame,
                        preview=self._config.excel_preview,
                        language=lang,
                    )
                    grid.selection_hint.connect(self._set_status)
                    grid.selected_cells.connect(self._paste_excel)
                    grid.copy_cells.connect(self._copy_excel)
                    group_layout.addWidget(grid)
                for idx in visible_indices:
                    item_text = items[idx]
                    key = (entry.entry_id, idx)
                    state = self._state_for_target(key, pending)
                    card_media = entry.media if (entry.media and idx == 0) else None
                    thumbnail = None
                    if card_media and card_media.image is not None:
                        if entry_id not in self._thumbnails:
                            self._thumbnails[entry_id] = QPixmap.fromImage(
                                card_media.image.scaled(96, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                        thumbnail = self._thumbnails[entry_id]
                    editable = not entry.media and not entry.excel and entry_id not in self._raw_ids
                    pinnable = (not entry.media or idx > 0) and not entry.excel and entry_id not in self._raw_ids and bool(item_text and not item_text.isspace())
                    card = ItemCardButton(entry_id, idx, item_text, state, self._card_icons,
                                          group_frame, card_media, thumbnail,
                                          editable=editable, language=lang)
                    card.edit_requested.connect(self._edit_card)
                    card.copy_requested.connect(self.copy_target)
                    card.clicked.connect(
                        lambda _c, eid=entry.entry_id, i=idx: self.paste_target(eid, i)
                    )
                    card.right_clicked.connect(self._toggle_item_pasted)
                    card.hover_entered.connect(self._on_card_hover_entered)
                    card.hover_left.connect(self._on_card_hover_left)
                    if editable or pinnable:
                        card_row = QHBoxLayout()
                        card_row.setContentsMargins(0, 0, 0, 0)
                        card_row.setSpacing(4)
                        card_row.addWidget(card, stretch=1)
                        if pinnable:
                            already_pinned = item_text in pinned_texts
                            pin_btn = QPushButton(group_frame)
                            pin_btn.setObjectName("CardPinBtn")
                            pin_btn.setProperty("pinned", already_pinned)
                            pin_btn.setIcon(self._pin_card_active_icon if already_pinned else self._pin_card_icon)
                            pin_btn.setIconSize(QSize(14, 14))
                            pin_btn.setFixedSize(26, 26)
                            pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                            pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                            pin_btn.setToolTip(
                                tr("pinned_card_tip" if already_pinned else "pin_card_tip", self._config.language)
                            )
                            pin_btn.clicked.connect(
                                lambda _c, eid=entry.entry_id, i=idx: self._pin_card(eid, i)
                            )
                            card.pin_btn = pin_btn
                            card_row.addWidget(pin_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
                        if editable:
                            edit_btn = QPushButton(group_frame)
                            edit_btn.setObjectName("CardEditBtn")
                            edit_btn.setIcon(self._edit_card_icon)
                            edit_btn.setIconSize(QSize(14, 14))
                            edit_btn.setFixedSize(26, 26)
                            edit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                            edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                            edit_btn.setToolTip("编辑此条内容（不会粘贴，也可 Alt+单击）")
                            edit_btn.clicked.connect(
                                lambda _c, eid=entry.entry_id, i=idx: self._edit_card(eid, i)
                            )
                            card.edit_btn = edit_btn
                            card_row.addWidget(edit_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
                        group_layout.addLayout(card_row)
                    else:
                        group_layout.addWidget(card)
                    self._card_buttons[key] = card

            self.items_layout.insertWidget(layout_index, group_frame)

        scroll.setValue(scroll_value)
        self._refresh_card_states()

    @contextmanager
    def _panel_modal(self, dialog: QDialog):
        self._hide_card_preview()
        self._settings_dialog = dialog
        self._finish_tray_reveal()
        self._edge.pause(True)
        self._apply_window_style()
        try:
            yield
        finally:
            if self._shortcut_recording:
                self._shortcut_recording = False
                if not self._is_exiting:
                    self._apply_hotkeys()
            self._settings_dialog = None
            dialog.deleteLater()
            self._apply_window_style()
            self._edge.pause(False)
            QTimer.singleShot(0, self._reassert_window_z_order)

    def _make_panel_modal(self, title: str, width: int, height: int) -> QDialog:
        dialog = QDialog()
        dialog.setObjectName("SettingsDialog")
        dialog.setStyleSheet(get_stylesheet(self._config.theme, self._config.appearance_for("settings")))
        dialog.setWindowIcon(self.windowIcon())
        dialog.setWindowTitle(title)
        dialog.resize(width, height)
        return dialog

    @staticmethod
    def _style_dialog_buttons(
        buttons: QDialogButtonBox,
        ok_text: str = "确定",
        cancel_text: str = "取消",
    ) -> tuple[QPushButton | None, QPushButton | None]:
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(ok_text)
            ok_btn.setObjectName("PrimaryActionBtn")
            ok_btn.setMinimumWidth(84)
            ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText(cancel_text)
            cancel_btn.setObjectName("SecondaryActionBtn")
            cancel_btn.setMinimumWidth(76)
            cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return ok_btn, cancel_btn

    def _confirm_dialog(
        self,
        title: str,
        text: str,
        *,
        yes_text: str = "确定",
        no_text: str = "取消",
    ) -> bool:
        box = QMessageBox()
        box.setObjectName("SettingsDialog")
        box.setStyleSheet(get_stylesheet(self._config.theme, self._config.appearance_for("settings")))
        box.setWindowIcon(self.windowIcon())
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Question)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text)
        yes_btn = box.addButton(yes_text, QMessageBox.ButtonRole.YesRole)
        no_btn = box.addButton(no_text, QMessageBox.ButtonRole.NoRole)
        yes_btn.setObjectName("PrimaryActionBtn")
        no_btn.setObjectName("SecondaryActionBtn")
        yes_btn.setMinimumWidth(84)
        no_btn.setMinimumWidth(80)
        yes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        no_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        box.setDefaultButton(no_btn)
        box.setEscapeButton(no_btn)
        with self._panel_modal(box):
            box.exec()
            return box.clickedButton() == yes_btn

    def _prompt_card_text(self, title: str, hint_text: str, initial: str = "") -> str | None:
        dialog = self._make_panel_modal(title, 440, 270)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        hint = QLabel(hint_text)
        hint.setObjectName("HintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        viewer = QPlainTextEdit(initial, dialog)
        layout.addWidget(viewer, stretch=1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._style_dialog_buttons(buttons, "保存", "取消")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        viewer.setFocus()
        with self._panel_modal(dialog):
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return None
            return viewer.toPlainText()

    def _edit_card(self, entry_id: str, index: int) -> None:
        is_pinned = entry_id == PINNED_ENTRY_ID
        key = entry_id, index
        if is_pinned:
            if (self._is_exiting or self._settings_dialog is not None
                    or not (0 <= index < len(self._pinned.items))
                    or key not in self._target_texts):
                return
            pinned_item = self._pinned.items[index]
            entry = None
        else:
            entry = self._history.get(entry_id)
            pinned_item = None
            if (self._is_exiting or self._settings_dialog is not None or entry is None
                    or entry.excel or entry.media is not None or entry_id in self._raw_ids
                    or key not in self._target_texts):
                return
        self._queue.cancel()
        if self._queue.attention is not None:
            self._set_status("请先核对已发送的条目，再编辑")
            return
        before = self._target_texts[key]
        changed = self._prompt_card_text(
            "编辑置顶卡片（不会粘贴）" if is_pinned else "编辑卡片（不会粘贴）",
            "修改将直接更新该条置顶记录并独立保存。"
            if is_pinned
            else "仅修改这次会话的卡片，原文不变，不写入历史文件。",
            before,
        )
        if changed is None or changed == before:
            return
        if len(changed) > max(len(before), self._config.text_limit):
            self._set_status("编辑超长，未保存")
            return
        if is_pinned:
            assert pinned_item is not None
            ok, reason = self._pinned.update(pinned_item.item_id, changed)
            if not ok:
                if reason == "empty":
                    self._set_status("置顶内容不能为空，未保存")
                elif reason == "duplicate":
                    self._set_status("置顶区已存在相同内容，未保存")
                return
            if self._active_entry_id == PINNED_ENTRY_ID:
                self._batch_start = min(self._batch_start, index)
            self._save_pinned()
            self._rebuild_history_view()
            self._set_status("置顶卡片已更新，未发送")
            return
        if self._history.get(entry_id) is not entry:
            return
        self._card_edits.setdefault(entry_id, {})[index] = changed
        entry.pasted_indices.discard(index)
        if entry_id == self._active_entry_id:
            self._batch_start = min(self._batch_start, index)
        self._rebuild_history_view()
        self._set_status("卡片已编辑，未发送")

    def _search_history(self) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            return
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status("请先处理粘贴队列，再查找历史")
            return
        dialog = self._make_panel_modal("查找历史", 450, 350)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        field = QLineEdit(dialog)
        field.setMaxLength(128)
        field.setClearButtonEnabled(True)
        field.setPlaceholderText("输入文字搜索历史组")
        layout.addWidget(field)
        results = QListWidget(dialog)
        layout.addWidget(results, stretch=1)
        default_hint = "搜索每组文字前 32768 字符。只定位，不切换粘贴批次。"
        hint = QLabel(default_hint)
        hint.setObjectName("HintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        go, _ = self._style_dialog_buttons(buttons, "定位", "取消")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        results.itemActivated.connect(lambda _: dialog.accept())
        layout.addWidget(buttons)

        def refresh(query):
            query = query.casefold().strip()
            results.clear()
            for entry in self._history.entries:
                media_paths = entry.media.paths if entry.media else ()
                sources = (
                    entry.raw_text,
                    entry.ocr_text,
                    *media_paths,
                    *self._card_edits.get(entry.entry_id, {}).values(),
                )
                match = next((s[:32768] for s in sources if query in s[:32768].casefold()), None)
                if match is None:
                    continue
                offset = max(0, match.casefold().find(query) - 20)
                preview = " ".join(match[offset:offset+95].split())
                item = QListWidgetItem(f"{entry.created_at}  {preview}")
                item.setData(Qt.ItemDataRole.UserRole, entry.entry_id)
                results.addItem(item)
            if results.count():
                results.setCurrentRow(0)
                hint.setText(default_hint)
            else:
                hint.setText("未找到匹配的历史记录" if query else default_hint)
            go.setEnabled(results.count() > 0)

        field.textChanged.connect(refresh)
        refresh("")
        field.setFocus()
        with self._panel_modal(dialog):
            if dialog.exec() == QDialog.DialogCode.Accepted and (item := results.currentItem()):
                entry_id = item.data(Qt.ItemDataRole.UserRole)
                entry = self._history.get(entry_id)
                if entry is None:
                    return
                if entry.collapsed:
                    entry.collapsed = False
                    self._rebuild_history_view()
                if cached := self._group_frames.get(entry_id):
                    self.scroll_area.ensureWidgetVisible(cached[1])
                    self._set_status("已定位到匹配的历史组")
                else:
                    self._set_status("该条记录在当前拆分规则下无可显示条目")

    def _edit_ocr_text(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        if not entry or not entry.ocr_text or self._is_exiting or self._settings_dialog is not None:
            return
        self._queue.cancel()
        if self._queue.attention is not None:
            self._set_status("请先核对已发送的条目，再校改识别文字")
            return
        dialog = self._make_panel_modal("校改识别文字", 540, 350)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        viewer = QPlainTextEdit(entry.ocr_text, dialog)
        viewer.setPlaceholderText("可校对错字、分隔符和换行")
        layout.addWidget(viewer, stretch=1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._style_dialog_buttons(buttons, "应用并拆分", "取消")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        with self._panel_modal(dialog):
            if dialog.exec() != QDialog.DialogCode.Accepted or self._history.get(entry_id) is not entry:
                return
            text = viewer.toPlainText().strip()
            if text != entry.ocr_text:
                entry.ocr_text = text
                entry.ocr_status = "done" if text else "empty"
                entry.pasted_indices.intersection_update({0})
                if self._active_entry_id == entry_id:
                    self._batch_start = 0
                self._rebuild_history_view()
                self._set_status("已按校改后的文字重新拆分" if text else "已清除识别文字，图片仍保留")

    def _view_raw(self, raw: str) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            return
        self._queue.cancel()
        dialog = self._make_panel_modal(f"原文 · {len(raw):,} 字符", 600, 440)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        viewer = QPlainTextEdit(dialog)
        viewer.setReadOnly(True)
        layout.addWidget(viewer, stretch=1)
        nav = QHBoxLayout()
        previous = QPushButton("上一页", dialog)
        previous.setObjectName("SecondaryActionBtn")
        previous.setCursor(Qt.CursorShape.PointingHandCursor)
        following = QPushButton("下一页", dialog)
        following.setObjectName("SecondaryActionBtn")
        following.setCursor(Qt.CursorShape.PointingHandCursor)
        position = QLabel(dialog)
        position.setObjectName("HintText")
        position.setAlignment(Qt.AlignCenter)
        nav.addWidget(previous)
        nav.addWidget(position, 1)
        nav.addWidget(following)
        layout.addLayout(nav)
        page = 0
        size = 4096
        total_pages = max(1, (len(raw) + size - 1) // size)

        def move(delta):
            nonlocal page
            page += delta
            offset = page * size
            viewer.setPlainText(raw[offset:offset + size])
            previous.setEnabled(page > 0)
            following.setEnabled(offset + size < len(raw))
            position.setText(f"{page + 1} / {total_pages}")

        previous.clicked.connect(lambda: move(-1))
        following.clicked.connect(lambda: move(1))
        move(0)
        with self._panel_modal(dialog):
            dialog.exec()

    def _is_pasted(self, target: TargetKey | None) -> bool:
        if target is None:
            return True
        if target[0] == PINNED_ENTRY_ID:
            return target[1] in self._pinned.pasted_indices
        entry = self._history.get(target[0])
        return entry is not None and target[1] in entry.pasted_indices

    def _pending_keys(self) -> set[TargetKey]:
        keys = {job.key for job in self._queue.jobs}
        if self._queue.attention is not None:
            keys.add(self._queue.attention.key)
        return keys

    def _state_for_target(self, target: TargetKey, pending: set[TargetKey]) -> str:
        if target in pending:
            return "pending"
        if self._is_pasted(target):
            return "pasted"
        if target == self._next_target:
            return "next"
        return "normal"

    def _find_first_unpasted(self) -> TargetKey | None:
        if self._active_entry_id == PINNED_ENTRY_ID:
            if self._pinned.collapsed or not self._pinned.items:
                return None
            pending = {job.key for job in self._queue.jobs}
            for index in range(self._batch_start, len(self._pinned.items)):
                key = (PINNED_ENTRY_ID, index)
                if index not in self._pinned.pasted_indices and key not in pending:
                    return key
            return None
        entry = self._history.get(self._active_entry_id) if self._active_entry_id else None
        if entry is None or entry.collapsed:
            return None
        first = max(self._batch_start, int(entry.media is not None))
        pending = {job.key for job in self._queue.jobs}
        for index in range(first, self._entry_counts.get(entry.entry_id, 0)):
            key = (entry.entry_id, index)
            if index not in entry.pasted_indices and key not in pending:
                return key
        return None

    def _select_batch(self, entry_id: str) -> None:
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status("请先处理完正在发送或待核对的条目")
            return
        if entry_id == PINNED_ENTRY_ID:
            if not self._pinned.items:
                return
            self._pinned.collapsed = False
            self._active_entry_id = PINNED_ENTRY_ID
            self._batch_start = 0
            self._rebuild_history_view()
            self._save_pinned()
            self._set_status("已切换当前批次为置顶区")
            return
        entry = self._history.get(entry_id)
        if entry is None:
            return
        entry.collapsed = False
        self._active_entry_id = entry_id
        self._batch_start = 0
        self._rebuild_history_view()
        self._save_history_if_enabled()
        self._set_status("已切换当前批次，只处理本组文本")

    def _update_next_button(self) -> None:
        key = self._next_target
        base = tr("next_btn", self._config.language)
        if key is None:
            self.next_btn.setText(base)
            return
        if key[0] == PINNED_ENTRY_ID:
            count = len(self._pinned.items)
            if not 0 <= key[1] < count:
                self.next_btn.setText(base)
                return
            self.next_btn.setText(f"{base} · {key[1] + 1}/{count}")
            return
        entry = self._history.get(key[0])
        count = self._entry_counts.get(key[0], 0)
        if entry is None or not 0 <= key[1] < count:
            self.next_btn.setText(base)
            return
        skip = int(entry.media is not None)
        self.next_btn.setText(f"{base} · {key[1] + 1 - skip}/{count - skip}")

    def _refresh_card_states(self, changed=()) -> None:
        pending = self._pending_keys()
        special = pending | ({self._next_target} if self._next_target else set())
        for key in self._special_card_keys | special | set(changed):
            if card := self._card_buttons.get(key):
                card.set_state(self._state_for_target(key, pending))
        self._special_card_keys = special
        self._update_count_badge()
        self._update_next_button()

    def _update_count_badge(self) -> None:
        num_entries = len(self._history.entries)
        total_items = len(self._flat_targets)
        if self._search_query.strip() and (num_entries or self._pinned.items):
            badge, tip = format_search_count(self._search_match_count, total_items, self._config.language)
            self.count_badge.setText(badge)
            self.count_badge.setToolTip(tip)
            return
        done_items = sum(sum(0 <= i < self._entry_counts.get(entry.entry_id, 0) for i in entry.pasted_indices)
                         for entry in self._history.entries)
        done_items += sum(0 <= i < len(self._pinned.items) for i in self._pinned.pasted_indices)
        if not total_items:
            self.count_badge.setText(format_count(num_entries, "badge", self._config.language))
        else:
            count = f"{done_items}/{total_items}" if total_items < 1000 else f"{done_items * 100 // total_items}%"
            self.count_badge.setText(count)
        pinned_part = f"，置顶 {len(self._pinned.items)} 项" if self._pinned.items else ""
        self.count_badge.setToolTip(f"{num_entries} 条历史{pinned_part}，已处理 {done_items} 项，共 {total_items} 项")

    def _copy_excel(self, rows: list[list[str]]) -> bool:
        """Copy selected Excel grid cells to clipboard as text/TSV without writing to Excel."""
        lang = self._config.language
        if self._is_exiting or self._settings_dialog is not None:
            return False
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status(tr("copy_busy", lang))
            return False
        if not rows or not rows[0]:
            return False
        if not any(cell for row in rows for cell in row):
            self._set_status(tr("copy_empty", lang))
            return False
        tsv = excel.format_cells_tsv(rows)
        if not self._write_clipboard_payload(text=tsv):
            return False
        self._set_status(format_copy_excel_status(len(rows), len(rows[0]), lang))
        return True

    def _paste_excel(self, rows: list[list[str]]) -> None:
        if self._settings_dialog or self._is_exiting:
            return
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status("请先处理完正在发送或待核对的文本")
            return
        self._cancel_excel()
        hwnd = foreground_window()
        if not win_input.external_window(hwnd):
            self._set_status("请先在 Excel 中选择目标单元格")
            return
        if not self._config.excel_preview:
            self._set_status(excel.paste_cells(rows, hwnd))
            return
        preview = excel.preview_cells(rows, hwnd)
        if isinstance(preview, str):
            self._set_status(preview)
            return
        self._excel_preview_data = (rows, preview)
        self._excel_label.setText(preview.label + "；覆盖可能无法撤销。")
        self._excel_panel.show()

    def _cancel_excel(self) -> None:
        self._excel_preview_data = None
        self._excel_panel.hide()

    def _confirm_excel(self) -> None:
        pending = self._excel_preview_data
        self._cancel_excel()
        if pending is None or self._queue.jobs or self._queue.attention is not None or self._is_exiting:
            return
        rows, preview = pending
        if not win_input.external_window(preview.hwnd):
            self._set_status("Excel 目标窗口已失效，未写入")
            return
        self._set_status(excel.paste_cells(rows, preview.hwnd, expected=preview))

    def _write_clipboard_payload(self, *, text: str = "", media: Media | None = None) -> bool:
        """Write *text* or *media* privately to clipboard without triggering auto-listen recapture."""
        lang = self._config.language
        self._cancel_excel()
        if media is not None:
            try:
                mime = media.to_mime()
            except OSError:
                self._set_status(tr("copy_media_missing", lang))
                return False
        else:
            mime = QMimeData()
            mime.setText(text)
        clipboard = QApplication.clipboard()
        self._queue.writing = True
        try:
            win_input.mark_private_clipboard(mime)
            clipboard.setMimeData(mime)
            self._queue.internal_sequence = clipboard_sequence()
        finally:
            self._queue.writing = False
        if not clipboard.ownsClipboard() or (media is None and clipboard.text() != text):
            self._set_status(tr("copy_failed", lang))
            return False
        return True

    def copy_group(self, entry_id: str) -> bool:
        """Copy a history group's original content (or all pinned items) without pasting."""
        lang = self._config.language
        if self._is_exiting or self._settings_dialog is not None:
            return False
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status(tr("copy_busy", lang))
            return False
        if entry_id == PINNED_ENTRY_ID:
            if not self._pinned.items:
                return False
            joined = "\n".join(item.text for item in self._pinned.items)
            if not self._write_clipboard_payload(text=joined):
                return False
            self._set_status(format_copy_pinned_status(len(self._pinned.items), lang))
            return True
        entry = self._history.get(entry_id)
        if entry is None:
            return False
        if entry.media is not None:
            if not self._write_clipboard_payload(media=entry.media):
                return False
        else:
            if not entry.raw_text:
                self._set_status(tr("copy_empty", lang))
                return False
            if not self._write_clipboard_payload(text=entry.raw_text):
                return False
        self._set_status(tr("copy_group_success", lang))
        return True

    def _copy_first_search_match(self) -> bool:
        """Copy the first visible search match to clipboard when Enter is pressed in inline search."""
        if self._is_exiting or self._settings_dialog is not None:
            return False
        if not self._search_query.strip():
            return False
        if self._search_visible_targets:
            chosen = self._search_visible_targets[0]
            for key in self._search_visible_targets:
                entry_id, idx = key
                entry = None if entry_id == PINNED_ENTRY_ID else self._history.get(entry_id)
                has_media = bool(entry is not None and entry.media and idx == 0)
                if has_media or self._target_texts.get(key):
                    chosen = key
                    break
            return self.copy_target(*chosen)
        if self._search_visible_groups:
            return self.copy_group(self._search_visible_groups[0])
        self._set_status(tr("search_no_match", self._config.language))
        return False

    def copy_target(self, entry_id: str, item_index: int) -> bool:
        """Copy a card's content to the clipboard without sending paste/post keys or marking done."""
        lang = self._config.language
        if self._is_exiting or self._settings_dialog is not None:
            return False
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status(tr("copy_busy", lang))
            return False
        key = (entry_id, item_index)
        text = self._target_texts.get(key)
        is_pinned = entry_id == PINNED_ENTRY_ID
        if is_pinned:
            if text is None or not (0 <= item_index < len(self._pinned.items)):
                return False
            entry = None
        else:
            entry = self._history.get(entry_id)
            if text is None or entry is None:
                return False
        item_media = entry.media if (entry is not None and entry.media and item_index == 0) else None
        if not item_media and not text:
            self._set_status(tr("copy_empty", lang))
            return False
        if not self._write_clipboard_payload(text=text, media=item_media):
            return False
        self._set_status(tr("copy_success", lang))
        return True

    def paste_target(self, entry_id: str, item_index: int) -> None:
        if self._queue.attention is not None:
            self._set_status("请先核对上一项，不会自动重发")
            return
        key = (entry_id, item_index)
        text = self._target_texts.get(key)
        is_pinned = entry_id == PINNED_ENTRY_ID
        if is_pinned:
            if text is None or not (0 <= item_index < len(self._pinned.items)) or (self._pinned.collapsed and key not in self._card_buttons):
                return
            entry = None
        else:
            entry = self._history.get(entry_id)
            if text is None or entry is None or (entry.collapsed and key not in self._card_buttons):
                return
        if any(job.key[0] != entry_id or job.key == key for job in self._queue.jobs):
            self._set_status("请先等待本批次发送完成")
            return
        hwnd = foreground_window()
        if self._settings_dialog or self._is_exiting or not win_input.external_window(hwnd):
            self._set_status("请先选择目标窗口")
            return

        if self._queue.jobs and self._queue.jobs[0].hwnd != hwnd:
            self._set_status("目标窗口已改变，请等待本批次队列停止")
            return
        self._cancel_excel()
        item_media = entry.media if (entry is not None and entry.media and item_index == 0) else None
        if self._queue.jobs and item_media:
            self._set_status("请先等待文本发送完成，再单独粘贴图片或文件")
            return
        if not item_media:
            if self._active_entry_id != entry_id:
                self._active_entry_id = entry_id
                self._batch_start = item_index + 1
                self._rebuild_history_view()
            else:
                self._batch_start = item_index + 1
        job = PasteJob(key, text, hwnd, "none" if item_media else self._config.post_key,
                       self._config.click_delay_ms, self._config.paste_delay_ms, item_media,
                       focus_hwnd=win_input.window_focus(hwnd))
        self._queue.enqueue(job)
        if self._queue.jobs:
            self._next_target = self._find_first_unpasted()
            self._refresh_card_states()
            self._set_status(f"正在发送，剩余 {len(self._queue.jobs)} 项")

    def _queue_changed(self) -> None:
        busy = bool(self._queue.jobs)
        attention = self._queue.attention
        self._refresh_card_states()
        lang = self._config.language
        self.reset_btn.setText(tr("stop_btn" if busy else "reset_btn", lang))
        self.reset_btn.setToolTip(tr("stop_tip" if busy else "reset_tip", lang))
        self._attention_panel.setVisible(attention is not None)
        self.next_btn.setEnabled(attention is None)
        if attention is not None:
            self._attention_label.setText(f"第 {attention.key[1] + 1} 项可能已填入。请先核对原目标：")
            self._attention_buttons["navigate"].setEnabled(attention.post_key != "none")

    def _resolve_paste(self, action: str) -> None:
        if self._settings_dialog or self._is_exiting:
            return
        if not self._queue.resolve(action):
            self._set_status("请先切回原目标窗口及输入位置，再选择补跳格或重发")
        elif action == "confirm":
            self._set_status("已按你的核对标记为处理完成，未再发按键")
        elif self._queue.jobs:
            self._set_status("正在补发跳格键" if action == "navigate" else "正在重发本项")

    def _paste_stopped(self, job: PasteJob, reason: str) -> None:
        if job.key[0] == self._active_entry_id:
            self._batch_start = job.key[1]
            self._next_target = self._find_first_unpasted()
        self._refresh_card_states()
        self._set_status(reason)

    def _paste_completed(self, job: PasteJob) -> None:
        if job.key[0] == PINNED_ENTRY_ID:
            self._pinned.pasted_indices.add(job.key[1])
        else:
            entry = self._history.get(job.key[0])
            if entry:
                entry.pasted_indices.add(job.key[1])
        if job.key[0] == self._active_entry_id and (not job.media):
            self._batch_start = max(self._batch_start, job.key[1] + 1)
        self._next_target = self._find_first_unpasted()
        self._refresh_card_states((job.key,))
        if self._next_target in self._card_buttons:
            self.scroll_area.ensureWidgetVisible(self._card_buttons[self._next_target])
        if self._queue.jobs:
            self._set_status(f"正在发送，剩余 {len(self._queue.jobs)} 项")
        elif job.navigation_only:
            self._set_status("仅补发了跳格键，没有重发粘贴")
        else:
            self._set_status("按键已发送，请核对目标" if job.text else "已处理空项")

    def paste_next_item(self) -> None:
        if self._queue.attention is not None:
            self._set_status("请先核对上一项，不会自动重发")
            return
        if self._active_entry_id == PINNED_ENTRY_ID:
            if not self._pinned.items:
                self._set_status("请先复制文本，或选择历史组作为当前批次")
            elif self._pinned.collapsed:
                self._set_status("置顶区已折叠，展开后再继续")
            elif self._next_target is None:
                self._set_status("正在发送" if self._queue.jobs else "当前批次已无待处理文本，不会跳到其他历史组")
            else:
                self.paste_target(*self._next_target)
            return
        entry = self._history.get(self._active_entry_id) if self._active_entry_id else None
        if entry is None:
            self._set_status("请先复制文本，或选择历史组作为当前批次")
        elif entry.collapsed:
            self._set_status("当前批次已折叠，展开后再继续")
        elif entry.use_grid(self.current_split_options()):
            self._set_status("请在 Excel 网格中单击或拖选要写入的范围")
        elif self._next_target is None:
            self._set_status("正在发送" if self._queue.jobs else "当前批次已无待处理文本，不会跳到其他历史组")
        else:
            self.paste_target(*self._next_target)

    def _toggle_item_pasted(self, entry_id: str, item_index: int) -> None:
        self._queue.cancel()
        if self._queue.attention is not None:
            self._set_status("请先用核对按钮处理上一项")
            return
        if entry_id == PINNED_ENTRY_ID:
            if not (0 <= item_index < len(self._pinned.items)):
                return
            pasted_set = self._pinned.pasted_indices
        else:
            entry = self._history.get(entry_id)
            if entry is None:
                return
            pasted_set = entry.pasted_indices
        if item_index in pasted_set:
            pasted_set.remove(item_index)
            if entry_id == self._active_entry_id:
                self._batch_start = min(self._batch_start, item_index)
            message = "已取消处理标记，未发送粘贴"
        else:
            pasted_set.add(item_index)
            message = "已手动标记为处理完成，未发送粘贴"
        self._next_target = self._find_first_unpasted()
        self._refresh_card_states(((entry_id, item_index),))
        self._set_status(message)

    def toggle_group_pasted(self, entry_id: str) -> bool:
        """Toggle done markers for all items in a history group or pinned section without pasting."""
        if self._is_exiting or self._settings_dialog is not None:
            return False
        self._queue.cancel()
        lang = self._config.language
        if self._queue.attention is not None:
            self._set_status(tr("toggle_done_attention", lang))
            return False
        is_pinned = entry_id == PINNED_ENTRY_ID
        if is_pinned:
            count = len(self._pinned.items)
            if count <= 0:
                return False
            pasted_set = self._pinned.pasted_indices
        else:
            entry = self._history.get(entry_id)
            count = self._entry_counts.get(entry_id, 0)
            if entry is None or count <= 0:
                return False
            pasted_set = entry.pasted_indices
        all_indices = set(range(count))
        mark_done = not all_indices.issubset(pasted_set)
        changed = [(entry_id, i) for i in range(count)]
        if mark_done:
            pasted_set.update(all_indices)
        else:
            pasted_set.clear()
            if entry_id == self._active_entry_id:
                self._batch_start = 0
        self._next_target = self._find_first_unpasted()
        self._refresh_card_states(changed)
        self._set_status(
            format_toggle_group_done_status(count, marked_done=mark_done, is_pinned=is_pinned, language=lang)
        )
        return True

    def _toggle_group_collapsed(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        if entry is None:
            return
        if self._queue.jobs and self._queue.jobs[0].key[0] == entry_id:
            self._queue.cancel("当前列表的显示状态已改变")
        entry.collapsed = not entry.collapsed
        self._save_history_if_enabled()
        self._rebuild_history_view()

    def _delete_history_entry(self, entry_id: str) -> None:
        self._queue.cancel()
        if self._queue.attention is not None and self._queue.attention.key[0] == entry_id:
            self._set_status("请先核对本组的待确认项，再删除")
            return
        if self._history.remove(entry_id):
            self._card_edits.pop(entry_id, None)
            if self._active_entry_id == entry_id:
                self._active_entry_id = None
                self._batch_start = 0
            self._save_history_if_enabled()
            self._rebuild_history_view()
            self._set_status(f"已删除 1 条历史，剩余 {len(self._history.entries)} 条")

    def _reset_pasted_state(self) -> None:
        if self._queue.jobs:
            self._queue.cancel()
            return
        if self._queue.attention is not None:
            self._set_status("请先核对上一项，再重置批次")
            return
        if self._active_entry_id == PINNED_ENTRY_ID:
            changed = [(PINNED_ENTRY_ID, i) for i in self._pinned.pasted_indices]
            self._pinned.reset_pasted()
            self._batch_start = 0
            self._next_target = self._find_first_unpasted()
            self._refresh_card_states(changed)
            self._set_status("已重置置顶区的处理标记")
            return
        entry = self._history.get(self._active_entry_id) if self._active_entry_id else None
        if entry is not None:
            changed = [(entry.entry_id, i) for i in entry.pasted_indices]
            entry.pasted_indices.clear()
            self._batch_start = 0
            self._next_target = self._find_first_unpasted()
            self._refresh_card_states(changed)
            self._set_status("已重置当前批次的处理标记")

    def _request_clear_history(self, disk: bool) -> None:
        if disk or self._queue.jobs or self._queue.attention is not None:
            scope = ("清除本工具的当前列表和磁盘历史，并关闭启动时导入 Win+V。"
                     if disk else "仅清空本工具的当前列表，保留已有磁盘历史。")
            if not self._confirm_dialog(
                "清理 SplitPaste 历史",
                scope + "\n不会清除 Windows 剪贴板或旧版原文件，也不会撤销已发送的按键。",
                yes_text="确认清理",
                no_text="取消",
            ):
                return
        self._clear_history(disk=disk)

    def _clear_history(self, *, disk: bool = False) -> None:
        self._clipboard_retry_timer.stop()
        self._clipboard_retry = None
        self._hide_card_preview()
        self._cancel_excel()
        self._queue.cancel()
        self._queue.dismiss_attention()
        self._history.clear()
        self._card_edits.clear()
        if self._active_entry_id != PINNED_ENTRY_ID:
            self._active_entry_id = None
            self._batch_start = 0
            self._next_target = None
        self.search_widget.clear_search(collapse=True)
        self._rebuild_history_view()
        message = "已清空本次列表；磁盘历史和 Windows 历史未清除"
        if disk and self._persist_config:
            self._config.import_system_history = False
            try:
                write_json(get_app_data_dir() / "history-cleared.json", {"prevent_auto_import": True})
                self._storage_errors.discard("Win+V 清理保护")
            except OSError:
                self._storage_errors.add("Win+V 清理保护")
            self._save_current_config()
            try:
                self._history.clear_saved()
                self._storage_errors.discard("历史")
                message = "已清除本工具列表和磁盘历史；Windows 历史未清除"
            except OSError:
                self._storage_errors.add("历史删除")
                message = "已清空列表，但磁盘历史删除失败；Windows 历史未清除"
            else:
                self._storage_errors.discard("历史删除")
            self._refresh_warnings()
        if self._pinned.items:
            message += f"（已保留 {len(self._pinned.items)} 条置顶）"
        self._set_status(message)

    def _import_legacy_history(self) -> None:
        if not self._persist_config or not self._config.persist_history:
            self._set_status("导入会明文保存，请先主动开启本地历史保存")
            return
        marker = legacy_history_marker()
        if marker.exists():
            self._set_status("此用户已完成一次旧版历史迁移")
            return
        if self._queue.jobs or self._queue.attention is not None:
            self._set_status("请先处理完粘贴，再迁移旧版历史")
            return
        filename, _ = QFileDialog.getOpenFileName(self, "选择你确认的旧版历史", "", "JSON (*.json)")
        if not filename or not self._confirm_dialog(
            "导入旧版历史",
            "将读取你选择的文件，已有历史优先，导入的文本会明文保存在本工具用户目录。\n不修改旧版文件。继续？",
            yes_text="继续导入",
            no_text="取消",
        ):
            return
        previous = self._history.entries[:]
        marked = False
        try:
            items = read_legacy_history(Path(filename), self._history.max_entries)
            seen = {(e.raw_text, e.excel) for e in previous if e.media is None}
            for row in items:
                if len(self._history.entries) >= self._history.max_entries:
                    break
                raw, source = row["raw_text"], row.get("excel") is True
                if raw and (source or not raw.isspace()) and (raw, source) not in seen:
                    seen.add((raw, source))
                    self._history.entries.append(HistoryEntry(
                        raw, created_at=str(row.get("created_at") or ""), excel=source))
            count = len(self._history.entries) - len(previous)
            if not count:
                self._set_status("未导入新记录，请检查文件内容或历史上限")
                return
            self._history.trim()
            write_json(marker, {"imported": True})
            marked = True
            self._history.save()
        except (OSError, ValueError, RecursionError):
            self._history.entries = previous
            self._history.trim()
            if marked:
                try:
                    marker.unlink(missing_ok=True)
                except OSError:
                    self._storage_errors.add("迁移标记删除")
            self._set_status("无法迁移旧版历史，原文件未改动")
            return
        self._rebuild_history_view()
        self._set_status(f"已导入 {count} 条旧版历史，原文件仍保留")

    # --- UI toggle handlers ---

    def _on_toggle_pin(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._config.always_on_top = checked
        self._apply_window_style(force=True)
        if not checked and not self._edge.active:
            self.raise_()
            self.activateWindow()
        self._save_current_config()
        self._set_status("窗口已置顶" if checked else "已取消置顶")

    def _sync_listen_action(self) -> None:
        hint = ("暂停自动监听剪贴板" if self._config.auto_listen else "开启自动监听剪贴板")
        self.auto_btn.setToolTip(hint)
        self.auto_btn.setAccessibleName(hint)
        if action := getattr(self, "_tray_listen_action", None):
            action.setText(hint)

    def _on_toggle_auto_listen(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._config.auto_listen = checked
        self._sync_listen_action()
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
            "enter": "Enter（换行 / 确认，可能提交表单）",
            "down": "↓ (下行)",
            "right": "→ (右格)",
            "none": "无附加按键",
        }.get(self._config.post_key, self._config.post_key)

    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)
        self.status_label.setToolTip(message)
        self._refresh_warnings()

    def _refresh_warnings(self) -> None:
        warnings = []
        if self._storage_errors:
            warnings.append("本地操作失败：" + "、".join(sorted(self._storage_errors)) + "，请检查权限")
        if self._hotkey_error:
            warnings.append(self._hotkey_error)
        self.warning_label.setText("；".join(warnings))
        self.warning_label.setVisible(bool(warnings))

    # --- Window animations (startup / hide / exit) ---

    def _stop_active_animation(self) -> None:
        if self._anim_group is not None:
            self._anim_group.stop()
            self._anim_group.deleteLater()
            self._anim_group = None

    def _visible_position(self, point: QPoint) -> QPoint:
        return clamp_position(point, self.size(), [s.availableGeometry() for s in QGuiApplication.screens()])

    def show_with_animation(self) -> None:
        """Show the window with a smooth fade-in and upward slide animation."""
        if self._is_exiting:
            return
        if self._edge.active:
            self._edge.peek()
            return
        if self.isVisible() and not self.isMinimized() and self._anim_group is None:
            self.move(self._visible_position(self.pos()))
            return
        self._stop_active_animation()
        if self._initial_show_done and self._config.rotation_enabled and self._config.rotation_trigger == "window_open":
            self._advance_theme_rotation()
        self._initial_show_done = True

        target_pos = self._visible_position(self._rest_pos if self._rest_pos is not None else self.pos())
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
        saved = self._leave_edge(restore=False)
        if not self.isVisible() or self.isMinimized():
            self.showMinimized()
            return
        self._stop_active_animation()

        origin_pos = self.pos()
        self._rest_pos = saved if saved is not None else origin_pos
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
            self.move(self._rest_pos)
            self.setWindowOpacity(self._config.opacity)
            self._anim_group = None

        group.finished.connect(_on_done)
        self._anim_group = group
        group.start()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        if event.type() == QEvent.Type.WindowDeactivate and self._search_focus_active:
            self.search_widget.clear_focus()
            self._set_search_focus_mode(False)
        if event.type() == QEvent.Type.WindowStateChange:
            was_minimized = bool(event.oldState() & Qt.WindowState.WindowMinimized)
            now_minimized = self.isMinimized()
            if now_minimized:
                self._leave_edge()
            if was_minimized and not now_minimized and self.isVisible() and not self._is_exiting:
                QTimer.singleShot(0, self.show_with_animation)
        super().changeEvent(event)

    def _animate_hide(self) -> None:
        """Hide the window to tray only when there is a way to show it again."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self._set_status("系统托盘不可用，窗口仍保持显示")
            return
        self._finish_tray_reveal()
        saved = self._leave_edge(restore=False)
        if not self.isVisible() or self.isMinimized():
            self.hide()
            return
        self._stop_active_animation()

        origin_pos = self.pos()
        self._rest_pos = saved if saved is not None else origin_pos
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
            self.move(self._rest_pos)
            self.setWindowOpacity(self._config.opacity)
            self._anim_group = None

        group.finished.connect(_on_done)
        self._anim_group = group
        group.start()

    def _reveal_from_tray(self) -> None:
        if self._is_exiting or self._settings_dialog is not None:
            return
        self._tray_revealing = True
        # Prevent activation before showing; refresh Z-order after Qt maps the window.
        self._apply_window_style(force=True)
        self.show_with_animation()
        self._apply_window_style(force=True)
        self._tray_reveal_timer.start()

    def _finish_tray_reveal(self) -> None:
        if not self._tray_revealing:
            return
        self._tray_revealing = False
        self._tray_reveal_timer.stop()
        self._apply_window_style(force=True)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._reveal_from_tray()

    def _on_close_button_clicked(self) -> None:
        self._queue.cancel()
        if self._config.close_action == "exit" or not QSystemTrayIcon.isSystemTrayAvailable():
            self._quit_app()
        else:
            self._animate_hide()

    def _finalize_quit(self) -> None:
        self._prune_ocr_jobs(all_jobs=True)
        self._ocr_pool.clear()
        ocr.shutdown_ocr_engines()
        self._unregister_hotkeys()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        self.hide()
        self._quit_ocr_deadline = time.monotonic() + QUIT_OCR_WAIT_SECONDS
        self._finish_quit_when_ocr_idle()

    def _finish_quit_when_ocr_idle(self) -> None:
        if self._ocr_pool.activeThreadCount():
            deadline = self._quit_ocr_deadline
            if deadline is None or time.monotonic() < deadline:
                QTimer.singleShot(50, self._finish_quit_when_ocr_idle)
                return
            get_logger(__name__).error(
                "Timed out waiting %.1fs for %d OCR thread(s) on exit; forcing quit",
                QUIT_OCR_WAIT_SECONDS,
                self._ocr_pool.activeThreadCount(),
            )
        QApplication.quit()

    def _quit_app(self) -> None:
        if self._is_exiting:
            return
        self._is_exiting = True
        self._finish_tray_reveal()
        self._stop_drag_candidate()
        self._leave_edge()
        self._queue.cancel()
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


def _startup_error(stage: str, detail: str) -> None:
    get_logger(__name__).error("Startup error [%s]: %s", stage, detail)
    message = f"{datetime.now().isoformat(timespec='seconds')} {stage}: {detail}"
    try:
        path = get_app_data_dir() / "startup.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(message + "\n")
    except OSError:
        pass


def run() -> int:
    """Launch the SplitPaste desktop application."""
    setup_error_logging()
    install_exception_hooks()
    set_app_user_model_id("SplitPaste.App")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("SplitPaste")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())

    # Windows permits multiple listeners on one pipe, so elect the owner first.
    raw_temp = QDir.tempPath().encode("utf-8")
    name = f"SplitPaste-{zlib.crc32(raw_temp):08x}{zlib.adler32(raw_temp):08x}"
    lock = QLockFile(QDir.temp().filePath("SplitPaste.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if lock.error() != QLockFile.LockError.LockFailedError:
            _startup_error('QLockFile.tryLock', str(lock.error()))
            return 1
        client = QLocalSocket()
        client.connectToServer(name)
        if client.waitForConnected(1000):
            return 0
        _startup_error("QLocalSocket.connectToServer", client.errorString())
        return 1

    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    listening = server.listen(name)
    if not listening:
        # The lock still prevents duplicate instances without the wake-up pipe.
        _startup_error("QLocalServer.listen", server.errorString())
    notices = migrate_legacy_data()
    theme_errors = reload_themes()
    config = load_config(notices=notices)
    notices.extend(theme_errors)
    window = SplitPasteWindow(config=config, persist_config=True)

    def wake_existing_window() -> None:
        while server.hasPendingConnections():
            server.nextPendingConnection().deleteLater()
        if not window._is_exiting:
            window.show_with_animation()

    server.newConnection.connect(wake_existing_window)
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
    if not listening:
        notices.append("单实例唤醒不可用，请从托盘打开 · 详见 startup.log")
    if notices:
        QTimer.singleShot(250, lambda: window._set_status(" · ".join(notices)))
    try:
        return app.exec()
    finally:
        server.close()
        lock.unlock()
