"""Generate SplitPaste logo and Argus-style animated feature SVGs (light & dark)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "docs" / "images"
FEATURES_DIR = IMG_DIR / "features"

FONT_STACK = (
    "'Segoe UI Variable Text','Segoe UI','PingFang SC','Microsoft YaHei UI',"
    "'Microsoft YaHei','Noto Sans CJK SC',system-ui,-apple-system,sans-serif"
)

THEMES = {
    "light": {
        "frame_bg": "#F5F6FA",
        "frame_stroke": "rgba(32,36,58,0.13)",
        "panel": "#FFFFFF",
        "panel_alt": "#F8F9FC",
        "ink": "#20243A",
        "muted": "#586176",
        "subtle": "#8C93A6",
        "edge": "#DDE1ED",
        "hover": "#EBEDF6",
        "accent": "#5545D9",
        "accent_soft": "#EEEBFF",
        "outline": "#9388F4",
        "active_ink": "#4736BC",
        "on": "#FFFFFF",
        "done": "#08745D",
        "mint": "#DDF7F0",
        "mint_edge": "#7BD8BE",
        "excel": "#1F8F4E",
        "excel_soft": "#E5F6EC",
        "warn_bg": "#FFF2D6",
        "warn_ink": "#92500A",
        "warn_edge": "#F0C36D",
        "desktop_bg": "#E8ECF6",
        "window_bar": "#EDF0F7",
        "cursor_fill": "#FFFFFF",
        "cursor_stroke": "#1B1C22",
        "ripple": "#5545D9",
    },
    "dark": {
        "frame_bg": "#141622",
        "frame_stroke": "rgba(255,255,255,0.12)",
        "panel": "#1F2232",
        "panel_alt": "#1A1D2B",
        "ink": "#F2F3FC",
        "muted": "#ACB3CA",
        "subtle": "#7D85A0",
        "edge": "#353A51",
        "hover": "#2A2E44",
        "accent": "#ABA1FF",
        "accent_soft": "#332E59",
        "outline": "#8376DE",
        "active_ink": "#C8C0FF",
        "on": "#171432",
        "done": "#6CE4C1",
        "mint": "#183D39",
        "mint_edge": "#2E7D6B",
        "excel": "#3AC478",
        "excel_soft": "#193A2B",
        "warn_bg": "#45351E",
        "warn_ink": "#FFD185",
        "warn_edge": "#8A6732",
        "desktop_bg": "#0E1019",
        "window_bar": "#25293C",
        "cursor_fill": "#FFFFFF",
        "cursor_stroke": "#0D0E14",
        "ripple": "#ABA1FF",
    },
}


def generate_logo_svg() -> str:
    """Exact vector version of splitpaste/icons.py logo()."""
    return """<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 64 64" role="img" aria-label="SplitPaste Logo">
  <title>SplitPaste</title>
  <defs>
    <linearGradient id="sp-bg" x1="8" y1="0" x2="52" y2="64" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#7466FF"/>
      <stop offset="100%" stop-color="#3530CA"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="62" height="62" rx="15" fill="url(#sp-bg)"/>
  <rect x="13" y="14" width="38" height="15" rx="4" fill="#FFFFFF"/>
  <rect x="13" y="35" width="17" height="15" rx="4" fill="#FFFFFF"/>
  <path d="M37 42.5H51M45 35.5L52 42.5L45 49.5" fill="none" stroke="#80FFDC" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def _wrap_svg(title: str, css: str, body: str, c: dict[str, str]) -> str:
    base_css = (
        f"text{{font-family:{FONT_STACK};font-variant-numeric:tabular-nums}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="440" height="260" '
        f'viewBox="0 0 440 260" role="img" aria-label="{title}">'
        f"<title>{title}</title>"
        f"<style>{base_css}{css}</style>"
        f'<rect x="0.5" y="0.5" width="439" height="259" rx="12" '
        f'fill="{c["frame_bg"]}" stroke="{c["frame_stroke"]}" stroke-width="1"/>'
        f"{body}</svg>"
    )


def _mini_logo(x: float, y: float, size: float = 16, grad_id: str = "lg") -> str:
    scale = size / 64.0
    return (
        f'<defs><linearGradient id="{grad_id}" x1="8" y1="0" x2="52" y2="64" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0%" stop-color="#7466FF"/><stop offset="100%" stop-color="#3530CA"/>'
        f"</linearGradient></defs>"
        f'<g transform="translate({x} {y}) scale({scale:.4f})">'
        f'<rect x="1" y="1" width="62" height="62" rx="15" fill="url(#{grad_id})"/>'
        f'<rect x="13" y="14" width="38" height="15" rx="4" fill="#FFF"/>'
        f'<rect x="13" y="35" width="17" height="15" rx="4" fill="#FFF"/>'
        f'<path d="M37 42.5H51M45 35.5L52 42.5L45 49.5" fill="none" stroke="#80FFDC" '
        f'stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/></g>'
    )


def _cursor_path(c: dict[str, str]) -> str:
    return (
        f'<path d="M0 0v15.5l3.9-3.5 2.4 5.6 2.3-1-2.4-5.5h5.2z" '
        f'fill="{c["cursor_fill"]}" stroke="{c["cursor_stroke"]}" '
        f'stroke-width="1.15" stroke-linejoin="round"/>'
    )


