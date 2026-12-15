"""Serialize paste and navigation on the Qt event loop."""

from collections import deque
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal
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

    def enqueue(self, job: PasteJob) -> None:
        self.jobs.append(job)
        self.changed.emit()
        if len(self.jobs) == 1:
            self._start()

    def _start(self) -> None:
        job = self.jobs[0]
        if not job.hwnd or job.hwnd != win_input.foreground_window():
            self.cancel("目标窗口已改变")
            return
        if job.text or job.media:
            clipboard = QApplication.clipboard()
            self.writing = True
            try:
                if job.media:
                    try:
                        mime = job.media.to_mime()
                    except OSError:
                        self.cancel("文件已移动、删除或无法访问")
                        return
                    clipboard.setMimeData(mime)
                else:
                    clipboard.setText(job.text)
                self.internal_sequence = win_input.clipboard_sequence()
            finally:
                self.writing = False
            if not clipboard.ownsClipboard() or (not job.media and clipboard.text() != job.text):
                self.cancel("剪贴板写入失败")
                return
        self.timer.start(job.click_delay)

    def _step(self) -> None:
        job = self.jobs[0]
        if job.hwnd != win_input.foreground_window():
            self.cancel("目标窗口已改变")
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
        if (job.text or job.media) and not self._waiting_post:
            if (self.internal_sequence != win_input.clipboard_sequence()
                    or not QApplication.clipboard().ownsClipboard()):
                self.cancel("剪贴板已被替换")
                return
            if not win_input.send_paste():
                self.cancel("粘贴发送失败，请核对目标")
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

    def cancel(self, reason: str = "已停止") -> None:
        if not self.jobs:
            return
        self.timer.stop()
        job = self.jobs[0]
        self.jobs.clear()
        if self._waiting_post:
            reason += "，已发送粘贴，请核对"
        self._waiting_post = False
        self._retries = 0
        self.stopped.emit(job, reason)
        self.changed.emit()
