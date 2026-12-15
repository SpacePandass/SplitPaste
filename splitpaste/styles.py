"""Shared Qt style rules for SplitPaste palettes."""

from string import Template

_LIGHT = dict(
    canvas="#F5F6FA", panel="#FFFFFF", ink="#20243A", muted="#586176", edge="#DDE1ED",
    hover="#EBEDF6", accent="#5545D9", strong="#4334B9", pressed="#332598", on="#FFFFFF",
    tint="#EEEBFF", outline="#9388F4", active="#4736BC", done="#08745D", mint="#DDF7F0",
    danger="#BC344B", rose="#FFE6EB", scroll="#B8BED1", queued="#92500A", waiting="#FFF2D6",
)
_DARK = dict(
    canvas="#141622", panel="#1F2232", ink="#F2F3FC", muted="#ACB3CA", edge="#353A51",
    hover="#2A2E44", accent="#ABA1FF", strong="#BEB6FF", pressed="#9184FA", on="#171432",
    tint="#332E59", outline="#8376DE", active="#C8C0FF", done="#6CE4C1", mint="#183D39",
    danger="#FF9CAD", rose="#482736", scroll="#545B79", queued="#FFD185", waiting="#45351E",
)


# Adapted from Helangel's Azur JetBrains palettes. Keep the warm text and
# selection colors, using the source's aqua and yellow for paste states.
_AZUR = dict(
    canvas="#202124", panel="#232429", ink="#ebdbb2", muted="#b7a88b", edge="#393b4e",
    hover="#333541", accent="#ebdbb2", strong="#fabd2f", pressed="#83a598", on="#191b1f",
    tint="#333541", outline="#83a598", active="#ebdbb2", done="#8ec07c", mint="#23332b",
    danger="#fb4934", rose="#260000", scroll="#657073", queued="#fabd2f", waiting="#413421",
    field="#191b1f", selected="#26282d", action="#232120", underline="#ebdbb2",
)
_AZUR_BLUE = dict(
    _AZUR, canvas="#1e2b32", panel="#222d35", edge="#384956", hover="#33434f",
    on="#172126", tint="#33434f", done="#a2c699", mint="#203b35", danger="#dc686b",
    field="#172126", selected="#2a363e", action="#1b262d", underline="#a9dc76",
)

THEMES = {
    "light": ("白色主题 (Light)", _LIGHT),
    "dark": ("深色主题 (Dark)", _DARK),
    "azur": ("Azur", _AZUR),
    "azur_blue": ("Azur Blue", _AZUR_BLUE),
    "islands_azur": ("[Islands] Azur", dict(_AZUR, canvas="#26282d", action="#26282d")),
    "islands_azur_blue": ("[Islands] Azur Blue", dict(_AZUR_BLUE, canvas="#2a363e")),
}


def palette(theme: str) -> dict[str, str]:
    return THEMES.get(theme, THEMES["light"])[1]


