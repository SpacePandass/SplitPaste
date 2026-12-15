"""Custom appearance controls, image cropping and two window previews."""
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSlider, QStyle, QStyleOptionSpinBox, QVBoxLayout, QWidget,
)

from splitpaste.appearance import Appearance
from splitpaste.background import BackgroundRenderer, load_image
from splitpaste.icons import glyph
from splitpaste.styles import crop_stylesheet, palette


class CropCanvas(QWidget):
    changed = Signal()

    def __init__(self, appearance, parent=None):
        super().__init__(parent)
        self.image = load_image(appearance.image_path)
        self.selection = QRectF(appearance.crop_x, appearance.crop_y,
                                appearance.crop_width, appearance.crop_height)
        self._start = None
        self._original = None
        self._mode = ''
        self.setMinimumSize(400, 260)
        self.setMouseTracking(True)

    def image_rect(self):
        if self.image.isNull():
            return QRectF()
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width()-size.width())/2, (self.height()-size.height())/2,
                      size.width(), size.height())

    def view_selection(self):
        frame = self.image_rect()
        return QRectF(frame.x()+self.selection.x()*frame.width(),
                      frame.y()+self.selection.y()*frame.height(),
                      self.selection.width()*frame.width(), self.selection.height()*frame.height())

    def set_selection(self, rect):
        width = max(.001, min(1., rect.width()))
        height = max(.001, min(1., rect.height()))
        self.selection = QRectF(max(0., min(1-width, rect.x())), max(0., min(1-height, rect.y())), width, height)
        self.changed.emit()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#171a23'))
        frame = self.image_rect()
        if frame.isEmpty():
            return
        painter.drawImage(frame, self.image)
        selected = self.view_selection()
        painter.fillRect(QRectF(frame.left(), frame.top(), frame.width(), selected.top()-frame.top()), QColor(0, 0, 0, 140))
        painter.fillRect(QRectF(frame.left(), selected.bottom(), frame.width(), frame.bottom()-selected.bottom()), QColor(0, 0, 0, 140))
        painter.fillRect(QRectF(frame.left(), selected.top(), selected.left()-frame.left(), selected.height()), QColor(0, 0, 0, 140))
        painter.fillRect(QRectF(selected.right(), selected.top(), frame.right()-selected.right(), selected.height()), QColor(0, 0, 0, 140))
        painter.setPen(QPen(QColor('white'), 1.5))
        painter.drawRect(selected)
        painter.setPen(QPen(QColor(255, 255, 255, 100), 1, Qt.PenStyle.DashLine))
        for fraction in (1/3, 2/3):
            x = selected.left()+selected.width()*fraction
            y = selected.top()+selected.height()*fraction
            painter.drawLine(QPointF(x, selected.top()), QPointF(x, selected.bottom()))
            painter.drawLine(QPointF(selected.left(), y), QPointF(selected.right(), y))
        painter.fillRect(QRectF(selected.right()-6, selected.bottom()-6, 12, 12), QColor('white'))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.image_rect().isEmpty():
            return
        self._start = event.position()
        self._original = QRectF(self.selection)
        handle = self.view_selection().bottomRight()
        self._mode = ('resize' if (event.position()-handle).manhattanLength() < 20 else
                      'move' if self.view_selection().contains(event.position()) else 'new')

    def mouseMoveEvent(self, event):
        if self._start is None:
            return
        frame = self.image_rect()
        delta = event.position()-self._start
        dx, dy = delta.x()/frame.width(), delta.y()/frame.height()
        rect = QRectF(self._original)
        if self._mode == 'move':
            rect.translate(dx, dy)
        elif self._mode == 'resize':
            rect.setWidth(min(1-rect.x(), max(.001, rect.width()+dx)))
            rect.setHeight(min(1-rect.y(), max(.001, rect.height()+dy)))
        else:
            point = QPointF((self._start.x()-frame.x())/frame.width(),
                            (self._start.y()-frame.y())/frame.height())
            rect = QRectF(point, point+QPointF(dx, dy)).normalized().intersected(QRectF(0, 0, 1, 1))
        self.set_selection(rect)

    def mouseReleaseEvent(self, event):
        self._start = None

    def wheelEvent(self, event):
        factor = .9 if event.angleDelta().y() > 0 else 1/.9
        rect = QRectF(self.selection)
        center = rect.center()
        rect.setSize(rect.size()*factor)
        rect.moveCenter(center)
        self.set_selection(rect)
        event.accept()


class CropSizeSpinBox(QDoubleSpinBox):
    def __init__(self, arrow_color):
        super().__init__()
        self._arrows = {
            QStyle.SubControl.SC_SpinBoxUp: glyph('up', arrow_color),
            QStyle.SubControl.SC_SpinBoxDown: glyph('down', arrow_color),
        }

    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionSpinBox()
        self.initStyleOption(option)
        with QPainter(self) as painter:
            for control, icon in self._arrows.items():
                rect = self.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, option, control, self)
                icon.paint(painter, rect.adjusted(3, 0, -3, 0))


