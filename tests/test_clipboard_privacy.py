"""Verify native clipboard privacy controls without opening the real clipboard."""

import ctypes
from ctypes import wintypes
from unittest.mock import Mock

import pytest

from splitpaste import win_input


@pytest.mark.parametrize(("formats", "flag_value", "opened", "allowed"), [
    (set(), 0, True, True),
    ({win_input.CLIPBOARD_EXCLUDE}, 0, True, False),
    ({win_input.CLIPBOARD_RESTRICT_FLAGS[0]}, 0, True, False),
    ({win_input.CLIPBOARD_RESTRICT_FLAGS[1]}, 0, True, False),
    ({win_input.CLIPBOARD_RESTRICT_FLAGS[0]}, 1, True, True),
    (set(), 0, False, False),
])
def test_capture_uses_windows_privacy_formats_without_reading_content(
    monkeypatch, formats, flag_value, opened, allowed,
):
    names = (win_input.CLIPBOARD_EXCLUDE, *win_input.CLIPBOARD_RESTRICT_FLAGS)
    ids = {name: index for index, name in enumerate(names, 1)}
    binary = wintypes.DWORD(flag_value)
    access = Mock()
    access.OpenClipboard.return_value = opened
    access.RegisterClipboardFormatW.side_effect = ids.__getitem__
    access.IsClipboardFormatAvailable.side_effect = lambda fmt: fmt in {ids[x] for x in formats}
    access.GetClipboardData.return_value = 7
    handles = Mock()
    handles.GlobalSize.return_value = 4
    handles.GlobalLock.return_value = ctypes.addressof(binary)
    monkeypatch.setattr(win_input, "IS_WINDOWS", True)
    monkeypatch.setattr(win_input, "user32", access, raising=False)
    monkeypatch.setattr(win_input, "kernel32", handles, raising=False)

    if opened:
        assert win_input.clipboard_capture_allowed() is allowed
    else:
        with pytest.raises(win_input.ClipboardBusyError):
            win_input.clipboard_capture_allowed()
    assert access.CloseClipboard.call_count == int(opened)
    if not opened or not formats or win_input.CLIPBOARD_EXCLUDE in formats:
        access.GetClipboardData.assert_not_called()