# ---------------------------------------------------------------------------
# 1. Split & Sequential Paste (智能拆分与逐项粘贴)
# ---------------------------------------------------------------------------
def build_split_paste(mode: str) -> str:
    c = THEMES[mode]
    # 9s loop:
    # 0-12%: Card 1 active, Form field 1 focused
    # 15%: Click paste -> Field 1 filled "林小雨", Card 1 -> mint check, Card 2 active, Field 2 focused
    # 40%: Click paste -> Field 2 filled "A-204", Card 2 -> mint check, Card 3 active, Field 3 focused
    # 65%: Click paste -> Field 3 filled "lin@example.test", Card 3 -> mint check
    # 92-100%: Reset smoothly
    css = """
    @keyframes c1_act{0%,14%{opacity:1}17%,92%{opacity:0}96%,100%{opacity:1}}
    @keyframes c1_done{0%,15%{opacity:0}18%,91%{opacity:1}95%,100%{opacity:0}}
    @keyframes c2_act{0%,16%{opacity:0}19%,39%{opacity:1}42%,100%{opacity:0}}
    @keyframes c2_done{0%,40%{opacity:0}43%,91%{opacity:1}95%,100%{opacity:0}}
    @keyframes c3_act{0%,41%{opacity:0}44%,64%{opacity:1}67%,100%{opacity:0}}
    @keyframes c3_done{0%,65%{opacity:0}68%,91%{opacity:1}95%,100%{opacity:0}}
    @keyframes f1_val{0%,15%{opacity:0}18%,91%{opacity:1}95%,100%{opacity:0}}
    @keyframes f2_val{0%,40%{opacity:0}43%,91%{opacity:1}95%,100%{opacity:0}}
    @keyframes f3_val{0%,65%{opacity:0}68%,91%{opacity:1}95%,100%{opacity:0}}
    @keyframes focus_box{
      0%,16%{transform:translate(0px,0px);opacity:1}
      19%,41%{transform:translate(0px,54px);opacity:1}
      44%,66%{transform:translate(0px,108px);opacity:1}
      69%,92%{transform:translate(0px,108px);opacity:0}
      96%,100%{transform:translate(0px,0px);opacity:1}
    }
    @keyframes tab_badge{
      0%,15%{opacity:0;transform:translateY(4px)}
      18%,25%{opacity:1;transform:translateY(0)}
      29%,40%{opacity:0;transform:translateY(4px)}
      43%,50%{opacity:1;transform:translateY(0)}
      54%,100%{opacity:0;transform:translateY(4px)}
    }
    @keyframes btn_press{
      0%,13%,18%,38%,43%,63%,68%,100%{transform:scale(1)}
      15%,40%,65%{transform:scale(0.96)}
    }
    @keyframes ripple1{
      0%,14%{opacity:0;transform:scale(0.3)}
      15%{opacity:0.6;transform:scale(0.3)}
      21%{opacity:0;transform:scale(1.2)}
      39%{opacity:0;transform:scale(0.3)}
      40%{opacity:0.6;transform:scale(0.3)}
      46%{opacity:0;transform:scale(1.2)}
      64%{opacity:0;transform:scale(0.3)}
      65%{opacity:0.6;transform:scale(0.3)}
      71%{opacity:0;transform:scale(1.2)}
      100%{opacity:0;transform:scale(1.2)}
    }
    @keyframes cur_sp{
      0%{transform:translate(160px,230px);opacity:0}
      5%{transform:translate(110px,196px);opacity:1}
      12%,68%{transform:translate(110px,76px);opacity:1}
      78%{transform:translate(160px,220px);opacity:1}
      84%,100%{transform:translate(160px,220px);opacity:0}
    }
    .c1a{animation:c1_act 9s ease infinite}
    .c1d{animation:c1_done 9s ease infinite}
    .c2a{animation:c2_act 9s ease infinite}
    .c2d{animation:c2_done 9s ease infinite}
    .c3a{animation:c3_act 9s ease infinite}
    .c3d{animation:c3_done 9s ease infinite}
    .f1v{animation:f1_val 9s ease infinite}
    .f2v{animation:f2_val 9s ease infinite}
    .f3v{animation:f3_val 9s ease infinite}
    .fbox{animation:focus_box 9s cubic-bezier(0.2,0.8,0.2,1) infinite}
    .tbadge{animation:tab_badge 9s ease infinite}
    .btnp{animation:btn_press 9s ease infinite;transform-box:fill-box;transform-origin:center}
    .rip{animation:ripple1 9s ease-out infinite;transform-box:fill-box;transform-origin:center}
    .cur{animation:cur_sp 9s cubic-bezier(0.4,0,0.2,1) infinite}
    """

    body = f"""
    <!-- Left: SplitPaste mini window -->
    <rect x="14" y="14" width="196" height="232" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    {_mini_logo(24, 23, 16, f'lg-sp-{mode}')}
    <text x="45" y="35.5" font-size="11.5" font-weight="700" fill="{c['ink']}">SplitPaste</text>
    <rect x="150" y="23" width="50" height="16" rx="8" fill="{c['accent_soft']}"/>
    <text x="175" y="34" font-size="9" font-weight="600" fill="{c['active_ink']}" text-anchor="middle">跳格 Tab</text>
    <line x1="14" y1="47" x2="210" y2="47" stroke="{c['edge']}"/>

    <!-- Primary Paste Button -->
    <g class="btnp">
      <rect x="24" y="56" width="176" height="28" rx="7" fill="{c['accent']}"/>
      <text x="112" y="74" font-size="11" font-weight="600" fill="{c['on']}" text-anchor="middle">→ 粘贴下一项 · Ctrl+Alt+V</text>
    </g>

    <!-- Card 1 -->
    <g transform="translate(24 94)">
      <rect width="176" height="36" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <g class="c1a">
        <rect width="176" height="36" rx="8" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.3"/>
        <text x="11" y="22.5" font-size="11" font-weight="600" fill="{c['active_ink']}">→  林小雨</text>
      </g>
      <g class="c1d" opacity="0">
        <rect width="176" height="36" rx="8" fill="{c['mint']}" stroke="{c['mint_edge']}"/>
        <text x="11" y="22.5" font-size="11" font-weight="600" fill="{c['done']}">✓  林小雨</text>
      </g>
    </g>

    <!-- Card 2 -->
    <g transform="translate(24 138)">
      <rect width="176" height="36" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="11" y="22.5" font-size="11" fill="{c['ink']}">○  A-204</text>
      <g class="c2a" opacity="0">
        <rect width="176" height="36" rx="8" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.3"/>
        <text x="11" y="22.5" font-size="11" font-weight="600" fill="{c['active_ink']}">→  A-204</text>
      </g>
      <g class="c2d" opacity="0">
        <rect width="176" height="36" rx="8" fill="{c['mint']}" stroke="{c['mint_edge']}"/>
        <text x="11" y="22.5" font-size="11" font-weight="600" fill="{c['done']}">✓  A-204</text>
      </g>
    </g>

    <!-- Card 3 -->
    <g transform="translate(24 182)">
      <rect width="176" height="36" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="11" y="22.5" font-size="11" fill="{c['ink']}">○  lin@example.test</text>
      <g class="c3a" opacity="0">
        <rect width="176" height="36" rx="8" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.3"/>
        <text x="11" y="22.5" font-size="11" font-weight="600" fill="{c['active_ink']}">→  lin@example.test</text>
      </g>
      <g class="c3d" opacity="0">
        <rect width="176" height="36" rx="8" fill="{c['mint']}" stroke="{c['mint_edge']}"/>
        <text x="11" y="22.5" font-size="11" font-weight="600" fill="{c['done']}">✓  lin@example.test</text>
      </g>
    </g>
    <text x="112" y="235" font-size="8.6" fill="{c['subtle']}" text-anchor="middle">剪贴板：林小雨, A-204, lin@example.test</text>

    <!-- Right: Target Form Window -->
    <rect x="226" y="14" width="200" height="232" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    <rect x="226.5" y="14.5" width="199" height="28" rx="10" fill="{c['window_bar']}"/>
    <rect x="226.5" y="32" width="199" height="11" fill="{c['window_bar']}"/>
    <circle cx="240" cy="28" r="3.5" fill="#FF6B6B" opacity="0.8"/>
    <circle cx="252" cy="28" r="3.5" fill="#FFD166" opacity="0.8"/>
    <circle cx="264" cy="28" r="3.5" fill="#06D6A0" opacity="0.8"/>
    <text x="278" y="32" font-size="10.5" font-weight="600" fill="{c['muted']}">人员登记表单</text>

    <!-- Field 1 -->
    <text x="242" y="62" font-size="10" fill="{c['muted']}">姓名</text>
    <rect x="242" y="68" width="168" height="28" rx="6" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text class="f1v" x="252" y="86" font-size="11.5" font-weight="500" fill="{c['ink']}" opacity="0">林小雨</text>

    <!-- Field 2 -->
    <text x="242" y="116" font-size="10" fill="{c['muted']}">工位编号</text>
    <rect x="242" y="122" width="168" height="28" rx="6" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text class="f2v" x="252" y="140" font-size="11.5" font-weight="500" fill="{c['ink']}" opacity="0">A-204</text>

    <!-- Field 3 -->
    <text x="242" y="170" font-size="10" fill="{c['muted']}">电子邮箱</text>
    <rect x="242" y="176" width="168" height="28" rx="6" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text class="f3v" x="252" y="194" font-size="11.5" font-weight="500" fill="{c['ink']}" opacity="0">lin@example.test</text>

    <!-- Moving Focus Ring -->
    <rect class="fbox" x="242" y="68" width="168" height="28" rx="6" fill="none" stroke="{c['accent']}" stroke-width="1.8"/>

    <!-- Tab Jump Pill -->
    <g class="tbadge" opacity="0">
      <rect x="348" y="214" width="62" height="19" rx="9.5" fill="{c['accent_soft']}" stroke="{c['outline']}"/>
      <text x="379" y="227" font-size="9.5" font-weight="600" fill="{c['active_ink']}" text-anchor="middle">Tab 跳格 ⇥</text>
    </g>

    <!-- Click Ripple & Cursor -->
    <g transform="translate(110 70)">
      <circle class="rip" r="11" fill="none" stroke="{c['on']}" stroke-width="1.6" opacity="0"/>
    </g>
    <g class="cur">{_cursor_path(c)}</g>
    """
    return _wrap_svg("SplitPaste · 智能拆分与逐项粘贴", css, body, c)


