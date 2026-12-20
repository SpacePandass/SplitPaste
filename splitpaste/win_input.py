"""Windows Win32 helpers for non-activating topmost windows, key injection, and hotkeys."""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

# Window style constants
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000

HWND_TOP = 0
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

# Only for reading the physical pointer's outer monitor edge.
MONITOR_DEFAULTTONULL = 0

# Window messages
WM_MOUSEACTIVATE = 0x0021
MA_ACTIVATE = 1
MA_NOACTIVATE = 3
WM_HOTKEY = 0x0312

# Hotkey modifiers
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Virtual-Key codes
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_S = 0x53
VK_V = 0x56

POST_KEY_VK_MAP: dict[str, int | None] = {
    "tab": VK_TAB,
    "enter": VK_RETURN,
    "down": VK_DOWN,
    "right": VK_RIGHT,
    "none": None,
}

# Native Windows clipboard privacy formats; Qt exposes these as custom Windows MIME.
CLIPBOARD_EXCLUDE = "ExcludeClipboardContentFromMonitorProcessing"
CLIPBOARD_RESTRICT_FLAGS = ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")


def mark_private_clipboard(mime) -> None:
    mime.setData(f'application/x-qt-windows-mime;value="{CLIPBOARD_EXCLUDE}"', b"\x01\0\0\0")
    for name in CLIPBOARD_RESTRICT_FLAGS:
        mime.setData(f'application/x-qt-windows-mime;value="{name}"', b"\0\0\0\0")


class ClipboardBusyError(Exception):
    """The caller can retry native clipboard access without reading its contents."""


def clipboard_capture_allowed() -> bool:
    """Honor exclusion on every capture; distinguish lock contention from a privacy denial."""
    if not IS_WINDOWS:
        return True
    exclude = user32.RegisterClipboardFormatW(CLIPBOARD_EXCLUDE)
    flags = [user32.RegisterClipboardFormatW(name) for name in CLIPBOARD_RESTRICT_FLAGS]
    if not exclude or not all(flags):
        return False
    if not user32.OpenClipboard(None):
        raise ClipboardBusyError
    try:
        if user32.IsClipboardFormatAvailable(exclude):
            return False
        for fmt in flags:
            if not user32.IsClipboardFormatAvailable(fmt):
                continue
            handle = user32.GetClipboardData(fmt)
            if not handle or kernel32.GlobalSize(handle) < 4:
                return False
            value = kernel32.GlobalLock(handle)
            if not value:
                return False
            try:
                if ctypes.wintypes.DWORD.from_address(value).value != 1:
                    return False
            finally:
                kernel32.GlobalUnlock(handle)
        return True
    finally:
        user32.CloseClipboard()


# Process/token privilege constants for Windows UIPI checks
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20
ERROR_ACCESS_DENIED = 5

# SendInput structures
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002

if IS_WINDOWS:
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [
            ("ki", KEYBDINPUT),
            ("mi", MOUSEINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", _INPUTUNION),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    for name, args, result in (
        ("RegisterClipboardFormatW", [wintypes.LPCWSTR], wintypes.UINT),
        ("IsClipboardFormatAvailable", [wintypes.UINT], wintypes.BOOL),
        ("OpenClipboard", [wintypes.HWND], wintypes.BOOL),
        ("CloseClipboard", [], wintypes.BOOL),
        ("GetClipboardData", [wintypes.UINT], wintypes.HANDLE),
    ):
        func = getattr(user32, name)
        func.argtypes = args
        func.restype = result
    for name, result in (("GlobalSize", ctypes.c_size_t), ("GlobalLock", ctypes.c_void_p),
                         ("GlobalUnlock", wintypes.BOOL)):
        func = getattr(kernel32, name)
        func.argtypes = [wintypes.HANDLE]
        func.restype = result
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL

    if ctypes.sizeof(ctypes.c_void_p) == 8:
        _GetWindowLongPtr = user32.GetWindowLongPtrW
        _SetWindowLongPtr = user32.SetWindowLongPtrW
        _GetWindowLongPtr.restype = ctypes.c_ssize_t
        _SetWindowLongPtr.restype = ctypes.c_ssize_t
        _GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
        _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    else:
        _GetWindowLongPtr = user32.GetWindowLongW
        _SetWindowLongPtr = user32.SetWindowLongW
        _GetWindowLongPtr.restype = ctypes.c_long
        _SetWindowLongPtr.restype = ctypes.c_long
        _GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
        _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]

    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL

    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                    *((name, wintypes.HWND) for name in (
                        "hwndActive", "hwndFocus", "hwndCapture", "hwndMenuOwner",
                        "hwndMoveSize", "hwndCaret")),
                    ("rcCaret", wintypes.RECT)]

    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
    user32.GetGUIThreadInfo.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT

    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short

    user32.RegisterHotKey.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.RegisterHotKey.restype = wintypes.BOOL

    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UnregisterHotKey.restype = wintypes.BOOL


