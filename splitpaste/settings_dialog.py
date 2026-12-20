"""Settings dialog UI for SplitPaste."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import uuid

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QTextBrowser,
    QMessageBox,
    QPushButton,
    QSlider,
    QScrollArea,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionSpinBox,
    QStyleOptionViewItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from splitpaste import __version__
from splitpaste.config import AppConfig
from splitpaste.appearance import Appearance, CUSTOM_PRESET_PREFIX, CustomThemePreset
from splitpaste.appearance_editor import AppearanceEditor, AppearancePreview
from splitpaste.background import BackgroundRenderer, import_background
from splitpaste.i18n import LANGUAGES, tr
from splitpaste.icons import glyph
from splitpaste.logging_setup import get_log_dir, get_logger
from splitpaste.ocr import shutdown_ocr_engines
from splitpaste.ocr_pack import (
    OcrPackDownloadWorker,
    RAPIDOCR_DOWNLOAD_MIRRORS,
    RAPIDOCR_PACK_URL,
    SEVEN_ZIP_EXTRACTOR_URL,
    TRUST_UNAVAILABLE,
    get_ocr_dir,
    get_rapidocr_dir,
    is_rapidocr_installed,
    remove_rapidocr_pack,
    trust_available,
)
from splitpaste.storage import get_app_data_dir
from splitpaste.styles import get_stylesheet, palette
from splitpaste.themes import CUSTOM_THEME, THEMES, builtin_appearance, import_theme, reload_themes
from splitpaste.win_input import auto_start_command, parse_hotkey, set_auto_start


class ShortcutEdit(QLineEdit):
    recording_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self._recording = False

    def begin_recording(self):
        if self._recording or not self.isEnabled():
            return
        self.setFocus()
        self._recording = True
        self.setAccessibleDescription("按下组合键，Esc 取消录制")
        self.selectAll()
        self.recording_changed.emit(True)

    def _finish_recording(self):
        if self._recording:
            self._recording = False
            self.setAccessibleDescription("")
            self.deselect()
            self.recording_changed.emit(False)

    def focusOutEvent(self, event):
        self._finish_recording()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self._finish_recording()
        super().hideEvent(event)

    def event(self, event):
        if getattr(self, "_recording", False) and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if not self._recording:
            return super().keyPressEvent(event)
        event.accept()
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self._finish_recording()
            return
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            final = chr(key)
        elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            final = f"F{key - Qt.Key.Key_F1 + 1}"
        else:
            return
        held = event.modifiers()
        modifiers = [(Qt.KeyboardModifier.ControlModifier, "Ctrl"), (Qt.KeyboardModifier.AltModifier, "Alt"),
                     (Qt.KeyboardModifier.ShiftModifier, "Shift"), (Qt.KeyboardModifier.MetaModifier, "Win")]
        candidate = "+".join([name for flag, name in modifiers if held & flag] + [final])
        if parse_hotkey(candidate) is not None:
            self.setText(candidate)
            self._finish_recording()


class CheckIndicatorDelegate(QStyledItemDelegate):
    """Paint the same crisp vector tick on checkable QListWidget items."""

    @staticmethod
    def _is_checked(index) -> bool:
        value = index.data(Qt.ItemDataRole.CheckStateRole)
        return value in (Qt.CheckState.Checked, Qt.CheckState.Checked.value)

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        if self._is_checked(index):
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            widget = opt.widget
            style = widget.style() if widget else QApplication.style()
            rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemCheckIndicator, opt, widget)
            if rect.isValid() and widget is not None:
                tick = getattr(widget.window(), "tick", None)
                if tick is not None:
                    tick.paint(painter, rect)


class DelimiterChipDelegate(CheckIndicatorDelegate):
    """Render custom delimiters as compact, easy-to-click rounded chips."""

    def sizeHint(self, option, index) -> QSize:
        base = super().sizeHint(option, index)
        return QSize(max(52, base.width() + 14), max(28, base.height() + 6))

    def paint(self, painter, option, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        widget = opt.widget
        colors = getattr(widget.window(), "_theme_colors", None) if widget is not None else None
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        if colors is not None:
            from PySide6.QtGui import QColor, QPalette, QPen

            fill = QColor(colors["tint"] if selected else (colors["hover"] if hovered else colors["canvas"]))
            edge = QColor(colors["accent"] if selected else (colors["outline"] if hovered else colors["edge"]))
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setBrush(fill)
            painter.setPen(QPen(edge, 1.0))
            painter.drawRoundedRect(QRectF(opt.rect).adjusted(0.5, 0.5, -0.5, -0.5), 6.0, 6.0)
            painter.restore()
            if selected:
                opt.palette.setColor(QPalette.ColorRole.Text, QColor(colors["active"]))
            opt.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_MouseOver)
        super().paint(painter, opt, index)


class ThemeCheckBox(QCheckBox):
    """Use the same vector tick as the history list, with native hit testing."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.isChecked():
            opt = QStyleOptionButton()
            self.initStyleOption(opt)
            rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opt, self)
            with QPainter(self) as painter:
                self.window().tick.paint(painter, rect)


class ThemeComboBox(QComboBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, opt, QStyle.SubControl.SC_ComboBoxArrow, self
        )
        with QPainter(self) as painter:
            self.window().down.paint(painter, rect.adjusted(3, 0, -3, 0))


class ThemeSpinBox(QSpinBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        opt = QStyleOptionSpinBox()
        self.initStyleOption(opt)
        with QPainter(self) as painter:
            for control, icon in ((QStyle.SubControl.SC_SpinBoxUp, self.window().up),
                                  (QStyle.SubControl.SC_SpinBoxDown, self.window().down)):
                rect = self.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, opt, control, self)
                icon.paint(painter, rect)


