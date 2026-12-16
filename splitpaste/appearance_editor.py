"""Custom appearance controls, image cropping and two window previews."""
from dataclasses import replace
from pathlib import Path
import re

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSizePolicy, QSlider, QStyle, QStyleOptionSpinBox, QVBoxLayout, QWidget,
)

from splitpaste.appearance import Appearance
from splitpaste.background import BackgroundRenderer, load_image
from splitpaste.icons import glyph
from splitpaste.styles import crop_stylesheet, palette


_SUPPORTED_IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
_SHA256_STEM = re.compile(r'^[0-9a-f]{64}$')


def _display_image_name(path: str) -> str:
    if not path:
        return '未选择图片'
    p = Path(path)
    if _SHA256_STEM.fullmatch(p.stem) and p.parent.name == 'backgrounds':
        return f'已保存的背景图片 ({p.suffix.lower()})'
    return p.name


class CropCanvas(QWidget):
    changed = Signal()

    def __init__(self, appearance, parent=None):
        super().__init__(parent)
        self.image = load_image(appearance.image_path)
        self.selection = QRectF(appearance.crop_x, appearance.crop_y,
                                appearance.crop_width, appearance.crop_height)
        self.locked_ratio: float | None = None
        self._start = None
        self._original = None
        self._mode = ''
        self.setMinimumSize(360, 220)
        self.setMouseTracking(True)

    def image_aspect(self) -> float:
        if self.image.isNull() or self.image.height() <= 0:
            return 1.0
        return self.image.width() / self.image.height()

    def _normalized_ratio(self, pixel_ratio: float) -> float:
        # Convert pixel aspect ratio (w_px / h_px) into normalized [0..1] image coords ratio.
        return max(0.01, pixel_ratio / self.image_aspect())

    def fit_target_ratio(self, target_size: QSize) -> None:
        if target_size.width() <= 0 or target_size.height() <= 0 or self.image.isNull():
            return
        norm_ratio = self._normalized_ratio(target_size.width() / target_size.height())
        if norm_ratio >= 1.0:
            width = 1.0
            height = max(0.001, min(1.0, 1.0 / norm_ratio))
        else:
            height = 1.0
            width = max(0.001, min(1.0, norm_ratio))
        rect = QRectF((1.0 - width) / 2.0, (1.0 - height) / 2.0, width, height)
        self.set_selection(rect)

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

    def _hit_mode(self, pos: QPointF) -> str:
        sel = self.view_selection()
        if sel.isEmpty():
            return 'new'
        tol = 10.0
        left = abs(pos.x() - sel.left()) <= tol and sel.top() - tol <= pos.y() <= sel.bottom() + tol
        right = abs(pos.x() - sel.right()) <= tol and sel.top() - tol <= pos.y() <= sel.bottom() + tol
        top = abs(pos.y() - sel.top()) <= tol and sel.left() - tol <= pos.x() <= sel.right() + tol
        bottom = abs(pos.y() - sel.bottom()) <= tol and sel.left() - tol <= pos.x() <= sel.right() + tol
        if right and bottom:
            return 'resize_br'
        if left and top:
            return 'resize_tl'
        if right and top:
            return 'resize_tr'
        if left and bottom:
            return 'resize_bl'
        if left:
            return 'resize_l'
        if right:
            return 'resize_r'
        if top:
            return 'resize_t'
        if bottom:
            return 'resize_b'
        if sel.contains(pos):
            return 'move'
        return 'new'

    def _update_cursor(self, mode: str) -> None:
        cursors = {
            'resize_br': Qt.CursorShape.SizeFDiagCursor,
            'resize_tl': Qt.CursorShape.SizeFDiagCursor,
            'resize_tr': Qt.CursorShape.SizeBDiagCursor,
            'resize_bl': Qt.CursorShape.SizeBDiagCursor,
            'resize_l': Qt.CursorShape.SizeHorCursor,
            'resize_r': Qt.CursorShape.SizeHorCursor,
            'resize_t': Qt.CursorShape.SizeVerCursor,
            'resize_b': Qt.CursorShape.SizeVerCursor,
            'move': Qt.CursorShape.OpenHandCursor,
            'new': Qt.CursorShape.CrossCursor,
        }
        self.setCursor(cursors.get(mode, Qt.CursorShape.ArrowCursor))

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
        for pt in (selected.topLeft(), selected.topRight(), selected.bottomLeft(), selected.bottomRight()):
            painter.fillRect(QRectF(pt.x()-5, pt.y()-5, 10, 10), QColor('white'))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.image_rect().isEmpty():
            return
        self._start = event.position()
        self._original = QRectF(self.selection)
        self._mode = self._hit_mode(event.position())
        if self._mode == 'move':
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        frame = self.image_rect()
        if frame.width() <= 0 or frame.height() <= 0:
            return
        if self._start is None:
            self._update_cursor(self._hit_mode(event.position()))
            return
        delta = event.position()-self._start
        dx, dy = delta.x()/frame.width(), delta.y()/frame.height()
        rect = QRectF(self._original)
        if self._mode == 'move':
            rect.translate(dx, dy)
        elif self._mode == 'new':
            point = QPointF((self._start.x()-frame.x())/frame.width(),
                            (self._start.y()-frame.y())/frame.height())
            rect = QRectF(point, point+QPointF(dx, dy)).normalized().intersected(QRectF(0, 0, 1, 1))
            if self.locked_ratio is not None and rect.width() > 0 and rect.height() > 0:
                norm_ratio = self._normalized_ratio(self.locked_ratio)
                if rect.width() / rect.height() > norm_ratio:
                    rect.setWidth(rect.height() * norm_ratio)
                else:
                    rect.setHeight(rect.width() / norm_ratio)
        else:
            left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
            if 'l' in self._mode:
                left = max(0.0, min(right - 0.001, left + dx))
            if 'r' in self._mode:
                right = min(1.0, max(left + 0.001, right + dx))
            if 't' in self._mode:
                top = max(0.0, min(bottom - 0.001, top + dy))
            if 'b' in self._mode:
                bottom = min(1.0, max(top + 0.001, bottom + dy))
            rect = QRectF(QPointF(left, top), QPointF(right, bottom))
            if self.locked_ratio is not None:
                norm_ratio = self._normalized_ratio(self.locked_ratio)
                if self._mode in ('resize_t', 'resize_b'):
                    new_w = min(1.0, max(0.001, rect.height() * norm_ratio))
                    new_h = new_w / norm_ratio
                    cx = rect.center().x()
                    rect.setWidth(new_w)
                    rect.setHeight(new_h)
                    rect.moveCenter(QPointF(cx, rect.center().y()))
                else:
                    new_h = min(1.0, max(0.001, rect.width() / norm_ratio))
                    new_w = new_h * norm_ratio
                    if 'l' in self._mode:
                        rect.setLeft(max(0.0, rect.right() - new_w))
                    else:
                        rect.setWidth(min(1.0 - rect.left(), new_w))
                    if 't' in self._mode:
                        rect.setTop(max(0.0, rect.bottom() - new_h))
                    else:
                        rect.setHeight(min(1.0 - rect.top(), new_h))
        self.set_selection(rect)

    def mouseReleaseEvent(self, event):
        self._start = None
        if event is not None:
            self._update_cursor(self._hit_mode(event.position()))

    def wheelEvent(self, event):
        factor = .9 if event.angleDelta().y() > 0 else 1/.9
        rect = QRectF(self.selection)
        center = rect.center()
        new_w = max(0.001, min(1.0, rect.width() * factor))
        new_h = max(0.001, min(1.0, rect.height() * factor))
        if self.locked_ratio is not None:
            norm_ratio = self._normalized_ratio(self.locked_ratio)
            if new_w / new_h > norm_ratio:
                new_w = new_h * norm_ratio
            else:
                new_h = new_w / norm_ratio
            if new_w > 1.0:
                new_w = 1.0
                new_h = min(1.0, 1.0 / norm_ratio)
            if new_h > 1.0:
                new_h = 1.0
                new_w = min(1.0, norm_ratio)
        rect.setSize(QSizeF(new_w, new_h))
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
    def __init__(self, appearance, parent=None, target_size: QSize | None = None):
        super().__init__(parent)
        self.setObjectName('BackgroundCropDialog')
        self._target_size = target_size
        colors = palette('custom', appearance)
        control_palette = self.palette()
        control_palette.setColor(QPalette.ColorRole.Base, QColor(colors['panel']))
        control_palette.setColor(QPalette.ColorRole.Button, QColor(colors['panel']))
        control_palette.setColor(QPalette.ColorRole.ButtonText, QColor(colors['ink']))
        control_palette.setColor(QPalette.ColorRole.Text, QColor(colors['ink']))
        self.setPalette(control_palette)
        self.setStyleSheet(crop_stylesheet(appearance))
        self.setWindowTitle('裁剪背景图片')
        self.resize(640, 500)
        self.setMinimumSize(460, 380)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('拖动选区移动，拖动四边或四角调整大小，空白处拖出新选区；滚轮缩放选区。'))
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
        if target_size is not None and target_size.width() > 0 and target_size.height() > 0:
            self.chk_lock_ratio = QCheckBox('锁定窗口比例')
            self.chk_lock_ratio.toggled.connect(self._on_lock_toggled)
            form.addWidget(self.chk_lock_ratio)
            fit_btn = QPushButton('按窗口比例')
            fit_btn.setObjectName('SecondaryActionBtn')
            fit_btn.clicked.connect(lambda: self.canvas.fit_target_ratio(target_size))
            form.addWidget(fit_btn)
        else:
            self.chk_lock_ratio = None
        reset = QPushButton('完整图片')
        reset.setObjectName('SecondaryActionBtn')
        reset.clicked.connect(self._reset_full)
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

    def _on_lock_toggled(self, checked: bool) -> None:
        if checked and self._target_size is not None:
            self.canvas.locked_ratio = self._target_size.width() / self._target_size.height()
            self.canvas.fit_target_ratio(self._target_size)
        else:
            self.canvas.locked_ratio = None

    def _reset_full(self) -> None:
        if self.chk_lock_ratio is not None and self.chk_lock_ratio.isChecked():
            self.chk_lock_ratio.setChecked(False)
        self.canvas.set_selection(QRectF(0, 0, 1, 1))

    def _sync_values(self):
        for spin, value in ((self.width_spin, self.canvas.selection.width()),
                            (self.height_spin, self.canvas.selection.height())):
            spin.blockSignals(True)
            spin.setValue(value*100)
            spin.blockSignals(False)

    def _resize_selection(self):
        rect = QRectF(self.canvas.selection)
        center = rect.center()
        new_w = self.width_spin.value() / 100
        new_h = self.height_spin.value() / 100
        if self.canvas.locked_ratio is not None:
            norm_ratio = self.canvas._normalized_ratio(self.canvas.locked_ratio)
            sender = self.sender()
            if sender is self.width_spin:
                new_h = max(0.001, min(1.0, new_w / norm_ratio))
                new_w = min(1.0, new_h * norm_ratio)
            else:
                new_w = max(0.001, min(1.0, new_h * norm_ratio))
                new_h = min(1.0, new_w / norm_ratio)
        rect.setWidth(new_w)
        rect.setHeight(new_h)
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
        self._target_size: QSize | None = None
        self.setAcceptDrops(True)
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.image_name = QLabel('未选择图片')
        self.image_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.image_name.setMinimumWidth(80)
        image_row = QHBoxLayout()
        choose = QPushButton('选择图片…')
        choose.setObjectName('SecondaryActionBtn')
        choose.clicked.connect(self._choose_image)
        self.clear_button = QPushButton('移除')
        self.clear_button.setObjectName('SecondaryActionBtn')
        self.clear_button.clicked.connect(self._clear_image)
        self.reset_button = QPushButton('重置')
        self.reset_button.setObjectName('SecondaryActionBtn')
        self.reset_button.setToolTip('恢复当前目标的默认外观')
        self.reset_button.clicked.connect(self._reset_appearance)
        image_row.addWidget(choose)
        image_row.addWidget(self.clear_button)
        image_row.addWidget(self.reset_button)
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
        self.control_opacity_slider, self.control_opacity_label = self._slider(layout, '控件不透明度', 0, 100)
        self.blur_slider, self.blur_label = self._slider(layout, '背景模糊', 0, 40)
        color_row = QHBoxLayout()
        self.color_swatch = QLabel()
        self.color_swatch.setFixedSize(20, 20)
        self.color_edit = QLineEdit()
        self.color_edit.setPlaceholderText('#20243A')
        self.color_edit.setMinimumWidth(80)
        self.color_edit.textChanged.connect(self._on_color_text_changed)
        self.color_edit.editingFinished.connect(self._validate_color)
        self.color_button = QPushButton('取色…')
        self.color_button.setObjectName('SecondaryActionBtn')
        self.color_button.clicked.connect(self._choose_color)
        dark_preset = QPushButton('深字')
        dark_preset.setObjectName('SecondaryActionBtn')
        dark_preset.setToolTip('深色文字（浅色底）#20243A')
        dark_preset.clicked.connect(lambda: self._apply_preset_color('#20243A'))
        light_preset = QPushButton('浅字')
        light_preset.setObjectName('SecondaryActionBtn')
        light_preset.setToolTip('浅色文字（深色底）#F5F6FA')
        light_preset.clicked.connect(lambda: self._apply_preset_color('#F5F6FA'))
        color_row.addWidget(self.color_swatch)
        color_row.addWidget(self.color_edit, 1)
        color_row.addWidget(self.color_button)
        color_row.addWidget(dark_preset)
        color_row.addWidget(light_preset)
        layout.addRow('字体颜色', color_row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addRow(self.status)
        self.set_appearance(Appearance())

    def set_target_size(self, size: QSize) -> None:
        self._target_size = QSize(max(1, size.width()), max(1, size.height()))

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
        display_name = _display_image_name(self._value.image_path)
        metrics = self.image_name.fontMetrics()
        width = max(140, self.image_name.width() or 220)
        self.image_name.setText(metrics.elidedText(display_name, Qt.TextElideMode.ElideMiddle, width))
        self.image_name.setToolTip(self._value.image_path)
        self.fit_combo.setCurrentIndex(self.fit_combo.findData(self._value.fit_mode))
        self.opacity_slider.setValue(round(self._value.opacity*100))
        self.control_opacity_slider.setValue(round(self._value.control_opacity*100))
        self.blur_slider.setValue(round(self._value.blur))
        self.color_edit.setText(self._value.font_color.upper())
        self._loading = False
        self._update_labels()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._value.image_path:
            display_name = _display_image_name(self._value.image_path)
            metrics = self.image_name.fontMetrics()
            self.image_name.setText(metrics.elidedText(display_name, Qt.TextElideMode.ElideMiddle, max(120, self.image_name.width())))

    def appearance(self):
        return replace(self._value, opacity=self.opacity_slider.value()/100,
                       control_opacity=self.control_opacity_slider.value()/100,
                       blur=self.blur_slider.value(), font_color=self.color_edit.text().strip(),
                       fit_mode=self.fit_combo.currentData()).sanitized()

    def _update_labels(self):
        self.opacity_label.setText(f'{self.opacity_slider.value()}%')
        self.control_opacity_label.setText(f'{self.control_opacity_slider.value()}%')
        self.blur_label.setText(f'{self.blur_slider.value()} px')
        color = self._value.font_color
        self.color_swatch.setStyleSheet(f'background: {color}; border: 1px solid #9098AE; border-radius: 4px;')
        valid = not load_image(self._value.image_path).isNull()
        self.crop_button.setEnabled(valid)
        self.clear_button.setEnabled(bool(self._value.image_path))
        self.status.setText('图片不可用，当前使用基础背景，请重新选择。' if self._value.image_path and not valid
                            else '支持拖入图片；仅图片受不透明度和模糊影响，文字与按钮保持清晰。')

    def _emit(self, *args):
        if self._loading:
            return
        self._value = self.appearance()
        self._update_labels()
        self.changed.emit(self._value)

    def _on_color_text_changed(self, text: str) -> None:
        if self._loading:
            return
        if re.fullmatch(r'#[0-9a-fA-F]{6}', text.strip()):
            self._emit()

    def _apply_preset_color(self, hex_color: str) -> None:
        self.color_edit.setText(hex_color.upper())
        self._emit()

    def _validate_color(self):
        self.color_edit.setText(self.appearance().font_color.upper())
        self._emit()

    def _choose_color(self):
        color = QColorDialog.getColor(QColor(self.appearance().font_color), self, '选择字体颜色')
        if color.isValid():
            self.color_edit.setText(color.name().upper())
            self._emit()

    def _apply_image_path(self, path: str) -> None:
        if load_image(path).isNull():
            QMessageBox.warning(self, '图片不可用', '无法读取该图片，请选择有效的本地图片。')
            return
        value = replace(self.appearance(), image_path=path, crop_x=0, crop_y=0, crop_width=1, crop_height=1)
        self.set_appearance(value)
        self._emit()

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择背景图片', '', '图片 (*.png *.jpg *.jpeg *.webp *.bmp)')
        if path:
            self._apply_image_path(path)

    def _clear_image(self):
        self.set_appearance(replace(self.appearance(), image_path='', crop_x=0, crop_y=0, crop_width=1, crop_height=1))
        self._emit()

    def _reset_appearance(self):
        self.set_appearance(Appearance())
        self._emit()

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls() if event.mimeData() else []
        for url in urls:
            if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in _SUPPORTED_IMAGE_SUFFIXES:
                event.acceptProposedAction()
                return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        urls = event.mimeData().urls() if event.mimeData() else []
        for url in urls:
            if url.isLocalFile():
                local = url.toLocalFile()
                if Path(local).suffix.lower() in _SUPPORTED_IMAGE_SUFFIXES:
                    self._apply_image_path(local)
                    event.acceptProposedAction()
                    return
        super().dropEvent(event)

    def _crop_image(self):
        dialog = CropDialog(self.appearance(), self, target_size=self._target_size)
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
        self.target_size = QSize(316, 480) if kind == 'main' else QSize(820, 620)
        self.setMinimumSize(110, 140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self):
        return QSize(150, 210) if self.kind == 'main' else QSize(190, 170)

    def set_target_size(self, size):
        self.target_size = QSize(max(1, size.width()), max(1, size.height()))
        self.update()

    def set_appearance(self, appearance):
        self.appearance = Appearance.from_value(appearance)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        colors = palette('custom', self.appearance)
        avail_w = max(20, self.width() - 2)
        avail_h = max(20, self.height() - 2)
        size = self.target_size.scaled(avail_w, avail_h, Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRectF((self.width()-size.width())/2, (self.height()-size.height())/2, size.width(), size.height())
        scale = rect.width() / self.target_size.width()
        radius = max(4.0, 13.0 * scale)
        painter.save()
        painter.translate(rect.topLeft())
        painter.scale(scale, rect.height()/self.target_size.height())
        self.renderer.paint(painter, QRectF(0, 0, self.target_size.width(), self.target_size.height()), self.appearance, 13)
        painter.restore()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(colors['edge']))
        painter.drawRoundedRect(rect, radius, radius)
        bar_h = min(24.0, max(16.0, rect.height() * 0.14))
        panel_color = QColor(colors['panel'])
        panel_color.setAlphaF(self.appearance.control_opacity)
        painter.fillRect(QRectF(rect.x()+7, rect.y()+7, rect.width()-14, bar_h), panel_color)
        painter.setPen(QColor(colors['ink']))
        painter.drawText(QRectF(rect.x()+12, rect.y()+7, rect.width()-24, bar_h), Qt.AlignmentFlag.AlignVCenter,
                         'SplitPaste' if self.kind == 'main' else '设置')
        labels = ('01  复制的文本', '02  下一条内容', '03  待处理条目') if self.kind == 'main' else ('外观与窗口', '拆分与历史', '粘贴与快捷键')
        color_pairs = (('canvas', 'ink'), ('tint', 'active'), ('waiting', 'queued'))
        if self.kind == 'settings':
            color_pairs = (('tint', 'active'), ('panel', 'ink'), ('panel', 'ink'))
        top_start = rect.y() + 12 + bar_h
        avail_cards = max(30.0, rect.height() - (18 + bar_h))
        step = min(34.0, avail_cards / 3.0)
        height = max(14.0, min(28.0, step - 3.0))
        for index, (text, (surface, foreground)) in enumerate(zip(labels, color_pairs)):
            top = top_start + index * step
            bg = QColor(colors[surface])
            bg.setAlphaF(self.appearance.control_opacity)
            painter.fillRect(QRectF(rect.x()+7, top, rect.width()-14, height), bg)
            painter.setPen(QColor(colors[foreground]))
            painter.drawText(QRectF(rect.x()+12, top, rect.width()-24, height), Qt.AlignmentFlag.AlignVCenter, text)