# ---------------------------------------------------------------------------
# 2. Custom Delimiters (自定义分隔符与完整匹配)
# ---------------------------------------------------------------------------
def build_custom_delimiters(mode: str) -> str:
    c = THEMES[mode]
    # 8s loop:
    # 0-22%: Raw text card "A|B||C-->D" (only comma/newline active, no match)
    # 24%: Cursor clicks custom pill "||" -> turns active, splits into 2 cards ("A|B", "C-->D")
    # 52%: Cursor clicks custom pill "-->" -> turns active, splits into 3 cards ("A|B", "C", "D")
    # 90-100%: Reset
    css = """
    @keyframes p1_on{0%,24%{opacity:0}26%,88%{opacity:1}92%,100%{opacity:0}}
    @keyframes p2_on{0%,52%{opacity:0}54%,88%{opacity:1}92%,100%{opacity:0}}
    @keyframes st0{0%,24%{opacity:1}27%,89%{opacity:0}93%,100%{opacity:1}}
    @keyframes st1{0%,25%{opacity:0}28%,52%{opacity:1}55%,100%{opacity:0}}
    @keyframes st2{0%,53%{opacity:0}56%,88%{opacity:1}92%,100%{opacity:0}}
    @keyframes r1{0%,23%{opacity:0;transform:scale(0.3)}24%{opacity:0.65;transform:scale(0.3)}30%{opacity:0;transform:scale(1.2)}100%{opacity:0;transform:scale(1.2)}}
    @keyframes r2{0%,51%{opacity:0;transform:scale(0.3)}52%{opacity:0.65;transform:scale(0.3)}58%{opacity:0;transform:scale(1.2)}100%{opacity:0;transform:scale(1.2)}}
    @keyframes cur_cd{
      0%{transform:translate(360px,235px);opacity:0}
      6%{transform:translate(360px,220px);opacity:1}
      20%,30%{transform:translate(274px,74px);opacity:1}
      48%,58%{transform:translate(332px,74px);opacity:1}
      72%{transform:translate(370px,215px);opacity:1}
      80%,100%{transform:translate(370px,215px);opacity:0}
    }
    .p1{animation:p1_on 8s ease infinite}
    .p2{animation:p2_on 8s ease infinite}
    .st0{animation:st0 8s ease infinite}
    .st1{animation:st1 8s ease infinite}
    .st2{animation:st2 8s ease infinite}
    .r1{animation:r1 8s ease-out infinite;transform-box:fill-box;transform-origin:center}
    .r2{animation:r2 8s ease-out infinite;transform-box:fill-box;transform-origin:center}
    .cur{animation:cur_cd 8s cubic-bezier(0.4,0,0.2,1) infinite}
    """

    body = f"""
    <rect x="16" y="14" width="408" height="232" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    {_mini_logo(28, 23, 16, f'lg-cd-{mode}')}
    <text x="50" y="35.5" font-size="11.5" font-weight="700" fill="{c['ink']}">拆分规则 · 完整匹配</text>
    <rect x="334" y="23" width="76" height="18" rx="9" fill="{c['accent_soft']}"/>
    <text x="372" y="35" font-size="9.5" font-weight="600" fill="{c['active_ink']}" text-anchor="middle">长分隔符优先</text>
    <line x1="16" y1="48" x2="424" y2="48" stroke="{c['edge']}"/>

    <!-- Delimiter Bar -->
    <text x="28" y="76" font-size="10.5" font-weight="600" fill="{c['muted']}">拆分</text>
    <rect x="62" y="60" width="44" height="24" rx="7" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.2"/>
    <text x="84" y="76" font-size="10.5" font-weight="600" fill="{c['active_ink']}" text-anchor="middle">逗号</text>
    <rect x="112" y="60" width="44" height="24" rx="7" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text x="134" y="76" font-size="10.5" fill="{c['muted']}" text-anchor="middle">空格</text>
    <rect x="162" y="60" width="44" height="24" rx="7" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text x="184" y="76" font-size="10.5" fill="{c['muted']}" text-anchor="middle">Tab</text>
    <rect x="212" y="60" width="32" height="24" rx="7" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text x="228" y="76" font-size="12" fill="{c['muted']}" text-anchor="middle">+</text>

    <!-- Custom pill 1: || -->
    <g transform="translate(252 60)">
      <rect width="44" height="24" rx="7" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="22" y="16" font-size="11" font-weight="600" fill="{c['muted']}" text-anchor="middle">||</text>
      <g class="p1" opacity="0">
        <rect width="44" height="24" rx="7" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.4"/>
        <text x="22" y="16" font-size="11" font-weight="700" fill="{c['active_ink']}" text-anchor="middle">||</text>
      </g>
    </g>

    <!-- Custom pill 2: --> -->
    <g transform="translate(302 60)">
      <rect width="58" height="24" rx="7" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="29" y="16" font-size="11" font-weight="600" fill="{c['muted']}" text-anchor="middle">--&gt;</text>
      <g class="p2" opacity="0">
        <rect width="58" height="24" rx="7" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.4"/>
        <text x="29" y="16" font-size="11" font-weight="700" fill="{c['active_ink']}" text-anchor="middle">--&gt;</text>
      </g>
    </g>

    <!-- Source bar -->
    <rect x="28" y="96" width="384" height="28" rx="7" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text x="40" y="114" font-size="10.5" fill="{c['muted']}">原文</text>
    <text x="72" y="114" font-size="11.5" font-weight="600" fill="{c['ink']}">A|B<tspan font-weight="700" fill="{c['accent']}">||</tspan>C<tspan font-weight="700" fill="{c['accent']}">--&gt;</tspan>D</text>
    <text x="398" y="114" font-size="9.5" fill="{c['subtle']}" text-anchor="end">保留单个 | 不误拆</text>

    <!-- State 0: 1 unsplit card -->
    <g class="st0">
      <text x="28" y="144" font-size="10" fill="{c['muted']}">当前批次 · 1 项</text>
      <rect x="28" y="152" width="384" height="36" rx="8" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.2"/>
      <text x="42" y="174.5" font-size="12" font-weight="600" fill="{c['active_ink']}">→  A|B||C--&gt;D</text>
    </g>

    <!-- State 1: 2 cards -->
    <g class="st1" opacity="0">
      <text x="28" y="144" font-size="10" fill="{c['muted']}">当前批次 · 2 项（已启用 ||）</text>
      <rect x="28" y="152" width="186" height="36" rx="8" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.2"/>
      <text x="42" y="174.5" font-size="12" font-weight="600" fill="{c['active_ink']}">→  A|B</text>
      <rect x="224" y="152" width="188" height="36" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="238" y="174.5" font-size="12" fill="{c['ink']}">○  C--&gt;D</text>
    </g>

    <!-- State 2: 3 cards -->
    <g class="st2" opacity="0">
      <text x="28" y="144" font-size="10" fill="{c['done']}" font-weight="600">当前批次 · 3 项（已启用 || 与 --&gt;）</text>
      <rect x="28" y="152" width="122" height="36" rx="8" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.2"/>
      <text x="42" y="174.5" font-size="12" font-weight="600" fill="{c['active_ink']}">→  A|B</text>
      <rect x="160" y="152" width="122" height="36" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="174" y="174.5" font-size="12" fill="{c['ink']}">○  C</text>
      <rect x="292" y="152" width="120" height="36" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="306" y="174.5" font-size="12" fill="{c['ink']}">○  D</text>
      <rect x="28" y="198" width="384" height="32" rx="7" fill="{c['mint']}" stroke="{c['mint_edge']}"/>
      <text x="220" y="218" font-size="10.5" font-weight="600" fill="{c['done']}" text-anchor="middle">✓ 每个自定义分隔符独立开关，亦支持快速预设（键值对 / 逗号 / Tab）</text>
    </g>

    <g transform="translate(274 72)"><circle class="r1" r="10" fill="none" stroke="{c['ripple']}" stroke-width="1.6" opacity="0"/></g>
    <g transform="translate(331 72)"><circle class="r2" r="10" fill="none" stroke="{c['ripple']}" stroke-width="1.6" opacity="0"/></g>
    <g class="cur">{_cursor_path(c)}</g>
    """
    return _wrap_svg("SplitPaste · 自定义分隔符与完整匹配", css, body, c)


