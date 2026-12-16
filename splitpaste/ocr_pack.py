"""Download, import, and manage the external RapidOCR resource pack in user data."""

from __future__ import annotations

import ctypes
import hashlib
import os
import re
import stat
import shutil
import subprocess
import sys
import threading
import urllib.parse
import zipfile
from ctypes import wintypes
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Callable

from PySide6.QtCore import QThread, Signal

from splitpaste import ocr_trust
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
SEVEN_ZIP_EXTRACTOR_URL = "https://github.com/ip7z/7zip/releases/download/26.06/7zr.exe"
# Only reuse HTTPS transports already configured for the pinned OCR archive.
SEVEN_ZIP_EXTRACTOR_URLS = (SEVEN_ZIP_EXTRACTOR_URL,) + tuple(
    mirror.removesuffix(RAPIDOCR_PACK_URL) + SEVEN_ZIP_EXTRACTOR_URL
    for _, mirror in RAPIDOCR_DOWNLOAD_MIRRORS if mirror != RAPIDOCR_PACK_URL
)
EXTRACTOR_SOURCE_SECONDS = 22.0

PACK_MAX_BYTES = 96 * 1024 * 1024
EXTRACTOR_MAX_BYTES = 2 * 1024 * 1024
PACK_INSTALL_SECONDS = 420.0
MIRROR_SECONDS = 145.0

ProgressCallback = Callable[[int, int], None]
TRUST_UNAVAILABLE = "此版本缺少可信校验清单，高精度识别的下载、导入和运行已禁用。可使用系统识别。"


