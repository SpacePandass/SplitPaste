"""Built-in palettes and validated, local JSON themes."""

import json
import re
import sys
from pathlib import Path

from splitpaste.appearance import Appearance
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


CUSTOM_THEME = "custom"


def _theme_asset(filename: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return str(base / "assets" / "themes" / filename)


def _make_light_preset(
    *, canvas: str, panel: str, ink: str, muted: str, edge: str, hover: str,
    accent: str, strong: str, pressed: str, tint: str, outline: str, active: str,
    scroll: str,
) -> dict[str, str]:
    return dict(
        canvas=canvas, panel=panel, ink=ink, muted=muted, edge=edge, hover=hover,
        accent=accent, strong=strong, pressed=pressed, on="#FFFFFF",
        tint=tint, outline=outline, active=active,
        done="#08745D", mint="#DDF7F0", danger="#BC344B", rose="#FFE6EB",
        scroll=scroll, queued="#92500A", waiting="#FFF2D6",
    )


def _make_dark_preset(
    *, canvas: str, panel: str, ink: str, muted: str, edge: str, hover: str,
    accent: str, strong: str, pressed: str, on: str, tint: str, outline: str,
    active: str, scroll: str,
) -> dict[str, str]:
    return dict(
        canvas=canvas, panel=panel, ink=ink, muted=muted, edge=edge, hover=hover,
        accent=accent, strong=strong, pressed=pressed, on=on,
        tint=tint, outline=outline, active=active,
        done="#6CE4C1", mint="#183D39", danger="#FF9CAD", rose="#482736",
        scroll=scroll, queued="#FFD185", waiting="#45351E",
    )


_PRESET_SPECS: list[tuple[str, str, dict[str, str], str, float, float, bool]] = [
    (
        "rose_sketch", "粉黛速写 (Rose Sketch)",
        _make_light_preset(
            canvas="#FBF4F6", panel="#FFFFFF", ink="#331B24", muted="#6E4E5A",
            edge="#E8CFD7", hover="#F5E4EA", accent="#B83B5E", strong="#9E2D4D",
            pressed="#82213D", tint="#FCE8EE", outline="#DF8DA4", active="#9E2D4D",
            scroll="#D2AEB9",
        ),
        "rose_sketch.png", 0.84, 3.0, True,
    ),
    (
        "crimson_anime", "绯红暗影 (Crimson Shadow)",
        _make_dark_preset(
            canvas="#161013", panel="#23191E", ink="#FBF2F4", muted="#CCAAB2",
            edge="#4D323A", hover="#322228", accent="#FF7582", strong="#FF949E",
            pressed="#E85866", on="#260A10", tint="#472029", outline="#D65A69",
            active="#FFB5BD", scroll="#6F4B55",
        ),
        "crimson_anime.jpg", 0.82, 2.0, True,
    ),
    (
        "silver_hairpin", "银灰少女 (Silver Hairpin)",
        _make_light_preset(
            canvas="#F3F5F8", panel="#FFFFFF", ink="#1E2430", muted="#576174",
            edge="#D4DAE4", hover="#E9EDF3", accent="#465C7A", strong="#364964",
            pressed="#28374D", tint="#E6ECF4", outline="#8CA0BC", active="#364964",
            scroll="#B3BDCB",
        ),
        "silver_hairpin.jpg", 0.85, 2.0, True,
    ),
    (
        "cobalt_portrait", "深海冷调 (Cobalt Chill)",
        _make_dark_preset(
            canvas="#0B1829", panel="#13253D", ink="#EEF5FF", muted="#A5BEDB",
            edge="#2A466B", hover="#1B3352", accent="#68B5FF", strong="#8AC6FF",
            pressed="#499DF0", on="#081C33", tint="#1B3B61", outline="#589BE0",
            active="#A3D2FF", scroll="#44658E",
        ),
        "cobalt_portrait.jpg", 0.82, 3.0, False,
    ),
    (
        "amber_noir", "琥珀微光 (Amber Noir)",
        _make_dark_preset(
            canvas="#171210", panel="#241C18", ink="#FBF4EE", muted="#CCB5A6",
            edge="#4A3930", hover="#322721", accent="#E5A97E", strong="#F0BF9B",
            pressed="#CC8D60", on="#26160B", tint="#422E22", outline="#C48960",
            active="#F5CBA9", scroll="#6B5447",
        ),
        "amber_noir.jpg", 0.82, 2.0, False,
    ),
    (
        "cozy_indoor", "静谧居家 (Cozy Indoor)",
        _make_dark_preset(
            canvas="#1B1E23", panel="#262A32", ink="#F3F5F8", muted="#B4BCC9",
            edge="#424956", hover="#323843", accent="#8FB2DC", strong="#ABC6E8",
            pressed="#7298C6", on="#101B29", tint="#2E3B4E", outline="#7697BF",
            active="#BCD4F0", scroll="#5D6677",
        ),
        "cozy_indoor.jpg", 0.84, 3.0, True,
    ),
    (
        "caramel_note", "焦糖便签 (Caramel Note)",
        _make_light_preset(
            canvas="#FAF5F0", panel="#FFFFFF", ink="#332319", muted="#6E5546",
            edge="#E5D3C5", hover="#F3E8DE", accent="#94542E", strong="#7B4322",
            pressed="#623318", tint="#F8EAE0", outline="#CE9B79", active="#7B4322",
            scroll="#CBB4A3",
        ),
        "caramel_note.jpg", 0.86, 3.0, True,
    ),
    (
        "tangerine_pop", "橘光俏皮 (Tangerine Pop)",
        _make_light_preset(
            canvas="#FCF6F0", panel="#FFFFFF", ink="#362012", muted="#73513B",
            edge="#EAD4C0", hover="#F7EADC", accent="#BF5206", strong="#A04203",
            pressed="#803301", tint="#FDECE0", outline="#E59862", active="#A04203",
            scroll="#D4B59A",
        ),
        "tangerine_pop.jpg", 0.85, 3.0, True,
    ),
    (
        "winter_chalet", "冬日木屋 (Winter Chalet)",
        _make_dark_preset(
            canvas="#1D1A18", panel="#2A2522", ink="#FAF4EE", muted="#C9BCB2",
            edge="#4D433D", hover="#38312D", accent="#F0B55B", strong="#F6C87F",
            pressed="#D99B3E", on="#261905", tint="#443522", outline="#C99649",
            active="#F9D59B", scroll="#6E6159",
        ),
        "winter_chalet.jpg", 0.84, 3.0, False,
    ),
    (
        "ghibli_sky", "晴空物语 (Ghibli Sky)",
        _make_light_preset(
            canvas="#F1F6FA", panel="#FFFFFF", ink="#16293B", muted="#4A647A",
            edge="#CBDCEB", hover="#E3EFF8", accent="#2165C0", strong="#1852A1",
            pressed="#113F80", tint="#E2EEFA", outline="#76A9E3", active="#1852A1",
            scroll="#A8C0D6",
        ),
        "ghibli_sky.jpg", 0.84, 2.0, True,
    ),
    (
        "azure_cartoon", "青空漫影 (Azure Toon)",
        _make_light_preset(
            canvas="#F2F7F9", panel="#FFFFFF", ink="#162C33", muted="#4A6670",
            edge="#CBE0E6", hover="#E2F0F4", accent="#0B7192", strong="#075B77",
            pressed="#04475E", tint="#DFF1F6", outline="#6BB4CA", active="#075B77",
            scroll="#A6C4CD",
        ),
        "azure_cartoon.jpg", 0.85, 3.0, True,
    ),
    (
        "wallstreet_pro", "商务金棕 (Executive Bronze)",
        _make_dark_preset(
            canvas="#1A1513", panel="#261F1C", ink="#FAF3EE", muted="#C8B6AC",
            edge="#4B3D37", hover="#342A26", accent="#E8A274", strong="#F2B892",
            pressed="#D08757", on="#261408", tint="#432F24", outline="#C4845C",
            active="#F6C9AA", scroll="#6B5950",
        ),
        "wallstreet_pro.jpg", 0.85, 3.0, False,
    ),
    (
        "meadow_puppy", "青草萌犬 (Meadow Puppy)",
        _make_light_preset(
            canvas="#F3F8F2", panel="#FFFFFF", ink="#1A2F1C", muted="#4A684D",
            edge="#CCE0CD", hover="#E4F1E5", accent="#2B7A34", strong="#206328",
            pressed="#174E1E", tint="#E2F4E4", outline="#79BC80", active="#206328",
            scroll="#A8C7AA",
        ),
        "meadow_puppy.jpg", 0.86, 3.0, True,
    ),
    (
        "spring_night", "春日夜色 (Spring Night)",
        _make_dark_preset(
            canvas="#17161A", panel="#232128", ink="#F6F4F9", muted="#BDB6C7",
            edge="#423D4B", hover="#2F2C36", accent="#DECBB8", strong="#EADCCF",
            pressed="#C4AE98", on="#241D15", tint="#39333E", outline="#AE9E90",
            active="#EFE4D8", scroll="#615A6B",
        ),
        "spring_night.jpg", 0.82, 2.0, True,
    ),
    (
        "coral_quote", "珊瑚手绘 (Coral Sketch)",
        _make_light_preset(
            canvas="#FDF4F3", panel="#FFFFFF", ink="#381A1A", muted="#744B4A",
            edge="#ECCBC9", hover="#F9E3E2", accent="#C43432", strong="#A62523",
            pressed="#881918", tint="#FDE6E5", outline="#E58987", active="#A62523",
            scroll="#D7ABA8",
        ),
        "coral_quote.jpg", 0.86, 3.0, True,
    ),
]


BUILTINS = {
    "light": ("白色主题 (Light)", _LIGHT),
    "dark": ("深色主题 (Dark)", _DARK),
    **{key: (label, colors) for key, label, colors, *_ in _PRESET_SPECS},
}

_BUILTIN_APPEARANCES: dict[str, Appearance] = {
    key: Appearance(
        image_path=_theme_asset(filename),
        opacity=1.0,
        control_opacity=control_opacity,
        blur=blur,
        font_color=colors["ink"],
        fit_mode="cover",
    )
    for key, _label, colors, filename, control_opacity, blur, _islands in _PRESET_SPECS
}
_BUILTIN_ISLANDS: set[str] = {
    key for key, *_rest, islands in _PRESET_SPECS if islands
}


THEMES = BUILTINS.copy()
_ISLANDS: set[str] = set(_BUILTIN_ISLANDS)


def palette(theme: str) -> dict[str, str]:
    return THEMES.get(theme, THEMES["light"])[1]


def builtin_appearance(theme: str) -> Appearance | None:
    return _BUILTIN_APPEARANCES.get(theme)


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
    if key in BUILTINS or key == CUSTOM_THEME:
        raise ValueError("不能使用内置主题或自定义模式的 ID")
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
    _ISLANDS.clear()
    _ISLANDS.update(_BUILTIN_ISLANDS)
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
