"""Lightweight bilingual UI labels for SplitPaste (zh_CN / en_US)."""

from __future__ import annotations

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("zh_CN", "简体中文"),
    ("en_US", "English"),
)

_EN: dict[str, str] = {
    # Main window
    "split_lbl": "Split",
    "post_lbl": "Next",
    "comma": "Comma",
    "semicolon": "Semi",
    "space": "Space",
    "tab": "Tab",
    "newline": "Line",
    "post_down": "Down",
    "post_right": "Right",
    "post_none": "None",
    "read_btn": "Read",
    "next_btn": "Paste Next",
    "reset_btn": "Reset",
    "stop_btn": "Stop",
    "reset_tip": "Clear done markers for current batch",
    "stop_tip": "Stop paste queue",
    "clear_btn": "Clear",
    "search_btn": "Search",
    "search_btn_tip": "Hover to expand search and filter cards (Ctrl+F)",
    "search_placeholder": "Search history…",
    "search_input_tip": "Filter by keywords (space-separated) · Enter to copy first match · Esc to clear",
    "search_clear_tip": "Clear search",
    "search_no_match": "No matching history",
    "split_no_items": "No items to display under current split rules\n\nAdjust delimiters above or disable \"Ignore empty\"",
    "pinned_header": "Pinned",
    "pinned_toggle_tip": "Click to collapse / expand pinned items · Ctrl+Click to copy all pinned · Right-click to toggle all done (saved independently)",
    "group_toggle_tip": "Click to collapse / expand · Ctrl+Click to copy full original content · Right-click to toggle all done",
    "excel_group_toggle_tip": "Click to collapse / expand · Ctrl+Click to copy full original content",
    "toggle_done_attention": "Resolve the pending item before changing done markers",
    "add_pinned_tip": "Add a pinned item directly (keeps clipboard untouched)",
    "add_pinned_title": "Add Pinned Item",
    "add_pinned_hint": "Saved independently in Pinned; clearing history will not remove it.",
    "pin_card_tip": "Pin this item to top (saved independently)",
    "pinned_card_tip": "Already pinned (manage in Pinned section)",
    "unpin_card_tip": "Remove pinned item",
    "drag_reorder_tip": "Drag to reorder pinned items",
    "clear_all_pinned_btn": "Delete All Pinned",
    "current_prefix": "Active · ",
    "set_current_btn": "Use",
    "view_raw_btn": "View Raw",
    "ocr_btn": "OCR",
    "ocr_retry_btn": "Retry OCR",
    "ocr_edit_btn": "Edit OCR",
    "status_ready": "Click item to paste · Right-click to toggle done",
    "card_tip": "Click to paste · Ctrl+Click to copy only · Right-click to toggle done · ✓ Does not verify target input",
    "card_tip_edit_suffix": " · Alt+Click to edit (no paste)",
    "copy_busy": "Finish or stop the current paste queue before copying",
    "copy_empty": "Empty item cannot be copied",
    "copy_media_missing": "File was moved, deleted, or is inaccessible",
    "copy_failed": "Failed to write to clipboard",
    "copy_success": "Copied to clipboard (not pasted)",
    "copy_group_success": "Copied full group to clipboard (not pasted)",
    "excel_hint_preview": "Excel · Release to preview · Ctrl+Drag to copy",
    "excel_hint_overwrite": "Excel · Release to overwrite · Ctrl+Drag to copy",
    "excel_notice_preview": "Release to preview target; empty cells clear destination and may not be undoable. Move outside grid to cancel.",
    "excel_notice_overwrite": "Release to overwrite target; empty cells clear destination and may not be undoable. Move outside grid to cancel.",
    "excel_notice_copy": "Release to copy selection to clipboard (not pasted). Move outside grid to cancel.",
    "excel_grid_tip_prefix": "Select target cell in Excel first, or Ctrl+Drag to copy only. ",
    "empty_hint": "No clipboard history yet\n\nCopy text, images, files or click「Read」\nClick a split card to paste",
    # Settings dialog tabs & buttons
    "settings_title": "SplitPaste Settings",
    "tab_appearance": "Appearance",
    "tab_split": "Split & History",
    "tab_paste": "Paste & Hotkeys",
    "tab_custom": "Custom Look",
    "tab_system": "System",
    "btn_reset_defaults": "Reset Defaults",
    "btn_cancel": "Cancel",
    "btn_save": "Save & Apply",
}

