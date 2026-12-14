"""QSS stylesheets for SplitPaste (light & dark themes)."""

LIGHT_STYLESHEET = """
QWidget#RootContainer {
    background-color: #ffffff;
    border: 1px solid #d5dce6;
    border-radius: 12px;
}

QFrame#HeaderBar {
    background-color: #f6f8fb;
    border-top-left-radius: 11px;
    border-top-right-radius: 11px;
    border-bottom: 1px solid #e4e9f0;
}

QLabel#TitleLabel {
    color: #1e293b;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
    font-weight: 700;
}

QLabel#CountBadge {
    background-color: #e8f0fe;
    color: #1d4ed8;
    border-radius: 8px;
    padding: 1px 7px;
    font-family: "Consolas", "Segoe UI", monospace;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#HeaderIconBtn {
    background-color: transparent;
    color: #475569;
    border: none;
    border-radius: 6px;
    padding: 3px 6px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
}

QPushButton#HeaderIconBtn:hover {
    background-color: #e2e8f0;
    color: #0f172a;
}

QPushButton#HeaderIconBtn:checked {
    background-color: #dbeafe;
    color: #1d4ed8;
    font-weight: 600;
}

QPushButton#CloseBtn {
    background-color: transparent;
    color: #64748b;
    border: none;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#CloseBtn:hover {
    background-color: #ef4444;
    color: #ffffff;
}

QLabel#SectionLabel {
    color: #64748b;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#PillBtn {
    background-color: #f8fafc;
    color: #475569;
    border: 1px solid #d8e0ea;
    border-radius: 6px;
    padding: 4px 8px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
}

QPushButton#PillBtn:hover {
    background-color: #f1f5f9;
    color: #0f172a;
}

QPushButton#PillBtn:checked {
    background-color: #eff6ff;
    color: #1d4ed8;
    border: 1px solid #60a5fa;
    font-weight: 600;
}

QPushButton#PostKeyBtn {
    background-color: #f8fafc;
    color: #475569;
    border: 1px solid #d8e0ea;
    border-radius: 6px;
    padding: 4px 8px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
}

QPushButton#PostKeyBtn:hover {
    background-color: #f1f5f9;
    color: #0f172a;
}

QPushButton#PostKeyBtn:checked {
    background-color: #ecfdf5;
    color: #047857;
    border: 1px solid #34d399;
    font-weight: 600;
}

QPushButton#PrimaryActionBtn {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 7px;
    padding: 6px 12px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#PrimaryActionBtn:hover {
    background-color: #1d4ed8;
}

QPushButton#PrimaryActionBtn:pressed {
    background-color: #1e40af;
}

QPushButton#SecondaryActionBtn {
    background-color: #f8fafc;
    color: #334155;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 6px 10px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
}

QPushButton#SecondaryActionBtn:hover {
    background-color: #eef2f7;
    color: #0f172a;
}

QScrollArea#ItemsScroll {
    background-color: transparent;
    border: none;
}

QWidget#ItemsContainer {
    background-color: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px;
}

QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 3px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QPushButton#ItemCard {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 8px 10px;
    text-align: left;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
}

QPushButton#ItemCard:hover {
    background-color: #f8fafc;
    border: 1px solid #93c5fd;
}

QPushButton#ItemCard[state="next"] {
    background-color: #eff6ff;
    border: 1px solid #3b82f6;
    color: #1e3a8a;
    font-weight: 600;
}

QPushButton#ItemCard[state="next"]:hover {
    background-color: #dbeafe;
}

QPushButton#ItemCard[state="pasted"] {
    background-color: #f8fafc;
    border: 1px solid #edf2f7;
    color: #94a3b8;
}

QPushButton#ItemCard[state="pasted"]:hover {
    background-color: #f1f5f9;
    color: #64748b;
}

QLabel#EmptyHint {
    color: #94a3b8;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
    padding: 24px 12px;
}

QLabel#StatusBar {
    color: #64748b;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
    padding: 2px 4px;
}

QFrame#HistoryGroup {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 9px;
}

QPushButton#GroupToggleBtn {
    background-color: transparent;
    color: #475569;
    border: none;
    text-align: left;
    padding: 2px 4px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#GroupToggleBtn:hover {
    color: #0f172a;
}

QPushButton#GroupDeleteBtn {
    background-color: transparent;
    color: #94a3b8;
    border: none;
    border-radius: 4px;
    padding: 1px 5px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#GroupDeleteBtn:hover {
    background-color: #fee2e2;
    color: #dc2626;
}

/* Settings Dialog (Light) */
QDialog#SettingsDialog {
    background-color: #ffffff;
    color: #1e293b;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
}

QDialog#SettingsDialog QLabel {
    color: #334155;
}

QDialog#SettingsDialog QLabel#HintText {
    color: #64748b;
    font-size: 11px;
}

QDialog#SettingsDialog QTabWidget::pane {
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    background-color: #f8fafc;
    padding: 8px;
}

QDialog#SettingsDialog QTabBar::tab {
    background-color: #f1f5f9;
    color: #475569;
    border: 1px solid #e2e8f0;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 6px 14px;
    margin-right: 4px;
}

QDialog#SettingsDialog QTabBar::tab:selected {
    background-color: #ffffff;
    color: #1d4ed8;
    font-weight: 600;
}

QDialog#SettingsDialog QLineEdit,
QDialog#SettingsDialog QSpinBox,
QDialog#SettingsDialog QComboBox {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 4px 8px;
    min-height: 22px;
}

QDialog#SettingsDialog QLineEdit:focus,
QDialog#SettingsDialog QSpinBox:focus,
QDialog#SettingsDialog QComboBox:focus {
    border: 1px solid #3b82f6;
}

QDialog#SettingsDialog QCheckBox {
    color: #334155;
    spacing: 6px;
}
"""

