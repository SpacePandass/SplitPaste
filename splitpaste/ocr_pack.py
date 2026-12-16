"""Download, import, and manage the external RapidOCR resource pack in user data."""

from __future__ import annotations

import ctypes
import shutil
import subprocess
import sys
import threading
import urllib.parse
import zipfile
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from splitpaste.logging_setup import get_logger
from splitpaste.storage import get_app_data_dir

IS_WINDOWS = sys.platform == "win32"

RAPIDOCR_PACK_VERSION = "v0.2.0"
RAPIDOCR_PACK_URL = (
    "https://github.com/hiroi-sora/RapidOCR-json/releases/download/"
    "v0.2.0/RapidOCR-json_v0.2.0.7z"
)
RAPIDOCR_DOWNLOAD_MIRRORS: tuple[tuple[str, str], ...] = (
    ("国内镜像源 1", "https://ghfast.top/" + RAPIDOCR_PACK_URL),
    ("国内镜像源 2", "https://gh-proxy.com/" + RAPIDOCR_PACK_URL),
    ("国内镜像源 3", "https://hk.gh-proxy.com/" + RAPIDOCR_PACK_URL),
    ("GitHub 官方源", RAPIDOCR_PACK_URL),
)
SEVEN_ZIP_EXTRACTOR_URL = "https://www.7-zip.org/a/7zr.exe"

ProgressCallback = Callable[[int, int], None]


def get_ocr_dir() -> Path:
    """Return the user-data directory where OCR packs are stored."""
    return get_app_data_dir() / "ocr"


def get_rapidocr_dir() -> Path:
    """Return the directory where RapidOCR-json is extracted."""
    return get_ocr_dir() / "rapidocr"


def find_rapidocr_exe(root: Path | None = None) -> Path | None:
    """Locate RapidOCR-json.exe inside the installed pack directory."""
    target = root or get_rapidocr_dir()
    if not target.exists():
        return None
    for name in ("RapidOCR-json.exe", "RapidOCR_json.exe"):
        direct = target / name
        if direct.is_file():
            return direct
    for candidate in target.rglob("RapidOCR*json.exe"):
        if candidate.is_file():
            return candidate
    return None


def is_rapidocr_installed(root: Path | None = None) -> bool:
    exe = find_rapidocr_exe(root)
    return exe is not None and (exe.parent / "models").is_dir()


def remove_rapidocr_pack(root: Path | None = None) -> None:
    target = root or get_rapidocr_dir()
    if target.exists():
        shutil.rmtree(target)