_ZH: dict[str, str] = {
    "split_lbl": "拆分",
    "post_lbl": "跳格",
    "comma": "逗号",
    "semicolon": "分号",
    "space": "空格",
    "tab": "Tab",
    "newline": "换行",
    "post_down": "下行",
    "post_right": "右移",
    "post_none": "无",
    "read_btn": "读取",
    "next_btn": "粘贴下一项",
    "reset_btn": "重置",
    "stop_btn": "停止",
    "reset_tip": "清除当前批次的处理标记",
    "stop_tip": "停止队列",
    "clear_btn": "清空",
    "search_btn": "查找",
    "search_btn_tip": "悬停展开搜索框，输入后自动筛选候选栏 (Ctrl+F)",
    "search_placeholder": "搜索历史…",
    "search_input_tip": "输入关键词筛选（空格分隔多词）· Enter 复制首条匹配 · Esc 清空",
    "search_clear_tip": "清空搜索",
    "search_no_match": "未找到匹配的历史记录",
    "split_no_items": "当前拆分规则下没有可显示的条目\n\n可调整上方分隔符或在设置中关闭「忽略空条目」",
    "pinned_header": "已置顶",
    "pinned_toggle_tip": "点击折叠 / 展开置顶区 · Ctrl+单击复制全部置顶 · 右键切换全部完成状态（置顶项独立保存，清空历史不删除）",
    "group_toggle_tip": "点击折叠 / 展开此条历史记录 · Ctrl+单击复制整组原文 · 右键切换整组完成状态",
    "excel_group_toggle_tip": "点击折叠 / 展开此条历史记录 · Ctrl+单击复制整组原文",
    "toggle_done_attention": "请先用核对按钮处理上一项",
    "add_pinned_tip": "新增一条置顶记录（不改变当前剪贴板）",
    "add_pinned_title": "新增置顶记录",
    "add_pinned_hint": "将独立保存到置顶区，清空普通历史不会删除。",
    "pin_card_tip": "置顶此条记录（独立保存，清空历史不删除）",
    "pinned_card_tip": "已在置顶区（可在顶部置顶区管理）",
    "unpin_card_tip": "删除此条置顶记录",
    "drag_reorder_tip": "按住拖动调整置顶顺序",
    "clear_all_pinned_btn": "全部删除置顶",
    "current_prefix": "当前 · ",
    "set_current_btn": "设为当前",
    "view_raw_btn": "查看原文",
    "ocr_btn": "识别文字",
    "ocr_retry_btn": "重试识别",
    "ocr_edit_btn": "校改识别文字",
    "status_ready": "点击条目粘贴 · 右键切换完成状态",
    "card_tip": "左键粘贴 · Ctrl+单击仅复制 · 右键标记处理 · ✓ 不保证目标已录入",
    "card_tip_edit_suffix": " · Alt+单击编辑（不会粘贴）",
    "copy_busy": "请先处理完当前粘贴队列，再复制",
    "copy_empty": "空条目无需复制",
    "copy_media_missing": "文件已移动、删除或无法访问",
    "copy_failed": "剪贴板写入失败",
    "copy_success": "已复制到剪贴板（未自动粘贴）",
    "copy_group_success": "已复制整组原文到剪贴板（未自动粘贴）",
    "excel_hint_preview": "Excel · 松开先预览 · Ctrl+拖选仅复制",
    "excel_hint_overwrite": "Excel · 松开即覆盖，空格会清空目标 · Ctrl+拖选仅复制",
    "excel_notice_preview": "松开时先预览目标；空单元格会清空目标格，写入可能无法撤销。移出网格可取消。",
    "excel_notice_overwrite": "松开将覆盖目标；空单元格会清空目标格，可能无法撤销。移出网格再松开可取消。",
    "excel_notice_copy": "松开将复制选区到剪贴板（不自动粘贴）。移出网格再松开可取消。",
    "excel_grid_tip_prefix": "先在 Excel 点选目标起始格，或 Ctrl+拖选仅复制。 ",
    "empty_hint": "暂无剪贴板记录\n\n复制文本、图片、文件或点击「读取」\n拆分后点击条目即可粘贴",
    "settings_title": "SplitPaste 设置",
    "tab_appearance": "外观与窗口",
    "tab_split": "拆分与历史",
    "tab_paste": "粘贴与快捷键",
    "tab_custom": "自定义外观",
    "tab_system": "系统设置",
    "btn_reset_defaults": "恢复默认",
    "btn_cancel": "取消",
    "btn_save": "保存并应用",
}


