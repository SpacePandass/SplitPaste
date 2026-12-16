"""Persistent configuration management for SplitPaste."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from splitpaste.appearance import Appearance, CUSTOM_PRESET_PREFIX, CustomThemePreset
from splitpaste.splitter import DEFAULT_TEXT_LIMIT, SplitOptions
from splitpaste.storage import get_app_data_dir, write_json
from splitpaste.themes import CUSTOM_THEME, THEMES


@dataclass
class AppConfig:
    """User-configurable settings for SplitPaste."""

    # System
    language: str = "zh_CN"  # "zh_CN" | "en_US"
    auto_start: bool = False

    # Appearance
    theme: str = "light"
    custom_shared: bool = True
    custom_independent_initialized: bool = False
    main_appearance: Appearance = field(default_factory=Appearance)
    settings_appearance: Appearance = field(default_factory=Appearance)
    saved_custom_themes: list[CustomThemePreset] = field(default_factory=list)
    rotation_enabled: bool = False
    rotation_queue: list[str] = field(default_factory=list)
    rotation_trigger: str = "window_open"  # "window_open" | "interval"
    rotation_mode: str = "sequential"  # "sequential" | "random"
    rotation_interval_minutes: int = 30
    rotation_index: int = 0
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
    split_key_value: bool = False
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
            key_value=self.split_key_value,
            custom_delimiters=tuple(k for k, enabled in self.delimiter_states().items() if enabled),
            text_limit=self.text_limit,
            strip_items=self.strip_items,
            ignore_empty=self.ignore_empty,
        )

    def sanitized(self, *, notices: list[str] | None = None) -> AppConfig:
        """Repair malformed fields independently, preserving other preferences."""
        defaults = AppConfig()
        invalid: list[str] = []

        def fallback(name):
            invalid.append(name)
            return getattr(defaults, name)

        def number(name, convert, minimum, maximum=None):
            value = getattr(self, name)
            try:
                if isinstance(value, bool):
                    raise ValueError
                value = convert(value)
                if convert is float and not math.isfinite(value):
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                value = fallback(name)
            return max(minimum, value) if maximum is None else min(maximum, max(minimum, value))

        def coord(name):
            value = getattr(self, name)
            if value is None or type(value) is int:
                return value
            return fallback(name)

        def hotkey(name):
            value = getattr(self, name)
            return value.strip() if isinstance(value, str) and value.strip() else fallback(name)

        def finish(config):
            if invalid and notices is not None:
                notices.append("\u90e8\u5206\u8bbe\u7f6e\u65e0\u6548\uff0c\u4ec5\u8fd9\u4e9b\u5b57\u6bb5\u5df2\u6062\u590d\u9ed8\u8ba4\uff1a" + ", ".join(invalid))
            return config

        presets: list[CustomThemePreset] = []
        seen_ids: set[str] = set()
        if isinstance(self.saved_custom_themes, list):
            for item in self.saved_custom_themes:
                preset = CustomThemePreset.from_value(item)
                if preset.preset_id not in seen_ids:
                    seen_ids.add(preset.preset_id)
                    presets.append(preset)
        preset_keys = {preset.theme_key for preset in presets}
        valid_theme = isinstance(self.theme, str) and (
            self.theme in THEMES or self.theme == CUSTOM_THEME or self.theme in preset_keys
        )
        theme = self.theme if valid_theme else "light"
        queue: list[str] = []
        seen_queue: set[str] = set()
        if isinstance(self.rotation_queue, list):
            for key in self.rotation_queue:
                if (
                    isinstance(key, str)
                    and key not in seen_queue
                    and (key in THEMES or key == CUSTOM_THEME or key in preset_keys)
                ):
                    seen_queue.add(key)
                    queue.append(key)
        rotation_trigger = self.rotation_trigger if self.rotation_trigger in ("window_open", "interval") else "window_open"
        rotation_mode = self.rotation_mode if self.rotation_mode in ("sequential", "random") else "sequential"
        rotation_interval_minutes = number("rotation_interval_minutes", int, 1, 1440)
        rotation_index = number("rotation_index", int, 0)
        language = self.language if self.language in ("zh_CN", "en_US") else "zh_CN"
        opacity = number("opacity", float, 0.5, 1.0)
        close_action = self.close_action if self.close_action in ("minimize", "exit") else "minimize"
        ocr_engine = self.ocr_engine if self.ocr_engine in ("off", "rapidocr", "windows") else "off"
        auto_ocr = ocr_engine != "off" and self.ocr_clipboard_image is True
        post_key = self.post_key if self.post_key in ("tab", "enter", "down", "right", "none") else "tab"
        click_delay_ms = number("click_delay_ms", int, 10, 300)
        paste_delay_ms = number("paste_delay_ms", int, 10, 500)
        max_history = number("max_history", int, 5, 300)
        width = number("window_width", int, 276)
        height = number("window_height", int, 300)
        return finish(AppConfig(
            language=language,
            auto_start=self.auto_start is True,
            theme=theme,
            custom_shared=self.custom_shared is True,
            custom_independent_initialized=self.custom_independent_initialized is True or self.custom_shared is False,
            main_appearance=Appearance.from_value(self.main_appearance),
            settings_appearance=Appearance.from_value(self.settings_appearance),
            saved_custom_themes=presets,
            rotation_enabled=self.rotation_enabled is True,
            rotation_queue=queue,
            rotation_trigger=rotation_trigger,
            rotation_mode=rotation_mode,
            rotation_interval_minutes=rotation_interval_minutes,
            rotation_index=rotation_index,
            opacity=opacity,
            always_on_top=bool(self.always_on_top),
            remember_position=bool(self.remember_position),
            edge_click_to_open=self.edge_click_to_open is True,
            close_action=close_action,
            window_x=coord("window_x"),
            window_y=coord("window_y"),
            window_width=width,
            window_height=height,
            split_comma=bool(self.split_comma),
            split_semicolon=bool(self.split_semicolon),
            split_space=bool(self.split_space),
            split_tab=bool(self.split_tab),
            split_newline=bool(self.split_newline),
            split_key_value=self.split_key_value is True,
            custom_delimiters=self.custom_delimiters if isinstance(self.custom_delimiters, str) else self.delimiter_states(),
            text_limit=number("text_limit", int, 1, 1_000_000),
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
            hotkey_paste_next=hotkey("hotkey_paste_next"),
            hotkey_split_clip=hotkey("hotkey_split_clip"),
        ))

    def find_custom_preset(self, theme_or_id: str) -> CustomThemePreset | None:
        if not isinstance(theme_or_id, str):
            return None
        pid = theme_or_id[len(CUSTOM_PRESET_PREFIX):] if theme_or_id.startswith(CUSTOM_PRESET_PREFIX) else theme_or_id
        for preset in self.saved_custom_themes:
            if preset.preset_id == pid:
                return preset
        return None

    def is_custom_theme(self, theme: str | None = None) -> bool:
        key = self.theme if theme is None else theme
        return key == CUSTOM_THEME or self.find_custom_preset(key) is not None

    def appearance_for(self, window: str, theme: str | None = None) -> Appearance:
        key = self.theme if theme is None else theme
        preset = self.find_custom_preset(key)
        if preset is not None:
            value = preset.main_appearance if preset.custom_shared or window == 'main' else preset.settings_appearance
            return Appearance.from_value(value)
        value = self.main_appearance if self.custom_shared or window == 'main' else self.settings_appearance
        return Appearance.from_value(value)

    def theme_label(self, theme_key: str) -> str:
        if theme_key == CUSTOM_THEME:
            return "自定义"
        preset = self.find_custom_preset(theme_key)
        if preset is not None:
            return f"自定义 · {preset.name}"
        if theme_key in THEMES:
            return THEMES[theme_key][0]
        return theme_key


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
        config = AppConfig(**filtered).sanitized(notices=notices)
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