def _download_file_winhttp(
    url: str,
    dest: Path,
    *,
    progress: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> None:
    """Download *url* to *dest* using Windows native WinHTTP (no OpenSSL required)."""
    if not IS_WINDOWS:
        raise RuntimeError("仅支持在 Windows 上使用内置下载器")

    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"不支持的下载地址：{url}")

    winhttp = ctypes.WinDLL("winhttp", use_last_error=True)

    HINTERNET = wintypes.HANDLE
    WINHTTP_ACCESS_TYPE_DEFAULT_PROXY = 0
    WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY = 4
    WINHTTP_FLAG_SECURE = 0x00800000
    WINHTTP_QUERY_STATUS_CODE = 19
    WINHTTP_QUERY_CONTENT_LENGTH = 5
    WINHTTP_QUERY_FLAG_NUMBER = 0x20000000
    WINHTTP_OPTION_REDIRECT_POLICY = 88
    WINHTTP_OPTION_REDIRECT_POLICY_ALWAYS = 2
    WINHTTP_OPTION_SECURITY_FLAGS = 31

    winhttp.WinHttpOpen.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ]
    winhttp.WinHttpOpen.restype = HINTERNET
    winhttp.WinHttpConnect.argtypes = [HINTERNET, wintypes.LPCWSTR, wintypes.WORD, wintypes.DWORD]
    winhttp.WinHttpConnect.restype = HINTERNET
    winhttp.WinHttpOpenRequest.argtypes = [
        HINTERNET, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD,
    ]
    winhttp.WinHttpOpenRequest.restype = HINTERNET
    winhttp.WinHttpSetOption.argtypes = [HINTERNET, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    winhttp.WinHttpSetOption.restype = wintypes.BOOL
    winhttp.WinHttpSetTimeouts.argtypes = [HINTERNET, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    winhttp.WinHttpSetTimeouts.restype = wintypes.BOOL
    winhttp.WinHttpSendRequest.argtypes = [
        HINTERNET, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t,
    ]
    winhttp.WinHttpSendRequest.restype = wintypes.BOOL
    winhttp.WinHttpReceiveResponse.argtypes = [HINTERNET, ctypes.c_void_p]
    winhttp.WinHttpReceiveResponse.restype = wintypes.BOOL
    winhttp.WinHttpQueryHeaders.argtypes = [
        HINTERNET, wintypes.DWORD, wintypes.LPCWSTR, ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
    ]
    winhttp.WinHttpQueryHeaders.restype = wintypes.BOOL
    winhttp.WinHttpQueryDataAvailable.argtypes = [HINTERNET, ctypes.POINTER(wintypes.DWORD)]
    winhttp.WinHttpQueryDataAvailable.restype = wintypes.BOOL
    winhttp.WinHttpReadData.argtypes = [HINTERNET, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    winhttp.WinHttpReadData.restype = wintypes.BOOL
    winhttp.WinHttpCloseHandle.argtypes = [HINTERNET]
    winhttp.WinHttpCloseHandle.restype = wintypes.BOOL

    session = winhttp.WinHttpOpen(
        "SplitPaste/1.0",
        WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
        None,
        None,
        0,
    )
    if not session:
        session = winhttp.WinHttpOpen(
            "SplitPaste/1.0",
            WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
            None,
            None,
            0,
        )
    if not session:
        raise OSError(f"无法初始化网络会话 (WinHTTP {ctypes.get_last_error()})")

    connect = None
    request = None
    part_file = dest.with_suffix(dest.suffix + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        winhttp.WinHttpSetTimeouts(session, 15000, 15000, 30000, 30000)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        connect = winhttp.WinHttpConnect(session, parsed.hostname, port, 0)
        if not connect:
            raise OSError(f"无法连接服务器 (WinHTTP {ctypes.get_last_error()})")

        object_path = parsed.path or "/"
        if parsed.query:
            object_path += "?" + parsed.query
        flags = WINHTTP_FLAG_SECURE if parsed.scheme == "https" else 0
        request = winhttp.WinHttpOpenRequest(connect, "GET", object_path, None, None, None, flags)
        if not request:
            raise OSError(f"无法创建请求 (WinHTTP {ctypes.get_last_error()})")

        redirect_policy = wintypes.DWORD(WINHTTP_OPTION_REDIRECT_POLICY_ALWAYS)
        winhttp.WinHttpSetOption(
            request,
            WINHTTP_OPTION_REDIRECT_POLICY,
            ctypes.byref(redirect_policy),
            ctypes.sizeof(redirect_policy),
        )

        if not winhttp.WinHttpSendRequest(request, None, 0, None, 0, 0, 0):
            raise OSError(f"网络连接失败，请检查网络或代理设置 (WinHTTP {ctypes.get_last_error()})")
        if not winhttp.WinHttpReceiveResponse(request, None):
            raise OSError(f"服务器未响应 (WinHTTP {ctypes.get_last_error()})")

        status_code = wintypes.DWORD(0)
        status_size = wintypes.DWORD(ctypes.sizeof(status_code))
        if winhttp.WinHttpQueryHeaders(
            request,
            WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
            None,
            ctypes.byref(status_code),
            ctypes.byref(status_size),
            None,
        ):
            if status_code.value >= 400:
                raise OSError(f"下载失败，HTTP 状态码：{status_code.value}")

        total_bytes = 0
        len_buf = ctypes.create_unicode_buffer(64)
        len_size = wintypes.DWORD(ctypes.sizeof(len_buf))
        if winhttp.WinHttpQueryHeaders(
            request,
            WINHTTP_QUERY_CONTENT_LENGTH,
            None,
            len_buf,
            ctypes.byref(len_size),
            None,
        ):
            try:
                total_bytes = int(len_buf.value.strip())
            except ValueError:
                total_bytes = 0

        downloaded = 0
        chunk = ctypes.create_string_buffer(65536)
        with part_file.open("wb") as fh:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("已取消下载")
                avail = wintypes.DWORD(0)
                if not winhttp.WinHttpQueryDataAvailable(request, ctypes.byref(avail)):
                    raise OSError(f"读取响应失败 (WinHTTP {ctypes.get_last_error()})")
                if avail.value == 0:
                    break
                to_read = min(avail.value, len(chunk))
                read_len = wintypes.DWORD(0)
                if not winhttp.WinHttpReadData(request, chunk, to_read, ctypes.byref(read_len)):
                    raise OSError(f"读取数据中断 (WinHTTP {ctypes.get_last_error()})")
                if read_len.value == 0:
                    break
                fh.write(chunk.raw[: read_len.value])
                downloaded += read_len.value
                if progress is not None:
                    progress(downloaded, total_bytes)

        part_file.replace(dest)
    except Exception:
        part_file.unlink(missing_ok=True)
        raise
    finally:
        if request:
            winhttp.WinHttpCloseHandle(request)
        if connect:
            winhttp.WinHttpCloseHandle(connect)
        if session:
            winhttp.WinHttpCloseHandle(session)


def _find_7z_extractor(ocr_dir: Path) -> Path | None:
    local_7zr = ocr_dir / "7zr.exe"
    if local_7zr.is_file():
        return local_7zr
    for cmd in ("7z", "7za", "7zr"):
        found = shutil.which(cmd)
        if found:
            return Path(found)
    for candidate in (
        Path(r"C:\Program Files\7-Zip\7z.exe"),
        Path(r"C:\Program Files (x86)\7-Zip\7z.exe"),
    ):
        if candidate.is_file():
            return candidate
    return None


def _extract_zip(archive: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(archive, "r") as zf:
        for member in zf.infolist():
            target = (dest_resolved / member.filename).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise ValueError(f"压缩包包含非法路径：{member.filename}")
        zf.extractall(dest_resolved)


def _extract_7z(
    archive: Path,
    dest: Path,
    ocr_dir: Path,
    *,
    cancel_event: threading.Event | None = None,
) -> None:
    extractor = _find_7z_extractor(ocr_dir)
    if extractor is None:
        extractor = ocr_dir / "7zr.exe"
        _download_file_winhttp(SEVEN_ZIP_EXTRACTOR_URL, extractor, cancel_event=cancel_event)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(
        [str(extractor), "x", str(archive), f"-o{dest}", "-y"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
        timeout=180,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:]
        raise RuntimeError(f"解压 7z 资源包失败：{detail[0] if detail else proc.returncode}")


def install_rapidocr_archive(
    archive: Path,
    *,
    ocr_dir: Path | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Extract a .zip or .7z RapidOCR-json archive into *ocr_dir*/rapidocr and verify it."""
    base = ocr_dir or get_ocr_dir()
    base.mkdir(parents=True, exist_ok=True)
    staging = base / "rapidocr.staging"
    final_dir = base / "rapidocr"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    try:
        suffix = archive.suffix.lower()
        if suffix == ".zip":
            _extract_zip(archive, staging)
        elif suffix == ".7z":
            _extract_7z(archive, staging, base, cancel_event=cancel_event)
        else:
            raise ValueError("仅支持 .7z 或 .zip 格式的 RapidOCR-json 资源包")

        exe = find_rapidocr_exe(staging)
        if exe is None or not (exe.parent / "models").is_dir():
            raise ValueError("压缩包中未找到 RapidOCR-json.exe 或 models 模型目录")

        if final_dir.exists():
            shutil.rmtree(final_dir)
        staging.rename(final_dir)
        installed_exe = find_rapidocr_exe(final_dir)
        if installed_exe is None:
            raise RuntimeError("资源包安装后校验失败")
        return installed_exe
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise


class OcrPackDownloadWorker(QThread):
    """Background worker to download and install RapidOCR-json into user data."""

    progress = Signal(int, int, str)  # downloaded_bytes, total_bytes, stage_message
    finished_pack = Signal(bool, str)  # success, message

    def __init__(
        self,
        *,
        archive_path: Path | None = None,
        urls: tuple[tuple[str, str], ...] = RAPIDOCR_DOWNLOAD_MIRRORS,
        ocr_dir: Path | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._archive_path = archive_path
        self._urls = urls
        self._ocr_dir = ocr_dir or get_ocr_dir()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        downloaded_file: Path | None = None
        try:
            if self._archive_path is not None:
                self.progress.emit(0, 0, "正在解压本地资源包…")
                install_rapidocr_archive(
                    self._archive_path,
                    ocr_dir=self._ocr_dir,
                    cancel_event=self._cancel,
                )
                self.finished_pack.emit(True, "高精度图片识别资源包已导入并就绪")
                return

            self._ocr_dir.mkdir(parents=True, exist_ok=True)
            downloaded_file = self._ocr_dir / f"RapidOCR-json_{RAPIDOCR_PACK_VERSION}.7z"
            errors: list[str] = []
            downloaded_ok = False

            for label, url in self._urls:
                if self._cancel.is_set():
                    raise InterruptedError("已取消下载")
                self.progress.emit(0, 0, f"正在连接{label}…")

                def _on_progress(done: int, total: int, src: str = label) -> None:
                    if total > 0:
                        mb_done = done / (1024 * 1024)
                        mb_total = total / (1024 * 1024)
                        self.progress.emit(done, total, f"正在从{src}下载：{mb_done:.1f} / {mb_total:.1f} MB")
                    else:
                        mb_done = done / (1024 * 1024)
                        self.progress.emit(done, 0, f"正在从{src}下载：{mb_done:.1f} MB")

                try:
                    _download_file_winhttp(
                        url,
                        downloaded_file,
                        progress=_on_progress,
                        cancel_event=self._cancel,
                    )
                    downloaded_ok = True
                    break
                except InterruptedError:
                    raise
                except Exception as exc:
                    errors.append(f"{label}：{exc}")

            if not downloaded_ok:
                raise OSError("\n".join(errors) if errors else "所有下载源均不可用")

            if self._cancel.is_set():
                raise InterruptedError("已取消下载")

            self.progress.emit(1, 1, "下载完成，正在解压安装到用户目录…")
            install_rapidocr_archive(
                downloaded_file,
                ocr_dir=self._ocr_dir,
                cancel_event=self._cancel,
            )
            downloaded_file.unlink(missing_ok=True)
            self.finished_pack.emit(True, "高精度图片识别资源包已下载并就绪")
        except InterruptedError as exc:
            if downloaded_file is not None:
                downloaded_file.unlink(missing_ok=True)
            self.finished_pack.emit(False, str(exc))
        except Exception as exc:
            if downloaded_file is not None:
                downloaded_file.unlink(missing_ok=True)
            get_logger(__name__).error("OCR resource pack download/install failed: %s", exc, exc_info=True)
            self.finished_pack.emit(False, str(exc))