def tr(key: str, language: str = "zh_CN") -> str:
    table = _EN if language == "en_US" else _ZH
    return table.get(key, _ZH.get(key, key))


def format_count(count: int, kind: str = "items", language: str = "zh_CN") -> str:
    """Format a localized entry or item count label."""
    if language == "en_US":
        return f"{count} item" if count == 1 else f"{count} items"
    return f"{count}条" if kind == "badge" else f"{count} 项"


def format_search_count(matched: int, total: int, language: str = "zh_CN") -> tuple[str, str]:
    """Format localized (badge, tooltip) labels for active inline search results."""
    if language == "en_US":
        noun = "item" if total == 1 else "items"
        return f"{matched} found", f"Filtered: {matched} of {total} {noun}"
    return f"匹配 {matched}", f"筛选结果：{matched} 项（共 {total} 项）"


def format_copy_pinned_status(count: int, language: str = "zh_CN") -> str:
    """Format localized status text after copying all pinned items to clipboard."""
    if language == "en_US":
        if count == 1:
            return "Copied 1 pinned item to clipboard (not pasted)"
        return f"Copied all {count} pinned items to clipboard (not pasted)"
    return f"已复制全部 {count} 条置顶到剪贴板（未自动粘贴）"


def format_copy_excel_status(row_count: int, col_count: int, language: str = "zh_CN") -> str:
    """Format localized status text after copying an Excel grid selection to clipboard."""
    if row_count == 1 and col_count == 1:
        if language == "en_US":
            return "Copied Excel cell to clipboard (not pasted)"
        return "已复制 Excel 单元格到剪贴板（未自动粘贴）"
    if language == "en_US":
        return f"Copied Excel selection to clipboard · {row_count}×{col_count} (not pasted)"
    return f"已复制 Excel 选区到剪贴板 · {row_count} 行 × {col_count} 列（未自动粘贴）"


def format_toggle_group_done_status(
    count: int,
    *,
    marked_done: bool,
    is_pinned: bool = False,
    language: str = "zh_CN",
) -> str:
    """Format localized status text after right-clicking a group/pinned header to toggle done markers."""
    if language == "en_US":
        if is_pinned:
            if marked_done:
                if count == 1:
                    return "Marked 1 pinned item as done (not pasted)"
                return f"Marked all {count} pinned items as done (not pasted)"
            if count == 1:
                return "Cleared done marker for 1 pinned item (not pasted)"
            return f"Cleared done markers for all {count} pinned items (not pasted)"
        if marked_done:
            if count == 1:
                return "Marked 1 item in group as done (not pasted)"
            return f"Marked all {count} items in group as done (not pasted)"
        if count == 1:
            return "Cleared done marker for 1 item in group (not pasted)"
        return f"Cleared done markers for all {count} items in group (not pasted)"
    if is_pinned:
        if marked_done:
            return f"已将全部 {count} 条置顶标记为完成（未发送粘贴）"
        return f"已取消全部 {count} 条置顶的处理标记（未发送粘贴）"
    if marked_done:
        return f"已将整组 {count} 项标记为完成（未发送粘贴）"
    return f"已取消整组 {count} 项的处理标记（未发送粘贴）"
