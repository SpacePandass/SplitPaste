"""Settings dialog UI for SplitPaste."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from splitpaste.config import AppConfig
from splitpaste.styles import get_stylesheet
from splitpaste.win_input import parse_hotkey


class SettingsDialog(QDialog):
    """Modal settings dialog for configuring SplitPaste."""

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._initial_config = replace(config)
        self._result_config = replace(config)

        self.setObjectName("SettingsDialog")
        self.setWindowTitle("SplitPaste 设置")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(400)
        self.resize(420, 380)

        self._build_ui()
        self._load_values(self._initial_config)
        self.setStyleSheet(get_stylesheet(self._initial_config.theme))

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

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("白色主题 (Light)", "light")
        self.theme_combo.addItem("深色主题 (Dark)", "dark")
        self.theme_combo.currentIndexChanged.connect(self._on_theme_preview)
        form_general.addRow("界面主题：", self.theme_combo)

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(50, 100)
        self.opacity_slider.setSingleStep(5)
        self.opacity_label = QLabel("100%")
        self.opacity_label.setFixedWidth(40)
        self.opacity_slider.valueChanged.connect(lambda v: self.opacity_label.setText(f"{v}%"))
        opacity_row.addWidget(self.opacity_slider, stretch=1)
        opacity_row.addWidget(self.opacity_label)
        form_general.addRow("窗口透明度：", opacity_row)

        self.chk_always_on_top = QCheckBox("启动时保持窗口置顶（点击不抢焦点）")
        form_general.addRow("", self.chk_always_on_top)

        self.chk_remember_pos = QCheckBox("记住上次关闭时的窗口位置与尺寸")
        form_general.addRow("", self.chk_remember_pos)

        self.close_action_combo = QComboBox()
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
        self.chk_comma = QCheckBox("逗号 (, ，)")
        self.chk_semicolon = QCheckBox("分号 (; ；)")
        self.chk_space = QCheckBox("空格")
        self.chk_newline = QCheckBox("换行")
        for chk in (self.chk_comma, self.chk_semicolon, self.chk_space, self.chk_newline):
            delim_box.addWidget(chk)
        form_split.addRow("默认分隔符：", delim_box)

        self.custom_delim_edit = QLineEdit()
        self.custom_delim_edit.setPlaceholderText("例如：| 或 、/（每个字符均作为分隔符）")
        form_split.addRow("自定义分隔符：", self.custom_delim_edit)

        self.chk_strip = QCheckBox("自动去除每条文本首尾空格")
        form_split.addRow("", self.chk_strip)

        self.chk_ignore_empty = QCheckBox("忽略拆分产生的空条目")
        form_split.addRow("", self.chk_ignore_empty)

        self.chk_auto_listen = QCheckBox("自动监听系统剪贴板并实时拆分")
        form_split.addRow("", self.chk_auto_listen)

        self.max_history_spin = QSpinBox()
        self.max_history_spin.setRange(5, 300)
        self.max_history_spin.setSingleStep(10)
        self.max_history_spin.setSuffix(" 条")
        form_split.addRow("历史记录上限：", self.max_history_spin)

        self.chk_persist_history = QCheckBox("退出时保留历史记录（下次启动自动恢复）")
        form_split.addRow("", self.chk_persist_history)

        self.tabs.addTab(tab_split, "拆分与历史")

        # --- Tab 3: Paste & Hotkeys ---
        tab_paste = QWidget()
        form_paste = QFormLayout(tab_paste)
        form_paste.setContentsMargins(10, 12, 10, 12)
        form_paste.setSpacing(10)

        self.post_key_combo = QComboBox()
        self.post_key_combo.addItem("Tab ⇥（下一输入框 / 单元格）", "tab")
        self.post_key_combo.addItem("Enter ↵（下一行 / 确认）", "enter")
        self.post_key_combo.addItem("↓ 方向下键（表格下一行）", "down")
        self.post_key_combo.addItem("→ 方向右键（表格右一格）", "right")
        self.post_key_combo.addItem("无（仅粘贴不跳格）", "none")
        form_paste.addRow("粘贴后动作：", self.post_key_combo)

        self.click_delay_spin = QSpinBox()
        self.click_delay_spin.setRange(10, 300)
        self.click_delay_spin.setSingleStep(5)
        self.click_delay_spin.setSuffix(" ms")
        form_paste.addRow("粘贴触发延迟：", self.click_delay_spin)

        self.paste_delay_spin = QSpinBox()
        self.paste_delay_spin.setRange(10, 500)
        self.paste_delay_spin.setSingleStep(10)
        self.paste_delay_spin.setSuffix(" ms")
        form_paste.addRow("跳格按键延迟：", self.paste_delay_spin)

        delay_hint = QLabel("若网页或软件响应较慢，可适当调大跳格按键延迟（如 80~120 ms）。")
        delay_hint.setObjectName("HintText")
        delay_hint.setWordWrap(True)
        form_paste.addRow("", delay_hint)

        self.chk_enable_hotkeys = QCheckBox("启用全局快捷键")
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
        self.chk_newline.setChecked(cfg.split_newline)
        self.custom_delim_edit.setText(cfg.custom_delimiters)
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

    def _on_theme_preview(self) -> None:
        theme = str(self.theme_combo.currentData() or "light")
        self.setStyleSheet(get_stylesheet(theme))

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
            if hk_next.lower() == hk_split.lower():
                QMessageBox.warning(self, "快捷键冲突", "两个全局快捷键不能相同，请修改其中一个。")
                self.tabs.setCurrentIndex(2)
                return

        self._result_config = AppConfig(
            theme=str(self.theme_combo.currentData() or "light"),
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
            split_newline=self.chk_newline.isChecked(),
            custom_delimiters=self.custom_delim_edit.text(),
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
