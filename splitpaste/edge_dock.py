"""Session-only edge docking. The hidden panel leaves only a small no-focus handle."""

from __future__ import annotations

from time import monotonic

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from splitpaste import win_input


def outer_edge_at(point: QPoint, screen: QRect, screens: list[QRect]) -> str | None:
    """Qt-coordinate fallback for platforms without Win32 physical monitor geometry."""
    if not screen.contains(point):
        return None
    for side, edge, outside in (("left", screen.left(), screen.left() - 1),
                                ("right", screen.right(), screen.right() + 1)):
        if abs(point.x() - edge) <= 1 and not any(
            rect.contains(QPoint(outside, point.y())) for rect in screens
        ):
            return side
    return None


def dock_geometry(area: QRect, size: QSize, side: str, top: int, anchor: int) -> tuple[QPoint, QRect]:
    """Align to the usable screen edge, with the handle inside the revealed panel footprint."""
    width = min(size.width(), area.width())
    height = min(size.height(), area.height())
    y = max(area.top(), min(top, area.bottom() - height + 1))
    x = area.left() if side == "left" else area.right() - width + 1
    marker_width, marker_height = min(9, width), min(76, height)
    marker_x = area.left() if side == "left" else area.right() - marker_width + 1
    marker_y = max(y, min(anchor - marker_height // 2, y + height - marker_height))
    return QPoint(x, y), QRect(marker_x, marker_y, marker_width, marker_height)


def drag_target(point: QPoint):
    screen = QGuiApplication.screenAt(point)
    if screen is None:
        return None
    if win_input.IS_WINDOWS and QGuiApplication.platformName() == "windows":
        # Windows may expose gaps in Qt logical geometry at different DPI scales.
        side = win_input.cursor_outer_screen_edge()
    else:
        side = outer_edge_at(point, screen.geometry(), [s.geometry() for s in QGuiApplication.screens()])
    return (screen, side) if side else None


def left_button_held() -> bool:
    if win_input.IS_WINDOWS and QGuiApplication.platformName() == "windows":
        return win_input.left_mouse_held()
    return bool(QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton)


class EdgeHandle(QWidget):
    detach = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAccessibleName("SplitPaste 贴边影子")
        self.setToolTip("移入展开 SplitPaste，右键解除贴边")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color = QColor("#606B85")

    def paintEvent(self, event) -> None:
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.color)
            painter.drawRoundedRect(self.rect(), 4, 4)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.detach.emit()
        else:
            super().mouseReleaseEvent(event)


class EdgeDock(QObject):
    def __init__(self, panel: QWidget) -> None:
        super().__init__(panel)
        self.panel = panel
        self.handle = EdgeHandle()
        panel.destroyed.connect(self.handle.deleteLater)
        self.side: str | None = None
        self.normal_position: QPoint | None = None
        self._screen = None
        self._top = self._anchor = 0
        self._panel_pos = QPoint()
        self.collapsed = False
        self._paused = False
        self._armed = False
        self._deadline: float | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._poll)

    @property
    def active(self) -> bool:
        return self.side is not None

    def dock(self, side: str, screen, anchor: int, normal_position: QPoint) -> None:
        self.side = side
        self.normal_position = QPoint(normal_position)
        self._screen = screen
        self._top = self.panel.y()
        self._anchor = anchor
        self._deadline = None
        self.collapsed = True
        self._layout()
        self.panel.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._collapse(QCursor.pos())
        self._timer.start()

    def clear(self) -> QPoint | None:
        normal = self.normal_position
        self._timer.stop()
        self.handle.hide()
        self.side = None
        self.normal_position = None
        self._screen = None
        self._deadline = None
        self.collapsed = False
        self._paused = False
        return normal

    def pause(self, paused: bool) -> None:
        self._paused = paused
        self._deadline = None
        if self.active and self.collapsed:
            if paused:
                self.handle.hide()
            else:
                self._layout()
                self._armed = not self.handle.geometry().contains(QCursor.pos())
                self.handle.show()

    def set_color(self, value: str) -> None:
        self.handle.color = QColor(value)
        self.handle.color.setAlpha(190)
        self.handle.update()

    def _layout(self) -> None:
        if self._screen not in QGuiApplication.screens():
            self._screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if self._screen is not None:
            self._panel_pos, marker = dock_geometry(
                self._screen.availableGeometry(), self.panel.size(), self.side, self._top, self._anchor,
            )
            if self.handle.geometry() != marker:
                self.handle.setGeometry(marker)
            if not self.collapsed and self.panel.isVisible() and self.panel.pos() != self._panel_pos:
                self.panel.move(self._panel_pos)

    def _collapse(self, pointer: QPoint) -> None:
        self.collapsed = True
        self.panel.hide()
        self._armed = not self.handle.geometry().contains(pointer)
        if not self._paused:
            self.handle.show()

    def _reveal(self) -> None:
        self.collapsed = False
        self.panel.move(self._panel_pos)
        self.panel.show()  # Main window reapplies no-activation flags in showEvent.
        self.handle.hide()

    def _poll(self) -> None:
        if not self.active or self._paused:
            return
        self._layout()
        pointer = QCursor.pos()
        on_handle = self.handle.geometry().contains(pointer)
        if self.collapsed and not on_handle:
            self._armed = True
        ready = (self._armed and on_handle if self.collapsed
                 else not (self.panel.frameGeometry().contains(pointer) or on_handle))
        if not ready or left_button_held():
            self._deadline = None
            return
        now = monotonic()
        if self._deadline is None:
            self._deadline = now + (0.09 if self.collapsed else 0.30)
        elif now >= self._deadline:
            self._deadline = None
            if self.collapsed:
                self._reveal()
            else:
                self._collapse(pointer)
