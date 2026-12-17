"""Serialize paste and navigation on the Qt event loop."""

from collections import deque
from dataclasses import dataclass, replace

from PySide6.QtCore import QMimeData, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from splitpaste import win_input
from splitpaste.media import Media


@dataclass(frozen=True)
class PasteJob:
    key: tuple[str, int]
    text: str
    hwnd: int
    post_key: str
    click_delay: int
    post_delay: int
    media: Media | None = None
    navigation_only: bool = False
    focus_hwnd: int = 0


class PasteQueue(QObject):
    completed = Signal(object)
    stopped = Signal(object, str)
    changed = Signal()

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.jobs: deque[PasteJob] = deque()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._step)
        self.writing = False
        self.internal_sequence = 0
        self._waiting_post = False
        self._retries = 0
        self.attention: PasteJob | None = None

    def enqueue(self, job: PasteJob) -> None:
        if self.attention is not None:
            return
        self.jobs.append(job)
        self.changed.emit()
        if len(self.jobs) == 1:
            self._start()

    @staticmethod
    def _target_error(job: PasteJob) -> str:
        if job.hwnd != win_input.foreground_window() or not win_input.external_window(job.hwnd):
            return "目标窗口已改变"
        if job.focus_hwnd and win_input.window_focus(job.hwnd) != job.focus_hwnd:
            return "目标窗口的输入焦点已变化或无法确认"
        return ""

    def _start(self) -> None:
        job = self.jobs[0]
        if reason := self._target_error(job):
            self.cancel(reason)
            return
        if not job.navigation_only and (job.text or job.media):
            clipboard = QApplication.clipboard()
            self.writing = True
            try:
                if job.media:
                    try:
                        mime = job.media.to_mime()
                    except OSError:
                        self.cancel("文件已移动、删除或无法访问")
                        return
                else:
                    mime = QMimeData()
                    mime.setText(job.text)
                win_input.mark_private_clipboard(mime)
                clipboard.setMimeData(mime)
                self.internal_sequence = win_input.clipboard_sequence()
            finally:
                self.writing = False
            if not clipboard.ownsClipboard() or (not job.media and clipboard.text() != job.text):
                self.cancel("剪贴板写入失败")
                return
        if win_input.window_requires_elevation(job.hwnd):
            copied = not job.navigation_only and bool(job.text or job.media)
            reason = (
                "权限不足，无法自动粘贴到管理员窗口（已复制，请手动 Ctrl+V 或以管理员运行）"
                if copied
                else "权限不足，无法向管理员窗口发送按键（请以管理员身份运行 SplitPaste）"
            )
            self.cancel(reason)
            return
        self.timer.start(job.click_delay)

    def _step(self) -> None:
        job = self.jobs[0]
        if reason := self._target_error(job):
            self.cancel(reason)
            return
        # Wait for the user's shortcut keys instead of synthesizing key-up events.
        if win_input.modifiers_held():
            self._retries += 1
            if self._retries > 50:
                self.cancel("请松开快捷键后重试")
            else:
                self.timer.start(20)
            return
        self._retries = 0
        if not job.navigation_only and (job.text or job.media) and not self._waiting_post:
            if (self.internal_sequence != win_input.clipboard_sequence()
                    or not QApplication.clipboard().ownsClipboard()):
                self.cancel("剪贴板已被替换")
                return
            if reason := self._target_error(job):
                self.cancel(reason)
                return
            if not win_input.send_paste():
                self.cancel("粘贴未完全发送", uncertain=True)
                return
            self._waiting_post = True
            # Even without navigation, allow time for the target to read the clipboard.
            self.timer.start(job.post_delay)
            return
        if job.post_key != "none" and not win_input.send_post_key(job.post_key):
            self.cancel("跳格发送失败")
            return
        self.jobs.popleft()
        self._waiting_post = False
        self.completed.emit(job)
        self.changed.emit()
        if self.jobs:
            self._start()

    def resolve(self, action: str) -> bool:
        job = self.attention
        if job is None or action not in ("confirm", "navigate", "resend"):
            return False
        if action != "confirm" and self._target_error(job):
            return False
        if action == "navigate" and job.post_key == "none":
            return False
        self.attention = None
        if action == "confirm":
            self.completed.emit(job)
            self.changed.emit()
        else:
            self.enqueue(replace(job, navigation_only=(action == "navigate")))
        return True

    def dismiss_attention(self) -> None:
        self.attention = None
        self.changed.emit()

    def cancel(self, reason: str = "已停止", *, uncertain: bool = False) -> None:
        if not self.jobs:
            return
        self.timer.stop()
        job = self.jobs[0]
        self.jobs.clear()
        if self._waiting_post or job.navigation_only or uncertain:
            self.attention = job
            reason += "；本项可能已填入，请先核对目标"
        self._waiting_post = False
        self._retries = 0
        self.stopped.emit(job, reason)
        self.changed.emit()