def set_app_user_model_id(app_id: str = "SplitPaste.App") -> None:
    """Set explicit AppUserModelID so Windows taskbar displays the app's own icon."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def cursor_outer_screen_edge() -> str | None:
    """Return a physical desktop left/right boundary, not an internal monitor join."""
    if not IS_WINDOWS:
        return None
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        return None
    monitor = user32.MonitorFromPoint(point, MONITOR_DEFAULTTONULL)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(info)
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    bounds = info.rcMonitor
    for side, edge, outside in (("left", bounds.left, bounds.left - 1),
                                ("right", bounds.right - 1, bounds.right)):
        if abs(point.x - edge) <= 1 and not user32.MonitorFromPoint(
            wintypes.POINT(outside, point.y), MONITOR_DEFAULTTONULL,
        ):
            return side
    return None


def client_animations_enabled() -> bool:
    """Read Windows' setting without changing it."""
    if not IS_WINDOWS:
        return True
    enabled = wintypes.BOOL(True)
    ok = user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)  # SPI_GETCLIENTAREAANIMATION
    return not ok or bool(enabled.value)


def left_mouse_held() -> bool:
    return bool(IS_WINDOWS and user32.GetAsyncKeyState(0x01) & 0x8000)


def apply_no_activate_style(
    hwnd: int,
    always_on_top: bool = True,
    *,
    no_activate: bool | None = None,
    tool_window: bool = True,
) -> None:
    """Configure floating tool window style without taskbar button. Mouse clicks use WM_MOUSEACTIVATE."""
    if not IS_WINDOWS or not hwnd:
        return

    # Frameless Qt windows omit the minimize command used by Explorer.
    style = _GetWindowLongPtr(hwnd, GWL_STYLE)
    _SetWindowLongPtr(hwnd, GWL_STYLE, style | WS_SYSMENU | WS_MINIMIZEBOX)
    ex_style = _GetWindowLongPtr(hwnd, GWL_EXSTYLE)
    if tool_window:
        ex_style &= ~WS_EX_APPWINDOW
        ex_style |= WS_EX_TOOLWINDOW
    else:
        ex_style &= ~WS_EX_TOOLWINDOW
        ex_style |= WS_EX_APPWINDOW
    ex_style &= ~WS_EX_NOACTIVATE
    if no_activate is None:
        no_activate = always_on_top
    if no_activate:
        ex_style |= WS_EX_NOACTIVATE

    # Never modify WS_EX_TOPMOST via SetWindowLongPtr; SetWindowPos manages it and Z-order together.
    _SetWindowLongPtr(hwnd, GWL_EXSTYLE, ex_style)
    insert_after = HWND_TOPMOST if always_on_top else HWND_NOTOPMOST
    user32.SetWindowPos(
        hwnd,
        insert_after,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
    )


def raise_window_without_activating(hwnd: int) -> None:
    """Bring a non-topmost window to the top of normal windows without stealing focus."""
    if not IS_WINDOWS or not hwnd:
        return
    user32.SetWindowPos(
        hwnd,
        HWND_TOP,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )


def activate_window(hwnd: int) -> bool:
    """Explicitly bring *hwnd* to the foreground when user clicks an interactive input."""
    if not IS_WINDOWS or not hwnd:
        return False
    return bool(user32.SetForegroundWindow(hwnd))


