"""Persistent configuration management for SplitPaste."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from splitpaste.appearance import Appearance
from splitpaste.splitter import DEFAULT_TEXT_LIMIT, SplitOptions
from splitpaste.storage import get_app_data_dir, write_json
from splitpaste.themes import CUSTOM_THEME, THEMES


@dataclass
class AppConfig:
    """User-configurable settings for SplitPaste."""

    # Appearance
    theme: str = "light"
    custom_shared: bool = True
    custom_independent_initialized: bool = False
    main_appearance: Appearance = field(default_factory=Appearance)
    settings_appearance: Appearance = field(default_factory=Appearance)
    opacity: float = 1.0  # 0.5 ~ 1.0
    always_on_top: bool = True
    remember_position: bool = True
    edge_click_to_open: bool = False
    close_action: str = "minimize"  # "minimize" | "exit"
    window_x: int | None = None
    window_y: int | None = None
    window_width: int = 316
    window_height: int = 480

    # Splitting
    split_comma: bool = True
    split_semicolon: bool = True
    split_space: bool = False
    split_tab: bool = False
    split_newline: bool = True
    custom_delimiters: str | dict[str, bool] = ""
    text_limit: int = DEFAULT_TEXT_LIMIT
    custom_enabled: bool = True
    custom_literal: bool = False
    strip_items: bool = True
    ignore_empty: bool = True
    auto_listen: bool = True
    ocr_engine: str = "off"  # "off" | "rapidocr" | "windows"
    ocr_clipboard_image: bool = False
    max_history: int = 50
    persist_history: bool = False
    import_system_history: bool = False

    # Paste & navigation
    post_key: str = "tab"  # "tab" | "enter" | "down" | "right" | "none"
    click_delay_ms: int = 35
    paste_delay_ms: int = 60
    excel_preview: bool = True

    # Global hotkeys
    enable_hotkeys: bool = True
    hotkey_paste_next: str = "Ctrl+Alt+V"
    hotkey_split_clip: str = "Ctrl+Alt+S"

    def delimiter_states(self) -> dict[str, bool]:
        values = self.custom_delimiters
        if isinstance(values, dict):
            return {key: enabled is True for key, enabled in values.items() if isinstance(key, str) and key}
        if isinstance(values, str) and values:
            return dict.fromkeys([values] if self.custom_literal else values, self.custom_enabled)
        return {}

    def to_split_options(self) -> SplitOptions:
        return SplitOptions(
            comma=self.split_comma,
            semicolon=self.split_semicolon,
            space=self.split_space,
            tab=self.split_tab,
            newline=self.split_newline,
            custom_delimiters=tuple(k for k, enabled in self.delimiter_states().items() if enabled),
            text_limit=self.text_limit,
            strip_items=self.strip_items,
            ignore_empty=self.ignore_empty,
        )

    def sanitized(self) -> AppConfig:
        """Clamp numeric and enum fields to safe ranges."""
        valid_theme = isinstance(self.theme, str) and (self.theme in THEMES or self.theme == CUSTOM_THEME)
        theme = self.theme if valid_theme else "light"
        opacity = min(1.0, max(0.5, float(self.opacity)))
        close_action = self.close_action if self.close_action in ("minimize", "exit") else "minimize"
        ocr_engine = self.ocr_engine if self.ocr_engine in ("off", "rapidocr", "windows") else "off"
        auto_ocr = ocr_engine != "off" and self.ocr_clipboard_image is True
        post_key = self.post_key if self.post_key in ("tab", "enter", "down", "right", "none") else "tab"
        click_delay_ms = min(300, max(10, int(self.click_delay_ms)))
        paste_delay_ms = min(500, max(10, int(self.paste_delay_ms)))
        max_history = min(300, max(5, int(self.max_history)))
        width = max(276, int(self.window_width))
        height = max(300, int(self.window_height))
        return AppConfig(
            theme=theme,
            custom_shared=self.custom_shared is True,
            custom_independent_initialized=self.custom_independent_initialized is True or self.custom_shared is False,
            main_appearance=Appearance.from_value(self.main_appearance),
            settings_appearance=Appearance.from_value(self.settings_appearance),
            opacity=opacity,
            always_on_top=bool(self.always_on_top),
            remember_position=bool(self.remember_position),
            edge_click_to_open=self.edge_click_to_open is True,
            close_action=close_action,
            window_x=self.window_x if isinstance(self.window_x, int) else None,
            window_y=self.window_y if isinstance(self.window_y, int) else None,
            window_width=width,
            window_height=height,
            split_comma=bool(self.split_comma),
            split_semicolon=bool(self.split_semicolon),
            split_space=bool(self.split_space),
            split_tab=bool(self.split_tab),
            split_newline=bool(self.split_newline),
            custom_delimiters=self.custom_delimiters if isinstance(self.custom_delimiters, str) else self.delimiter_states(),
            text_limit=max(1, min(1_000_000, int(self.text_limit))),
            custom_enabled=bool(self.custom_enabled),
            custom_literal=bool(self.custom_literal),
            strip_items=bool(self.strip_items),
            ignore_empty=bool(self.ignore_empty),
            auto_listen=self.auto_listen is True,
            ocr_engine=ocr_engine,
            ocr_clipboard_image=auto_ocr,
            max_history=max_history,
            persist_history=self.persist_history is True,
            import_system_history=self.import_system_history is True,
            post_key=post_key,
            click_delay_ms=click_delay_ms,
            paste_delay_ms=paste_delay_ms,
            excel_preview=self.excel_preview is True,
            enable_hotkeys=bool(self.enable_hotkeys),
            hotkey_paste_next=str(self.hotkey_paste_next).strip() or "Ctrl+Alt+V",
            hotkey_split_clip=str(self.hotkey_split_clip).strip() or "Ctrl+Alt+S",
        )

    def appearance_for(self, window: str) -> Appearance:
        value = self.main_appearance if self.custom_shared or window == 'main' else self.settings_appearance
        return Appearance.from_value(value)


def load_config(path: Path | None = None, *, notices: list[str] | None = None) -> AppConfig:
    """Load settings from JSON file, falling back to defaults on error."""
    target = path or get_app_data_dir() / "settings.json"
    if not target.exists():
        return AppConfig()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AppConfig()
        valid_names = {f.name for f in fields(AppConfig)}
        filtered = {k: v for k, v in raw.items() if k in valid_names}
        filtered.setdefault("split_tab", filtered.get("split_space", False))
        filtered.setdefault("excel_preview", False)  # Keep the behavior of older settings files.
        if "ocr_engine" not in filtered and filtered.get("ocr_clipboard_image") is True:
            filtered["ocr_engine"] = "windows"
        config = AppConfig(**filtered).sanitized()
        if notices is not None and raw.get("theme", "light") != config.theme:
            notices.append("原主题缺失或损坏，已切换到白色主题")
        return config
    except Exception:
        return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Persist settings to JSON file."""
    target = path or get_app_data_dir() / "settings.json"
    clean = config.sanitized()
    write_json(target, asdict(clean))
