"""Offline clipboard image OCR supporting external RapidOCR and enhanced Windows WinRT OCR."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QRunnable, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter

from splitpaste.logging_setup import get_logger
from splitpaste.ocr_pack import find_rapidocr_exe

IS_WINDOWS = sys.platform == "win32"

# CJK unified ideographs, CJK punctuation, and full-width symbols.
_CJK_CLASS = r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]"
_CJK_INNER_SPACE = re.compile(rf"(?<={_CJK_CLASS})[ \t]+(?={_CJK_CLASS})")
_SPACE_AFTER_FULLWIDTH_PUNCT = re.compile(r"(?<=[，。；：！？、（【《“‘])[ \t]+(?=\S)")
_SPACE_BEFORE_ASCII_PUNCT = re.compile(rf"(?<={_CJK_CLASS})[ \t]+(?=[,.;:!?)\]])")
_SPACE_AFTER_OPEN_PUNCT = re.compile(rf"(?<=[(\[])[ \t]+(?={_CJK_CLASS})")

# Linear contrast stretch lookup table: map [28, 232] -> [0, 255].
_CONTRAST_LUT = bytes(
    0 if v <= 28 else (255 if v >= 232 else int((v - 28) * 255 / (232 - 28)))
    for v in range(256)
)


@dataclass(frozen=True)
class OcrOutcome:
    """Result of running OCR on a single image."""

    text: str = ""
    error: str = ""


def clean_ocr_text(lines: list[str]) -> str:
    """Normalize OCR line output by removing extraneous CJK spacing while keeping English spaces."""
    cleaned: list[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        line = _CJK_INNER_SPACE.sub("", line)
        line = _SPACE_AFTER_FULLWIDTH_PUNCT.sub("", line)
        line = _SPACE_BEFORE_ASCII_PUNCT.sub("", line)
        line = _SPACE_AFTER_OPEN_PUNCT.sub("", line)
        cleaned.append(line)
    return "\n".join(cleaned)


def _mean_luminance(image: QImage) -> float:
    """Estimate mean luminance [0..255] by sampling Format_ARGB32 (BGRA) bytes."""
    raw = bytes(image.constBits()[: image.sizeInBytes()])
    total_pixels = len(raw) // 4
    if total_pixels <= 0:
        return 255.0
    # Sample up to ~4096 pixels for speed.
    stride_px = max(1, total_pixels // 4096)
    step = stride_px * 4
    b_vals = raw[0::step]
    g_vals = raw[1::step]
    r_vals = raw[2::step]
    n = min(len(b_vals), len(g_vals), len(r_vals))
    if n == 0:
        return 255.0
    lum_sum = sum(77 * r_vals[i] + 150 * g_vals[i] + 29 * b_vals[i] for i in range(n))
    return lum_sum / (256.0 * n)


def _stretch_contrast_argb32(image: QImage) -> QImage:
    """Apply fast contrast stretching on RGB channels of an ARGB32 image."""
    w, h = image.width(), image.height()
    raw = bytearray(image.constBits()[: image.sizeInBytes()])
    # Apply LUT to B, G, R channels while keeping A channel at 255.
    raw[0::4] = bytes(raw[0::4]).translate(_CONTRAST_LUT)
    raw[1::4] = bytes(raw[1::4]).translate(_CONTRAST_LUT)
    raw[2::4] = bytes(raw[2::4]).translate(_CONTRAST_LUT)
    out = QImage(bytes(raw), w, h, image.bytesPerLine(), QImage.Format.Format_ARGB32)
    return out.copy()


def prepare_image_for_ocr(
    image: QImage,
    *,
    max_dim: int = 2600,
    enhance_for_winrt: bool = True,
    padding: int = 24,
) -> QImage:
    """Preprocess screenshot for OCR: flatten alpha, upscale small text, optional dark-mode invert & contrast, and pad."""
    if image.isNull() or image.width() <= 0 or image.height() <= 0:
        return QImage()

    pad = max(0, int(padding))
    limit = max(1, int(max_dim) - pad * 2)
    src = image
    w, h = src.width(), src.height()

    if max(w, h) > limit:
        src = src.scaled(
            limit,
            limit,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    elif max(w, h) < 600 or min(w, h) < 200:
        scale = min(2, max(1, limit // max(w, h)))
        if scale > 1:
            src = src.scaled(
                w * scale,
                h * scale,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

    # Flatten transparency onto solid white.
    flat = QImage(src.width(), src.height(), QImage.Format.Format_ARGB32)
    flat.fill(QColor(255, 255, 255))
    painter = QPainter(flat)
    try:
        painter.drawImage(0, 0, src)
    finally:
        painter.end()

    if enhance_for_winrt:
        # Dark-mode screenshots (light text on dark background) invert cleanly to black-on-white.
        if _mean_luminance(flat) < 120.0:
            flat.invertPixels(QImage.InvertMode.InvertRgb)
        flat = _stretch_contrast_argb32(flat)

    if pad <= 0:
        return flat

    # Add a clean white border so edge-hugging text is never clipped.
    padded = QImage(flat.width() + pad * 2, flat.height() + pad * 2, QImage.Format.Format_ARGB32)
    padded.fill(QColor(255, 255, 255))
    border_painter = QPainter(padded)
    try:
        border_painter.drawImage(pad, pad, flat)
    finally:
        border_painter.end()
    return padded


def _create_winrt_engine():
    from winrt.windows.media.ocr import OcrEngine

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is not None:
        return engine

    available = list(OcrEngine.available_recognizer_languages)
    if not available:
        return None
    for prefix in ("zh-hans", "zh", "en"):
        for lang in available:
            if lang.language_tag.lower().startswith(prefix):
                candidate = OcrEngine.try_create_from_language(lang)
                if candidate is not None:
                    return candidate
    return OcrEngine.try_create_from_language(available[0])


def recognize_with_winrt(image: QImage) -> OcrOutcome:
    """Run preprocessed Windows built-in WinRT OCR on *image*."""
    if not IS_WINDOWS:
        return OcrOutcome(error="当前系统不支持本地图片识别")
    if image is None or image.isNull():
        return OcrOutcome(error="无效图片")

    try:
        from winrt.windows.graphics.imaging import (
            BitmapAlphaMode,
            BitmapPixelFormat,
            SoftwareBitmap,
        )
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
    except Exception:
        return OcrOutcome(error="缺少 Windows OCR 运行组件")

    try:
        engine = _create_winrt_engine()
        if engine is None:
            return OcrOutcome(error="系统未安装 OCR 语言包")

        max_dim = int(getattr(OcrEngine, "max_image_dimension", 2600) or 2600)
        prepared = prepare_image_for_ocr(image, max_dim=max_dim, enhance_for_winrt=True)
        if prepared.isNull():
            return OcrOutcome(error="无效图片")

        raw_bytes = bytes(prepared.constBits()[: prepared.sizeInBytes()])
        writer = DataWriter()
        writer.write_bytes(raw_bytes)
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(),
            BitmapPixelFormat.BGRA8,
            prepared.width(),
            prepared.height(),
            BitmapAlphaMode.IGNORE,
        )

        async def _recognize() -> list[str]:
            result = await engine.recognize_async(bitmap)
            return [line.text for line in result.lines]

        lines = asyncio.run(_recognize())
        return OcrOutcome(text=clean_ocr_text(lines))
    except Exception as exc:
        get_logger(__name__).error("Windows WinRT OCR failed: %s", exc, exc_info=True)
        return OcrOutcome(error=f"识别失败：{exc}")


def _rapidocr_model_args(models_dir: Path) -> list[str]:
    """Prefer PP-OCRv4 models when present in the RapidOCR-json models directory."""
    args: list[str] = []
    det_v4 = models_dir / "ch_PP-OCRv4_det_infer.onnx"
    rec_v4 = models_dir / "ch_PP-OCRv4_rec_infer.onnx"
    cls_v2 = models_dir / "ch_ppocr_mobile_v2.0_cls_infer.onnx"
    keys = models_dir / "ppocr_keys_v1.txt"
    if det_v4.is_file() and rec_v4.is_file():
        args.extend([f"--det={det_v4.name}", f"--rec={rec_v4.name}"])
        if cls_v2.is_file():
            args.append(f"--cls={cls_v2.name}")
        if keys.is_file():
            args.append(f"--keys={keys.name}")
    return args


class RapidOcrRunner:
    """Manages a persistent RapidOCR-json.exe subprocess for fast offline recognition."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._exe_path: Path | None = None

    def shutdown(self) -> None:
        with self._lock:
            self._close_locked()

    def _close_locked(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except OSError:
                pass
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
            self._exe_path = None

    def _ensure_started_locked(self, exe_path: Path) -> subprocess.Popen[bytes]:
        if self._proc is not None and self._proc.poll() is None and self._exe_path == exe_path:
            return self._proc
        self._close_locked()
        models_dir = exe_path.parent / "models"
        cmd = [str(exe_path), "--models=models", "--ensure_ascii=1", *_rapidocr_model_args(models_dir)]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            cmd,
            cwd=str(exe_path.parent),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        # Drain startup banner until "OCR init completed."
        assert proc.stdout is not None
        for _ in range(30):
            line = proc.stdout.readline()
            if not line:
                proc.wait(timeout=2)
                raise RuntimeError("高精度 OCR 引擎启动失败")
            if b"OCR init completed" in line:
                break
        self._proc = proc
        self._exe_path = exe_path
        return proc

    def recognize(self, image: QImage, exe_path: Path | None = None) -> OcrOutcome:
        target_exe = exe_path or find_rapidocr_exe()
        if target_exe is None:
            return OcrOutcome(error="未下载高精度识别资源包，请在设置中下载")

        prepared = prepare_image_for_ocr(image, max_dim=2600, enhance_for_winrt=False)
        if prepared.isNull():
            return OcrOutcome(error="无效图片")

        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if not prepared.save(buf, "PNG"):
            return OcrOutcome(error="图片编码失败")
        b64 = base64.b64encode(bytes(buf.data())).decode("ascii")
        payload = (json.dumps({"image_base64": b64}) + "\n").encode("utf-8")

        with self._lock:
            for attempt in range(2):
                try:
                    proc = self._ensure_started_locked(target_exe)
                    assert proc.stdin is not None and proc.stdout is not None
                    proc.stdin.write(payload)
                    proc.stdin.flush()
                    raw_line = proc.stdout.readline()
                    if not raw_line:
                        self._close_locked()
                        if attempt == 0:
                            continue
                        return OcrOutcome(error="高精度 OCR 引擎无响应")
                    parsed = json.loads(raw_line.decode("utf-8", errors="replace"))
                    code = parsed.get("code")
                    if code == 101:
                        return OcrOutcome(text="")
                    if code == 100:
                        items = parsed.get("data") or []
                        lines = [
                            str(item.get("text", "")).strip()
                            for item in items
                            if isinstance(item, dict) and str(item.get("text", "")).strip()
                        ]
                        return OcrOutcome(text="\n".join(lines))
                    return OcrOutcome(error=f"高精度识别失败：{parsed.get('data', code)}")
                except Exception as exc:
                    self._close_locked()
                    if attempt == 0:
                        continue
                    get_logger(__name__).error("RapidOCR execution failed: %s", exc, exc_info=True)
                    return OcrOutcome(error=f"高精度识别异常：{exc}")
        return OcrOutcome(error="高精度识别失败")


_RAPIDOCR_RUNNER = RapidOcrRunner()


def shutdown_ocr_engines() -> None:
    """Terminate any persistent external OCR subprocess."""
    _RAPIDOCR_RUNNER.shutdown()


def recognize_image(image: QImage, *, engine: str = "rapidocr") -> OcrOutcome:
    """Run the selected OCR engine on *image* with preprocessing."""
    if engine == "rapidocr":
        return _RAPIDOCR_RUNNER.recognize(image)
    return recognize_with_winrt(image)


class _OcrSignals(QObject):
    finished = Signal(str, object)


class OcrTask(QRunnable):
    """Background OCR task executed on a Qt thread pool."""

    def __init__(
        self,
        entry_id: str,
        image: QImage,
        *,
        engine: str = "rapidocr",
        recognizer=recognize_image,
    ) -> None:
        super().__init__()
        self.entry_id = entry_id
        self.image = image.copy()
        self._engine = engine
        self._recognizer = recognizer
        self.signals = _OcrSignals()

    def run(self) -> None:
        try:
            outcome = self._recognizer(self.image, engine=self._engine)
        except TypeError:
            outcome = self._recognizer(self.image)
        except Exception as exc:
            outcome = OcrOutcome(error=f"识别失败：{exc}")
        self.signals.finished.emit(self.entry_id, outcome)
