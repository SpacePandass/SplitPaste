"""Background-only image rendering and managed local image storage."""
from functools import lru_cache
import hashlib
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene, QStyle, QStyleOption, QWidget

from splitpaste.appearance import Appearance


@lru_cache(maxsize=2)
def _decode_image(path: str, modified: int) -> QImage:
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > 2048:
        reader.setScaledSize(size.scaled(2048, 2048, Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


def load_image(path: str) -> QImage:
    try:
        source = Path(path)
        if not path or not source.is_file():
            return QImage()
        return _decode_image(str(source.resolve()), source.stat().st_mtime_ns)
    except (OSError, ValueError):
        return QImage()


def render_background(appearance: Appearance, size: QSize) -> QImage:
    """Compose only an image layer. Text and controls are painted separately."""
    value = Appearance.from_value(appearance)
    size = QSize(max(1, size.width()), max(1, size.height()))
    result = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(QColor('#141622' if value.dark_base else '#F5F6FA'))
    source = load_image(value.image_path)
    if source.isNull() or value.opacity == 0:
        return result
    crop = QRectF(value.crop_x * source.width(), value.crop_y * source.height(),
                  value.crop_width * source.width(), value.crop_height * source.height())
    crop = crop.intersected(QRectF(source.rect()))
    destination = QRectF(0, 0, size.width(), size.height())
    source_ratio = crop.width()/crop.height()
    target_ratio = size.width()/size.height()
    if value.fit_mode == 'cover':
        # Compute visible source coordinates before drawing, with no large intermediate image.
        center = crop.center()
        if source_ratio > target_ratio:
            crop.setWidth(crop.height()*target_ratio)
        else:
            crop.setHeight(crop.width()/target_ratio)
        crop.moveCenter(center)
    else:
        if source_ratio > target_ratio:
            destination.setHeight(size.width()/source_ratio)
        else:
            destination.setWidth(size.height()*source_ratio)
        destination.moveCenter(QRectF(0, 0, size.width(), size.height()).center())
    image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    composition = QPainter(image)
    composition.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    composition.drawImage(destination, source, crop)
    composition.end()
    if value.blur > 0:
        scene = QGraphicsScene()
        item = QGraphicsPixmapItem(QPixmap.fromImage(image))
        effect = QGraphicsBlurEffect()
        effect.setBlurRadius(value.blur)
        effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
        item.setGraphicsEffect(effect)
        scene.addItem(item)
        blurred = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        blurred.fill(Qt.GlobalColor.transparent)
        painter = QPainter(blurred)
        scene.render(painter, QRectF(blurred.rect()), QRectF(image.rect()))
        painter.end()
        image = blurred
    painter = QPainter(result)
    painter.setOpacity(value.opacity)
    painter.drawImage(0, 0, image)
    painter.end()
    return result


class BackgroundRenderer:
    def __init__(self):
        self.key = None
        self.image = QImage()

    def paint(self, painter: QPainter, rect: QRectF, appearance: Appearance, radius=0):
        try:
            modified = Path(appearance.image_path).stat().st_mtime_ns if appearance.image_path else 0
        except OSError:
            modified = 0
        # Bound working image size even on a very large display.
        size = rect.size().toSize().scaled(2048, 2048, Qt.AspectRatioMode.KeepAspectRatio)
        if rect.width() <= 2048 and rect.height() <= 2048:
            size = rect.size().toSize()
        key = (repr(appearance), size.width(), size.height(), modified)
        if key != self.key:
            self.image = render_background(appearance, size)
            self.key = key
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setClipPath(path)
        painter.drawImage(rect, self.image)
        painter.restore()


class BackgroundWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.appearance = None
        self.renderer = BackgroundRenderer()

    def set_appearance(self, appearance):
        self.appearance = Appearance.from_value(appearance) if appearance is not None else None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.appearance is None:
            option = QStyleOption()
            option.initFrom(self)
            self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, painter, self)
        else:
            rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
            self.renderer.paint(painter, rect, self.appearance, 13)
            painter.setPen(QColor('#DDE1ED'))
            painter.drawRoundedRect(rect, 13, 13)


def import_background(path: str, directory: Path) -> str:
    """Copy a valid selected image into the application's local image folder."""
    if not path:
        return ''
    source = Path(path)
    if load_image(str(source)).isNull():
        raise ValueError('无法读取背景图片，请重新选择。')
    digest = hashlib.sha256()
    with source.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (digest.hexdigest() + source.suffix.lower())
    if not target.exists():
        with NamedTemporaryFile(dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
        try:
            shutil.copyfile(source, temporary)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return str(target.resolve())
