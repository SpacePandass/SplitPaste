"""Session-only clipboard snapshots. Never retain Qt's borrowed clipboard MIME object."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QImage, QPixmap


@dataclass(frozen=True)
class Media:
    image: QImage | None = None
    paths: tuple[str, ...] = ()

    @classmethod
    def capture(cls, mime: QMimeData | None):
        if not isinstance(mime, QMimeData):
            return None
        if mime.hasUrls():
            urls = mime.urls()
            if urls and all(url.isLocalFile() for url in urls):
                return cls(paths=tuple(url.toLocalFile() for url in urls))
        if mime.hasImage():
            image = mime.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            if isinstance(image, QImage) and not image.isNull():
                return cls(image=image.copy())
        return None

    @property
    def label(self) -> str:
        if self.image is not None:
            return f"图片 · {self.image.width()} × {self.image.height()}"
        return "、".join(Path(path).name or path for path in self.paths)

    def to_mime(self) -> QMimeData:
        mime = QMimeData()
        if self.image is not None:
            mime.setImageData(self.image)
        else:
            if not all(Path(path).exists() for path in self.paths):
                raise FileNotFoundError
            mime.setUrls([QUrl.fromLocalFile(path) for path in self.paths])
        return mime
