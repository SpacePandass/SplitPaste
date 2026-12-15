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
    """Copy missing SplitPaste data only, leaving the original files intact."""
    if legacy is None:
        legacy = (Path(sys.executable).parent if getattr(sys, "frozen", False)
                  else Path(__file__).resolve().parent.parent)
    errors = []
    for name in ("settings.json", "history.json"):
        source = legacy / name
        target = get_app_data_dir() / name
        try:
            if target.exists() or not source.is_file():
                continue
            data = json.loads(source.read_text(encoding="utf-8-sig"))
            # A desktop or downloads folder may contain unrelated JSON files.
            if name == "settings.json":
                if not isinstance(data, dict) or not {"theme", "split_comma", "auto_listen"}.intersection(data):
                    continue
            elif not isinstance(data, list) or not all(
                isinstance(item, dict) and isinstance(item.get("raw_text"), str) for item in data
            ):
                continue
            write_json(target, data)
        except (OSError, ValueError, RecursionError):
            errors.append(f"{name} 迁移失败，原文件已保留")
    return errors