def _valid_digest(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def trust_available(suffix: str | None = None) -> bool:
    formats = (suffix,) if suffix else (".zip", ".7z")
    return bool(ocr_trust.PACK_FILE_SHA256) and all(
        _valid_digest(digest) for digest in ocr_trust.PACK_FILE_SHA256.values()
    ) and any(
        _valid_digest(ocr_trust.ARCHIVE_SHA256.get(fmt, ""))
        and (fmt != ".7z" or _valid_digest(ocr_trust.EXTRACTOR_SHA256))
        for fmt in formats
    )


def _check_cancel(cancel_event: threading.Event | None, deadline: float | None = None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("已取消 OCR 操作")
    if deadline is not None and monotonic() >= deadline:
        raise TimeoutError("OCR 资源操作超时，可重试或导入已下载的资源包")


def _bounded_copy(source: Path, dest: Path, limit: int, cancel_event, deadline: float) -> None:
    _check_cancel(cancel_event, deadline)
    info = source.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise ValueError("OCR 资源文件过大或不是普通文件")
    size = 0
    with source.open("rb") as original, dest.open("wb") as snapshot:
        while True:
            _check_cancel(cancel_event, deadline)
            block = original.read(1024 * 1024)
            _check_cancel(cancel_event, deadline)
            if not block:
                break
            size += len(block)
            if size > limit:
                raise ValueError("OCR 资源文件超过大小限制")
            snapshot.write(block)


def _require_digest(path: Path, expected: str, cancel_event: threading.Event | None = None,
                    *, deadline: float | None = None) -> None:
    if not _valid_digest(expected):
        raise ValueError(TRUST_UNAVAILABLE)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            _check_cancel(cancel_event, deadline)
            digest.update(block)
    _check_cancel(cancel_event, deadline)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name} 的可信 SHA-256 校验未通过")


def _is_reparse(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _verify_tree(root: Path, cancel_event: threading.Event | None = None, *, deadline: float | None = None) -> Path:
    if not trust_available():
        raise ValueError(TRUST_UNAVAILABLE)
    files = set()
    paths = [root]
    for path in paths:
        _check_cancel(cancel_event, deadline)
        if _is_reparse(path):
            raise ValueError("资源包包含无法验证的文件链接")
        if path.is_dir():
            paths.extend(path.iterdir())
        elif path.is_file():
            relative = path.relative_to(root).as_posix()
            _require_digest(path, ocr_trust.PACK_FILE_SHA256.get(relative, ""), cancel_event, deadline=deadline)
            files.add(relative)
        else:
            raise ValueError("资源包包含非普通文件")
    if files != set(ocr_trust.PACK_FILE_SHA256):
        raise ValueError("资源包文件清单不完整")
    exe = find_rapidocr_exe(root)
    if exe is None or exe.relative_to(root).as_posix() not in files or not (exe.parent / "models").is_dir():
        raise ValueError("资源包缺少程序或模型目录")
    return exe


def verified_rapidocr_exe(cancel_event: threading.Event | None = None) -> Path:
    if not trust_available():
        raise ValueError(TRUST_UNAVAILABLE)
    root = get_rapidocr_dir()
    if not root.exists():
        raise ValueError("未安装高精度资源包，可改用系统识别")
    return _verify_tree(root, cancel_event)


def clean_process_env() -> dict[str, str]:
    env = os.environ.copy()
    system_root = env.get("SystemRoot", r"C:\Windows")
    env["PATH"] = str(Path(system_root) / "System32") + os.pathsep + system_root
    return env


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
    return trust_available() and exe is not None and (exe.parent / "models").is_dir()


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
    max_bytes: int = PACK_MAX_BYTES,
    deadline: float | None = None,
) -> None:
    """Download *url* to *dest* using Windows native WinHTTP (no OpenSSL required)."""
    if not IS_WINDOWS:
        raise RuntimeError("仅支持在 Windows 上使用内置下载器")

    deadline = deadline if deadline is not None else monotonic() + MIRROR_SECONDS
    _check_cancel(cancel_event, deadline)
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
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
    WINHTTP_OPTION_REDIRECT_POLICY_DISALLOW_HTTPS_TO_HTTP = 1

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

    dest.parent.mkdir(parents=True, exist_ok=True)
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
    try:
        timeout_ms = max(1, min(15000, int((deadline - monotonic()) * 1000)))
        if not winhttp.WinHttpSetTimeouts(session, timeout_ms, timeout_ms, timeout_ms, timeout_ms):
            raise OSError("无法设置 OCR 下载网络超时")
        _check_cancel(cancel_event, deadline)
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

        redirect_policy = wintypes.DWORD(WINHTTP_OPTION_REDIRECT_POLICY_DISALLOW_HTTPS_TO_HTTP)
        winhttp.WinHttpSetOption(
            request,
            WINHTTP_OPTION_REDIRECT_POLICY,
            ctypes.byref(redirect_policy),
            ctypes.sizeof(redirect_policy),
        )

        def check_network_budget():
            _check_cancel(cancel_event, deadline)
            remaining_ms = max(1, min(15000, int((deadline - monotonic()) * 1000)))
            if not winhttp.WinHttpSetTimeouts(request, remaining_ms, remaining_ms, remaining_ms, remaining_ms):
                raise OSError("无法设置 OCR 下载请求超时")

        check_network_budget()
        if not winhttp.WinHttpSendRequest(request, None, 0, None, 0, 0, 0):
            raise OSError(f"网络连接失败，请检查网络或代理设置 (WinHTTP {ctypes.get_last_error()})")
        check_network_budget()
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

        _check_cancel(cancel_event, deadline)
        if total_bytes > max_bytes:
            raise ValueError("OCR 下载超过大小限制")
        downloaded = 0
        chunk = ctypes.create_string_buffer(65536)
        with part_file.open("wb") as fh:
            while True:
                check_network_budget()
                avail = wintypes.DWORD(0)
                if not winhttp.WinHttpQueryDataAvailable(request, ctypes.byref(avail)):
                    raise OSError(f"读取响应失败 (WinHTTP {ctypes.get_last_error()})")
                if avail.value == 0:
                    break
                to_read = min(avail.value, len(chunk))
                read_len = wintypes.DWORD(0)
                check_network_budget()
                if not winhttp.WinHttpReadData(request, chunk, to_read, ctypes.byref(read_len)):
                    raise OSError(f"读取数据中断 (WinHTTP {ctypes.get_last_error()})")
                if read_len.value == 0:
                    break
                _check_cancel(cancel_event, deadline)
                downloaded += read_len.value
                if downloaded > max_bytes:
                    raise ValueError("OCR 下载超过大小限制")
                fh.write(chunk.raw[: read_len.value])
                if progress is not None:
                    progress(downloaded, total_bytes)

        _check_cancel(cancel_event, deadline)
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


def _extract_zip(archive: Path, dest: Path, cancel_event, deadline: float) -> None:
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(archive, "r") as zf:
        members = zf.infolist()
        if sum(member.file_size for member in members) > 256 * 1024 * 1024:
            raise ValueError("OCR 解压后的文件超过大小限制")
        for member in members:
            _check_cancel(cancel_event, deadline)
            target = (dest_resolved / member.filename).resolve()
            if not target.is_relative_to(dest_resolved):
                raise ValueError("压缩包包含超出安装目录的路径")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as original, target.open("wb") as stream:
                for block in iter(lambda: original.read(1024 * 1024), b""):
                    _check_cancel(cancel_event, deadline)
                    stream.write(block)


def _extract_7z(
    archive: Path,
    dest: Path,
    work_dir: Path,
    local_dirs: tuple[Path, ...],
    *,
    deadline: float,
    cancel_event: threading.Event | None = None,
) -> None:
    if not _valid_digest(ocr_trust.EXTRACTOR_SHA256):
        raise ValueError(TRUST_UNAVAILABLE)
    extractor = work_dir / "7zr.exe"
    # Prefer a verified helper beside the imported archive for genuine offline use.
    for directory in dict.fromkeys(local_dirs):
        candidate = directory / "7zr.exe"
        if not candidate.is_file():
            continue
        try:
            _bounded_copy(candidate, extractor, EXTRACTOR_MAX_BYTES, cancel_event, deadline)
            _require_digest(extractor, ocr_trust.EXTRACTOR_SHA256, cancel_event, deadline=deadline)
        except (InterruptedError, TimeoutError):
            raise
        except (OSError, ValueError):
            # An old or mismatching helper is never executed or altered in place.
            continue
        break
    else:
        errors = []
        for url in SEVEN_ZIP_EXTRACTOR_URLS:
            _check_cancel(cancel_event, deadline)
            source_deadline = min(deadline, monotonic() + EXTRACTOR_SOURCE_SECONDS)
            try:
                _download_file_winhttp(url, extractor, cancel_event=cancel_event,
                                       deadline=source_deadline, max_bytes=EXTRACTOR_MAX_BYTES)
                _require_digest(extractor, ocr_trust.EXTRACTOR_SHA256, cancel_event, deadline=source_deadline)
                break
            except InterruptedError:
                raise
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(str(exc))
                extractor.unlink(missing_ok=True)
        else:
            raise OSError("7-Zip 解压器下载或校验失败：" + " | ".join(errors))
    _check_cancel(cancel_event, deadline)
    result = subprocess.run(
        [str(extractor), "x", str(archive), f"-o{dest}", "-y"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=work_dir,
        env=clean_process_env(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=min(180, max(0.001, deadline - monotonic())),
    )
    if result.returncode != 0:
        raise RuntimeError(f"解压 7z 资源包失败（退出代码 {result.returncode}）")


def install_rapidocr_archive(
    archive: Path,
    *,
    ocr_dir: Path | None = None,
    cancel_event: threading.Event | None = None,
    deadline: float | None = None,
) -> Path:
    """Validate a private archive snapshot before extraction, and all files before install."""
    suffix = archive.suffix.lower()
    if suffix not in (".zip", ".7z"):
        raise ValueError("仅支持已列入可信清单的 .7z 或 .zip 资源包")
    if not trust_available(suffix):
        raise ValueError(TRUST_UNAVAILABLE)
    deadline = deadline if deadline is not None else monotonic() + PACK_INSTALL_SECONDS
    _check_cancel(cancel_event, deadline)
    base = ocr_dir or get_ocr_dir()
    base.mkdir(parents=True, exist_ok=True)
    final_dir = base / "rapidocr"
    with TemporaryDirectory(prefix="verify-", dir=base) as tmp:
        work_dir = Path(tmp)
        snapshot = work_dir / ("archive" + suffix)
        _bounded_copy(archive, snapshot, PACK_MAX_BYTES, cancel_event, deadline)
        _require_digest(snapshot, ocr_trust.ARCHIVE_SHA256[suffix], cancel_event, deadline=deadline)
        staging = work_dir / "rapidocr.new"
        staging.mkdir()
        if suffix == ".zip":
            _extract_zip(snapshot, staging, cancel_event, deadline)
        else:
            _extract_7z(snapshot, staging, work_dir, (archive.parent, base), cancel_event=cancel_event, deadline=deadline)
        relative_exe = _verify_tree(staging, cancel_event, deadline=deadline).relative_to(staging)
        _check_cancel(cancel_event, deadline)
        previous = base / f"{work_dir.name}-rapidocr-backup"
        if final_dir.exists():
            final_dir.rename(previous)
        try:
            staging.rename(final_dir)
        except OSError:
            if previous.exists():
                try:
                    previous.rename(final_dir)
                except OSError:
                    raise OSError(f"恢复旧资源包失败，备份保留在 {previous}") from None
            raise
        if previous.exists():
            shutil.rmtree(previous, ignore_errors=True)
        return final_dir / relative_exe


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
        download_dir = None
        deadline = monotonic() + PACK_INSTALL_SECONDS
        try:
            if self._archive_path is not None:
                self.progress.emit(0, 0, "正在验证本地资源包…")
                install_rapidocr_archive(
                    self._archive_path,
                    ocr_dir=self._ocr_dir,
                    cancel_event=self._cancel,
                    deadline=deadline,
                )
                self.finished_pack.emit(True, "高精度图片识别资源包已导入并就绪")
                return

            if not trust_available(".7z"):
                raise ValueError(TRUST_UNAVAILABLE)
            self._ocr_dir.mkdir(parents=True, exist_ok=True)
            download_dir = TemporaryDirectory(prefix="download-", dir=self._ocr_dir)
            downloaded_file = Path(download_dir.name) / f"RapidOCR-json_{RAPIDOCR_PACK_VERSION}.7z"
            errors: list[str] = []
            downloaded_ok = False

            for label, url in self._urls:
                _check_cancel(self._cancel, deadline)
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
                        deadline=min(deadline, monotonic() + MIRROR_SECONDS),
                    )
                    _require_digest(downloaded_file, ocr_trust.ARCHIVE_SHA256[".7z"], self._cancel, deadline=deadline)
                    downloaded_ok = True
                    break
                except InterruptedError:
                    raise
                except Exception as exc:
                    errors.append(f"{label}：{exc}")

            if not downloaded_ok:
                raise OSError("\n".join(errors) if errors else "所有下载源均不可用")

            _check_cancel(self._cancel, deadline)

            self.progress.emit(1, 1, "下载完成，正在解压安装到用户目录…")
            install_rapidocr_archive(
                downloaded_file,
                ocr_dir=self._ocr_dir,
                cancel_event=self._cancel,
                deadline=deadline,
            )
            self.finished_pack.emit(True, "高精度图片识别资源包已下载并就绪")
        except InterruptedError as exc:
            self.finished_pack.emit(False, str(exc))
        except Exception as exc:
            get_logger(__name__).error("OCR resource pack download/install failed: %s", exc, exc_info=True)
            self.finished_pack.emit(False, str(exc))
        finally:
            if download_dir is not None:
                download_dir.cleanup()