# ---------------------------------------------------------------------------
# 3. Excel Grid Paste (Excel 选区网格自动写入 — 贴合实际 UI)
# ---------------------------------------------------------------------------
def build_excel_grid(mode: str) -> str:
    c = THEMES[mode]
    # 8s loop:
    # 0-14%: Cursor moves to cell (0,0) in SplitPaste ExcelGrid
    # 14-38%: Drag rectangle from (0,0) to (1,1) -> 2x2 selection highlights
    # 40%: Release mouse -> immediately writes into Excel Sheet1!B2:C3, status bar updates
    # 90-100%: Reset
    css = """
    @keyframes sel_rect{
      0%,14%{width:0px;height:0px;opacity:0}
      16%{width:54px;height:30px;opacity:1}
      38%,88%{width:110px;height:62px;opacity:1}
      93%,100%{width:110px;height:62px;opacity:0}
    }
    @keyframes st_idle{
      0%,39%{opacity:1}
      42%,89%{opacity:0}
      93%,100%{opacity:1}
    }
    @keyframes st_done{
      0%,39%{opacity:0}
      42%,89%{opacity:1}
      93%,100%{opacity:0}
    }
    @keyframes xl_fill{
      0%,39%{opacity:0}
      43%,88%{opacity:1}
      93%,100%{opacity:0}
    }
    @keyframes cur_xl{
      0%{transform:translate(182px,232px);opacity:0}
      6%{transform:translate(56px,106px);opacity:1}
      14%{transform:translate(56px,106px);opacity:1}
      38%,45%{transform:translate(114px,140px);opacity:1}
      62%{transform:translate(182px,224px);opacity:1}
      72%,100%{transform:translate(182px,224px);opacity:0}
    }
    .selr{animation:sel_rect 8s cubic-bezier(0.3,0,0.2,1) infinite}
    .stid{animation:st_idle 8s ease infinite}
    .stdo{animation:st_done 8s ease infinite}
    .xlf{animation:xl_fill 8s ease infinite}
    .cur{animation:cur_xl 8s cubic-bezier(0.4,0,0.2,1) infinite}
    """

    body = f"""
    <!-- Left: SplitPaste Window with actual Group + ExcelGrid -->
    <rect x="14" y="14" width="204" height="232" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    {_mini_logo(24, 22, 16, f'lg-xl-{mode}')}
    <text x="45" y="34.5" font-size="11.5" font-weight="700" fill="{c['ink']}">SplitPaste</text>
    <line x1="14" y1="45" x2="218" y2="45" stroke="{c['edge']}"/>

    <!-- History Group Frame (actual SplitPaste group style) -->
    <rect x="22" y="54" width="188" height="156" rx="9" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <text x="32" y="71" font-size="9.5" font-weight="600" fill="{c['ink']}">⌄ 当前 · Excel · 3 行 × 3 列</text>
    <text x="32" y="85" font-size="8.6" fill="{c['muted']}">Excel · 松开即写入工作表</text>

    <!-- 3x3 ExcelGrid -->
    <g transform="translate(28 94)">
      <rect x="0" y="0" width="54" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="27" y="19" font-size="10.5" fill="{c['ink']}" text-anchor="middle">0042</text>
      <rect x="56" y="0" width="54" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="83" y="19" font-size="10.5" fill="{c['ink']}" text-anchor="middle">林小雨</text>
      <rect x="112" y="0" width="64" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="144" y="19" font-size="10" fill="{c['muted']}" text-anchor="middle">研发部</text>

      <rect x="0" y="32" width="54" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="27" y="51" font-size="10.5" fill="{c['ink']}" text-anchor="middle">0043</text>
      <rect x="56" y="32" width="54" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="83" y="51" font-size="10.5" fill="{c['ink']}" text-anchor="middle">陈知行</text>
      <rect x="112" y="32" width="64" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="144" y="51" font-size="10" fill="{c['muted']}" text-anchor="middle">产品部</text>

      <rect x="0" y="64" width="54" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="27" y="83" font-size="10.5" fill="{c['muted']}" text-anchor="middle">0044</text>
      <rect x="56" y="64" width="54" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="83" y="83" font-size="10.5" fill="{c['muted']}" text-anchor="middle">周明远</text>
      <rect x="112" y="64" width="64" height="30" rx="4" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="144" y="83" font-size="10" fill="{c['muted']}" text-anchor="middle">设计部</text>

      <!-- Drag selection overlay -->
      <rect class="selr" x="0" y="0" width="0" height="0" rx="5" fill="{c['accent']}" fill-opacity="0.18" stroke="{c['accent']}" stroke-width="1.8" opacity="0"/>
    </g>

    <!-- Bottom StatusBar (actual QLabel#StatusBar, no fake button) -->
    <text class="stid" x="26" y="232" font-size="9.2" fill="{c['muted']}">拖动框选区域，松开自动粘贴</text>
    <text class="stdo" x="26" y="232" font-size="9.2" font-weight="600" fill="{c['done']}" opacity="0">已写入 Sheet1!B2:C3（4 格）</text>

    <!-- Right: Excel Worksheet -->
    <rect x="230" y="14" width="196" height="232" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    <rect x="230.5" y="14.5" width="195" height="30" rx="10" fill="#1F8F4E"/>
    <rect x="230.5" y="34" width="195" height="11" fill="#1F8F4E"/>
    <text x="244" y="33.5" font-size="11" font-weight="700" fill="#FFFFFF">Excel · 员工名册.xlsx</text>

    <!-- Spreadsheet headers -->
    <g transform="translate(240 56)">
      <rect x="0" y="0" width="24" height="22" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <rect x="24" y="0" width="50" height="22" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="49" y="15" font-size="10" font-weight="600" fill="{c['muted']}" text-anchor="middle">A</text>
      <rect x="74" y="0" width="52" height="22" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="100" y="15" font-size="10" font-weight="600" fill="{c['muted']}" text-anchor="middle">B</text>
      <rect x="126" y="0" width="50" height="22" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="151" y="15" font-size="10" font-weight="600" fill="{c['muted']}" text-anchor="middle">C</text>

      <!-- Row 1 -->
      <rect x="0" y="22" width="24" height="28" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="12" y="40" font-size="10" fill="{c['muted']}" text-anchor="middle">1</text>
      <rect x="24" y="22" width="50" height="28" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="49" y="40" font-size="10" font-weight="600" fill="{c['muted']}" text-anchor="middle">序号</text>
      <rect x="74" y="22" width="52" height="28" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="100" y="40" font-size="10" font-weight="600" fill="{c['muted']}" text-anchor="middle">工号</text>
      <rect x="126" y="22" width="50" height="28" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="151" y="40" font-size="10" font-weight="600" fill="{c['muted']}" text-anchor="middle">姓名</text>

      <!-- Row 2 -->
      <rect x="0" y="50" width="24" height="30" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="12" y="69" font-size="10" fill="{c['muted']}" text-anchor="middle">2</text>
      <rect x="24" y="50" width="50" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="49" y="69" font-size="10" fill="{c['muted']}" text-anchor="middle">1</text>
      <rect x="74" y="50" width="52" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>
      <rect x="126" y="50" width="50" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>

      <!-- Row 3 -->
      <rect x="0" y="80" width="24" height="30" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="12" y="99" font-size="10" fill="{c['muted']}" text-anchor="middle">3</text>
      <rect x="24" y="80" width="50" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="49" y="99" font-size="10" fill="{c['muted']}" text-anchor="middle">2</text>
      <rect x="74" y="80" width="52" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>
      <rect x="126" y="80" width="50" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>

      <!-- Row 4 -->
      <rect x="0" y="110" width="24" height="30" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <text x="12" y="129" font-size="10" fill="{c['muted']}" text-anchor="middle">4</text>
      <rect x="24" y="110" width="50" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>
      <rect x="74" y="110" width="52" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>
      <rect x="126" y="110" width="50" height="30" fill="{c['panel']}" stroke="{c['edge']}"/>

      <!-- Active Target B2 anchor -->
      <rect x="74" y="50" width="52" height="30" fill="none" stroke="{c['excel']}" stroke-width="1.8"/>

      <!-- Populated values immediately after drag release -->
      <g class="xlf" opacity="0">
        <rect x="74" y="50" width="102" height="60" fill="{c['excel_soft']}" stroke="{c['excel']}" stroke-width="1.8"/>
        <line x1="126" y1="50" x2="126" y2="110" stroke="{c['edge']}"/>
        <line x1="74" y1="80" x2="176" y2="80" stroke="{c['edge']}"/>
        <text x="100" y="69" font-size="10.5" font-weight="600" fill="{c['ink']}" text-anchor="middle">0042</text>
        <text x="151" y="69" font-size="10.5" font-weight="600" fill="{c['ink']}" text-anchor="middle">林小雨</text>
        <text x="100" y="99" font-size="10.5" font-weight="600" fill="{c['ink']}" text-anchor="middle">0043</text>
        <text x="151" y="99" font-size="10.5" font-weight="600" fill="{c['ink']}" text-anchor="middle">陈知行</text>
      </g>
    </g>

    <text x="328" y="226" font-size="9.5" fill="{c['subtle']}" text-anchor="middle">选中单元格后自动粘贴 · 保留前导零</text>
    <g class="cur">{_cursor_path(c)}</g>
    """
    return _wrap_svg("SplitPaste · Excel 选区网格自动写入", css, body, c)


