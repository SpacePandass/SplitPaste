"""Resolution-independent SplitPaste artwork for Qt and the Windows executable."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPen, QPixmap

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def logo(size: int) -> QImage:
    image = QImage(size * 3, size * 3, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(image.width() / 64, image.height() / 64)
        p.setPen(Qt.PenStyle.NoPen)
        gradient = QLinearGradient(8, 0, 52, 64)
        gradient.setColorAt(0, QColor("#7466FF"))
        gradient.setColorAt(1, QColor("#3530CA"))
        p.setBrush(gradient)
        p.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)
        # Split sheet with a forward arrow in the lower strip.
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(13, 14, 38, 15), 4, 4)
        p.drawRoundedRect(QRectF(13, 35, 17, 15), 4, 4)
        p.setPen(QPen(QColor("#80FFDC"), 5, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(37, 42.5), QPointF(51, 42.5))
        p.drawPolyline([QPointF(45, 35.5), QPointF(52, 42.5), QPointF(45, 49.5)])
    return image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


def app_icon() -> QIcon:
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(QPixmap.fromImage(logo(size)))
    return icon


# Polylines on a 24-unit grid, with round ends for small toolbar sizes.
_LINES = {
    "normal": [],
    "check": [[(4, 12), (10, 18), (20, 6)]],
    "pending": [[(12, 6), (12, 13), (16, 15)]],
    "listen": [[(7, 7), (4, 10), (4, 14), (7, 17)],
               [(17, 7), (20, 10), (20, 14), (17, 17)]],
    "pin": [[(7, 4), (17, 4)], [(9, 4), (8, 11), (5, 14), (5, 15),
             (19, 15), (19, 14), (16, 11), (15, 4)], [(12, 15), (12, 21)]],
    "settings": [[(3, 7), (6, 7)], [(12, 7), (21, 7)], [(3, 17), (12, 17)], [(18, 17), (21, 17)]],
    "dock-left": [[(5, 4), (5, 20)], [(9, 12), (20, 12)], [(13, 8), (9, 12), (13, 16)]],
    "dock-right": [[(19, 4), (19, 20)], [(4, 12), (15, 12)], [(11, 8), (15, 12), (11, 16)]],
    "minimize": [[(5, 12), (19, 12)]],
    "close": [[(6, 6), (18, 18)], [(6, 18), (18, 6)]],
    "paste": [[(4, 12), (20, 12)], [(13, 5), (20, 12), (13, 19)]],
    "up": [[(6, 15), (12, 9), (18, 15)]],
    "down": [[(6, 9), (12, 15), (18, 9)]],
    "right": [[(9, 6), (15, 12), (9, 18)]],
    "read": [[(8, 5), (5, 5), (5, 21), (19, 21), (19, 5), (16, 5)],
             [(9, 3), (15, 3), (15, 7), (9, 7), (9, 3)], [(9, 12), (15, 12)], [(9, 16), (13, 16)]],
    "edit": [[(4, 20), (8, 19), (19, 8), (16, 5), (5, 16), (4, 20)],
             [(14, 7), (17, 10)]],
    "grip": [],
}


def glyph(name: str, color: str, checked: str | None = None) -> QIcon:
    icon = QIcon()
    for state, ink in [(QIcon.State.Off, color), (QIcon.State.On, checked or color)]:
        pixmap = QPixmap(48, 48)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(2, 2)
            p.setPen(QPen(QColor(ink), 2, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            for line in _LINES[name]:
                p.drawPolyline([QPointF(x, y) for x, y in line])
            if name == "normal":
                p.drawEllipse(QPointF(12, 12), 4, 4)
            elif name == "pending":
                p.drawEllipse(QPointF(12, 12), 10, 10)
            elif name == "settings":
                for x, y in ((9, 7), (15, 17)):
                    p.drawEllipse(QPointF(x, y), 3, 3)
            elif name == "listen":
                p.setBrush(QColor(ink))
                p.drawEllipse(QPointF(12, 12), 2, 2)
            elif name == "grip":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(ink))
                for x in (9, 15):
                    for y in (6, 12, 18):
                        p.drawEllipse(QPointF(x, y), 1.4, 1.4)
        icon.addPixmap(pixmap, QIcon.Mode.Normal, state)
    return icon


if __name__ == "__main__":
    # Run python -m splitpaste.icons to refresh the multi-resolution Windows icon.
    import struct
    from pathlib import Path
    from PySide6.QtCore import QBuffer, QIODevice

    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    payload = bytearray()
    for side in SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not logo(side).save(buffer, "PNG"):
            raise RuntimeError("PNG encoding failed")
        data = bytes(buffer.data())
        offset = 6 + 16 * len(SIZES) + len(payload)
        directory.extend(struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
    (Path(__file__).resolve().parents[1] / "assets" / "SplitPaste.ico").write_bytes(directory + payload)
