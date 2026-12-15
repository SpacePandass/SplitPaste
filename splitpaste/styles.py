"""Shared Qt style rules for SplitPaste palettes."""

from string import Template

from splitpaste.appearance import Appearance, relative_luminance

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


THEMES = {
    "light": ("白色主题 (Light)", _LIGHT),
    "dark": ("深色主题 (Dark)", _DARK),
}


def contrast_ratio(first: str, second: str) -> float:
    dark, light = sorted((relative_luminance(first), relative_luminance(second)))
    return (light + .05) / (dark + .05)


def readable_text(preferred: str, *backgrounds: str) -> str:
    def minimum_contrast(color):
        return min(contrast_ratio(color, background) for background in backgrounds)

    if minimum_contrast(preferred) >= 4.5:
        return preferred
    return max(('#000000', '#FFFFFF'), key=minimum_contrast)


def palette(theme: str, appearance=None) -> dict[str, str]:
    if theme != 'custom':
        return THEMES.get(theme, THEMES['light'])[1]
    appearance = Appearance.from_value(appearance)
    colors = dict(_DARK if appearance.dark_base else _LIGHT)
    if appearance.dark_base:
        colors.update(edge='#727A96', outline='#B2A7FC')
    else:
        colors.update(edge='#9098AE', outline='#6957DE')
    backgrounds = {
        'ink': ('panel', 'canvas', 'hover'),
        'muted': ('panel', 'canvas', 'hover'),
        'active': ('tint', 'panel'),
        'done': ('mint',),
        'queued': ('waiting',),
        'danger': ('rose',),
        'on': ('accent', 'strong', 'pressed'),
    }
    for role, surfaces in backgrounds.items():
        colors[role] = readable_text(appearance.font_color, *(colors[surface] for surface in surfaces))
    return colors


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
QScrollArea#CustomAppearanceScroll, QWidget#CustomAppearancePage { background: transparent; border: none; }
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


_CUSTOM_QSS = Template("""
QWidget#RootContainer, QDialog#SettingsDialog { background: transparent; }
QLabel#SectionLabel, QLabel#StatusBar, QLabel#EmptyHint, QTabBar::tab {
    background: $panel; color: $ink; border-radius: 5px;
}
QLabel#SectionLabel { padding: 4px 2px; }
QLabel#StatusBar { padding: 3px 5px; }
QTabBar::tab:selected { background: $tint; color: $active; }
QPushButton#ItemCard { border-color: $edge; }
QPushButton#ItemCard[state="pasted"] { border-color: $done_border; }
QPushButton#ItemCard[state="pending"] { border-color: $queued_border; }
QPushButton#ItemCard[state="next"], QPushButton#ItemCard:hover { border-color: $outline; }
QPushButton#ItemCard[state="pasted"]:pressed, QPushButton#ItemCard[state="pending"]:pressed,
QPushButton#ItemCard[state="next"]:pressed { background: $hover; color: $ink; }
QPushButton#SecondaryActionBtn:disabled { background: $canvas; color: $muted; border: 1px dashed $edge; }
""")


def get_stylesheet(theme: str, appearance=None) -> str:
    colors = palette(theme, appearance)
    rules = _QSS.substitute(colors)
    if theme == 'custom':
        base = _DARK if Appearance.from_value(appearance).dark_base else _LIGHT
        rules += _CUSTOM_QSS.substitute(colors, done_border=base['done'], queued_border=base['queued'])
    return rules


_CROP_QSS = Template("""
QDialog#BackgroundCropDialog { background: $canvas; }
QDialog#BackgroundCropDialog QLabel { color: $ink; }
QDialog#BackgroundCropDialog QDoubleSpinBox {
    background: $panel; color: $ink; border: 1px solid $edge; border-radius: 6px;
    padding: 4px 6px; min-height: 22px; min-width: 80px;
    selection-background-color: $tint; selection-color: $active;
}
QDialog#BackgroundCropDialog QDoubleSpinBox:focus { border-color: $outline; }
QDialog#BackgroundCropDialog QDoubleSpinBox::up-button,
QDialog#BackgroundCropDialog QDoubleSpinBox::down-button {
    width: 18px; border: none; background: $hover;
}
QDialog#BackgroundCropDialog QDoubleSpinBox::up-button:hover,
QDialog#BackgroundCropDialog QDoubleSpinBox::down-button:hover { background: $tint; }
QDialog#BackgroundCropDialog QDoubleSpinBox::up-arrow,
QDialog#BackgroundCropDialog QDoubleSpinBox::down-arrow { image: none; }
""")


def crop_stylesheet(appearance) -> str:
    colors = palette('custom', appearance)
    return _QSS.substitute(colors) + _CROP_QSS.substitute(colors)