# ---------------------------------------------------------------------------
# 4. Local Image OCR (本地图片截图自动 OCR — 贴合实际 UI，无按钮)
# ---------------------------------------------------------------------------
def build_local_ocr(mode: str) -> str:
    c = THEMES[mode]
    # 8s loop matching actual SplitPaste group header + thumbnail card + split cards:
    # 0-40%: Group header shows "⌄ 当前 · 09:30:22 · 图片 · 识别中…", scanning beam sweeps thumbnail
    # 42-88%: Group header updates to "⌄ 当前 · 09:30:22 · 图片 · 识别 3 项" + "校改识别文字" link,
    #         3 split text cards appear right below the thumbnail card inside the same group
    # 92-100%: Reset
    css = """
    @keyframes scan_beam{
      0%,8%{opacity:0;transform:translateY(0px)}
      11%{opacity:0.95;transform:translateY(0px)}
      38%{opacity:0.95;transform:translateY(52px)}
      42%,100%{opacity:0;transform:translateY(52px)}
    }
    @keyframes hdr_scan{
      0%,40%{opacity:1}
      43%,91%{opacity:0}
      95%,100%{opacity:1}
    }
    @keyframes hdr_done{
      0%,41%{opacity:0}
      45%,88%{opacity:1}
      93%,100%{opacity:0}
    }
    @keyframes ocr_cards{
      0%,41%{opacity:0;transform:translateY(6px)}
      47%,88%{opacity:1;transform:translateY(0px)}
      93%,100%{opacity:0;transform:translateY(6px)}
    }
    .beam{animation:scan_beam 8s ease-in-out infinite}
    .hscan{animation:hdr_scan 8s ease infinite}
    .hdone{animation:hdr_done 8s ease infinite}
    .ocards{animation:ocr_cards 8s cubic-bezier(0.2,0.8,0.2,1) infinite}
    """

    body = f"""
    <rect x="16" y="14" width="408" height="232" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    {_mini_logo(28, 22, 16, f'lg-ocr-{mode}')}
    <text x="50" y="34.5" font-size="11.5" font-weight="700" fill="{c['ink']}">SplitPaste</text>
    <text x="410" y="34" font-size="9.5" fill="{c['muted']}" text-anchor="end">本机离线 OCR · Windows / RapidOCR</text>
    <line x1="16" y1="45" x2="424" y2="45" stroke="{c['edge']}"/>

    <!-- Actual SplitPaste History Group Frame -->
    <rect x="26" y="54" width="388" height="182" rx="9" fill="{c['panel_alt']}" stroke="{c['edge']}"/>

    <!-- Group Header Row: exact text from splitpaste/app.py -->
    <g class="hscan">
      <text x="38" y="73" font-size="10.2" font-weight="600" fill="{c['ink']}">⌄  当前 · 09:30:22 · 图片 · 识别中…</text>
    </g>
    <g class="hdone" opacity="0">
      <text x="38" y="73" font-size="10.2" font-weight="600" fill="{c['ink']}">⌄  当前 · 09:30:22 · 图片 · 识别 3 项</text>
      <text x="382" y="73" font-size="9.5" fill="{c['muted']}" text-anchor="end">校改识别文字</text>
    </g>
    <text x="400" y="73" font-size="11" fill="{c['muted']}" text-anchor="middle">×</text>

    <!-- Item 0: Image Thumbnail Card (no button inside) -->
    <rect x="36" y="84" width="368" height="70" rx="8" fill="{c['panel']}" stroke="{c['edge']}"/>
    <g transform="translate(46 91)">
      <rect width="128" height="56" rx="5" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="10" y="18" font-size="9.5" font-weight="700" fill="{c['ink']}">王小川</text>
      <text x="10" y="33" font-size="8.5" fill="{c['muted']}">138-0013-8000</text>
      <text x="10" y="47" font-size="8.5" fill="{c['muted']}">上海浦东张江示例路</text>

      <!-- Automatic Scanning Beam -->
      <g class="beam" opacity="0">
        <rect x="2" y="2" width="124" height="2.5" rx="1.2" fill="{c['accent']}"/>
        <rect x="2" y="2" width="124" height="12" fill="{c['accent']}" opacity="0.16"/>
      </g>
    </g>
    <text x="188" y="114" font-size="10.5" font-weight="600" fill="{c['ink']}">图片 · 640×360</text>
    <text x="188" y="132" font-size="9.2" fill="{c['muted']}">截图入板自动识别 · 点击卡片粘贴原图</text>

    <!-- Items 1..3: Auto-extracted Split Cards inside the same group -->
    <g class="ocards" opacity="0">
      <rect x="36" y="162" width="114" height="32" rx="7" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.2"/>
      <text x="48" y="182" font-size="10.8" font-weight="600" fill="{c['active_ink']}">→  王小川</text>

      <rect x="158" y="162" width="124" height="32" rx="7" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="170" y="182" font-size="10.5" fill="{c['ink']}">○  138-0013-8000</text>

      <rect x="290" y="162" width="114" height="32" rx="7" fill="{c['panel']}" stroke="{c['edge']}"/>
      <text x="302" y="182" font-size="10.5" fill="{c['ink']}">○  上海浦东张江…</text>

      <text x="38" y="220" font-size="9.2" fill="{c['done']}" font-weight="600">已收录图片（已识别 3 项）· 可直接逐项粘贴</text>
    </g>
    """
    return _wrap_svg("SplitPaste · 本地图片截图自动 OCR 识别", css, body, c)


