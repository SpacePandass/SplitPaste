"""Session-only edge docking. The hidden panel leaves only a small no-focus handle."""

from __future__ import annotations

from time import monotonic

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QRect, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QRegion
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
    marker_width, marker_height = min(9, width), min(116, height)
    marker_x = area.left() if side == "left" else area.right() - marker_width + 1
    marker_y = max(y, min(anchor - marker_height // 2, y + height - marker_height))
    return QPoint(x, y), QRect(marker_x, marker_y, marker_width, marker_height)


def clamp_position(point: QPoint, size: QSize, areas: list[QRect]) -> QPoint:
    if not areas:
        return point
    center = point + QPoint(size.width() // 2, size.height() // 2)

    def distance(area: QRect) -> int:
        dx = max(0, area.left() - center.x(), center.x() - area.right())
        dy = max(0, area.top() - center.y(), center.y() - area.bottom())
        return dx * dx + dy * dy

    area = min(areas, key=distance)
    return QPoint(max(area.left(), min(point.x(), area.right() + 1 - size.width())),
                  max(area.top(), min(point.y(), area.bottom() + 1 - size.height())))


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


def _motion_enabled() -> bool:
    if win_input.IS_WINDOWS and QGuiApplication.platformName() == "windows":
        return win_input.client_animations_enabled()
    return True


class EdgeHandle(QWidget):
    detach = Signal()
    reveal = Signal()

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
        elif event.button() == Qt.MouseButton.LeftButton:
            self.reveal.emit()
        else:
            super().mouseReleaseEvent(event)


class EdgeDock(QObject):
    OPEN_MS = 115
    CLOSE_MS = 105
    HOVER_DELAY = 0.030
    LEAVE_DELAY = 0.160

    def __init__(self, panel: QWidget) -> None:
        super().__init__(panel)
        self.panel = panel
        self.handle = EdgeHandle()
        self.handle.reveal.connect(self.peek)
        self.click_to_open = False
        self._hold_until = 0.0
        panel.destroyed.connect(self.handle.deleteLater)
        self.side: str | None = None
        self.normal_position: QPoint | None = None
        self._screen = None
        self._top = self._anchor = 0
        self._panel_pos = QPoint()
        self._area = QRect()
        self.collapsed = False
        self._paused = False
        self._armed = False
        self._deadline: float | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._poll)
        self._opacity = 1.0
        self._motion: str | None = None
        self._forced_close = False
        self._from_pos = QPoint()
        self._from_opacity = 1.0
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.valueChanged.connect(self._animate_frame)
        self._animation.finished.connect(self._finish_motion)

    @property
    def active(self) -> bool:
        return self.side is not None

    def dock(self, side: str, screen, anchor: int, normal_position: QPoint) -> None:
        self._cancel_motion()
        self._hold_until = 0.0
        self.side = side
        self.normal_position = QPoint(normal_position)
        self._screen = screen
        self._top = self.panel.y()
        self._anchor = anchor
        self.collapsed = True  # Compute the destination without moving the visible panel.
        self._layout()
        self.panel.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._start_motion("closing", forced=True)
        self._timer.start()

    def clear(self) -> QPoint | None:
        normal = self.normal_position
        self._timer.stop()
        if self._motion is not None and self.panel.isVisible():
            self.panel.move(self._panel_pos)
        self._cancel_motion()
        self.handle.hide()
        self.panel.clearMask()
        self.panel.setWindowOpacity(self._opacity)
        self.side = None
        self.normal_position = None
        self._screen = None
        self.collapsed = False
        self._paused = False
        return normal

    def pause(self, paused: bool) -> None:
        self._paused = paused
        self._deadline = None
        if not self.active:
            return
        if paused and self._motion is not None:
            # A partially visible window must stay fully available behind Settings.
            self._cancel_motion()
            self._settle_open()
        if self.collapsed:
            if paused:
                self.handle.hide()
            else:
                self._layout()
                self._armed = not self.handle.geometry().contains(QCursor.pos())
                self.handle.show()

    def set_click_to_open(self, enabled: bool) -> None:
        self.click_to_open = enabled
        self._deadline = None
        self.handle.setToolTip(("点击" if enabled else "悬停或点击") + "展开 SplitPaste；右键取消贴边")

    def peek(self) -> None:
        """An explicit reveal must last long enough to move from the tray or edge."""
        if self.active and not self._paused:
            self._hold_until = monotonic() + 0.9
            self._deadline = None
            if self.collapsed or self._motion == "closing":
                self._reveal()

    def set_opacity(self, opacity: float) -> None:
        self._opacity = opacity
        if self._motion is None:
            self.panel.setWindowOpacity(opacity)

    def set_color(self, value: str) -> None:
        self.handle.color = QColor(value)
        self.handle.color.setAlpha(190)
        self.handle.update()

    def _layout(self) -> None:
        if self._screen not in QGuiApplication.screens():
            self._screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if self._screen is None:
            return
        old_area = self._area
        self._area = self._screen.availableGeometry()
        self._panel_pos, marker = dock_geometry(
            self._area, self.panel.size(), self.side, self._top, self._anchor,
        )
        if self.handle.geometry() != marker:
            self.handle.setGeometry(marker)
        if self._motion is not None and old_area != self._area:
            self._finish_motion()  # Never continue a slide across changed display geometry.
        elif self._motion is None and not self.collapsed and self.panel.isVisible():
            if self.panel.pos() != self._panel_pos:
                self.panel.move(self._panel_pos)

    def _cancel_motion(self) -> None:
        self._animation.stop()
        self._motion = None
        self._forced_close = False
        self._deadline = None

    def _settle_closed(self, pointer: QPoint) -> None:
        self.collapsed = True
        self.panel.hide()
        self.panel.clearMask()
        self.panel.setWindowOpacity(self._opacity)
        self._armed = not self.handle.geometry().contains(pointer)
        if not self._paused:
            self.handle.show()

    def _settle_open(self) -> None:
        self.collapsed = False
        self.panel.move(self._panel_pos)
        self.panel.clearMask()
        self.panel.setWindowOpacity(self._opacity)
        self.panel.show()  # Main window reapplies no-activation flags in showEvent.
        self.handle.hide()

    def _slide_end(self) -> QPoint:
        # A short, clipped travel avoids jumping DPI when a neighboring screen touches this one.
        distance = min(54, max(1, self.panel.width() // 4))
        return self._panel_pos + QPoint(-distance if self.side == "left" else distance, 0)

    def _apply_frame(self, position: QPoint, opacity: float) -> None:
        frame = QRect(position, self.panel.size())
        visible = frame.intersected(self._area)
        if visible.isEmpty():
            opacity = 0.0
        elif visible != frame:
            self.panel.setMask(QRegion(visible.translated(-position)))
        self.panel.move(position)
        if visible == frame and not self.panel.mask().isEmpty():
            self.panel.clearMask()
        self.panel.setWindowOpacity(opacity)

    def _animate_frame(self, progress: float) -> None:
        if self._motion is None:
            return
        opening = self._motion == "opening"
        end = self._panel_pos if opening else self._slide_end()
        opacity = self._opacity if opening else 0.0
        position = self._from_pos + (end - self._from_pos) * progress
        self._apply_frame(position, self._from_opacity + (opacity - self._from_opacity) * progress)
        if opening and progress >= 0.16 and self.handle.isVisible():
            self.handle.hide()

    def _finish_motion(self) -> None:
        if self._motion is None:
            return
        opening = self._motion == "opening"
        self._cancel_motion()
        if opening:
            self._settle_open()
        else:
            self._settle_closed(QCursor.pos())

    def _start_motion(self, direction: str, *, forced: bool = False) -> None:
        reversing = self._motion is not None
        visible = self.panel.isVisible()
        self._cancel_motion()
        opening = direction == "opening"
        if not _motion_enabled() or (not opening and not visible):
            if opening:
                self._settle_open()
            else:
                self._settle_closed(QCursor.pos())
            return
        self._from_pos = self.panel.pos() if visible else self._slide_end()
        self._from_opacity = self.panel.windowOpacity() if visible else 0.0
        duration = self.OPEN_MS if opening else self.CLOSE_MS
        if reversing:
            rest = self._panel_pos if opening else self._slide_end()
            travel = (rest - self._from_pos).manhattanLength()
            duration = max(45, min(duration, round(duration * travel / 54)))
        elif forced:
            duration = min(155, duration + (self._from_pos - self._slide_end()).manhattanLength() // 6)
        self._animation.setDuration(duration)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic if opening else QEasingCurve.Type.InCubic)
        self._motion = direction
        self._forced_close = forced
        self.collapsed = False
        self._animate_frame(0.0)
        if not visible:
            self.panel.show()
        self._animation.start()

    def _reveal(self) -> None:
        self._start_motion("opening")

    def _poll(self) -> None:
        if not self.active or self._paused:
            return
        self._layout()
        pointer = QCursor.pos()
        on_handle = self.handle.geometry().contains(pointer)
        in_panel = self._area.contains(pointer) and self.panel.frameGeometry().contains(pointer)
        held = left_button_held()
        if self._motion is not None:
            reentered = (in_panel and not on_handle) if self.click_to_open else (on_handle or in_panel)
            if self._motion == "closing" and not self._forced_close and not held and reentered:
                self._reveal()  # Resume from the current position and opacity.
            return
        if self.collapsed and not on_handle:
            self._armed = True
        now = monotonic()
        if self.collapsed:
            ready = self._armed and on_handle and not self.click_to_open
        else:
            ready = now >= self._hold_until and not (in_panel or on_handle)
        if not ready or held:
            self._deadline = None
            return
        if self._deadline is None:
            self._deadline = now + (self.HOVER_DELAY if self.collapsed else self.LEAVE_DELAY)
        elif now >= self._deadline:
            self._deadline = None
            if self.collapsed:
                self._reveal()
            else:
                self._start_motion("closing")