def parse_hotkey(hotkey_str: str) -> tuple[int, int] | None:
    """Parse a human-readable hotkey like 'Ctrl+Alt+V' into (modifiers, vk).

    Supports Ctrl, Alt, Shift, Win modifiers plus A-Z, 0-9, and F1-F12.
    """
    if not hotkey_str:
        return None
    tokens = [t.strip().upper() for t in hotkey_str.split("+") if t.strip()]
    if len(tokens) < 2:
        return None

    mod_map = {
        "CTRL": MOD_CONTROL,
        "CONTROL": MOD_CONTROL,
        "ALT": MOD_ALT,
        "SHIFT": MOD_SHIFT,
        "WIN": MOD_WIN,
    }

    modifiers = 0
    key_token = tokens[-1]
    for mod in tokens[:-1]:
        if mod not in mod_map:
            return None
        modifiers |= mod_map[mod]

    if modifiers == 0:
        return None

    vk: int | None = None
    if len(key_token) == 1 and ("A" <= key_token <= "Z" or "0" <= key_token <= "9"):
        vk = ord(key_token)
    elif key_token.startswith("F") and key_token[1:].isdigit():
        num = int(key_token[1:])
        if 1 <= num <= 12:
            vk = 0x70 + (num - 1)  # VK_F1 = 0x70

    if vk is None:
        return None
    return modifiers, vk


def register_global_hotkey(hwnd: int, hotkey_id: int, modifiers: int, vk: int) -> bool:
    """Register a Windows global hotkey for *hwnd*."""
    if not IS_WINDOWS or not hwnd:
        return False
    return bool(user32.RegisterHotKey(hwnd, hotkey_id, modifiers | MOD_NOREPEAT, vk))


def unregister_global_hotkey(hwnd: int, hotkey_id: int) -> None:
    """Unregister a previously registered global hotkey."""
    if not IS_WINDOWS or not hwnd:
        return
    user32.UnregisterHotKey(hwnd, hotkey_id)


def _make_key_input(vk: int, key_up: bool = False) -> INPUT:
    flags = KEYEVENTF_KEYUP if key_up else 0
    return INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUTUNION(ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)),
    )


def foreground_window() -> int:
    return (user32.GetForegroundWindow() or 0) if IS_WINDOWS else 0


def external_window(hwnd: int) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    pid = wintypes.DWORD()
    return bool(user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) and pid.value
                and pid.value != os.getpid())


def _process_elevation_state(handle: int) -> tuple[bool | None, int]:
    """Return ``(is_elevated_or_none, win32_error)`` for a process handle."""
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(handle, TOKEN_QUERY, ctypes.byref(token)):
        return None, ctypes.get_last_error()
    try:
        elevation = wintypes.DWORD()
        returned = wintypes.DWORD()
        if not advapi32.GetTokenInformation(
            token,
            TOKEN_ELEVATION,
            ctypes.byref(elevation),
            ctypes.sizeof(elevation),
            ctypes.byref(returned),
        ):
            return None, ctypes.get_last_error()
        return bool(elevation.value), 0
    finally:
        kernel32.CloseHandle(token)


def is_current_process_elevated() -> bool:
    """Return True when SplitPaste itself is running with an elevated token."""
    if not IS_WINDOWS:
        return False
    elevated, _ = _process_elevation_state(kernel32.GetCurrentProcess())
    return bool(elevated)


def window_requires_elevation(hwnd: int) -> bool:
    """Return True when *hwnd* belongs to an elevated/protected process blocked by UIPI."""
    if not IS_WINDOWS or not hwnd or is_current_process_elevated():
        return False
    pid = wintypes.DWORD()
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value or pid.value == os.getpid():
        return False
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ctypes.get_last_error() == ERROR_ACCESS_DENIED
    try:
        elevated, err = _process_elevation_state(handle)
        if elevated is not None:
            return elevated
        return err == ERROR_ACCESS_DENIED
    finally:
        kernel32.CloseHandle(handle)


def window_focus(hwnd: int) -> int:
    """Return the observable native focused child, not an application field identifier."""
    if not IS_WINDOWS or not hwnd:
        return 0
    thread_id = user32.GetWindowThreadProcessId(hwnd, None)
    if not thread_id:
        return 0
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetGUIThreadInfo(thread_id, ctypes.byref(info)) or info.hwndActive != hwnd:
        return 0
    return info.hwndFocus or 0