# ---------------------------------------------------------------------------
# 5. Edge Dock Auto-Hide (左右贴边隐藏)
# ---------------------------------------------------------------------------
def build_edge_dock(mode: str) -> str:
    c = THEMES[mode]
    # 8s loop:
    # 0-16%: SplitPaste hidden on right edge as slim shadow pill; desktop work window occupies screen
    # 18-30%: Cursor moves to right screen edge -> SplitPaste glides out smoothly
    # 45%: Cursor clicks a card -> item pasted into work window
    # 62-75%: Cursor moves back to left -> SplitPaste slides smoothly back to right edge
    css = """
    @keyframes drawer_slide{
      0%,18%{transform:translateX(150px)}
      30%,64%{transform:translateX(0px)}
      76%,100%{transform:translateX(150px)}
    }
    @keyframes edge_pill{
      0%,19%{opacity:1}
      24%,68%{opacity:0}
      74%,100%{opacity:1}
    }
    @keyframes doc_line{
      0%,46%{opacity:0}
      50%,90%{opacity:1}
      95%,100%{opacity:0}
    }
    @keyframes rip_ed{
      0%,44%{opacity:0;transform:scale(0.3)}
      45%{opacity:0.65;transform:scale(0.3)}
      52%{opacity:0;transform:scale(1.2)}
      100%{opacity:0;transform:scale(1.2)}
    }
    @keyframes cur_ed{
      0%{transform:translate(160px,130px);opacity:1}
      18%,24%{transform:translate(414px,124px);opacity:1}
      38%,49%{transform:translate(342px,118px);opacity:1}
      64%,86%{transform:translate(160px,130px);opacity:1}
      100%{transform:translate(160px,130px);opacity:1}
    }
    .drawer{animation:drawer_slide 8s cubic-bezier(0.2,0.85,0.25,1) infinite}
    .epill{animation:edge_pill 8s ease infinite}
    .dline{animation:doc_line 8s ease infinite}
    .red{animation:rip_ed 8s ease-out infinite;transform-box:fill-box;transform-origin:center}
    .cur{animation:cur_ed 8s cubic-bezier(0.4,0,0.2,1) infinite}
    """

    body = f"""
    <defs>
      <clipPath id="desk-clip-{mode}">
        <rect x="14" y="14" width="412" height="232" rx="10"/>
      </clipPath>
    </defs>

    <!-- Desktop Frame -->
    <rect x="14" y="14" width="412" height="232" rx="10" fill="{c['desktop_bg']}" stroke="{c['edge']}"/>

    <g clip-path="url(#desk-clip-{mode})">
      <!-- Background Work Window -->
      <rect x="30" y="28" width="334" height="190" rx="9" fill="{c['panel']}" stroke="{c['edge']}"/>
      <rect x="30.5" y="28.5" width="333" height="26" rx="8" fill="{c['window_bar']}"/>
      <rect x="30.5" y="44" width="333" height="11" fill="{c['window_bar']}"/>
      <circle cx="44" cy="41" r="3.2" fill="#FF6B6B" opacity="0.75"/>
      <circle cx="55" cy="41" r="3.2" fill="#FFD166" opacity="0.75"/>
      <circle cx="66" cy="41" r="3.2" fill="#06D6A0" opacity="0.75"/>
      <text x="80" y="44.5" font-size="10" font-weight="600" fill="{c['muted']}">客户资料录入 · 浏览器</text>

      <!-- Mock fields inside work window -->
      <rect x="46" y="70" width="110" height="8" rx="4" fill="{c['edge']}"/>
      <rect x="46" y="86" width="220" height="28" rx="6" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
      <text x="56" y="104" font-size="10.5" fill="{c['muted']}">深圳市南山区科技园</text>

      <rect x="46" y="128" width="90" height="8" rx="4" fill="{c['edge']}"/>
      <rect x="46" y="144" width="220" height="28" rx="6" fill="{c['panel_alt']}" stroke="{c['accent']}" stroke-width="1.4"/>
      <text class="dline" x="56" y="162" font-size="10.5" font-weight="600" fill="{c['ink']}" opacity="0">INV-2026-0891</text>

      <text x="46" y="198" font-size="9.5" fill="{c['subtle']}">不遮挡主工作区 · 悬停或点击边缘影子即时呼出</text>

      <!-- Slim Taskbar at bottom -->
      <rect x="14" y="226" width="412" height="20" fill="{c['window_bar']}" stroke="{c['edge']}"/>
      <rect x="196" y="232" width="14" height="8" rx="2" fill="{c['accent']}" opacity="0.7"/>
      <rect x="216" y="232" width="14" height="8" rx="2" fill="{c['muted']}" opacity="0.4"/>
      <rect x="236" y="232" width="14" height="8" rx="2" fill="{c['muted']}" opacity="0.4"/>

      <!-- Slim Edge Shadow Pill (when docked) -->
      <g class="epill">
        <rect x="418" y="64" width="8" height="120" rx="4" fill="{c['accent']}" opacity="0.88"/>
        <rect x="421" y="108" width="2.5" height="32" rx="1.2" fill="{c['on']}" opacity="0.8"/>
      </g>

      <!-- Sliding SplitPaste Docked Window -->
      <g class="drawer">
        <rect x="274" y="34" width="152" height="184" rx="10" fill="{c['panel']}" stroke="{c['outline']}" stroke-width="1.3"/>
        {_mini_logo(283, 42, 14, f'lg-ed-{mode}')}
        <text x="301" y="53" font-size="10.5" font-weight="700" fill="{c['ink']}">SplitPaste</text>
        <rect x="392" y="42" width="24" height="15" rx="4" fill="{c['accent_soft']}"/>
        <text x="404" y="53" font-size="9" font-weight="700" fill="{c['active_ink']}" text-anchor="middle">→|</text>
        <line x1="274" y1="64" x2="426" y2="64" stroke="{c['edge']}"/>

        <rect x="284" y="74" width="132" height="28" rx="6" fill="{c['mint']}" stroke="{c['mint_edge']}"/>
        <text x="294" y="92" font-size="10" font-weight="600" fill="{c['done']}">✓ 深圳南山区…</text>

        <rect x="284" y="108" width="132" height="28" rx="6" fill="{c['accent_soft']}" stroke="{c['outline']}" stroke-width="1.2"/>
        <text x="294" y="126" font-size="10" font-weight="600" fill="{c['active_ink']}">→ INV-2026-0891</text>

        <rect x="284" y="142" width="132" height="28" rx="6" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
        <text x="294" y="160" font-size="10" fill="{c['ink']}">○ ¥12,800.00</text>

        <text x="350" y="198" font-size="8.8" fill="{c['subtle']}" text-anchor="middle">移出窗口自动收回</text>
      </g>
    </g>

    <g transform="translate(342 120)"><circle class="red" r="10" fill="none" stroke="{c['ripple']}" stroke-width="1.6" opacity="0"/></g>
    <g class="cur">{_cursor_path(c)}</g>
    """
    return _wrap_svg("SplitPaste · 左右贴边隐藏", css, body, c)


