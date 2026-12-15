"""Settings dialog UI for SplitPaste."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import (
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
from splitpaste.storage import get_app_data_dir
from splitpaste.styles import get_stylesheet, palette
from splitpaste.themes import CUSTOM_THEME, THEMES, import_theme, reload_themes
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

        self.setObjectName("SettingsDialog")
        self.setWindowTitle("SplitPaste 设置")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(620)
        self.resize(820, 580)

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

        self.close_action_combo = ThemeComboBox()
        self.close_action_combo.addItem("最小化隐藏到托盘（关闭任务栏图标，不退出）", "minimize")
        self.close_action_combo.addItem("直接退出程序", "exit")
        form_general.addRow("关闭按钮动作：", self.close_action_combo)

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
        self.chk_import = ThemeCheckBox("启动时导入 Win+V 历史（需开启监听）")
        self.chk_import.setToolTip("已从本地清除的记录可能从系统历史重新导入")
        form_split.addRow("", self.chk_import)

        self.max_history_spin = ThemeSpinBox()
        self.max_history_spin.setRange(5, 300)
        self.max_history_spin.setSingleStep(10)
        self.max_history_spin.setSuffix(" 条")
        form_split.addRow("历史记录上限：", self.max_history_spin)

        self.chk_persist_history = ThemeCheckBox("明文保存历史到本地（关闭后保留已有文件）")
        form_split.addRow("", self.chk_persist_history)

        self.tabs.addTab(tab_split, "拆分与历史")

        # --- Tab 3: Paste & Hotkeys ---
        tab_paste = QWidget()
        form_paste = QFormLayout(tab_paste)
        form_paste.setContentsMargins(10, 12, 10, 12)
        form_paste.setSpacing(10)

        self.post_key_combo = ThemeComboBox()
        self.post_key_combo.addItem("Tab（下一输入框 / 单元格）", "tab")
        self.post_key_combo.addItem("Enter（下一行 / 确认）", "enter")
        self.post_key_combo.addItem("↓ 方向下键（表格下一行）", "down")
        self.post_key_combo.addItem("→ 方向右键（表格右一格）", "right")
        self.post_key_combo.addItem("无（仅粘贴不跳格）", "none")
        form_paste.addRow("粘贴后动作：", self.post_key_combo)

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
        form_paste.addRow("拆分剪贴板热键：", self.hotkey_split_edit)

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
        enable = QPushButton('启用自定义')
        enable.setObjectName('PrimaryActionBtn')
        enable.clicked.connect(lambda: self.theme_combo.setCurrentIndex(self.theme_combo.findData(CUSTOM_THEME)))
        target_row.addWidget(enable)
        layout.addLayout(target_row)
        body = QHBoxLayout()
        self.appearance_editor = AppearanceEditor()
        body.addWidget(self.appearance_editor, 1)
        preview_column = QVBoxLayout()
        preview_row = QHBoxLayout()
        self.main_preview = AppearancePreview('main')
        self.settings_preview = AppearancePreview('settings')
        self.main_preview.setFixedSize(150, 225)
        self.settings_preview.setFixedSize(190, 170)
        self.main_preview.set_target_size(QSize(self._initial_config.window_width, self._initial_config.window_height))
        self.settings_preview.set_target_size(self.size())
        for label, preview in (('主悬浮窗预览', self.main_preview), ('设置窗口预览', self.settings_preview)):
            column = QVBoxLayout()
            column.addWidget(QLabel(label))
            column.addWidget(preview, 0, Qt.AlignmentFlag.AlignTop)
            column.addStretch()
            preview_row.addLayout(column)
        preview_column.addLayout(preview_row)
        hint = QLabel('默认统一。关闭统一后可切换窗口分别调整。\n预览不会写入配置，点击“保存并应用”后生效。')
        hint.setWordWrap(True)
        preview_column.addWidget(hint)
        preview_column.addStretch()
        body.addLayout(preview_column)
        layout.addLayout(body)
        layout.addStretch()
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

    def _on_custom_target_changed(self):
        if self._custom_loading:
            return
        self._store_editor()
        self._editing_target = self.custom_target.currentData()
        value = self._main_appearance if self._editing_target == 'main' else self._settings_appearance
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

    def _load_values(self, cfg: AppConfig) -> None:
        theme_idx = self.theme_combo.findData(cfg.theme)
        self.theme_combo.setCurrentIndex(max(0, theme_idx))

        self.opacity_slider.setValue(int(round(cfg.opacity * 100)))
        self.chk_always_on_top.setChecked(cfg.always_on_top)
        self.chk_remember_pos.setChecked(cfg.remember_position)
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
        appearance = self._main_appearance if not hasattr(self, 'chk_custom_shared') or self.chk_custom_shared.isChecked() else self._settings_appearance
        self._paint_appearance = appearance if theme == CUSTOM_THEME else None
        colors = palette(theme, appearance)
        self.tick = glyph("check", colors["on"])
        self.down = glyph("down", colors["muted"])
        self.up = glyph("up", colors["muted"])
        self.setStyleSheet(get_stylesheet(theme, appearance))
        self.update()

    def _on_toggle_hotkeys_enabled(self, enabled: bool) -> None:
        self.hotkey_next_edit.setEnabled(enabled)
        self.hotkey_split_edit.setEnabled(enabled)

    def _reset_defaults(self) -> None:
        defaults = AppConfig()
        self._load_values(defaults)
        self.setStyleSheet(get_stylesheet(defaults.theme))

    def _on_save(self) -> None:
        hk_next = self.hotkey_next_edit.text().strip()
        hk_split = self.hotkey_split_edit.text().strip()

        if self.chk_enable_hotkeys.isChecked():
            if parse_hotkey(hk_next) is None:
                QMessageBox.warning(self, "快捷键格式无效", f"顺序粘贴热键格式无效：{hk_next}\n示例：Ctrl+Alt+V")
                self.tabs.setCurrentIndex(2)
                return
            if parse_hotkey(hk_split) is None:
                QMessageBox.warning(self, "快捷键格式无效", f"拆分剪贴板热键格式无效：{hk_split}\n示例：Ctrl+Alt+S")
                self.tabs.setCurrentIndex(2)
                return
            if parse_hotkey(hk_next) == parse_hotkey(hk_split):
                QMessageBox.warning(self, "快捷键冲突", "两个全局快捷键不能相同，请修改其中一个。")
                self.tabs.setCurrentIndex(2)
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
            max_history=self.max_history_spin.value(),
            persist_history=self.chk_persist_history.isChecked(),
            post_key=str(self.post_key_combo.currentData() or "tab"),
            click_delay_ms=self.click_delay_spin.value(),
            paste_delay_ms=self.paste_delay_spin.value(),
            enable_hotkeys=self.chk_enable_hotkeys.isChecked(),
            hotkey_paste_next=hk_next or "Ctrl+Alt+V",
            hotkey_split_clip=hk_split or "Ctrl+Alt+S",
        ).sanitized()
        self.accept()

    def result_config(self) -> AppConfig:
        """Return the saved AppConfig after exec() == Accepted."""
        return self._result_config