DARK_STYLESHEET = """
QWidget#RootContainer {
    background-color: #181a20;
    border: 1px solid #2e3340;
    border-radius: 12px;
}

QFrame#HeaderBar {
    background-color: #1f222a;
    border-top-left-radius: 11px;
    border-top-right-radius: 11px;
    border-bottom: 1px solid #2a2e3a;
}

QLabel#TitleLabel {
    color: #f0f3f9;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
    font-weight: 700;
}

QLabel#CountBadge {
    background-color: #282d3a;
    color: #8ab4f8;
    border-radius: 8px;
    padding: 1px 7px;
    font-family: "Consolas", "Segoe UI", monospace;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#HeaderIconBtn {
    background-color: transparent;
    color: #9aa4b8;
    border: none;
    border-radius: 6px;
    padding: 3px 6px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
}

QPushButton#HeaderIconBtn:hover {
    background-color: #2c3140;
    color: #ffffff;
}

QPushButton#HeaderIconBtn:checked {
    background-color: #253858;
    color: #7ab3ff;
}

QPushButton#CloseBtn {
    background-color: transparent;
    color: #9aa4b8;
    border: none;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#CloseBtn:hover {
    background-color: #c93c37;
    color: #ffffff;
}

QLabel#SectionLabel {
    color: #7d8699;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#PillBtn {
    background-color: #222631;
    color: #9ba4b8;
    border: 1px solid #2f3545;
    border-radius: 6px;
    padding: 4px 8px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
}

QPushButton#PillBtn:hover {
    background-color: #2a2f3d;
    color: #e4e9f2;
}

QPushButton#PillBtn:checked {
    background-color: #1f3b64;
    color: #8cc0ff;
    border: 1px solid #3c78d8;
    font-weight: 600;
}

QPushButton#PostKeyBtn {
    background-color: #222631;
    color: #9ba4b8;
    border: 1px solid #2f3545;
    border-radius: 6px;
    padding: 4px 8px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
}

QPushButton#PostKeyBtn:hover {
    background-color: #2a2f3d;
    color: #e4e9f2;
}

QPushButton#PostKeyBtn:checked {
    background-color: #1e3d34;
    color: #6ce5b1;
    border: 1px solid #2d8a68;
    font-weight: 600;
}

QPushButton#PrimaryActionBtn {
    background-color: #2b6cb0;
    color: #ffffff;
    border: none;
    border-radius: 7px;
    padding: 6px 12px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#PrimaryActionBtn:hover {
    background-color: #357ec7;
}

QPushButton#PrimaryActionBtn:pressed {
    background-color: #235891;
}

QPushButton#SecondaryActionBtn {
    background-color: #252a36;
    color: #d3dae8;
    border: 1px solid #323848;
    border-radius: 7px;
    padding: 6px 10px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
}

QPushButton#SecondaryActionBtn:hover {
    background-color: #2f3545;
    color: #ffffff;
}

QScrollArea#ItemsScroll {
    background-color: transparent;
    border: none;
}

QWidget#ItemsContainer {
    background-color: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px;
}

QScrollBar::handle:vertical {
    background: #363c4d;
    border-radius: 3px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #4c556e;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QPushButton#ItemCard {
    background-color: #212530;
    color: #e6ebf5;
    border: 1px solid #2e3444;
    border-radius: 8px;
    padding: 8px 10px;
    text-align: left;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
}

QPushButton#ItemCard:hover {
    background-color: #293040;
    border: 1px solid #496696;
}

QPushButton#ItemCard[state="next"] {
    background-color: #1f2b3f;
    border: 1px solid #4a89e8;
    color: #ffffff;
}

QPushButton#ItemCard[state="next"]:hover {
    background-color: #263650;
}

QPushButton#ItemCard[state="pasted"] {
    background-color: #1b1e26;
    border: 1px solid #252a36;
    color: #6b7488;
}

QPushButton#ItemCard[state="pasted"]:hover {
    background-color: #232834;
    color: #9ba5b9;
}

QLabel#EmptyHint {
    color: #6e778c;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
    padding: 24px 12px;
}

QLabel#StatusBar {
    color: #7d8699;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
    padding: 2px 4px;
}

QFrame#HistoryGroup {
    background-color: #1c1f28;
    border: 1px solid #2b3040;
    border-radius: 9px;
}

QPushButton#GroupToggleBtn {
    background-color: transparent;
    color: #9aa4b8;
    border: none;
    text-align: left;
    padding: 2px 4px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#GroupToggleBtn:hover {
    color: #f0f3f9;
}

QPushButton#GroupDeleteBtn {
    background-color: transparent;
    color: #6e778c;
    border: none;
    border-radius: 4px;
    padding: 1px 5px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#GroupDeleteBtn:hover {
    background-color: #4c2326;
    color: #f87171;
}

/* Settings Dialog (Dark) */
QDialog#SettingsDialog {
    background-color: #181a20;
    color: #e6ebf5;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 12px;
}

QDialog#SettingsDialog QLabel {
    color: #d3dae8;
}

QDialog#SettingsDialog QLabel#HintText {
    color: #7d8699;
    font-size: 11px;
}

QDialog#SettingsDialog QTabWidget::pane {
    border: 1px solid #2e3444;
    border-radius: 8px;
    background-color: #1f222a;
    padding: 8px;
}

QDialog#SettingsDialog QTabBar::tab {
    background-color: #222631;
    color: #9ba4b8;
    border: 1px solid #2e3444;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 6px 14px;
    margin-right: 4px;
}

QDialog#SettingsDialog QTabBar::tab:selected {
    background-color: #1f222a;
    color: #8cc0ff;
    font-weight: 600;
}

QDialog#SettingsDialog QLineEdit,
QDialog#SettingsDialog QSpinBox,
QDialog#SettingsDialog QComboBox {
    background-color: #252a36;
    color: #e6ebf5;
    border: 1px solid #384052;
    border-radius: 6px;
    padding: 4px 8px;
    min-height: 22px;
}

QDialog#SettingsDialog QLineEdit:focus,
QDialog#SettingsDialog QSpinBox:focus,
QDialog#SettingsDialog QComboBox:focus {
    border: 1px solid #4a89e8;
}

QDialog#SettingsDialog QCheckBox {
    color: #d3dae8;
    spacing: 6px;
}
"""


def get_stylesheet(theme: str) -> str:
    """Return the QSS stylesheet for 'light' or 'dark' theme."""
    return DARK_STYLESHEET if theme == "dark" else LIGHT_STYLESHEET
