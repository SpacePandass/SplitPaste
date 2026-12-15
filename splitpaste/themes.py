"""Built-in palettes and validated, local JSON themes."""

import json
import re
from pathlib import Path

from splitpaste.storage import get_app_data_dir, write_json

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

BUILTINS = {
    "light": ("白色主题 (Light)", _LIGHT),
    "dark": ("深色主题 (Dark)", _DARK),
    "azur": ("Azur", _AZUR),
    "azur_blue": ("Azur Blue", _AZUR_BLUE),
    "islands_azur": ("[Islands] Azur", dict(_AZUR, canvas="#26282d", action="#26282d")),
    "islands_azur_blue": ("[Islands] Azur Blue", dict(_AZUR_BLUE, canvas="#2a363e")),
}


THEMES = BUILTINS.copy()
_ISLANDS = {key for key in BUILTINS if key.startswith('islands_')}


def palette(theme: str) -> dict[str, str]:
    return THEMES.get(theme, THEMES["light"])[1]


def is_islands(theme: str) -> bool:
    return theme in _ISLANDS


def _read_theme(path: Path) -> dict:
    try:
        if path.stat().st_size > 65536:
            raise ValueError("主题文件不能超过 64 KB")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise ValueError("请使用 UTF-8 编码的有效 JSON 文件") from exc
    if not isinstance(data, dict):
        raise ValueError("主题必须是 JSON 对象")
    key = data.get("id")
    if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", key):
        raise ValueError("主题 ID 须以小写字母开头，限 48 位小写字母、数字、下划线或短横线")
    if key in BUILTINS:
        raise ValueError("不能使用内置主题的 ID")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 48 or not name.isprintable():
        raise ValueError("请填写 1 到 48 个字符的主题名称")
    if data.get("variant", "standard") not in ("standard", "islands"):
        raise ValueError("样式仅支持 standard 或 islands")
    colors = data.get("palette")
    if not isinstance(colors, dict):
        raise ValueError("缺少 palette 色板")
    missing = _LIGHT.keys() - colors.keys()
    if missing:
        raise ValueError("缺少颜色字段 " + "、".join(sorted(missing)))
    if colors.keys() != _LIGHT.keys():
        raise ValueError("色板含未知字段，请对照示例主题")
    for field, value in colors.items():
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError(f"{field} 必须是 #RRGGBB 颜色")
    return data


def reload_themes() -> list[str]:
    directory = get_app_data_dir() / "themes"
    THEMES.clear()
    THEMES.update(BUILTINS)
    _ISLANDS.intersection_update(BUILTINS)
    errors = []
    try:
        directory.mkdir(parents=True, exist_ok=True)
        files = sorted(directory.glob("*.json"))
    except OSError:
        return ["无法访问主题目录，已使用内置主题"]
    for path in files:
        try:
            data = _read_theme(path)
            key = data["id"]
            if key in THEMES:
                raise ValueError("主题 ID 重复")
            THEMES[key] = (data["name"].strip(), data["palette"])
            if data.get("variant") == "islands":
                _ISLANDS.add(key)
        except (OSError, ValueError) as exc:
            errors.append(f"{path.name} 加载失败（{exc}）")
    return errors


def import_theme(path: Path) -> str:
    data = _read_theme(path)
    key = data["id"]
    target = get_app_data_dir() / "themes" / f"theme-{key}.json"
    reload_themes()
    if key in THEMES or target.exists():
        raise ValueError("主题 ID 或文件已存在，请更换 ID 后再导入")
    write_json(target, data)
    reload_themes()
    if key not in THEMES:
        raise ValueError("无法加载导入的主题，请检查主题目录")
    return key