_QSS = Template("""
QLabel, QPushButton, QDialog, QCheckBox, QTabBar, QComboBox, QLineEdit, QSpinBox, QMenu {
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 12px;
    color: $ink;
}
QWidget#RootContainer, QDialog#SettingsDialog { background: $canvas; }
QWidget#RootContainer { border: 1px solid $edge; border-radius: 13px; }
QFrame#HeaderBar {
    background: $panel; border: 1px solid $edge;
    border-top-left-radius: 13px; border-top-right-radius: 13px;
}
QLabel#TitleLabel { font: 700 15px "Segoe UI"; }
QLabel#CountBadge {
    color: $active; background: $tint; border-radius: 8px;
    padding: 2px 6px; font-size: 11px; font-weight: 600;
}
QPushButton { border: none; background: transparent; border-radius: 6px; }
QPushButton:hover { background: $hover; }
QPushButton#HeaderIconBtn:checked { background: $tint; }
QPushButton#HeaderIconBtn[listen="true"]:checked { background: $mint; }
QPushButton#CloseBtn:hover, QPushButton#GroupDeleteBtn:hover { background: $rose; color: $danger; }
QLabel#SectionLabel, QLabel#StatusBar, QLabel#HintText, QLabel#EmptyHint { color: $muted; }
QLabel#StatusBar, QLabel#HintText { font-size: 11px; padding: 2px; }
QLabel#EmptyHint { padding: 22px 10px; }
QPushButton#PillBtn, QPushButton#PostKeyBtn, QPushButton#SecondaryActionBtn {
    background: $panel; color: $muted; border: 1px solid $edge; padding: 4px 2px;
}
QPushButton#PillBtn:hover, QPushButton#PostKeyBtn:hover, QPushButton#SecondaryActionBtn:hover {
    border-color: $outline; color: $ink;
}
QPushButton#PillBtn:checked, QPushButton#PostKeyBtn:checked {
    background: $tint; border-color: $outline; color: $active; font-weight: 600;
}
QPushButton#SecondaryActionBtn { color: $ink; padding: 6px 8px; }
QPushButton#PrimaryActionBtn {
    background: $accent; color: $on; padding: 7px 10px; font-weight: 600; border-radius: 7px;
}
QPushButton#PrimaryActionBtn:hover { background: $strong; }
QPushButton#PrimaryActionBtn:pressed { background: $pressed; }
QScrollArea#ItemsScroll, QWidget#ItemsContainer { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 5px; margin: 2px 0px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 2px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QFrame#HistoryGroup { background: $panel; border: 1px solid $edge; border-radius: 10px; }
QPushButton#GroupToggleBtn {
    color: $muted; text-align: left; padding: 3px 4px; font-size: 11px; font-weight: 600;
}
QPushButton#GroupDeleteBtn { color: $muted; padding: 1px 6px; font-size: 15px; }
QPushButton#ItemCard {
    color: $ink; background: $canvas; border: 1px solid transparent;
    border-radius: 7px; padding: 8px; text-align: left; font-size: 13px;
}
QPushButton#ItemCard[state="next"] {
    background: $tint; border-color: $outline; color: $active; font-weight: 600;
}
QPushButton#ItemCard[state="pasted"] { background: $mint; color: $done; }
QPushButton#ItemCard[state="pending"] { background: $waiting; color: $queued; }
QPushButton#ItemCard:hover { border-color: $outline; }
QPushButton#ItemCard:pressed { background: $hover; }
QTabWidget::pane { background: $panel; border: 1px solid $edge; border-radius: 8px; padding: 8px; }
QTabBar::tab { color: $muted; padding: 8px 12px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $active; border-color: $accent; font-weight: 600; }
QLineEdit, QComboBox, QSpinBox, QMenu, QComboBox QAbstractItemView {
    background: $panel; color: $ink; border: 1px solid $edge; border-radius: 6px;
    selection-background-color: $tint; selection-color: $active; padding: 4px 8px; min-height: 22px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: $accent; }
QLineEdit:disabled { background: $canvas; color: $muted; }
QCheckBox { spacing: 6px; }
QCheckBox::indicator {
    width: 13px; height: 13px; border-radius: 4px;
    border: 1px solid $scroll; background: $canvas;
}
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QComboBox::drop-down, QSpinBox::up-button, QSpinBox::down-button {
    width: 22px; border: none; background: $hover; border-radius: 4px;
}
QComboBox::drop-down:hover, QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: $tint;
}
QMenu::item { padding: 6px 12px; border-radius: 4px; }
QMenu::item:selected { background: $tint; color: $active; }
QMenu::separator { height: 1px; background: $edge; margin: 4px; }
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: $edge; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal { background: $accent; width: 14px; margin: -5px 0; border-radius: 7px; }
""")


_AZUR_RULES = """
QPushButton#PrimaryActionBtn {
    background: $action; color: $ink; border: 1px solid $outline; padding: 6px 9px;
}
QPushButton#PrimaryActionBtn:hover { background: $hover; border-color: $ink; }
QPushButton#PrimaryActionBtn:pressed { background: $field; }
QPushButton#ItemCard { background: $field; }
QPushButton#ItemCard[state="next"] { background: $selected; border-color: $outline; }
QTabBar::tab:selected { border-color: $underline; }
"""
_ISLAND_RULES = """
QFrame#HeaderBar { background: $canvas; border-color: transparent; }
QFrame#HistoryGroup, QTabWidget::pane {
    background: $panel; border: 1px solid transparent; border-radius: 15px;
}
QPushButton#ItemCard { border-radius: 10px; }
"""


def get_stylesheet(theme: str) -> str:
    colors = palette(theme)
    rules = _QSS.substitute(colors)
    if "action" in colors:
        rules += Template(_AZUR_RULES).substitute(colors)
    if theme.startswith("islands_"):
        rules += Template(_ISLAND_RULES).substitute(colors)
    return rules
