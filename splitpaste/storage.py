"""Shared per-user storage and compatibility with pre-migration installs."""

import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


def get_app_data_dir() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / "SplitPaste"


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


def migrate_legacy_data(legacy: Path | None = None) -> list[str]:
    """Copy legacy preferences only. Never rehydrate legacy clipboard history at startup."""
    if legacy is None:
        legacy = (Path(sys.executable).parent if getattr(sys, "frozen", False)
                  else Path(__file__).resolve().parent.parent)
    source = legacy / "settings.json"
    target = get_app_data_dir() / "settings.json"
    try:
        if target.exists() or not source.is_file():
            return []
        data = json.loads(source.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and {"theme", "split_comma", "auto_listen"}.intersection(data):
            # Legacy settings must not turn on unattended history collection.
            data.update(persist_history=False, import_system_history=False)
            write_json(target, data)
    except (OSError, ValueError, RecursionError):
        return ["旧版设置迁移失败，原文件已保留"]
    return []


def legacy_history_marker() -> Path:
    return get_app_data_dir() / "legacy-history-imported.json"


def read_legacy_history(source: Path, limit: int) -> list[dict]:
    """Read a deliberately chosen legacy history file, not a configured path scan."""
    if source.resolve() == (get_app_data_dir() / "history.json").resolve():
        raise ValueError("请选择旧版的 history.json，不是当前历史文件")
    if source.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("历史文件过大")
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list) or not all(
        isinstance(item, dict) and isinstance(item.get("raw_text"), str) for item in data
    ):
        raise ValueError("不是有效的 SplitPaste 历史文件")
    return data[:limit]