def clipboard_sequence() -> int:
    return user32.GetClipboardSequenceNumber() if IS_WINDOWS else 0


def modifiers_held() -> bool:
    return IS_WINDOWS and any(
        user32.GetAsyncKeyState(vk) & 0x8000
        for vk in (VK_CONTROL, VK_MENU, VK_SHIFT, 0x5B, 0x5C)
    )


def _send_inputs(inputs: list[INPUT]) -> bool:
    if not IS_WINDOWS or not inputs:
        return False
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if 0 < sent < len(inputs):
        # Release only keys left down by the accepted prefix.
        held = set()
        for event in inputs[:sent]:
            key = event.union.ki
            if key.dwFlags & KEYEVENTF_KEYUP:
                held.discard(key.wVk)
            else:
                held.add(key.wVk)
        if held:
            releases = (INPUT * len(held))(*(_make_key_input(v, True) for v in held))
            user32.SendInput(len(held), releases, ctypes.sizeof(INPUT))
    return sent == len(inputs)


def send_paste() -> bool:
    return _send_inputs([
        _make_key_input(VK_CONTROL), _make_key_input(VK_V),
        _make_key_input(VK_V, True), _make_key_input(VK_CONTROL, True),
    ])


def send_post_key(post_key: str) -> bool:
    if post_key == "none":
        return True
    vk = POST_KEY_VK_MAP.get(post_key)
    return vk is not None and _send_inputs([_make_key_input(vk), _make_key_input(vk, True)])


def read_windows_clipboard_history(limit: int = 50) -> list[tuple[str, str]]:
    """Read permitted text already stored by Windows 10/11 Clipboard History (Win+V).

    Returns a list of ``(text, "HH:MM:SS")`` tuples ordered newest-first.
    Returns an empty list if not on Windows, WinRT is unavailable, or history is disabled.
    """
    if not IS_WINDOWS:
        return []
    try:
        import asyncio
        from winrt.windows.applicationmodel.datatransfer import (
            Clipboard,
            ClipboardHistoryItemsResultStatus,
            StandardDataFormats,
        )
    except Exception:
        return []

    async def _fetch() -> list[tuple[str, str]]:
        if not Clipboard.is_history_enabled():
            return []
        result = await Clipboard.get_history_items_async()
        if result.status != ClipboardHistoryItemsResultStatus.SUCCESS:
            return []

        entries: list[tuple[str, str]] = []
        for item in result.items:
            if len(entries) >= limit:
                break
            try:
                if any(item.content.contains(name) for name in (CLIPBOARD_EXCLUDE, *CLIPBOARD_RESTRICT_FLAGS)):
                    continue
                if not item.content.contains(StandardDataFormats.text):
                    continue
                text = await item.content.get_text_async()
                if not text or not text.strip():
                    continue
                ts = item.timestamp.astimezone().strftime("%H:%M:%S")
                entries.append((text, ts))
            except Exception:
                continue
        return entries

    try:
        return asyncio.run(_fetch())
    except Exception:
        return []


_RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_REG_NAME = "SplitPaste"


def auto_start_command() -> str:
    """Build the command registered under Windows Run for startup launch."""
    from pathlib import Path

    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    entry = Path(__file__).resolve().parents[1] / "main.py"
    return f'"{sys.executable}" "{entry}"'


def auto_start_registration() -> str | None:
    """Read just the SplitPaste Run entry; None means it could not be checked."""
    if not IS_WINDOWS:
        return None
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, _RUN_REG_NAME)
            return value.strip() if isinstance(value, str) else ""
    except FileNotFoundError:
        return ""
    except OSError:
        return None


def is_auto_start_enabled() -> bool:
    return bool(auto_start_registration())


def set_auto_start(enabled: bool) -> bool:
    """Enable or disable SplitPaste startup launch in HKCU Run."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, _RUN_REG_NAME, 0, winreg.REG_SZ, auto_start_command())
            else:
                try:
                    winreg.DeleteValue(key, _RUN_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