class CropDialog(QDialog):
    def __init__(self, appearance, parent=None):
        super().__init__(parent)
        self.setObjectName('BackgroundCropDialog')
        colors = palette('custom', appearance)
        control_palette = self.palette()
        control_palette.setColor(QPalette.ColorRole.Base, QColor(colors['panel']))
        control_palette.setColor(QPalette.ColorRole.Button, QColor(colors['panel']))
        control_palette.setColor(QPalette.ColorRole.ButtonText, QColor(colors['ink']))
        control_palette.setColor(QPalette.ColorRole.Text, QColor(colors['ink']))
        self.setPalette(control_palette)
        self.setStyleSheet(crop_stylesheet(appearance))
        self.setWindowTitle('裁剪背景图片')
        self.resize(620, 480)
        self.setMinimumSize(480, 400)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('拖动选区移动，拖动右下角调整大小；滚轮缩放选区。'))
        self.canvas = CropCanvas(appearance)
        layout.addWidget(self.canvas, 1)
        form = QHBoxLayout()
        self.width_spin = CropSizeSpinBox(colors['ink'])
        self.height_spin = CropSizeSpinBox(colors['ink'])
        for label, spin in (('截取宽度', self.width_spin), ('截取高度', self.height_spin)):
            form.addWidget(QLabel(label))
            spin.setRange(.1, 100)
            spin.setDecimals(1)
            spin.setSuffix('%')
            form.addWidget(spin)
            spin.valueChanged.connect(self._resize_selection)
        reset = QPushButton('完整图片')
        reset.setObjectName('SecondaryActionBtn')
        reset.clicked.connect(lambda: self.canvas.set_selection(QRectF(0, 0, 1, 1)))
        form.addWidget(reset)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        apply_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        apply_button.setObjectName('PrimaryActionBtn')
        apply_button.setText('应用裁剪')
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_button.setObjectName('SecondaryActionBtn')
        cancel_button.setText('取消')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.canvas.changed.connect(self._sync_values)
        self._sync_values()

    def _sync_values(self):
        for spin, value in ((self.width_spin, self.canvas.selection.width()),
                            (self.height_spin, self.canvas.selection.height())):
            spin.blockSignals(True)
            spin.setValue(value*100)
            spin.blockSignals(False)

    def _resize_selection(self):
        rect = QRectF(self.canvas.selection)
        center = rect.center()
        rect.setWidth(self.width_spin.value()/100)
        rect.setHeight(self.height_spin.value()/100)
        rect.moveCenter(center)
        self.canvas.set_selection(rect)

    def result_appearance(self, original):
        rect = self.canvas.selection
        return replace(original, crop_x=rect.x(), crop_y=rect.y(),
                       crop_width=rect.width(), crop_height=rect.height()).sanitized()