# ---------------------------------------------------------------------------
# 6. Built-in Themes & Custom Appearance (内置主题与自定义外观)
# ---------------------------------------------------------------------------
def build_themes_appearance(mode: str) -> str:
    c = THEMES[mode]
    # 9s loop cycling through 3 authentic SplitPaste themes:
    # 0-30%: Default Light (#F5F6FA / #5545D9)
    # 33-63%: Default Dark (#141622 / #ABA1FF)
    # 66-96%: Rose Sketch Custom (#FBF4F6 / #B83B5E with soft artistic backdrop)
    css = """
    @keyframes th0{0%,30%{opacity:1}34%,96%{opacity:0}100%{opacity:1}}
    @keyframes th1{0%,31%{opacity:0}35%,63%{opacity:1}67%,100%{opacity:0}}
    @keyframes th2{0%,64%{opacity:0}68%,96%{opacity:1}100%{opacity:0}}
    @keyframes sw_ring{
      0%,31%{transform:translate(0px,0px)}
      35%,64%{transform:translate(0px,42px)}
      68%,97%{transform:translate(0px,84px)}
      100%{transform:translate(0px,0px)}
    }
    @keyframes cur_th{
      0%,22%{transform:translate(124px,91px);opacity:1}
      30%,54%{transform:translate(124px,133px);opacity:1}
      62%,88%{transform:translate(124px,175px);opacity:1}
      96%,100%{transform:translate(124px,91px);opacity:1}
    }
    .th0{animation:th0 9s ease infinite}
    .th1{animation:th1 9s ease infinite}
    .th2{animation:th2 9s ease infinite}
    .swr{animation:sw_ring 9s cubic-bezier(0.2,0.8,0.2,1) infinite}
    .cur{animation:cur_th 9s cubic-bezier(0.4,0,0.2,1) infinite}
    """

    def _preview_card(
        cls: str,
        bg: str,
        panel: str,
        edge: str,
        ink: str,
        muted: str,
        accent: str,
        on: str,
        tint: str,
        outline: str,
        active: str,
        badge: str,
        extra_bg: str = "",
        initial_opacity: str = "1",
    ) -> str:
        return f"""
        <g class="{cls}" opacity="{initial_opacity}">
          <rect x="176" y="24" width="242" height="212" rx="12" fill="{bg}" stroke="{edge}" stroke-width="1.2"/>
          {extra_bg}
          <rect x="188" y="34" width="218" height="30" rx="8" fill="{panel}" fill-opacity="0.92" stroke="{edge}"/>
          <rect x="196" y="42" width="14" height="14" rx="4" fill="{accent}"/>
          <text x="216" y="53" font-size="10.5" font-weight="700" fill="{ink}">SplitPaste</text>
          <rect x="336" y="41" width="62" height="16" rx="8" fill="{tint}"/>
          <text x="367" y="52" font-size="8.8" font-weight="600" fill="{active}" text-anchor="middle">{badge}</text>

          <rect x="188" y="72" width="218" height="26" rx="7" fill="{accent}"/>
          <text x="297" y="89" font-size="10" font-weight="600" fill="{on}" text-anchor="middle">→ 粘贴下一项 · 1/3</text>

          <rect x="188" y="106" width="218" height="32" rx="8" fill="{tint}" fill-opacity="0.94" stroke="{outline}" stroke-width="1.2"/>
          <text x="200" y="126" font-size="10.5" font-weight="600" fill="{active}">→  林小雨</text>

          <rect x="188" y="144" width="218" height="32" rx="8" fill="{panel}" fill-opacity="0.92" stroke="{edge}"/>
          <text x="200" y="164" font-size="10.5" fill="{ink}">○  A-204</text>

          <rect x="188" y="182" width="218" height="32" rx="8" fill="{panel}" fill-opacity="0.92" stroke="{edge}"/>
          <text x="200" y="202" font-size="10.5" fill="{muted}">○  lin@example.test</text>
        </g>
        """

    rose_backdrop = (
        '<defs><linearGradient id="rose-g" x1="176" y1="24" x2="418" y2="236" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="#FCE8EE"/><stop offset="55%" stop-color="#F8D8E3"/>'
        '<stop offset="100%" stop-color="#F2C6D6"/></linearGradient></defs>'
        '<rect x="176" y="24" width="242" height="212" rx="12" fill="url(#rose-g)"/>'
        '<circle cx="380" cy="60" r="42" fill="#E89CB4" opacity="0.28"/>'
        '<circle cx="218" cy="200" r="48" fill="#B83B5E" opacity="0.14"/>'
    )

    body = f"""
    <!-- Left: Theme Selector Sidebar -->
    <rect x="16" y="24" width="146" height="212" rx="11" fill="{c['panel']}" stroke="{c['edge']}"/>
    <text x="30" y="48" font-size="11" font-weight="700" fill="{c['ink']}">外观与主题</text>
    <text x="30" y="62" font-size="9" fill="{c['muted']}">支持背景图、模糊与透明度</text>

    <!-- Swatch 1 -->
    <rect x="26" y="72" width="126" height="34" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <circle cx="44" cy="89" r="8" fill="#5545D9" stroke="#DDE1ED" stroke-width="1.5"/>
    <text x="60" y="93" font-size="10.5" font-weight="600" fill="{c['ink']}">默认浅色</text>

    <!-- Swatch 2 -->
    <rect x="26" y="114" width="126" height="34" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <circle cx="44" cy="131" r="8" fill="#1F2232" stroke="#ABA1FF" stroke-width="1.8"/>
    <text x="60" y="135" font-size="10.5" font-weight="600" fill="{c['ink']}">默认深色</text>

    <!-- Swatch 3 -->
    <rect x="26" y="156" width="126" height="34" rx="8" fill="{c['panel_alt']}" stroke="{c['edge']}"/>
    <circle cx="44" cy="173" r="8" fill="#B83B5E" stroke="#F5C6D6" stroke-width="1.8"/>
    <text x="60" y="177" font-size="10.5" font-weight="600" fill="{c['ink']}">粉黛速写</text>

    <text x="89" y="218" font-size="9" fill="{c['subtle']}" text-anchor="middle">+ 15 款插画预设 &amp; JSON</text>

    <!-- Active Selection Ring -->
    <rect class="swr" x="26" y="72" width="126" height="34" rx="8" fill="none" stroke="{c['accent']}" stroke-width="1.8"/>

    <!-- Right: Live Preview -->
    {_preview_card(
        "th0", "#F5F6FA", "#FFFFFF", "#DDE1ED", "#20243A", "#586176",
        "#5545D9", "#FFFFFF", "#EEEBFF", "#9388F4", "#4736BC", "默认浅色",
        initial_opacity="1",
    )}
    {_preview_card(
        "th1", "#141622", "#1F2232", "#353A51", "#F2F3FC", "#ACB3CA",
        "#ABA1FF", "#171432", "#332E59", "#8376DE", "#C8C0FF", "默认深色",
        initial_opacity="0",
    )}
    {_preview_card(
        "th2", "#FBF4F6", "#FFFFFF", "#E8CFD7", "#331B24", "#6E4E5A",
        "#B83B5E", "#FFFFFF", "#FCE8EE", "#DF8DA4", "#9E2D4D", "背景模糊",
        extra_bg=rose_backdrop, initial_opacity="0",
    )}

    <g class="cur">{_cursor_path(c)}</g>
    """
    return _wrap_svg("SplitPaste · 内置主题与自定义外观", css, body, c)


BUILDERS = {
    "split-paste": build_split_paste,
    "custom-delimiters": build_custom_delimiters,
    "excel-grid": build_excel_grid,
    "local-ocr": build_local_ocr,
    "edge-dock": build_edge_dock,
    "themes": build_themes_appearance,
}


def main() -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    FEATURES_DIR.mkdir(parents=True, exist_ok=True)

    (IMG_DIR / "logo.svg").write_text(generate_logo_svg(), encoding="utf-8")
    for name, builder in BUILDERS.items():
        for mode in ("light", "dark"):
            out = FEATURES_DIR / f"{name}-{mode}.svg"
            out.write_text(builder(mode), encoding="utf-8")
    print(f"Generated logo.svg and {len(BUILDERS) * 2} feature SVGs in {IMG_DIR}")


if __name__ == "__main__":
    main()
