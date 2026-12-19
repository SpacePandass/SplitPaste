"""Unit tests for the text splitting engine."""

from splitpaste.splitter import SplitOptions, split_text


def test_split_default_comma_semicolon_newline():
    text = "张三, 李四，王五;赵六；钱七\n孙八\r\n周九"
    assert split_text(text) == ["张三", "李四", "王五", "赵六", "钱七", "孙八", "周九"]


def test_split_space_disabled_by_default():
    text = "Hello World, Foo Bar"
    assert split_text(text) == ["Hello World", "Foo Bar"]


def test_split_space_enabled():
    text = "alpha  beta\tgamma　delta"
    opts = SplitOptions(comma=False, semicolon=False, newline=False, space=True)
    assert split_text(text, opts) == ["alpha", "beta", "gamma", "delta"]


def test_split_ignores_empty_segments():
    text = "a,, ,;\n\nb;"
    assert split_text(text) == ["a", "b"]


def test_split_no_delimiters_returns_whole_text():
    text = "keep, everything; together\nline2"
    opts = SplitOptions(comma=False, semicolon=False, space=False, newline=False)
    assert split_text(text, opts) == ["keep, everything; together\nline2"]


def test_split_empty_input():
    assert split_text("") == []
    assert split_text("   \n\t  ") == []


def test_excel_empty_cells_and_spaces():
    opts = SplitOptions(tab=True, ignore_empty=False)
    assert split_text("A B\t\tC\t", opts) == ["A B", "", "C", ""]
    assert split_text("A\t\tC", SplitOptions(space=True, ignore_empty=False)) == ["A", "", "C"]
    assert split_text("A\tB C", SplitOptions(tab=False, space=True)) == ["A\tB", "C"]



def test_key_value_mode_respects_colon_preserves_unlabelled_values_and_uses_limits():
    text = "姓名：张三\nTime: 10:30\nplain, preserved\n:literal"
    opt = SplitOptions(comma=False, semicolon=False, key_value=True)
    assert split_text(text, opt) == ["张三", "10:30", "plain, preserved", ":literal"]
    assert split_text(text, SplitOptions(comma=False, semicolon=False, key_value=True, text_limit=2)) == [text]


def test_key_value_mode_preserves_standalone_urls_and_windows_paths():
    text = (
        "https://github.com/SpacePandass/SplitPaste\n"
        "链接：https://example.com/docs\n"
        "URL:http://localhost:8080/api\n"
        "C:\\Users\\panda\\report.xlsx\n"
        "路径: D:/Projects/SplitPaste"
    )
    opt = SplitOptions(comma=False, semicolon=False, key_value=True)
    assert split_text(text, opt) == [
        "https://github.com/SpacePandass/SplitPaste",
        "https://example.com/docs",
        "http://localhost:8080/api",
        "C:\\Users\\panda\\report.xlsx",
        "D:/Projects/SplitPaste",
    ]


def test_key_value_mode_preserves_standalone_timestamps_ips_and_macs():
    text = (
        "10:30\n"
        "09:15:00\n"
        "10:30:45.123\n"
        "2:30 PM\n"
        "2026-12-19 10:30:00\n"
        "2026/12/19 09:05\n"
        "2026-12-19T10:30:00Z\n"
        "2026-12-19T10:30:00+08:00\n"
        "127.0.0.1:8080\n"
        "192.168.1.10:443/api\n"
        "AA:BB:CC:DD:EE:FF\n"
        "2001:db8::1\n"
        "fe80::1%eth0\n"
        "2001:0db8:85a3:0000:0000:8a2e:0370:7334\n"
        "::1"
    )
    opt = SplitOptions(comma=False, semicolon=False, key_value=True)
    assert split_text(text, opt) == text.splitlines()


def test_key_value_mode_still_strips_labels_for_structured_values_and_numbered_items():
    text = (
        "时间：2026-12-19 10:30:00\n"
        "地址: 127.0.0.1:8080\n"
        "MAC: AA:BB:CC:DD:EE:FF\n"
        "IPv6: 2001:db8::1\n"
        "1: first item\n"
        "10: note"
    )
    opt = SplitOptions(comma=False, semicolon=False, key_value=True)
    assert split_text(text, opt) == [
        "2026-12-19 10:30:00",
        "127.0.0.1:8080",
        "AA:BB:CC:DD:EE:FF",
        "2001:db8::1",
        "first item",
        "note",
    ]


def test_key_value_mode_preserves_standalone_colon_values_without_stripping():
    opt = SplitOptions(comma=False, semicolon=False, key_value=True, strip_items=False)
    assert split_text("  10:30  \n  127.0.0.1:8080 ", opt) == ["  10:30  ", "  127.0.0.1:8080 "]
