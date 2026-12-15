"""Persistent configuration management for SplitPaste."""

from __future__ import annotations

import json
import os
import sys
from tempfile import NamedTemporaryFile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from splitpaste.splitter import SplitOptions
from splitpaste.styles import THEMES
from splitpaste.appearance import Appearance


def get_app_data_dir() -> Path:
    """Return a writable directory for settings.json and history.json.

    In frozen (.exe) mode, prefers the executable's directory (portable mode)
    and falls back to %APPDATA%\\SplitPaste if that folder is read-only.
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        try:
            probe = exe_dir / ".splitpaste_write_test"
            probe.write_text("", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return exe_dir
        except OSError:
            appdata = os.environ.get("APPDATA")
            base = Path(appdata) if appdata else Path.home()
            return base / "SplitPaste"
    return Path(__file__).resolve().parent.parent


DEFAULT_CONFIG_PATH = get_app_data_dir() / "settings.json"


def write_json(target: Path, payload: object) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=target.parent, mode="w", encoding="utf-8", delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
        temp.replace(target)
    except Exception:
        temp.unlink(missing_ok=True)
        raise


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
    custom_delimiters: str = ""
    strip_items: bool = True
    ignore_empty: bool = True
    auto_listen: bool = True
    max_history: int = 50
    persist_history: bool = False
    import_system_history: bool = False

    # Paste & navigation
    post_key: str = "tab"  # "tab" | "enter" | "down" | "right" | "none"
    click_delay_ms: int = 35
    paste_delay_ms: int = 60

    # Global hotkeys
    enable_hotkeys: bool = True
    hotkey_paste_next: str = "Ctrl+Alt+V"
    hotkey_split_clip: str = "Ctrl+Alt+S"

    def to_split_options(self) -> SplitOptions:
        return SplitOptions(
            comma=self.split_comma,
            semicolon=self.split_semicolon,
            space=self.split_space,
            tab=self.split_tab,
            newline=self.split_newline,
            custom_delimiters=self.custom_delimiters,
            strip_items=self.strip_items,
            ignore_empty=self.ignore_empty,
        )

    def sanitized(self) -> AppConfig:
        """Clamp numeric and enum fields to safe ranges."""
        theme = self.theme if isinstance(self.theme, str) and self.theme in (*THEMES, "custom") else "light"
        opacity = min(1.0, max(0.5, float(self.opacity)))
        close_action = self.close_action if self.close_action in ("minimize", "exit") else "minimize"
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
            custom_delimiters=str(self.custom_delimiters),
            strip_items=bool(self.strip_items),
            ignore_empty=bool(self.ignore_empty),
            auto_listen=self.auto_listen is True,
            max_history=max_history,
            persist_history=self.persist_history is True,
            import_system_history=self.import_system_history is True,
            post_key=post_key,
            click_delay_ms=click_delay_ms,
            paste_delay_ms=paste_delay_ms,
            enable_hotkeys=bool(self.enable_hotkeys),
            hotkey_paste_next=str(self.hotkey_paste_next).strip() or "Ctrl+Alt+V",
            hotkey_split_clip=str(self.hotkey_split_clip).strip() or "Ctrl+Alt+S",
        )

    def appearance_for(self, window: str) -> Appearance:
        value = self.main_appearance if self.custom_shared or window == 'main' else self.settings_appearance
        return Appearance.from_value(value)


def load_config(path: Path | None = None) -> AppConfig:
    """Load settings from JSON file, falling back to defaults on error."""
    target = path or DEFAULT_CONFIG_PATH
    if not target.exists():
        return AppConfig()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AppConfig()
        valid_names = {f.name for f in fields(AppConfig)}
        filtered = {k: v for k, v in raw.items() if k in valid_names}
        filtered.setdefault("split_tab", filtered.get("split_space", False))
        return AppConfig(**filtered).sanitized()
    except Exception:
        return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Persist settings to JSON file."""
    target = path or DEFAULT_CONFIG_PATH
    clean = config.sanitized()
    write_json(target, asdict(clean))
