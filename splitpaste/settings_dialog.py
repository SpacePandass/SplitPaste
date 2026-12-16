"""Settings dialog UI for SplitPaste."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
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
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from splitpaste.config import AppConfig
from splitpaste.appearance import Appearance
from splitpaste.appearance_editor import AppearanceEditor, AppearancePreview
from splitpaste.background import BackgroundRenderer, import_background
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
from splitpaste.win_input import parse_hotkey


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

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._initial_config = replace(config)
        self._result_config = replace(config)
        self._main_appearance = Appearance.from_value(config.main_appearance)
        self._settings_appearance = Appearance.from_value(config.settings_appearance)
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
        self.setMinimumWidth(520)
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

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(50, 100)
        self.opacity_slider.setSingleStep(5)
        self.opacity_label = QLabel("100%")
        self.opacity_label.setFixedWidth(40)
        self.opacity_slider.valueChanged.connect(self._update_opacity_label)
        opacity_row.addWidget(self.opacity_slider, stretch=1)
        opacity_row.addWidget(self.opacity_label)
        form_general.addRow("窗口透明度：", opacity_row)

        self.chk_always_on_top = ThemeCheckBox("启动时保持窗口置顶（点击不抢焦点）")
        form_general.addRow("", self.chk_always_on_top)

        self.chk_remember_pos = ThemeCheckBox("记住上次关闭时的窗口位置与尺寸")
        form_general.addRow("", self.chk_remember_pos)

        self.chk_edge_click = ThemeCheckBox("贴边隐藏时只在点击影子后展开（防误触）")
        form_general.addRow("", self.chk_edge_click)

        self.close_action_combo = ThemeComboBox()
        self.close_action_combo.addItem("最小化隐藏到托盘（关闭任务栏图标，不退出）", "minimize")
        self.close_action_combo.addItem("直接退出程序", "exit")
        form_general.addRow("关闭按钮动作：", self.close_action_combo)

        log_row = QHBoxLayout()
        self.log_folder_btn = QPushButton("打开日志目录")
        self.log_folder_btn.setObjectName("SecondaryActionBtn")
        self.log_folder_btn.setToolTip("打开用户目录中的错误日志文件夹（仅记录 error 级别日志）")
        self.log_folder_btn.clicked.connect(self._open_log_folder)
        log_row.addWidget(self.log_folder_btn)
        log_hint = QLabel("仅记录错误日志")
        log_hint.setObjectName("HintText")
        log_row.addWidget(log_hint)
        log_row.addStretch()
        form_general.addRow("错误日志：", log_row)

        self.tabs.addTab(tab_general, "外观与窗口")

        # --- Tab 2: Splitting ---
        tab_split = QWidget()
        form_split = QFormLayout(tab_split)
        form_split.setContentsMargins(10, 12, 10, 12)
        form_split.setSpacing(10)

        delim_box = QHBoxLayout()
        self.chk_comma = ThemeCheckBox("逗号 (, ，)")
        self.chk_semicolon = ThemeCheckBox("分号 (; ；)")
        self.chk_space = ThemeCheckBox("空格")
        self.chk_newline = ThemeCheckBox("换行")
        self.chk_tab = ThemeCheckBox("Tab")
        for chk in (self.chk_comma, self.chk_semicolon, self.chk_space, self.chk_tab, self.chk_newline):
            delim_box.addWidget(chk)
        form_split.addRow("默认分隔符：", delim_box)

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
        self.delimiter_list.setFixedHeight(78)
        self.delimiter_list.setToolTip("勾选启用，取消勾选停用。选中某一行可删除。")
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

        self.tabs.addTab(tab_split, "拆分与历史")

        # --- Tab 3: Paste & Hotkeys ---
        tab_paste = QWidget()
        form_paste = QFormLayout(tab_paste)
        form_paste.setContentsMargins(10, 12, 10, 12)
        form_paste.setSpacing(10)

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

        self.hotkey_next_edit = QLineEdit()
        self.hotkey_next_edit.setPlaceholderText("如 Ctrl+Alt+V")
        form_paste.addRow("顺序粘贴热键：", self.hotkey_next_edit)

        self.hotkey_split_edit = QLineEdit()
        self.hotkey_split_edit.setPlaceholderText("如 Ctrl+Alt+S")
        form_paste.addRow("读取并显示热键：", self.hotkey_split_edit)

        hotkey_hint = QLabel("支持 Ctrl / Alt / Shift / Win 组合 A-Z、0-9、F1-F12。")
        hotkey_hint.setObjectName("HintText")
        form_paste.addRow("", hotkey_hint)

        self.tabs.addTab(tab_paste, "粘贴与快捷键")

        # --- Footer buttons ---
        self._build_custom_tab()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        reset_btn = QPushButton("恢复默认")
        reset_btn.setObjectName("SecondaryActionBtn")
        reset_btn.clicked.connect(self._reset_defaults)
        btn_row.addWidget(reset_btn)

        btn_row.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("SecondaryActionBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("保存并应用")
        save_btn.setObjectName("PrimaryActionBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)

        root.addLayout(btn_row)
        # Enter in the delimiter editor adds a rule without submitting the dialog.
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def _build_custom_tab(self):
        scroll = QScrollArea()
        scroll.setObjectName('CustomAppearanceScroll')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName('CustomAppearancePage')
        layout = QVBoxLayout(page)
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

    def _load_values(self, cfg: AppConfig) -> None:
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
        self._independent_initialized = cfg.custom_independent_initialized or not cfg.custom_shared
        self.chk_custom_shared.setChecked(cfg.custom_shared)
        self.custom_target.setEnabled(not cfg.custom_shared)
        self.custom_target.setCurrentIndex(0)
        self._editing_target = 'main'
        self._sync_editor_target_size()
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
        QMessageBox.warning(self, "无法打开主题文件夹", str(folder))

    def _show_theme_import(self) -> None:
        dialog = QDialog(self)
        dialog.setObjectName("ThemeImportDialog")
        dialog.setWindowTitle("导入主题 · 开发指南")
        dialog.resize(590, 520)
        layout = QVBoxLayout(dialog)
        guide = QTextBrowser()
        root = Path(__file__).resolve().parents[1]
        try:
            readme = (root / "README.md").read_text(encoding="utf-8")
            section = readme.split("## 自定义主题开发\n", 1)[1].split("\n## ", 1)[0]
            guide.setMarkdown(section)
        except (OSError, IndexError, UnicodeError):
            guide.setPlainText("请参考 README.md 的自定义主题开发章节。")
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
                QMessageBox.warning(self, "保存失败", str(exc))

    def _populate_themes(self, selected: str, errors: list[str]) -> None:
        self.theme_combo.blockSignals(True)
        self.theme_combo.clear()
        for key, (label, _) in THEMES.items():
            self.theme_combo.addItem(label, key)
        self.theme_combo.addItem("自定义", CUSTOM_THEME)
        if selected not in THEMES and selected != CUSTOM_THEME:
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
            QMessageBox.warning(self, "主题导入失败", str(exc))
            return
        self._populate_themes(key, [])
        self._on_theme_preview()

    def _on_theme_preview(self) -> None:
        theme = str(self.theme_combo.currentData() or "light")
        preset = builtin_appearance(theme)
        appearance = (
            preset if preset is not None else (
                self._main_appearance
                if not hasattr(self, 'chk_custom_shared') or self.chk_custom_shared.isChecked()
                else self._settings_appearance
            )
        )
        self._paint_appearance = appearance if (theme == CUSTOM_THEME or preset is not None) else None
        if hasattr(self, 'enable_custom_btn'):
            is_custom = theme == CUSTOM_THEME
            self.enable_custom_btn.setEnabled(not is_custom)
            self.enable_custom_btn.setText('已启用自定义' if is_custom else '启用自定义')
        colors = palette(theme, appearance)
        self.tick = glyph("check", colors["on"])
        self.down = glyph("down", colors["muted"])
        self.up = glyph("up", colors["muted"])
        self.setStyleSheet(get_stylesheet(theme, appearance))
        self.update()

    def _on_toggle_hotkeys_enabled(self, enabled: bool) -> None:
        self.hotkey_next_edit.setEnabled(enabled)
        self.hotkey_split_edit.setEnabled(enabled)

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
            self.ocr_pack_status.setText("未下载（约 70 MB，保存到用户目录）")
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
        box.setText(text)
        ok_btn = box.addButton("确定", QMessageBox.ButtonRole.AcceptRole)
        ok_btn.setObjectName("PrimaryActionBtn")
        ok_btn.setMinimumWidth(80)
        box.setDefaultButton(ok_btn)
        box.exec()

    def _prompt_download_before_enable(self) -> None:
        confirmed = self._confirm_dialog(
            "需要先下载识别资源包",
            "开启高精度图片识别前，需要先下载识别资源包到用户目录（约 70 MB）。\n\n是否立即开始下载？",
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
        QMessageBox.warning(self, "无法打开资源包目录", str(folder))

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
                QMessageBox.warning(self, "快捷键格式无效", f"顺序粘贴热键格式无效：{hk_next}\n示例：Ctrl+Alt+V")
                self.tabs.setCurrentIndex(2)
                return
            if parse_hotkey(hk_split) is None:
                QMessageBox.warning(self, "快捷键格式无效", f"读取并显示热键格式无效：{hk_split}\n示例：Ctrl+Alt+S")
                self.tabs.setCurrentIndex(2)
                return
            if parse_hotkey(hk_next) == parse_hotkey(hk_split):
                QMessageBox.warning(self, "快捷键冲突", "两个全局快捷键不能相同，请修改其中一个。")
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
            directory = get_app_data_dir() / 'backgrounds'
            if main.image_path and Path(main.image_path).is_file():
                main = replace(main, image_path=import_background(main.image_path, directory))
            if settings.image_path and Path(settings.image_path).is_file():
                settings = replace(settings, image_path=import_background(settings.image_path, directory))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, '背景图片保存失败', str(error))
            return

        self._add_delimiters()
        self._result_config = AppConfig(
            theme=str(self.theme_combo.currentData() or "light"),
            custom_shared=self.chk_custom_shared.isChecked(),
            custom_independent_initialized=self._independent_initialized,
            main_appearance=main,
            settings_appearance=settings,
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
