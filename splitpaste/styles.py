"""Shared Qt style rules for SplitPaste palettes."""

from string import Template

from splitpaste.appearance import Appearance, CUSTOM_PRESET_PREFIX, relative_luminance
from splitpaste.themes import BUILTINS, CUSTOM_THEME, builtin_appearance, is_islands, palette as theme_palette


def contrast_ratio(first: str, second: str) -> float:
    dark, light = sorted((relative_luminance(first), relative_luminance(second)))
    return (light + .05) / (dark + .05)


def readable_text(preferred: str, *backgrounds: str) -> str:
    def minimum_contrast(color):
        return min(contrast_ratio(color, background) for background in backgrounds)

    if minimum_contrast(preferred) >= 4.5:
        return preferred
    return max(('#000000', '#FFFFFF'), key=minimum_contrast)


def _is_custom_key(theme: str) -> bool:
    return theme == CUSTOM_THEME or (isinstance(theme, str) and theme.startswith(CUSTOM_PRESET_PREFIX))


def palette(theme: str, appearance=None) -> dict[str, str]:
    if not _is_custom_key(theme):
        return theme_palette(theme)
    appearance = Appearance.from_value(appearance)
    base = 'dark' if appearance.dark_base else 'light'
    colors = dict(BUILTINS[base][1])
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
QWidget#RootContainer, QDialog#SettingsDialog, QDialog#ThemeImportDialog { background: $canvas; }
QWidget#RootContainer { border: 1px solid $edge; border-radius: 13px; }
QFrame#HeaderBar {
    background: $panel; border: 1px solid $edge;
    border-top-left-radius: 13px; border-top-right-radius: 13px;
}
QLabel#TitleLabel { font: 700 15px "Segoe UI"; }
QLabel#CountBadge {
    color: $active; background: $tint; border-radius: 9px;
    padding: 2px 7px; font-size: 11px; font-weight: 600;
}
QPushButton { border: none; background: transparent; border-radius: 6px; }
QPushButton:hover { background: $hover; }
QPushButton#HeaderIconBtn, QPushButton#CloseBtn { border-radius: 7px; }
QPushButton#HeaderIconBtn:checked { background: $tint; border: 1px solid $outline; }
QPushButton#HeaderIconBtn[listen="true"]:checked { background: $mint; border: 1px solid $done; }
QPushButton#CloseBtn:hover, QPushButton#GroupDeleteBtn:hover { background: $rose; color: $danger; }
QLabel#SectionLabel, QLabel#StatusBar, QLabel#HintText, QLabel#EmptyHint { color: $muted; }
QLabel#SectionLabel { font-size: 11px; font-weight: 600; }
QLabel#StatusBar, QLabel#HintText { font-size: 11px; padding: 4px 8px; border-radius: 7px; }
QLabel#EmptyHint { padding: 20px 16px; border-radius: 12px; line-height: 1.5; }
QPushButton#PillBtn, QPushButton#PostKeyBtn, QPushButton#SecondaryActionBtn {
    background: $panel; color: $muted; border: 1px solid $edge; border-radius: 7px; padding: 4px 4px;
}
QPushButton#PillBtn:hover, QPushButton#PostKeyBtn:hover, QPushButton#SecondaryActionBtn:hover {
    border-color: $outline; color: $ink; background: $hover;
}
QPushButton#PillBtn:checked, QPushButton#PostKeyBtn:checked {
    background: $tint; border: 1.5px solid $outline; color: $active; font-weight: 600;
}
QPushButton#SecondaryActionBtn { color: $ink; padding: 6px 9px; }
QFrame#InlineSearchBox {
    background: $panel; border: 1px solid $edge; border-radius: 7px;
}
QFrame#InlineSearchBox:hover, QFrame#InlineSearchBox[focused="true"] {
    border-color: $outline;
}
QLineEdit#InlineSearchInput {
    background: transparent; color: $ink; border: none; border-radius: 0px;
    padding: 0px 2px 0px 7px; min-height: 0px; font-size: 12px;
}
QPushButton#InlineSearchClearBtn {
    background: transparent; color: $muted; border: none; border-radius: 5px;
    padding: 0px; font-size: 14px; font-weight: 600;
}
QPushButton#InlineSearchClearBtn:hover { background: $hover; color: $ink; }
QFrame#CardPreviewPopup {
    background: $panel; border: 1px solid $outline; border-radius: 9px;
}
QPlainTextEdit#CardPreviewText {
    background: transparent; color: $ink; border: none;
    padding: 0px; margin: 0px; font-size: 12px;
}
QPushButton#PrimaryActionBtn {
    background: $accent; color: $on; padding: 7px 12px; font-weight: 600; border-radius: 8px;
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
QScrollBar:horizontal { background: transparent; height: 5px; margin: 0px 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 2px; min-width: 24px; }
QScrollBar::handle:horizontal:hover { background: $muted; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QProgressBar {
    background: $canvas; color: $ink; border: 1px solid $edge;
    border-radius: 5px; text-align: center; min-height: 14px; font-size: 11px;
}
QProgressBar::chunk { background: $accent; border-radius: 4px; }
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
QPushButton#CardEditBtn, QPushButton#CardPinBtn, QPushButton#CardRemoveBtn {
    background: transparent; color: $muted; border: 1px solid transparent;
    border-radius: 6px; padding: 0px;
}
QPushButton#CardEditBtn:hover, QPushButton#CardPinBtn:hover {
    background: $hover; border-color: $outline; color: $ink;
}
QPushButton#CardEditBtn:pressed, QPushButton#CardPinBtn:pressed {
    background: $tint; border-color: $outline;
}
QPushButton#CardPinBtn[pinned="true"] {
    background: $tint; border-color: $outline; color: $active;
}
QPushButton#CardRemoveBtn { font-size: 14px; font-weight: 600; }
QPushButton#CardRemoveBtn:hover { background: $rose; border-color: $danger; color: $danger; }
QFrame#PinnedGroup {
    background: $panel; border: 1px solid $outline; border-radius: 10px;
}
QLabel#DragHandle {
    background: transparent; border-radius: 4px;
}
QLabel#DragHandle:hover { background: $hover; }
QFrame#PinnedDropIndicator {
    background: $accent; border: none; border-radius: 1px;
}
QTabWidget::pane { background: $panel; border: 1px solid $edge; border-radius: 8px; padding: 8px; }
QTabBar::tab { color: $muted; padding: 8px 12px; margin-right: 4px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $active; border-color: $accent; font-weight: 600; }
QListWidget, QTextBrowser, QPlainTextEdit, QLineEdit, QComboBox, QSpinBox, QMenu, QComboBox QAbstractItemView {
    background: $panel; color: $ink; border: 1px solid $edge; border-radius: 6px;
    selection-background-color: $tint; selection-color: $active; padding: 4px 8px; min-height: 22px;
}
QListWidget::item { padding: 3px; }
QListWidget::item:selected { background: $tint; color: $active; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus { border-color: $outline; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { background: $canvas; color: $muted; }
QCheckBox:disabled { color: $muted; }
QCheckBox { spacing: 6px; }
QCheckBox::indicator, QListWidget::indicator {
    width: 14px; height: 14px; border-radius: 4px;
    border: 1.5px solid $scroll; background: $canvas;
}
QCheckBox::indicator:hover, QListWidget::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background: $accent; border-color: $accent; }
QComboBox::drop-down, QSpinBox::up-button, QSpinBox::down-button {
    width: 22px; border: none; background: $hover; border-radius: 4px;
}
QComboBox::drop-down:hover, QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: $tint;
}
QMenu::item { padding: 6px 12px; border-radius: 4px; }
QMenu::item:selected { background: $tint; color: $active; }
QMenu::separator { height: 1px; background: $edge; margin: 4px; }
QMessageBox, QInputDialog { background: $canvas; color: $ink; }
QDialogButtonBox QPushButton, QMessageBox QPushButton, QInputDialog QPushButton {
    background: $panel; color: $ink; border: 1px solid $edge;
    border-radius: 7px; padding: 6px 14px; min-width: 72px;
}
QDialogButtonBox QPushButton:hover, QMessageBox QPushButton:hover, QInputDialog QPushButton:hover {
    border-color: $outline; background: $hover;
}
QDialogButtonBox QPushButton#PrimaryActionBtn, QMessageBox QPushButton#PrimaryActionBtn {
    background: $accent; color: $on; border: none; padding: 7px 16px;
    font-weight: 600; border-radius: 8px;
}
QDialogButtonBox QPushButton#PrimaryActionBtn:hover, QMessageBox QPushButton#PrimaryActionBtn:hover {
    background: $strong;
}
QDialogButtonBox QPushButton#PrimaryActionBtn:pressed, QMessageBox QPushButton#PrimaryActionBtn:pressed {
    background: $pressed;
}
QDialogButtonBox QPushButton#SecondaryActionBtn, QMessageBox QPushButton#SecondaryActionBtn {
    background: $panel; color: $ink; border: 1px solid $edge;
    border-radius: 7px; padding: 6px 14px;
}
QDialogButtonBox QPushButton#SecondaryActionBtn:hover, QMessageBox QPushButton#SecondaryActionBtn:hover {
    border-color: $outline; background: $hover;
}
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: $edge; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal { background: $accent; width: 14px; margin: -5px 0; border-radius: 7px; }
""")


_CUSTOM_QSS = Template("""
QWidget#RootContainer, QDialog#SettingsDialog { background: transparent; }
QLabel#SectionLabel, QLabel#StatusBar, QLabel#HintText, QLabel#EmptyHint, QTabBar::tab {
    background: $panel; color: $ink; border-radius: 6px;
}
QTabBar::tab { padding: 7px 13px; margin-right: 5px; margin-bottom: 4px; }
QLabel#SectionLabel { padding: 4px 3px; }
QLabel#StatusBar, QLabel#HintText { padding: 4px 8px; border-radius: 7px; }
QLabel#EmptyHint { border: 1px solid $edge; border-radius: 12px; padding: 20px 16px; }
QTabBar::tab:selected { background: $tint; color: $active; }
QPushButton#ItemCard { border-color: $edge; }
QPushButton#ItemCard[state="pasted"] { border-color: $done_border; }
QPushButton#ItemCard[state="pending"] { border-color: $queued_border; }
QPushButton#ItemCard[state="next"], QPushButton#ItemCard:hover { border-color: $outline; }
QPushButton#ItemCard[state="pasted"]:pressed, QPushButton#ItemCard[state="pending"]:pressed,
QPushButton#ItemCard[state="next"]:pressed { background: $hover; color: $ink; }
QPushButton#SecondaryActionBtn:disabled { background: $canvas; color: $muted; border: 1px dashed $edge; }
QListWidget, QTextBrowser { background: $panel; color: $ink; border: 1px solid $edge; }
QListWidget::item:selected { background: $tint; color: $active; }
QListWidget#DelimiterChipList { padding: 4px 6px; }
QListWidget#DelimiterChipList::item { background: transparent; color: $ink; border: none; padding: 0 5px; }
QListWidget#DelimiterChipList::item:hover { background: transparent; }
QListWidget#DelimiterChipList::item:selected { background: transparent; color: $active; }
""")

_ISLAND_RULES = Template("""
QFrame#HeaderBar { background: $canvas; border-color: transparent; }
QFrame#HistoryGroup, QFrame#PinnedGroup, QTabWidget::pane {
    background: $panel; border: 1px solid transparent; border-radius: 15px;
}
QFrame#PinnedGroup { border: 1px solid $outline; }
QPushButton#ItemCard { border-radius: 10px; }
""")


def _rgba(hex_color: str, alpha: int) -> str:
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


_TRANSLUCENT_QSS = Template("""
QFrame#HeaderBar, QFrame#HistoryGroup, QFrame#PinnedGroup, QTabWidget::pane { background: $panel_a; }
QLabel#SectionLabel, QLabel#StatusBar, QLabel#HintText, QLabel#EmptyHint, QTabBar::tab { background: $panel_a; }
QTabBar::tab:hover { background: $hover_a; }
QTabBar::tab:selected { background: $tint_a; }
QPushButton#HeaderIconBtn:hover { background: $hover_a; }
QPushButton#HeaderIconBtn:checked { background: $tint_a; }
QPushButton#HeaderIconBtn[listen="true"]:checked { background: $mint_a; }
QPushButton#PillBtn, QPushButton#PostKeyBtn, QPushButton#SecondaryActionBtn { background: $panel_a; }
QPushButton#PillBtn:hover, QPushButton#PostKeyBtn:hover, QPushButton#SecondaryActionBtn:hover { background: $hover_a; }
QPushButton#PillBtn:checked, QPushButton#PostKeyBtn:checked { background: $tint_a; }
QPushButton#PrimaryActionBtn { background: $accent_a; color: $primary_on; }
QPushButton#PrimaryActionBtn:hover { background: $strong_a; }
QPushButton#PrimaryActionBtn:pressed { background: $pressed_a; }
QPushButton#ItemCard { background: $canvas_a; }
QPushButton#ItemCard[state="next"] { background: $tint_a; }
QPushButton#ItemCard[state="pasted"] { background: $mint_a; }
QPushButton#ItemCard[state="pending"] { background: $waiting_a; }
QPushButton#ItemCard:pressed,
QPushButton#ItemCard[state="pasted"]:pressed,
QPushButton#ItemCard[state="pending"]:pressed,
QPushButton#ItemCard[state="next"]:pressed { background: $hover_a; }
QPushButton#CardEditBtn:hover, QPushButton#CardPinBtn:hover, QLabel#DragHandle:hover { background: $hover_a; }
QPushButton#CardEditBtn:pressed, QPushButton#CardPinBtn:pressed, QPushButton#CardPinBtn[pinned="true"] { background: $tint_a; }
QPushButton#SecondaryActionBtn:disabled { background: $canvas_a; }
QListWidget, QTextBrowser, QPlainTextEdit, QLineEdit, QComboBox, QSpinBox { background: $panel_a; }
QFrame#InlineSearchBox { background: $panel_a; }
QLineEdit#InlineSearchInput { background: transparent; }
QComboBox QAbstractItemView, QMenu, QFrame#CardPreviewPopup { background: $panel; }
QPlainTextEdit#CardPreviewText { background: transparent; }
""")


def get_stylesheet(theme: str, appearance=None) -> str:
    colors = palette(theme, appearance)
    rules = _QSS.substitute(colors)
    is_custom = _is_custom_key(theme)
    preset = builtin_appearance(theme) if not is_custom else None
    if is_custom or preset is not None:
        parsed = Appearance.from_value(appearance) if is_custom else preset
        base_theme = 'dark' if parsed.dark_base else 'light'
        base = BUILTINS[base_theme][1]
        done_border = base['done'] if is_custom else colors['done']
        queued_border = base['queued'] if is_custom else colors['queued']
        rules += _CUSTOM_QSS.substitute(colors, done_border=done_border, queued_border=queued_border)
        if is_islands(theme):
            rules += _ISLAND_RULES.substitute(colors)
        alpha = round(parsed.control_opacity * 255)
        if alpha < 255:
            rules += _TRANSLUCENT_QSS.substitute(
                panel=colors['panel'],
                panel_a=_rgba(colors['panel'], alpha),
                canvas_a=_rgba(colors['canvas'], alpha),
                hover_a=_rgba(colors['hover'], alpha),
                tint_a=_rgba(colors['tint'], alpha),
                mint_a=_rgba(colors['mint'], alpha),
                waiting_a=_rgba(colors['waiting'], alpha),
                accent_a=_rgba(colors['accent'], alpha),
                strong_a=_rgba(colors['strong'], alpha),
                pressed_a=_rgba(colors['pressed'], alpha),
                primary_on=colors['on'] if parsed.control_opacity >= 0.5 else colors['ink'],
            )
    elif is_islands(theme):
        rules += _ISLAND_RULES.substitute(colors)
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