class AppearanceEditor(QWidget):
    changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = Appearance()
        self._loading = False
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.image_name = QLabel('未选择图片')
        self.image_name.setWordWrap(True)
        image_row = QHBoxLayout()
        choose = QPushButton('选择图片…')
        choose.setObjectName('SecondaryActionBtn')
        choose.clicked.connect(self._choose_image)
        self.clear_button = QPushButton('移除')
        self.clear_button.setObjectName('SecondaryActionBtn')
        self.clear_button.clicked.connect(self._clear_image)
        image_row.addWidget(choose)
        image_row.addWidget(self.clear_button)
        image_row.addStretch()
        layout.addRow('背景图片', self.image_name)
        layout.addRow('', image_row)
        placement = QHBoxLayout()
        self.fit_combo = QComboBox()
        self.fit_combo.addItem('填满（等比裁切）', 'cover')
        self.fit_combo.addItem('完整显示（等比适应）', 'contain')
        self.fit_combo.currentIndexChanged.connect(self._emit)
        self.crop_button = QPushButton('裁剪与定位…')
        self.crop_button.setObjectName('SecondaryActionBtn')
        self.crop_button.clicked.connect(self._crop_image)
        placement.addWidget(self.fit_combo, 1)
        placement.addWidget(self.crop_button)
        layout.addRow('显示方式', placement)
        self.opacity_slider, self.opacity_label = self._slider(layout, '图片不透明度', 0, 100)
        self.blur_slider, self.blur_label = self._slider(layout, '背景模糊', 0, 40)
        color_row = QHBoxLayout()
        self.color_edit = QLineEdit()
        self.color_edit.setPlaceholderText('#20243A')
        self.color_edit.editingFinished.connect(self._validate_color)
        self.color_button = QPushButton('选择颜色…')
        self.color_button.setObjectName('SecondaryActionBtn')
        self.color_button.clicked.connect(self._choose_color)
        color_row.addWidget(self.color_edit, 1)
        color_row.addWidget(self.color_button)
        layout.addRow('字体颜色', color_row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addRow(self.status)
        self.set_appearance(Appearance())

    def _slider(self, layout, label, minimum, maximum):
        row = QHBoxLayout()
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(minimum, maximum)
        value_label = QLabel()
        value_label.setMinimumWidth(42)
        row.addWidget(slider, 1)
        row.addWidget(value_label)
        layout.addRow(label, row)
        slider.valueChanged.connect(self._emit)
        return slider, value_label

    def set_appearance(self, appearance):
        self._loading = True
        self._value = Appearance.from_value(appearance)
        self.image_name.setText(Path(self._value.image_path).name if self._value.image_path else '未选择图片')
        self.image_name.setToolTip(self._value.image_path)
        self.fit_combo.setCurrentIndex(self.fit_combo.findData(self._value.fit_mode))
        self.opacity_slider.setValue(round(self._value.opacity*100))
        self.blur_slider.setValue(round(self._value.blur))
        self.color_edit.setText(self._value.font_color.upper())
        self._loading = False
        self._update_labels()

    def appearance(self):
        return replace(self._value, opacity=self.opacity_slider.value()/100,
                       blur=self.blur_slider.value(), font_color=self.color_edit.text().strip(),
                       fit_mode=self.fit_combo.currentData()).sanitized()

    def _update_labels(self):
        self.opacity_label.setText(f'{self.opacity_slider.value()}%')
        self.blur_label.setText(f'{self.blur_slider.value()} px')
        valid = not load_image(self._value.image_path).isNull()
        self.crop_button.setEnabled(valid)
        self.clear_button.setEnabled(bool(self._value.image_path))
        self.status.setText('图片不可用，当前使用基础背景，请重新选择。' if self._value.image_path and not valid
                            else '仅图片受不透明度和模糊影响，文字与按钮保持清晰。')

    def _emit(self, *args):
        if self._loading:
            return
        self._value = self.appearance()
        self._update_labels()
        self.changed.emit(self._value)

    def _validate_color(self):
        self.color_edit.setText(self.appearance().font_color.upper())
        self._emit()

    def _choose_color(self):
        color = QColorDialog.getColor(QColor(self.appearance().font_color), self, '选择字体颜色')
        if color.isValid():
            self.color_edit.setText(color.name().upper())
            self._emit()

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择背景图片', '', '图片 (*.png *.jpg *.jpeg *.webp *.bmp)')
        if not path:
            return
        if load_image(path).isNull():
            QMessageBox.warning(self, '图片不可用', '无法读取该图片，请选择有效的本地图片。')
            return
        value = replace(self.appearance(), image_path=path, crop_x=0, crop_y=0, crop_width=1, crop_height=1)
        self.set_appearance(value)
        self._emit()

    def _clear_image(self):
        self.set_appearance(replace(self.appearance(), image_path='', crop_x=0, crop_y=0, crop_width=1, crop_height=1))
        self._emit()

    def _crop_image(self):
        dialog = CropDialog(self.appearance(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_appearance(dialog.result_appearance(self.appearance()))
            self._emit()
        dialog.deleteLater()


class AppearancePreview(QWidget):
    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.appearance = Appearance()
        self.renderer = BackgroundRenderer()
        self.target_size = QSize(316, 480) if kind == 'main' else QSize(820, 580)
        self.setMinimumSize(150, 170)

    def set_target_size(self, size):
        self.target_size = QSize(max(1, size.width()), max(1, size.height()))
        self.update()

    def set_appearance(self, appearance):
        self.appearance = Appearance.from_value(appearance)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        colors = palette('custom', self.appearance)
        size = self.target_size.scaled(self.width()-2, self.height()-2, Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRectF((self.width()-size.width())/2, 1, size.width(), size.height())
        painter.save()
        painter.translate(rect.topLeft())
        painter.scale(rect.width()/self.target_size.width(), rect.height()/self.target_size.height())
        self.renderer.paint(painter, QRectF(0, 0, self.target_size.width(), self.target_size.height()), self.appearance, 13)
        painter.restore()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(colors['edge']))
        painter.drawRoundedRect(rect, 10, 10)
        painter.fillRect(QRectF(rect.x()+7, rect.y()+7, rect.width()-14, 24), QColor(colors['panel']))
        painter.setPen(QColor(colors['ink']))
        painter.drawText(QRectF(rect.x()+12, rect.y()+7, rect.width()-24, 24), Qt.AlignmentFlag.AlignVCenter,
                         'SplitPaste' if self.kind == 'main' else '设置')
        labels = ('01  复制的文本', '02  下一条内容', '03  待处理条目') if self.kind == 'main' else ('外观与窗口', '拆分与历史', '粘贴与快捷键')
        color_pairs = (('canvas', 'ink'), ('tint', 'active'), ('waiting', 'queued'))
        if self.kind == 'settings':
            color_pairs = (('tint', 'active'), ('panel', 'ink'), ('panel', 'ink'))
        for index, (text, (surface, foreground)) in enumerate(zip(labels, color_pairs)):
            top = rect.y()+38+index*min(34, (rect.height()-45)/3)
            height = min(28, (rect.height()-45)/3-3)
            painter.fillRect(QRectF(rect.x()+7, top, rect.width()-14, height), QColor(colors[surface]))
            painter.setPen(QColor(colors[foreground]))
            painter.drawText(QRectF(rect.x()+12, top, rect.width()-24, height), Qt.AlignmentFlag.AlignVCenter, text)