class SettingsDialog(QDialog):
    """Modal settings dialog for configuring SplitPaste."""

    def __init__(
        self,
        config: AppConfig,
        parent: QWidget | None = None,
        *,
        pinned_count: int = 0,
        on_clear_pinned=None,
    ) -> None:
        super().__init__(parent)
        self._initial_config = replace(config)
        self._result_config = replace(config)
        self._pinned_count = max(0, int(pinned_count))
        self._on_clear_pinned = on_clear_pinned
        self._auto_start_initial = config.auto_start
        self._shortcut_buttons: list[QPushButton] = []
        self._main_appearance = Appearance.from_value(config.main_appearance)
        self._settings_appearance = Appearance.from_value(config.settings_appearance)
        self._saved_presets: list[CustomThemePreset] = [
            CustomThemePreset.from_value(item) for item in config.saved_custom_themes
        ]
        self._syncing_presets = False
        self._editing_target = 'main'
        self._custom_loading = False
        self._independent_initialized = config.custom_independent_initialized or not config.custom_shared
        self._background_renderer = BackgroundRenderer()
        self._paint_appearance = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(70)
        self._preview_timer.timeout.connect(self._refresh_custom_previews)
        self._ocr_worker: OcrPackDownloadWorker | None = None
        self._ocr_auto_enable_after_download = False
        self._close_when_ocr_done = False
        self._ocr_worker_result: tuple[bool, str] | None = None
        self._last_ocr_engine = "off"
        self._syncing_ocr = False

        self.setObjectName("SettingsDialog")
        self.setWindowTitle("SplitPaste 设置")
        self.setMinimumSize(520, 420)
        self.resize(800, 620)

        self._build_ui()
        self._load_values(self._initial_config)
        self._on_theme_preview()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, stretch=1)

        # --- Tab 1: Appearance & Window ---
        tab_general = QWidget()
        form_general = QFormLayout(tab_general)
        form_general.setContentsMargins(10, 12, 10, 12)
        form_general.setSpacing(10)

        self.theme_combo = ThemeComboBox()
        self.theme_notice = QLabel()
        self.theme_notice.setTextFormat(Qt.PlainText)
        self.theme_notice.setWordWrap(True)
        self._populate_themes(self._initial_config.theme, reload_themes())
        self.theme_combo.currentIndexChanged.connect(self._on_theme_preview)
        self.theme_combo.activated.connect(self._on_theme_activated)
        theme_row = QHBoxLayout()
        theme_row.addWidget(self.theme_combo, 1)
        import_btn = QPushButton("导入主题…")
        import_btn.setObjectName("SecondaryActionBtn")
        import_btn.clicked.connect(self._show_theme_import)
        theme_row.addWidget(import_btn)
        folder_btn = QPushButton("打开主题文件夹")
        folder_btn.setObjectName("SecondaryActionBtn")
        folder_btn.clicked.connect(self._open_theme_folder)
        theme_row.addWidget(folder_btn)
        form_general.addRow("界面主题：", theme_row)
        form_general.addRow("", self.theme_notice)

        self.chk_always_on_top = ThemeCheckBox("启动时保持窗口置顶（点击不抢焦点）")
        form_general.addRow("", self.chk_always_on_top)

        self.chk_remember_pos = ThemeCheckBox("记住上次关闭时的窗口位置与尺寸")
        form_general.addRow("", self.chk_remember_pos)

        self.chk_edge_click = ThemeCheckBox("贴边隐藏时只在点击影子后展开（防误触）")
        form_general.addRow("", self.chk_edge_click)

        self.chk_rotation = ThemeCheckBox("启用主题轮转队列（支持内置与已保存的自定义主题）")
        self.chk_rotation.toggled.connect(self._on_rotation_toggled)
        form_general.addRow("主题轮转：", self.chk_rotation)

        rot_row = QHBoxLayout()
        self.rotation_trigger_combo = ThemeComboBox()
        self.rotation_trigger_combo.addItem("每次唤出窗口时", "window_open")
        self.rotation_trigger_combo.addItem("按时间间隔", "interval")
        self.rotation_trigger_combo.currentIndexChanged.connect(self._on_rotation_toggled)
        rot_row.addWidget(self.rotation_trigger_combo, 1)
        self.rotation_interval_spin = ThemeSpinBox()
        self.rotation_interval_spin.setRange(1, 1440)
        self.rotation_interval_spin.setSuffix(" 分钟")
        rot_row.addWidget(self.rotation_interval_spin)
        self.rotation_mode_combo = ThemeComboBox()
        self.rotation_mode_combo.addItem("顺序轮换", "sequential")
        self.rotation_mode_combo.addItem("随机轮换", "random")
        rot_row.addWidget(self.rotation_mode_combo)
        form_general.addRow("轮转方式：", rot_row)

        self.rotation_list = QListWidget()
        self.rotation_list.setItemDelegate(CheckIndicatorDelegate(self.rotation_list))
        self.rotation_list.setMaximumHeight(136)
        form_general.addRow("轮转队列：", self.rotation_list)

        rot_btn_row = QHBoxLayout()
        for label, slot in (
            ("上移", lambda: self._move_rotation_item(-1)),
            ("下移", lambda: self._move_rotation_item(1)),
            ("全选图片主题", self._select_image_themes_for_rotation),
            ("清空勾选", self._clear_rotation_selection),
        ):
            btn = QPushButton(label)
            btn.setObjectName("SecondaryActionBtn")
            btn.clicked.connect(slot)
            rot_btn_row.addWidget(btn)
        rot_btn_row.addStretch()
        form_general.addRow("", rot_btn_row)

        self.tabs.addTab(self._wrap_tab_scroll(tab_general), "外观与窗口")

        # --- Tab 2: Splitting ---
        tab_split = QWidget()
        form_split = QFormLayout(tab_split)
        form_split.setContentsMargins(10, 12, 10, 12)
        form_split.setSpacing(10)
        form_split.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.split_preset_combo = ThemeComboBox()
        for name, key in (
            ("选择预设…", ""),
            ("表格行（Tab）", "tab"),
            ("键值对（每行取冒号后文字）", "key_value"),
            ("逗号列表", "comma"),
        ):
            self.split_preset_combo.addItem(name, key)
        self.split_preset_combo.activated.connect(self._apply_split_preset)
        form_split.addRow("快速预设：", self.split_preset_combo)

        delim_box = QHBoxLayout()
        self.chk_comma = ThemeCheckBox("逗号 (, ，)")
        self.chk_semicolon = ThemeCheckBox("分号 (; ；)")
        self.chk_space = ThemeCheckBox("空格")
        self.chk_newline = ThemeCheckBox("换行")
        self.chk_tab = ThemeCheckBox("Tab")
        for chk in (self.chk_comma, self.chk_semicolon, self.chk_space, self.chk_tab, self.chk_newline):
            delim_box.addWidget(chk)
        form_split.addRow("默认分隔符：", delim_box)

        self.chk_key_value = ThemeCheckBox("仅保留第一个冒号后的值（保留无键名的文字）")
        self.chk_key_value.setToolTip("例：时间：10:30 → 10:30")
        form_split.addRow("", self.chk_key_value)

        self.custom_delim_edit = QLineEdit()
        self.custom_delim_edit.setPlaceholderText("输入一个分隔符，例如 || 或 -->")
        self.custom_delim_edit.returnPressed.connect(self._add_delimiters)
        edit_row = QHBoxLayout()
        edit_row.addWidget(self.custom_delim_edit, 1)
        add_btn = QPushButton("添加")
        remove_btn = QPushButton("删除选中")
        for button in (add_btn, remove_btn):
            button.setObjectName("SecondaryActionBtn")
            button.setAutoDefault(False)
            edit_row.addWidget(button)
        add_btn.clicked.connect(self._add_delimiters)
        remove_btn.clicked.connect(self._remove_delimiter)
        form_split.addRow("自定义分隔符：", edit_row)
        self.chk_literal = ThemeCheckBox("完整匹配（取消勾选可逐字符批量添加）")
        form_split.addRow("", self.chk_literal)
        self.delimiter_list = QListWidget()
        self.delimiter_list.setObjectName("DelimiterChipList")
        self.delimiter_list.setFlow(QListWidget.Flow.LeftToRight)
        self.delimiter_list.setWrapping(True)
        self.delimiter_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.delimiter_list.setMovement(QListWidget.Movement.Static)
        self.delimiter_list.setSpacing(5)
        self.delimiter_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.delimiter_list.setItemDelegate(DelimiterChipDelegate(self.delimiter_list))
        self.delimiter_list.setFixedHeight(86)
        self.delimiter_list.setToolTip("勾选启用，取消勾选停用；选中某一项可删除。")
        form_split.addRow("已配置：", self.delimiter_list)

        self.text_limit_spin = ThemeSpinBox()
        self.text_limit_spin.setRange(1, 1_000_000)
        self.text_limit_spin.setSingleStep(1000)
        self.text_limit_spin.setSuffix(" 字符")
        self.text_limit_spin.setToolTip("超过上限或拆分超过 300 项时，保留原文为一条，点击整段粘贴")
        form_split.addRow("拆分字数上限：", self.text_limit_spin)

        self.chk_strip = ThemeCheckBox("自动去除每条文本首尾空格")
        form_split.addRow("", self.chk_strip)

        self.chk_ignore_empty = ThemeCheckBox("忽略空条目（取消勾选时空项仅执行跳格动作）")
        form_split.addRow("", self.chk_ignore_empty)

        self.chk_auto_listen = ThemeCheckBox("自动监听系统剪贴板并实时拆分")
        form_split.addRow("", self.chk_auto_listen)

        self.ocr_engine_combo = ThemeComboBox()
        self.ocr_engine_combo.addItem("按需使用系统识别", "off")
        self.ocr_engine_combo.addItem("高精度识别（需已验证资源包）", "rapidocr")
        self.ocr_engine_combo.addItem("系统自带识别（轻量）", "windows")
        self.ocr_engine_combo.setToolTip("选择图片卡片上手动使用的引擎。自动识别由下方选项单独控制。")
        self.ocr_engine_combo.currentIndexChanged.connect(self._on_ocr_engine_changed)
        form_split.addRow("图片文字识别：", self.ocr_engine_combo)
        self.chk_auto_ocr = ThemeCheckBox("收录图片时自动识别（默认关闭）")
        form_split.addRow("", self.chk_auto_ocr)

        ocr_pack_box = QVBoxLayout()
        ocr_pack_box.setSpacing(6)
        self.ocr_pack_status = QLabel()
        self.ocr_pack_status.setObjectName("HintText")
        self.ocr_pack_status.setWordWrap(True)
        ocr_pack_box.addWidget(self.ocr_pack_status)

        self.ocr_progress_bar = QProgressBar()
        self.ocr_progress_bar.setFixedHeight(14)
        self.ocr_progress_bar.setTextVisible(False)
        self.ocr_progress_bar.setVisible(False)
        ocr_pack_box.addWidget(self.ocr_progress_bar)

        ocr_btn_row = QHBoxLayout()
        ocr_btn_row.setSpacing(6)
        self.ocr_download_btn = QPushButton("下载资源包")
        self.ocr_download_btn.setObjectName("SecondaryActionBtn")
        self.ocr_download_btn.clicked.connect(self._on_ocr_download_clicked)
        ocr_btn_row.addWidget(self.ocr_download_btn)

        self.ocr_import_btn = QPushButton("手动导入…")
        self.ocr_import_btn.setObjectName("SecondaryActionBtn")
        self.ocr_import_btn.setToolTip("选择受支持的官方资源包；离线时把已验证的 7zr.exe 放在同一目录")
        self.ocr_import_btn.clicked.connect(self._import_ocr_pack)
        ocr_btn_row.addWidget(self.ocr_import_btn)

        self.ocr_folder_btn = QPushButton("打开目录")
        self.ocr_folder_btn.setObjectName("SecondaryActionBtn")
        self.ocr_folder_btn.clicked.connect(self._open_ocr_folder)
        ocr_btn_row.addWidget(self.ocr_folder_btn)

        self.ocr_remove_btn = QPushButton("删除")
        self.ocr_remove_btn.setObjectName("SecondaryActionBtn")
        self.ocr_remove_btn.clicked.connect(self._remove_ocr_pack)
        ocr_btn_row.addWidget(self.ocr_remove_btn)
        ocr_btn_row.addStretch()
        ocr_pack_box.addLayout(ocr_btn_row)
        form_split.addRow("识别资源包：", ocr_pack_box)

        self.chk_import = ThemeCheckBox("启动时导入 Win+V 历史（需开启监听）")
        self.chk_import.setToolTip("只读取系统允许和可读取的文本，最多到历史上限；不会清除 Windows 历史")
        form_split.addRow("", self.chk_import)

        self.max_history_spin = ThemeSpinBox()
        self.max_history_spin.setRange(5, 300)
        self.max_history_spin.setSingleStep(10)
        self.max_history_spin.setSuffix(" 条")
        form_split.addRow("历史记录上限：", self.max_history_spin)

        self.chk_persist_history = ThemeCheckBox("明文保存历史；关闭不删旧文件（托盘可清除）")
        form_split.addRow("", self.chk_persist_history)

        pinned_row = QHBoxLayout()
        pinned_row.setSpacing(8)
        self.pinned_status_label = QLabel()
        self.pinned_status_label.setObjectName("HintText")
        self.pinned_status_label.setWordWrap(True)
        pinned_row.addWidget(self.pinned_status_label, 1)
        self.clear_pinned_btn = QPushButton("全部删除置顶")
        self.clear_pinned_btn.setObjectName("SecondaryActionBtn")
        self.clear_pinned_btn.setToolTip("删除所有已置顶的单条记录（清空普通历史不会影响置顶）")
        self.clear_pinned_btn.clicked.connect(self._on_clear_pinned_clicked)
        pinned_row.addWidget(self.clear_pinned_btn)
        form_split.addRow("置顶记录：", pinned_row)
        self._refresh_pinned_ui()

        self.tabs.addTab(self._wrap_tab_scroll(tab_split), "拆分与历史")

        # --- Tab 3: Paste & Hotkeys ---
        tab_paste = QWidget()
        form_paste = QFormLayout(tab_paste)
        form_paste.setContentsMargins(10, 12, 10, 12)
        form_paste.setSpacing(10)
        form_paste.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.post_key_combo = ThemeComboBox()
        self.post_key_combo.addItem("Tab（下一输入框 / 单元格）", "tab")
        self.post_key_combo.addItem("Enter（换行 / 确认，可能提交表单）", "enter")
        self.post_key_combo.addItem("↓ 方向下键（表格下一行）", "down")
        self.post_key_combo.addItem("→ 方向右键（表格右一格）", "right")
        self.post_key_combo.addItem("无（仅粘贴不跳格）", "none")
        form_paste.addRow("粘贴后动作：", self.post_key_combo)
        self.chk_excel_preview = ThemeCheckBox("Excel 覆盖前预览并确认目标范围")
        form_paste.addRow("", self.chk_excel_preview)

        self.click_delay_spin = ThemeSpinBox()
        self.click_delay_spin.setRange(10, 300)
        self.click_delay_spin.setSingleStep(5)
        self.click_delay_spin.setSuffix(" ms")
        form_paste.addRow("粘贴触发延迟：", self.click_delay_spin)

        self.paste_delay_spin = ThemeSpinBox()
        self.paste_delay_spin.setRange(10, 500)
        self.paste_delay_spin.setSingleStep(10)
        self.paste_delay_spin.setSuffix(" ms")
        form_paste.addRow("跳格按键延迟：", self.paste_delay_spin)

        delay_hint = QLabel("若网页或软件响应较慢，可适当调大跳格按键延迟（如 80~120 ms）。")
        delay_hint.setObjectName("HintText")
        delay_hint.setWordWrap(True)
        form_paste.addRow("", delay_hint)

        self.chk_enable_hotkeys = ThemeCheckBox("启用全局快捷键")
        self.chk_enable_hotkeys.toggled.connect(self._on_toggle_hotkeys_enabled)
        form_paste.addRow("", self.chk_enable_hotkeys)

        self.hotkey_next_edit = ShortcutEdit()
        self.hotkey_next_edit.setPlaceholderText("如 Ctrl+Alt+V")
        form_paste.addRow("顺序粘贴热键：", self._shortcut_row(self.hotkey_next_edit))

        self.hotkey_split_edit = ShortcutEdit()
        self.hotkey_split_edit.setPlaceholderText("如 Ctrl+Alt+S")
        form_paste.addRow("读取并显示热键：", self._shortcut_row(self.hotkey_split_edit))

        hotkey_hint = QLabel("支持 Ctrl / Alt / Shift / Win 组合 A-Z、0-9、F1-F12。")
        hotkey_hint.setObjectName("HintText")
        form_paste.addRow("", hotkey_hint)

        self.tabs.addTab(self._wrap_tab_scroll(tab_paste), "粘贴与快捷键")

        # --- Footer buttons ---
        self._build_custom_tab()
        self._build_system_tab()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.reset_defaults_btn = QPushButton("恢复默认")
        self.reset_defaults_btn.setObjectName("SecondaryActionBtn")
        self.reset_defaults_btn.clicked.connect(self._reset_defaults)
        btn_row.addWidget(self.reset_defaults_btn)

        btn_row.addStretch()

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("SecondaryActionBtn")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("保存并应用")
        self.save_btn.setObjectName("PrimaryActionBtn")
        self.save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(self.save_btn)

        root.addLayout(btn_row)
        # Enter in the delimiter editor adds a rule without submitting the dialog.
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    @staticmethod
    def _wrap_tab_scroll(page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setObjectName("CustomAppearanceScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page.setObjectName("CustomAppearancePage")
        page.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(page)
        return scroll

    def _build_custom_tab(self):
        scroll = QScrollArea()
        scroll.setObjectName('CustomAppearanceScroll')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName('CustomAppearancePage')
        layout = QVBoxLayout(page)
        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel('已存主题'))
        self.custom_preset_combo = ThemeComboBox()
        self.custom_preset_combo.currentIndexChanged.connect(self._on_custom_preset_selected)
        preset_row.addWidget(self.custom_preset_combo, 1)
        self.btn_save_new_preset = QPushButton('另存为新主题…')
        self.btn_save_new_preset.setObjectName('SecondaryActionBtn')
        self.btn_save_new_preset.clicked.connect(self._save_as_new_preset)
        preset_row.addWidget(self.btn_save_new_preset)
        self.btn_update_preset = QPushButton('更新')
        self.btn_update_preset.setObjectName('SecondaryActionBtn')
        self.btn_update_preset.clicked.connect(self._update_current_preset)
        preset_row.addWidget(self.btn_update_preset)
        self.btn_rename_preset = QPushButton('重命名…')
        self.btn_rename_preset.setObjectName('SecondaryActionBtn')
        self.btn_rename_preset.clicked.connect(self._rename_current_preset)
        preset_row.addWidget(self.btn_rename_preset)
        self.btn_delete_preset = QPushButton('删除')
        self.btn_delete_preset.setObjectName('SecondaryActionBtn')
        self.btn_delete_preset.clicked.connect(self._delete_current_preset)
        preset_row.addWidget(self.btn_delete_preset)
        layout.addLayout(preset_row)
        self.chk_custom_shared = ThemeCheckBox('统一外观（主悬浮窗与设置窗口共用）')
        self.chk_custom_shared.setChecked(True)
        layout.addWidget(self.chk_custom_shared)
        target_row = QHBoxLayout()
        target_row.addWidget(QLabel('当前编辑'))
        self.custom_target = ThemeComboBox()
        self.custom_target.addItem('主悬浮窗 / 统一外观', 'main')
        self.custom_target.addItem('设置窗口', 'settings')
        self.custom_target.setEnabled(False)
        target_row.addWidget(self.custom_target, 1)
        self.enable_custom_btn = QPushButton('启用自定义')
        self.enable_custom_btn.setObjectName('PrimaryActionBtn')
        self.enable_custom_btn.clicked.connect(lambda: self.theme_combo.setCurrentIndex(self.theme_combo.findData(CUSTOM_THEME)))
        target_row.addWidget(self.enable_custom_btn)
        layout.addLayout(target_row)
        self._custom_body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._custom_body.setSpacing(14)
        self.appearance_editor = AppearanceEditor()
        self.appearance_editor.set_target_size(QSize(self._initial_config.window_width, self._initial_config.window_height))
        self._custom_body.addWidget(self.appearance_editor, 3)
        preview_column = QVBoxLayout()
        preview_row = QHBoxLayout()
        preview_row.setSpacing(10)
        self.main_preview = AppearancePreview('main')
        self.settings_preview = AppearancePreview('settings')
        self.main_preview.set_target_size(QSize(self._initial_config.window_width, self._initial_config.window_height))
        self.settings_preview.set_target_size(self.size())
        for label, preview in (('主悬浮窗预览', self.main_preview), ('设置窗口预览', self.settings_preview)):
            column = QVBoxLayout()
            column.addWidget(QLabel(label))
            column.addWidget(preview, 1)
            preview_row.addLayout(column, 1)
        preview_column.addLayout(preview_row, 1)
        hint = QLabel('默认统一。关闭统一后可切换窗口分别调整。\n预览不会写入配置，点击“保存并应用”后生效。')
        hint.setWordWrap(True)
        preview_column.addWidget(hint)
        self._custom_body.addLayout(preview_column, 2)
        layout.addLayout(self._custom_body, 1)
        scroll.setWidget(page)
        page.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        self.tabs.addTab(scroll, '自定义外观')
        self.appearance_editor.changed.connect(self._on_appearance_changed)
        self.custom_target.currentIndexChanged.connect(self._on_custom_target_changed)
        self.chk_custom_shared.toggled.connect(self._on_custom_shared_changed)

    def _build_system_tab(self) -> None:
        tab_system = QWidget()
        form_system = QFormLayout(tab_system)
        form_system.setContentsMargins(10, 12, 10, 12)
        form_system.setSpacing(12)
        form_system.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.language_combo = ThemeComboBox()
        for code, label in LANGUAGES:
            self.language_combo.addItem(label, code)
        self.language_combo.currentIndexChanged.connect(self._apply_dialog_language)
        form_system.addRow("界面语言：", self.language_combo)

        self.chk_auto_start = ThemeCheckBox("开机自动启动 SplitPaste（随 Windows 登录启动）")
        form_system.addRow("开机自启：", self.chk_auto_start)
        auto_start_hint = QLabel("写入当前用户启动项，一般无需管理员权限；若被安全软件拦截可放行。")
        auto_start_hint.setWordWrap(True)
        form_system.addRow("", auto_start_hint)

        self.close_action_combo = ThemeComboBox()
        self.close_action_combo.addItem("最小化隐藏到托盘（关闭任务栏图标，不退出）", "minimize")
        self.close_action_combo.addItem("直接退出程序", "exit")
        form_system.addRow("退出行为：", self.close_action_combo)

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(50, 100)
        self.opacity_slider.setSingleStep(5)
        self.opacity_label = QLabel("100%")
        self.opacity_label.setFixedWidth(40)
        self.opacity_slider.valueChanged.connect(self._update_opacity_label)
        opacity_row.addWidget(self.opacity_slider, stretch=1)
        opacity_row.addWidget(self.opacity_label)
        form_system.addRow("程序窗口整体透明度：", opacity_row)

        log_row = QHBoxLayout()
        self.log_folder_btn = QPushButton("打开日志目录")
        self.log_folder_btn.setObjectName("SecondaryActionBtn")
        self.log_folder_btn.setToolTip("打开用户目录中的错误日志文件夹（仅记录 error 级别日志）")
        self.log_folder_btn.clicked.connect(self._open_log_folder)
        log_row.addWidget(self.log_folder_btn)
        self.data_folder_btn = QPushButton("打开数据目录")
        self.data_folder_btn.setObjectName("SecondaryActionBtn")
        self.data_folder_btn.setToolTip("打开配置、历史与自定义主题所在目录")
        self.data_folder_btn.clicked.connect(self._open_data_folder)
        log_row.addWidget(self.data_folder_btn)
        log_row.addStretch()
        form_system.addRow("日志与数据：", log_row)
        log_hint = QLabel("注：程序仅记录 error 级别错误日志，常规操作不落盘。")
        log_hint.setWordWrap(True)
        form_system.addRow("", log_hint)

        self.version_label = QLabel(f"V{__version__}")
        form_system.addRow("当前版本：", self.version_label)

        self.tabs.addTab(self._wrap_tab_scroll(tab_system), "系统设置")

    def _apply_dialog_language(self) -> None:
        if not hasattr(self, "language_combo"):
            return
        lang = str(self.language_combo.currentData() or "zh_CN")
        self.setWindowTitle(tr("settings_title", lang))
        tab_keys = ("tab_appearance", "tab_split", "tab_paste", "tab_custom", "tab_system")
        for idx, key in enumerate(tab_keys):
            if idx < self.tabs.count():
                self.tabs.setTabText(idx, tr(key, lang))
        self.reset_defaults_btn.setText(tr("btn_reset_defaults", lang))
        self.cancel_btn.setText(tr("btn_cancel", lang))
        self.save_btn.setText(tr("btn_save", lang))
        if hasattr(self, "clear_pinned_btn"):
            self.clear_pinned_btn.setText(tr("clear_all_pinned_btn", lang))

    def _refresh_pinned_ui(self) -> None:
        if not hasattr(self, "pinned_status_label"):
            return
        if self._pinned_count > 0:
            self.pinned_status_label.setText(
                f"当前已置顶 {self._pinned_count} 条；独立明文保存在本机，主窗口「清空」不会删除。"
            )
            self.clear_pinned_btn.setEnabled(True)
        else:
            self.pinned_status_label.setText("当前无置顶记录（置顶项独立保存，不受清空普通历史影响）。")
            self.clear_pinned_btn.setEnabled(False)

    def _on_clear_pinned_clicked(self) -> None:
        if self._pinned_count <= 0:
            return
        if not self._confirm_dialog(
            "全部删除置顶",
            f"确定删除全部 {self._pinned_count} 条已置顶记录吗？\n删除后无法撤销，且会同步清除本机置顶文件。",
            yes_text="确认删除",
            no_text="取消",
        ):
            return
        if callable(self._on_clear_pinned):
            if self._on_clear_pinned() is False:
                return
        self._pinned_count = 0
        self._refresh_pinned_ui()

    def _open_data_folder(self) -> None:
        folder = get_app_data_dir()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                return
        except OSError:
            pass
        self._info_dialog("无法打开数据目录", str(folder), warning=True)

    def _store_editor(self):
        if not hasattr(self, 'appearance_editor'):
            return
        value = self.appearance_editor.appearance()
        if self._editing_target == 'main':
            self._main_appearance = value
        else:
            self._settings_appearance = value

    def _on_appearance_changed(self, value):
        if self._custom_loading:
            return
        self._store_editor()
        self._preview_timer.start()

    def _sync_editor_target_size(self) -> None:
        if not hasattr(self, 'appearance_editor'):
            return
        if self._editing_target == 'settings':
            self.appearance_editor.set_target_size(self.size())
        else:
            self.appearance_editor.set_target_size(
                QSize(self._initial_config.window_width, self._initial_config.window_height)
            )

    def _on_custom_target_changed(self):
        if self._custom_loading:
            return
        self._store_editor()
        self._editing_target = self.custom_target.currentData()
        value = self._main_appearance if self._editing_target == 'main' else self._settings_appearance
        self._sync_editor_target_size()
        self.appearance_editor.set_appearance(value)
        self._refresh_custom_previews()

    def _on_custom_shared_changed(self, checked):
        if self._custom_loading:
            return
        self._store_editor()
        if not checked and not self._independent_initialized:
            self._settings_appearance = replace(self._main_appearance)
            self._independent_initialized = True
        self.custom_target.setEnabled(not checked)
        self._custom_loading = True
        if checked:
            self.custom_target.setCurrentIndex(0)
        self._editing_target = self.custom_target.currentData()
        value = self._main_appearance if self._editing_target == 'main' else self._settings_appearance
        self._sync_editor_target_size()
        self.appearance_editor.set_appearance(value)
        self._custom_loading = False
        self._refresh_custom_previews()

    def _find_saved_preset(self, preset_id: str) -> CustomThemePreset | None:
        for preset in self._saved_presets:
            if preset.preset_id == preset_id:
                return preset
        return None

    def _refresh_custom_presets_ui(self, selected_id: str = '') -> None:
        if not hasattr(self, 'custom_preset_combo'):
            return
        self._syncing_presets = True
        try:
            current = selected_id or str(self.custom_preset_combo.currentData() or '')
            self.custom_preset_combo.clear()
            self.custom_preset_combo.addItem('当前临时自定义', '')
            for preset in self._saved_presets:
                self.custom_preset_combo.addItem(preset.name, preset.preset_id)
            idx = self.custom_preset_combo.findData(current)
            self.custom_preset_combo.setCurrentIndex(max(0, idx))
            has_sel = bool(self.custom_preset_combo.currentData())
            self.btn_update_preset.setEnabled(has_sel)
            self.btn_rename_preset.setEnabled(has_sel)
            self.btn_delete_preset.setEnabled(has_sel)
        finally:
            self._syncing_presets = False

    def _on_custom_preset_selected(self) -> None:
        if self._syncing_presets:
            return
        pid = str(self.custom_preset_combo.currentData() or '')
        has_sel = bool(pid)
        self.btn_update_preset.setEnabled(has_sel)
        self.btn_rename_preset.setEnabled(has_sel)
        self.btn_delete_preset.setEnabled(has_sel)
        preset = self._find_saved_preset(pid)
        if preset is None:
            return
        self._custom_loading = True
        self._main_appearance = Appearance.from_value(preset.main_appearance)
        self._settings_appearance = Appearance.from_value(preset.settings_appearance)
        self._independent_initialized = not preset.custom_shared
        self.chk_custom_shared.setChecked(preset.custom_shared)
        self.custom_target.setEnabled(not preset.custom_shared)
        self.custom_target.setCurrentIndex(0)
        self._editing_target = 'main'
        self._sync_editor_target_size()
        self.appearance_editor.set_appearance(self._main_appearance)
        self._custom_loading = False
        idx = self.theme_combo.findData(preset.theme_key)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self._refresh_custom_previews()

    def _import_preset_images(self, main: Appearance, settings: Appearance) -> tuple[Appearance, Appearance]:
        directory = get_app_data_dir() / 'backgrounds'
        if main.image_path and Path(main.image_path).is_file():
            main = replace(main, image_path=import_background(main.image_path, directory))
        if settings.image_path and Path(settings.image_path).is_file():
            settings = replace(settings, image_path=import_background(settings.image_path, directory))
        return main, settings

    def _save_as_new_preset(self) -> None:
        self._store_editor()
        default_name = f"主题 {chr(65 + len(self._saved_presets))}" if len(self._saved_presets) < 26 else f"主题 {len(self._saved_presets) + 1}"
        name, ok = QInputDialog.getText(self, "另存为新自定义主题", "主题名称：", text=default_name)
        if not ok:
            return
        clean_name = name.strip()[:40]
        if not clean_name:
            return
        try:
            main, settings = self._import_preset_images(self._main_appearance, self._settings_appearance)
        except (OSError, ValueError) as error:
            self._info_dialog('背景图片保存失败', str(error), warning=True)
            return
        self._main_appearance = main
        self._settings_appearance = settings
        preset = CustomThemePreset(
            preset_id=uuid.uuid4().hex[:8],
            name=clean_name,
            custom_shared=self.chk_custom_shared.isChecked(),
            main_appearance=main,
            settings_appearance=settings,
        ).sanitized()
        self._saved_presets.append(preset)
        self._refresh_custom_presets_ui(preset.preset_id)
        self._populate_themes(preset.theme_key, [])
        self._populate_rotation_list(self._rotation_queue_state())
        self._on_theme_preview()

    def _update_current_preset(self) -> None:
        pid = str(self.custom_preset_combo.currentData() or '')
        preset = self._find_saved_preset(pid)
        if preset is None:
            return
        self._store_editor()
        try:
            main, settings = self._import_preset_images(self._main_appearance, self._settings_appearance)
        except (OSError, ValueError) as error:
            self._info_dialog('背景图片保存失败', str(error), warning=True)
            return
        self._main_appearance = main
        self._settings_appearance = settings
        idx = self._saved_presets.index(preset)
        self._saved_presets[idx] = replace(
            preset,
            custom_shared=self.chk_custom_shared.isChecked(),
            main_appearance=main,
            settings_appearance=settings,
        ).sanitized()
        self._refresh_custom_previews()

    def _rename_current_preset(self) -> None:
        pid = str(self.custom_preset_combo.currentData() or '')
        preset = self._find_saved_preset(pid)
        if preset is None:
            return
        name, ok = QInputDialog.getText(self, "重命名自定义主题", "新名称：", text=preset.name)
        if not ok or not name.strip():
            return
        idx = self._saved_presets.index(preset)
        updated = replace(preset, name=name.strip()[:40]).sanitized()
        self._saved_presets[idx] = updated
        selected_theme = str(self.theme_combo.currentData() or 'light')
        self._refresh_custom_presets_ui(updated.preset_id)
        self._populate_themes(selected_theme, [])
        self._populate_rotation_list(self._rotation_queue_state())

    def _delete_current_preset(self) -> None:
        pid = str(self.custom_preset_combo.currentData() or '')
        preset = self._find_saved_preset(pid)
        if preset is None:
            return
        removed_key = preset.theme_key
        self._saved_presets = [p for p in self._saved_presets if p.preset_id != pid]
        selected_theme = str(self.theme_combo.currentData() or 'light')
        if selected_theme == removed_key:
            selected_theme = CUSTOM_THEME
        queue = [k for k in self._rotation_queue_state() if k != removed_key]
        self._refresh_custom_presets_ui('')
        self._populate_themes(selected_theme, [])
        self._populate_rotation_list(queue)
        self._on_theme_preview()

    def _on_rotation_toggled(self) -> None:
        if not hasattr(self, 'chk_rotation'):
            return
        enabled = self.chk_rotation.isChecked()
        is_interval = self.rotation_trigger_combo.currentData() == "interval"
        self.rotation_trigger_combo.setEnabled(enabled)
        self.rotation_interval_spin.setEnabled(enabled and is_interval)
        self.rotation_mode_combo.setEnabled(enabled)
        self.rotation_list.setEnabled(enabled)

    def _populate_rotation_list(self, queue: list[str]) -> None:
        if not hasattr(self, 'rotation_list'):
            return
        available: dict[str, str] = {key: label for key, (label, _) in THEMES.items()}
        for preset in self._saved_presets:
            available[preset.theme_key] = f"自定义 · {preset.name}"
        self.rotation_list.clear()
        added: set[str] = set()
        for key in queue:
            if key in available and key not in added:
                item = QListWidgetItem(available[key], self.rotation_list)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setCheckState(Qt.CheckState.Checked)
                added.add(key)
        for key, label in available.items():
            if key not in added:
                item = QListWidgetItem(label, self.rotation_list)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setCheckState(Qt.CheckState.Unchecked)

    def _rotation_queue_state(self) -> list[str]:
        if not hasattr(self, 'rotation_list'):
            return []
        result: list[str] = []
        for i in range(self.rotation_list.count()):
            item = self.rotation_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                result.append(str(item.data(Qt.ItemDataRole.UserRole)))
        return result

    def _move_rotation_item(self, delta: int) -> None:
        row = self.rotation_list.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.rotation_list.count():
            return
        item = self.rotation_list.takeItem(row)
        self.rotation_list.insertItem(target, item)
        self.rotation_list.setCurrentRow(target)

    def _select_image_themes_for_rotation(self) -> None:
        for i in range(self.rotation_list.count()):
            item = self.rotation_list.item(i)
            key = str(item.data(Qt.ItemDataRole.UserRole))
            checked = builtin_appearance(key) is not None or key.startswith(CUSTOM_PRESET_PREFIX)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def _clear_rotation_selection(self) -> None:
        for i in range(self.rotation_list.count()):
            self.rotation_list.item(i).setCheckState(Qt.CheckState.Unchecked)

    def _refresh_custom_previews(self):
        if not hasattr(self, 'main_preview'):
            return
        self.main_preview.set_appearance(self._main_appearance)
        value = self._main_appearance if self.chk_custom_shared.isChecked() else self._settings_appearance
        self.settings_preview.set_appearance(value)
        self._on_theme_preview()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._paint_appearance is not None:
            painter = QPainter(self)
            self._background_renderer.paint(painter, QRectF(self.rect()), self._paint_appearance)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'settings_preview'):
            self.settings_preview.set_target_size(self.size())
        self._sync_editor_target_size()
        if hasattr(self, '_custom_body'):
            direction = (
                QBoxLayout.Direction.LeftToRight
                if self.width() >= 700
                else QBoxLayout.Direction.TopToBottom
            )
            if self._custom_body.direction() != direction:
                self._custom_body.setDirection(direction)

    def _apply_split_preset(self, index: int) -> None:
        key = self.split_preset_combo.itemData(index)
        if not key:
            return
        self.chk_comma.setChecked(key == "comma")
        self.chk_semicolon.setChecked(False)
        self.chk_space.setChecked(False)
        self.chk_tab.setChecked(key == "tab")
        self.chk_newline.setChecked(key != "comma")
        self.chk_key_value.setChecked(key == "key_value")
        for i in range(self.delimiter_list.count()):
            self.delimiter_list.item(i).setCheckState(Qt.CheckState.Unchecked)
        self.split_preset_combo.setCurrentIndex(0)

    def _load_values(self, cfg: AppConfig) -> None:
        lang_idx = self.language_combo.findData(cfg.language)
        self.language_combo.setCurrentIndex(max(0, lang_idx))
        self.chk_auto_start.setChecked(cfg.auto_start)
        self._apply_dialog_language()

        theme_idx = self.theme_combo.findData(cfg.theme)
        self.theme_combo.setCurrentIndex(max(0, theme_idx))

        self.opacity_slider.setValue(int(round(cfg.opacity * 100)))
        self.chk_always_on_top.setChecked(cfg.always_on_top)
        self.chk_remember_pos.setChecked(cfg.remember_position)
        self.chk_edge_click.setChecked(cfg.edge_click_to_open)
        close_idx = self.close_action_combo.findData(cfg.close_action)
        self.close_action_combo.setCurrentIndex(max(0, close_idx))

        self.chk_comma.setChecked(cfg.split_comma)
        self.chk_semicolon.setChecked(cfg.split_semicolon)
        self.chk_space.setChecked(cfg.split_space)
        self.chk_tab.setChecked(cfg.split_tab)
        self.chk_import.setChecked(cfg.import_system_history)
        self.chk_newline.setChecked(cfg.split_newline)
        self.chk_key_value.setChecked(cfg.split_key_value)
        self.split_preset_combo.setCurrentIndex(0)
        self.custom_delim_edit.clear()
        self.chk_literal.setChecked(True)
        self.delimiter_list.clear()
        for token, enabled in cfg.delimiter_states().items():
            self._append_delimiter(token, enabled)
        self.text_limit_spin.setValue(cfg.text_limit)
        self.chk_strip.setChecked(cfg.strip_items)
        self.chk_ignore_empty.setChecked(cfg.ignore_empty)
        self.chk_auto_listen.setChecked(cfg.auto_listen)
        self._syncing_ocr = True
        try:
            engine = cfg.ocr_engine if cfg.ocr_engine in ("off", "rapidocr", "windows") else "off"
            if engine == "rapidocr" and not trust_available():
                engine = "windows"
            engine_idx = self.ocr_engine_combo.findData(engine)
            self.ocr_engine_combo.setCurrentIndex(max(0, engine_idx))
            self._last_ocr_engine = engine
        finally:
            self._syncing_ocr = False
        self.chk_auto_ocr.setChecked(cfg.ocr_clipboard_image)
        self.chk_excel_preview.setChecked(cfg.excel_preview)
        self._refresh_ocr_pack_ui()
        self.max_history_spin.setValue(cfg.max_history)
        self.chk_persist_history.setChecked(cfg.persist_history)

        post_idx = self.post_key_combo.findData(cfg.post_key)
        self.post_key_combo.setCurrentIndex(max(0, post_idx))
        self.click_delay_spin.setValue(cfg.click_delay_ms)
        self.paste_delay_spin.setValue(cfg.paste_delay_ms)

        self.chk_enable_hotkeys.setChecked(cfg.enable_hotkeys)
        self.hotkey_next_edit.setText(cfg.hotkey_paste_next)
        self.hotkey_split_edit.setText(cfg.hotkey_split_clip)
        self._on_toggle_hotkeys_enabled(cfg.enable_hotkeys)
        self._custom_loading = True
        self._main_appearance = Appearance.from_value(cfg.main_appearance)
        self._settings_appearance = Appearance.from_value(cfg.settings_appearance)
        self._saved_presets = [CustomThemePreset.from_value(item) for item in cfg.saved_custom_themes]
        self._independent_initialized = cfg.custom_independent_initialized or not cfg.custom_shared
        self.chk_custom_shared.setChecked(cfg.custom_shared)
        self.custom_target.setEnabled(not cfg.custom_shared)
        self.custom_target.setCurrentIndex(0)
        self._editing_target = 'main'
        self._sync_editor_target_size()
        active_pid = cfg.theme[len(CUSTOM_PRESET_PREFIX):] if cfg.theme.startswith(CUSTOM_PRESET_PREFIX) else ''
        if active_preset := self._find_saved_preset(active_pid):
            self._main_appearance = Appearance.from_value(active_preset.main_appearance)
            self._settings_appearance = Appearance.from_value(active_preset.settings_appearance)
            self.chk_custom_shared.setChecked(active_preset.custom_shared)
            self.custom_target.setEnabled(not active_preset.custom_shared)
        self._refresh_custom_presets_ui(active_pid)
        self._populate_themes(cfg.theme, [])
        self.chk_rotation.setChecked(cfg.rotation_enabled)
        trig_idx = self.rotation_trigger_combo.findData(cfg.rotation_trigger)
        self.rotation_trigger_combo.setCurrentIndex(max(0, trig_idx))
        self.rotation_interval_spin.setValue(cfg.rotation_interval_minutes)
        mode_idx = self.rotation_mode_combo.findData(cfg.rotation_mode)
        self.rotation_mode_combo.setCurrentIndex(max(0, mode_idx))
        self._populate_rotation_list(cfg.rotation_queue)
        self._on_rotation_toggled()
        self.appearance_editor.set_appearance(self._main_appearance)
        self._custom_loading = False
        self._refresh_custom_previews()

    def _update_opacity_label(self, value: int) -> None:
        self.opacity_label.setText(f"{value}%")

    def _append_delimiter(self, token: str, enabled: bool) -> None:
        item = QListWidgetItem(token.replace(" ", "␣"), self.delimiter_list)
        item.setData(Qt.UserRole, token)
        item.setCheckState(Qt.Checked if enabled else Qt.Unchecked)

    def _delimiter_states(self) -> dict[str, bool]:
        items = (self.delimiter_list.item(i) for i in range(self.delimiter_list.count()))
        return {item.data(Qt.UserRole): item.checkState() == Qt.Checked for item in items}

    def _add_delimiters(self) -> None:
        value = self.custom_delim_edit.text()
        if not value:
            return
        current = self._delimiter_states()
        for token in ([value] if self.chk_literal.isChecked() else dict.fromkeys(value)):
            if token not in current:
                self._append_delimiter(token, True)
        self.custom_delim_edit.clear()
        self.delimiter_list.setCurrentRow(self.delimiter_list.count() - 1)

    def _remove_delimiter(self) -> None:
        row = self.delimiter_list.currentRow()
        if row >= 0:
            self.delimiter_list.takeItem(row)

    def _open_theme_folder(self) -> None:
        folder = get_app_data_dir() / "themes"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                return
        except OSError:
            pass
        self._info_dialog("无法打开主题文件夹", str(folder), warning=True)

    def _show_theme_import(self) -> None:
        dialog = QDialog(self)
        dialog.setObjectName("ThemeImportDialog")
        dialog.setWindowTitle("导入主题 · 开发指南")
        dialog.resize(590, 520)
        layout = QVBoxLayout(dialog)
        guide = QTextBrowser()
        root = Path(__file__).resolve().parents[1]
        try:
            section = (root / "docs" / "custom-themes.md").read_text(encoding="utf-8")
            guide.setMarkdown(section)
        except (OSError, UnicodeError):
            guide.setPlainText("请参考项目的 docs/custom-themes.md。")
        layout.addWidget(guide)
        actions = QHBoxLayout()
        example = QPushButton("另存示例…")
        example.setObjectName("SecondaryActionBtn")
        example.clicked.connect(lambda: self._save_example(root / "assets" / "jade-coast.json"))
        actions.addWidget(example)
        actions.addStretch()
        choose = QPushButton("选择 JSON 文件…")
        choose.setObjectName("PrimaryActionBtn")
        choose.clicked.connect(dialog.accept)
        actions.addWidget(choose)
        layout.addLayout(actions)
        if dialog.exec() == QDialog.Accepted:
            self._import_theme()
        dialog.deleteLater()

    def _save_example(self, source: Path) -> None:
        filename, _ = QFileDialog.getSaveFileName(self, "另存示例", source.name, "JSON (*.json)")
        if filename:
            try:
                Path(filename).write_bytes(source.read_bytes())
            except OSError as exc:
                self._info_dialog("保存失败", str(exc), warning=True)

    def _populate_themes(self, selected: str, errors: list[str]) -> None:
        self.theme_combo.blockSignals(True)
        self.theme_combo.clear()
        for key, (label, _) in THEMES.items():
            self.theme_combo.addItem(label, key)
        self.theme_combo.addItem("自定义", CUSTOM_THEME)
        preset_keys = set()
        for preset in getattr(self, "_saved_presets", []):
            self.theme_combo.addItem(f"自定义 · {preset.name}", preset.theme_key)
            preset_keys.add(preset.theme_key)
        if selected not in THEMES and selected != CUSTOM_THEME and selected not in preset_keys:
            errors.insert(0, "原主题不可用，已回退到白色主题")
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(selected)))
        self.theme_combo.blockSignals(False)
        self.theme_notice.setText(errors[0] if errors else "")
        self.theme_notice.setToolTip("\n".join(errors))
        self.theme_notice.setVisible(bool(errors))

    def _import_theme(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "导入主题", "", "主题文件 (*.json)")
        if not filename:
            return
        try:
            key = import_theme(Path(filename))
        except (ValueError, OSError) as exc:
            self._info_dialog("主题导入失败", str(exc), warning=True)
            return
        self._populate_themes(key, [])
        self._on_theme_preview()

    def _on_theme_activated(self, index: int) -> None:
        theme = str(self.theme_combo.itemData(index) or "")
        if theme == CUSTOM_THEME:
            self.tabs.setCurrentIndex(3)
        elif theme.startswith(CUSTOM_PRESET_PREFIX):
            pid = theme[len(CUSTOM_PRESET_PREFIX):]
            if hasattr(self, "custom_preset_combo"):
                preset_idx = self.custom_preset_combo.findData(pid)
                if preset_idx >= 0:
                    self.custom_preset_combo.setCurrentIndex(preset_idx)
            self.tabs.setCurrentIndex(3)

    def _on_theme_preview(self) -> None:
        theme = str(self.theme_combo.currentData() or "light")
        preset = builtin_appearance(theme)
        saved = self._find_saved_preset(theme[len(CUSTOM_PRESET_PREFIX):]) if theme.startswith(CUSTOM_PRESET_PREFIX) and hasattr(self, '_saved_presets') else None
        is_custom = theme == CUSTOM_THEME or saved is not None
        if saved is not None:
            shared = saved.custom_shared
            appearance = saved.main_appearance if shared else saved.settings_appearance
        elif preset is not None:
            appearance = preset
        else:
            appearance = (
                self._main_appearance
                if not hasattr(self, 'chk_custom_shared') or self.chk_custom_shared.isChecked()
                else self._settings_appearance
            )
        self._paint_appearance = appearance if (is_custom or preset is not None) else None
        if hasattr(self, 'enable_custom_btn'):
            self.enable_custom_btn.setEnabled(not is_custom)
            self.enable_custom_btn.setText('已启用自定义' if is_custom else '启用自定义')
        colors = palette(theme, appearance)
        self._theme_colors = colors
        self.tick = glyph("check", colors["on"])
        self.down = glyph("down", colors["muted"])
        self.up = glyph("up", colors["muted"])
        self.setStyleSheet(get_stylesheet(theme, appearance))
        self.update()

    def _shortcut_row(self, editor: ShortcutEdit) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(editor, 1)
        button = QPushButton("录制")
        button.setObjectName("SecondaryActionBtn")
        button.setAutoDefault(False)
        button.setToolTip("按下组合键完成，Esc 取消")
        button.clicked.connect(editor.begin_recording)
        editor.recording_changed.connect(lambda active: button.setText("请按键…" if active else "录制"))
        button.setEnabled(self.chk_enable_hotkeys.isChecked())
        self._shortcut_buttons.append(button)
        row.addWidget(button)
        return row

    def _on_toggle_hotkeys_enabled(self, enabled: bool) -> None:
        self.hotkey_next_edit.setEnabled(enabled)
        self.hotkey_split_edit.setEnabled(enabled)
        for button in self._shortcut_buttons:
            button.setEnabled(enabled)

    def sync_auto_start(self, registration: str | None) -> None:
        if registration is None:
            self.chk_auto_start.setToolTip("无法查询 Windows 启动项，当前显示保存设置")
            return
        self._auto_start_initial = bool(registration)
        self.chk_auto_start.setChecked(self._auto_start_initial)
        if registration and registration.casefold() != auto_start_command().casefold():
            self.chk_auto_start.setToolTip("已登记另一版本；若要替换，先取消保存，再重新勾选保存")
        else:
            self.chk_auto_start.setToolTip("根据 Windows 当前登记状态显示")

    def _open_log_folder(self) -> None:
        folder = get_log_dir()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                return
        except OSError as exc:
            get_logger(__name__).error("Failed to open log folder %s: %s", folder, exc)
        self._info_dialog("无法打开日志目录", str(folder), warning=True)

    # --- OCR resource pack management ---

    def _current_ocr_engine(self) -> str:
        return str(self.ocr_engine_combo.currentData() or "off")

    def _set_ocr_engine_value(self, engine: str) -> None:
        self._syncing_ocr = True
        try:
            idx = self.ocr_engine_combo.findData(engine)
            self.ocr_engine_combo.setCurrentIndex(max(0, idx))
            self._last_ocr_engine = engine
        finally:
            self._syncing_ocr = False
        self.chk_auto_ocr.setEnabled(engine != "off")

    def _refresh_ocr_pack_ui(self, status_override: str | None = None) -> None:
        trusted = trust_available()
        installed = trusted and is_rapidocr_installed()
        busy = self._ocr_worker is not None and self._ocr_worker.isRunning()
        if status_override is not None:
            self.ocr_pack_status.setText(status_override)
        elif not trusted:
            self.ocr_pack_status.setText(TRUST_UNAVAILABLE)
        elif installed:
            self.ocr_pack_status.setText("已安装资源包；运行前会再次验证")
        else:
            self.ocr_pack_status.setText("未下载（下载约 70 MiB，解压后约 91 MiB）")
        self.ocr_download_btn.setText("取消下载" if busy else ("重新下载" if installed else "下载资源包"))
        self.ocr_engine_combo.model().item(self.ocr_engine_combo.findData("rapidocr")).setEnabled(trusted)
        self.ocr_download_btn.setEnabled(busy or trust_available(".7z"))
        self.ocr_import_btn.setEnabled(trusted and not busy)
        self.ocr_remove_btn.setEnabled(get_rapidocr_dir().is_dir() and not busy)
        self.chk_auto_ocr.setEnabled(self._current_ocr_engine() != "off")
        self.ocr_progress_bar.setVisible(busy)

    def _on_ocr_engine_changed(self) -> None:
        if self._syncing_ocr:
            return
        selected = self._current_ocr_engine()
        if selected == "rapidocr" and not trust_available():
            self._set_ocr_engine_value(self._last_ocr_engine if self._last_ocr_engine != "rapidocr" else "windows")
        elif selected == "rapidocr" and not is_rapidocr_installed():
            self._prompt_download_before_enable()
        else:
            self._last_ocr_engine = selected
        self._refresh_ocr_pack_ui()

    def _confirm_dialog(
        self,
        title: str,
        text: str,
        *,
        yes_text: str = "是",
        no_text: str = "否",
    ) -> bool:
        box = QMessageBox(self)
        box.setObjectName("SettingsDialog")
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Question)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text)
        yes_btn = box.addButton(yes_text, QMessageBox.ButtonRole.YesRole)
        no_btn = box.addButton(no_text, QMessageBox.ButtonRole.NoRole)
        yes_btn.setObjectName("PrimaryActionBtn")
        no_btn.setObjectName("SecondaryActionBtn")
        yes_btn.setMinimumWidth(80)
        no_btn.setMinimumWidth(80)
        box.setDefaultButton(yes_btn)
        box.setEscapeButton(no_btn)
        box.exec()
        return box.clickedButton() == yes_btn

    def _info_dialog(self, title: str, text: str, *, warning: bool = False) -> None:
        box = QMessageBox(self)
        box.setObjectName("SettingsDialog")
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Warning if warning else QMessageBox.Icon.Information)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text)
        ok_btn = box.addButton("确定", QMessageBox.ButtonRole.AcceptRole)
        ok_btn.setObjectName("PrimaryActionBtn")
        ok_btn.setMinimumWidth(80)
        box.setDefaultButton(ok_btn)
        box.exec()

    def _prompt_download_before_enable(self) -> None:
        confirmed = self._confirm_dialog(
            "需要先下载识别资源包",
            "开启高精度图片识别前，需要先下载识别资源包到用户目录（下载约 70 MiB，解压后约 91 MiB，安装时另需临时空间）。\n\n是否立即开始下载？",
            yes_text="是",
            no_text="否",
        )
        fallback = self._last_ocr_engine if self._last_ocr_engine != "rapidocr" else "off"
        self._set_ocr_engine_value(fallback)
        if confirmed:
            self._ocr_auto_enable_after_download = True
            self._start_ocr_download()

    def _on_ocr_download_clicked(self) -> None:
        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            self._ocr_worker.cancel()
            self.ocr_download_btn.setEnabled(False)
            self._refresh_ocr_pack_ui("正在取消下载…")
            return
        self._start_ocr_download()

    def _start_ocr_download(self, archive_path: Path | None = None) -> None:
        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            return
        shutdown_ocr_engines()
        worker = OcrPackDownloadWorker(archive_path=archive_path, parent=self)
        worker.progress.connect(self._on_ocr_pack_progress)
        worker.finished_pack.connect(self._record_ocr_pack_result)
        worker.finished.connect(self._on_ocr_worker_stopped)
        worker.finished.connect(worker.deleteLater)
        self._ocr_worker_result = None
        self._ocr_worker = worker
        self.ocr_progress_bar.setRange(0, 0)
        self.ocr_download_btn.setEnabled(True)
        self._refresh_ocr_pack_ui("正在准备下载资源包…" if archive_path is None else "正在解压本地资源包…")
        worker.start()

    def _on_ocr_pack_progress(self, done: int, total: int, message: str) -> None:
        if total > 0:
            self.ocr_progress_bar.setRange(0, 1000)
            self.ocr_progress_bar.setValue(min(1000, int(done * 1000 / total)))
        else:
            self.ocr_progress_bar.setRange(0, 0)
        self.ocr_pack_status.setText(message)

    def _record_ocr_pack_result(self, success: bool, message: str) -> None:
        self._ocr_worker_result = (success, message)

    def _on_ocr_worker_stopped(self) -> None:
        success, message = self._ocr_worker_result or (False, "资源包操作未完成")
        self._ocr_worker = None
        if self._close_when_ocr_done:
            super().reject()
            return
        self.ocr_download_btn.setEnabled(True)
        auto_enable = self._ocr_auto_enable_after_download
        self._ocr_auto_enable_after_download = False

        if success:
            if auto_enable:
                self._set_ocr_engine_value("rapidocr")
            self._refresh_ocr_pack_ui()
            self._info_dialog("资源包就绪", message)
            return

        self._refresh_ocr_pack_ui()
        if "已取消" not in message:
            self._show_ocr_download_failed(message)

    def _show_ocr_download_failed(self, reason: str) -> None:
        mirror_url = RAPIDOCR_DOWNLOAD_MIRRORS[0][1]
        dialog = QDialog(self)
        dialog.setObjectName("SettingsDialog")
        dialog.setWindowTitle("图片识别资源包下载失败")
        dialog.resize(520, 340)

        layout = QVBoxLayout(dialog)
        layout.setSpacing(10)

        intro = QLabel("自动下载未完成。可以手动下载官方资源包再导入；没有网络时，把官方固定版 7zr.exe 放在资源包同目录，无需单独运行。")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setPlainText(
            f"失败原因：\n{reason}\n\n"
            f"国内镜像下载地址：\n{mirror_url}\n\n"
            f"GitHub 官方资源包地址：\n{RAPIDOCR_PACK_URL}\n\n"
            f"官方固定版解压组件：\n{SEVEN_ZIP_EXTRACTOR_URL}"
        )
        layout.addWidget(detail, stretch=1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        copy_btn = QPushButton("复制国内地址")
        copy_btn.setObjectName("SecondaryActionBtn")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(mirror_url))
        actions.addWidget(copy_btn)

        open_btn = QPushButton("浏览器下载")
        open_btn.setObjectName("SecondaryActionBtn")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(mirror_url)))
        actions.addWidget(open_btn)

        actions.addStretch()

        upload_btn = QPushButton("手动选择文件导入…")
        upload_btn.setObjectName("PrimaryActionBtn")
        upload_btn.clicked.connect(dialog.accept)
        actions.addWidget(upload_btn)

        close_btn = QPushButton("关闭")
        close_btn.setObjectName("SecondaryActionBtn")
        close_btn.clicked.connect(dialog.reject)
        actions.addWidget(close_btn)
        layout.addLayout(actions)

        chosen_import = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if chosen_import:
            self._import_ocr_pack()

    def _import_ocr_pack(self) -> None:
        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            return
        patterns = " ".join(f"*{ext}" for ext in (".7z", ".zip") if trust_available(ext))
        if not patterns:
            self._info_dialog("暂不能导入", TRUST_UNAVAILABLE, warning=True)
            return
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "选择 RapidOCR-json 资源包",
            "",
            f"已支持的资源包 ({patterns})",
        )
        if not filename:
            return
        self._ocr_auto_enable_after_download = True
        self._start_ocr_download(archive_path=Path(filename))

    def _open_ocr_folder(self) -> None:
        folder = get_ocr_dir()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                return
        except OSError:
            pass
        self._info_dialog("无法打开资源包目录", str(folder), warning=True)

    def _remove_ocr_pack(self) -> None:
        if not get_rapidocr_dir().is_dir():
            return
        if not self._confirm_dialog(
            "删除识别资源包",
            "确定删除用户目录中的高精度图片识别资源包吗？删除后可随时重新下载。",
            yes_text="是",
            no_text="否",
        ):
            return
        shutdown_ocr_engines()
        try:
            remove_rapidocr_pack()
        except OSError as exc:
            self._info_dialog("删除失败", str(exc), warning=True)
            return
        if self._current_ocr_engine() == "rapidocr":
            self._set_ocr_engine_value("windows")
        self._refresh_ocr_pack_ui()

    def reject(self) -> None:
        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            self._close_when_ocr_done = True
            self._ocr_worker.cancel()
            self._refresh_ocr_pack_ui("正在取消，完成后关闭…")
            return
        super().reject()

    def _reset_defaults(self) -> None:
        defaults = AppConfig()
        self._load_values(defaults)
        self._on_theme_preview()

    def _on_save(self) -> None:
        hk_next = self.hotkey_next_edit.text().strip()
        hk_split = self.hotkey_split_edit.text().strip()

        if self.chk_enable_hotkeys.isChecked():
            if parse_hotkey(hk_next) is None:
                self._info_dialog("快捷键格式无效", f"顺序粘贴热键格式无效：{hk_next}\n示例：Ctrl+Alt+V", warning=True)
                self.tabs.setCurrentIndex(2)
                return
            if parse_hotkey(hk_split) is None:
                self._info_dialog("快捷键格式无效", f"读取并显示热键格式无效：{hk_split}\n示例：Ctrl+Alt+S", warning=True)
                self.tabs.setCurrentIndex(2)
                return
            if parse_hotkey(hk_next) == parse_hotkey(hk_split):
                self._info_dialog("快捷键冲突", "两个全局快捷键不能相同，请修改其中一个。", warning=True)
                self.tabs.setCurrentIndex(2)
                return

        if self._current_ocr_engine() == "rapidocr" and not is_rapidocr_installed():
            self._info_dialog(
                "未下载识别资源包",
                "已选择高精度识别，但尚未下载资源包到用户目录。\n请先下载或手动导入资源包，或切换为系统自带识别 / 关闭。",
                warning=True,
            )
            self.tabs.setCurrentIndex(1)
            return

        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            self._info_dialog("正在下载资源包", "请等待资源包下载完成或先取消下载后再保存。")
            self.tabs.setCurrentIndex(1)
            return

        self._store_editor()
        main = self._main_appearance
        settings = self._settings_appearance
        try:
            main, settings = self._import_preset_images(self._main_appearance, self._settings_appearance)
            saved_presets = []
            for p in self._saved_presets:
                p_main, p_settings = self._import_preset_images(p.main_appearance, p.settings_appearance)
                saved_presets.append(replace(p, main_appearance=p_main, settings_appearance=p_settings).sanitized())
        except (OSError, ValueError) as error:
            self._info_dialog('背景图片保存失败', str(error), warning=True)
            return

        auto_start = self.chk_auto_start.isChecked()
        if auto_start != self._auto_start_initial:
            if not set_auto_start(auto_start):
                self._info_dialog(
                    "开机自启设置未生效",
                    "无法写入当前用户的 Windows 启动项，可能被系统策略或安全软件拦截。",
                    warning=True,
                )
                auto_start = self._auto_start_initial

        self._add_delimiters()
        self._result_config = AppConfig(
            language=str(self.language_combo.currentData() or "zh_CN"),
            auto_start=auto_start,
            theme=str(self.theme_combo.currentData() or "light"),
            custom_shared=self.chk_custom_shared.isChecked(),
            custom_independent_initialized=self._independent_initialized,
            main_appearance=main,
            settings_appearance=settings,
            saved_custom_themes=saved_presets,
            rotation_enabled=self.chk_rotation.isChecked(),
            rotation_queue=self._rotation_queue_state(),
            rotation_trigger=str(self.rotation_trigger_combo.currentData() or "window_open"),
            rotation_mode=str(self.rotation_mode_combo.currentData() or "sequential"),
            rotation_interval_minutes=self.rotation_interval_spin.value(),
            rotation_index=self._initial_config.rotation_index,
            opacity=self.opacity_slider.value() / 100.0,
            always_on_top=self.chk_always_on_top.isChecked(),
            remember_position=self.chk_remember_pos.isChecked(),
            edge_click_to_open=self.chk_edge_click.isChecked(),
            close_action=str(self.close_action_combo.currentData() or "minimize"),
            window_x=self._initial_config.window_x,
            window_y=self._initial_config.window_y,
            window_width=self._initial_config.window_width,
            window_height=self._initial_config.window_height,
            split_comma=self.chk_comma.isChecked(),
            split_semicolon=self.chk_semicolon.isChecked(),
            split_space=self.chk_space.isChecked(),
            split_tab=self.chk_tab.isChecked(),
            import_system_history=self.chk_import.isChecked(),
            split_newline=self.chk_newline.isChecked(),
            split_key_value=self.chk_key_value.isChecked(),
            custom_delimiters=self._delimiter_states(),
            text_limit=self.text_limit_spin.value(),
            strip_items=self.chk_strip.isChecked(),
            ignore_empty=self.chk_ignore_empty.isChecked(),
            auto_listen=self.chk_auto_listen.isChecked(),
            ocr_engine=self._current_ocr_engine(),
            ocr_clipboard_image=self.chk_auto_ocr.isChecked() and self._current_ocr_engine() != "off",
            max_history=self.max_history_spin.value(),
            persist_history=self.chk_persist_history.isChecked(),
            post_key=str(self.post_key_combo.currentData() or "tab"),
            click_delay_ms=self.click_delay_spin.value(),
            paste_delay_ms=self.paste_delay_spin.value(),
            excel_preview=self.chk_excel_preview.isChecked(),
            enable_hotkeys=self.chk_enable_hotkeys.isChecked(),
            hotkey_paste_next=hk_next or "Ctrl+Alt+V",
            hotkey_split_clip=hk_split or "Ctrl+Alt+S",
        ).sanitized()
        self.accept()

    def result_config(self) -> AppConfig:
        """Return the saved AppConfig after exec() == Accepted."""
        return self._result_config
