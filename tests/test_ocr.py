"""Tests for offline clipboard image OCR, preprocessing, resource pack, and UI integration."""

from __future__ import annotations

import os
import sys
import hashlib
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, QMimeData, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMessageBox

from splitpaste import app, logging_setup, ocr, ocr_pack, paste_queue, win_input
from splitpaste.config import AppConfig
from splitpaste.settings_dialog import SettingsDialog


@pytest.fixture(autouse=True)
def user_data(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.fixture(scope="module")
def qt():
    import gc

    instance = QApplication.instance() or QApplication([])
    yield instance
    instance.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()


@pytest.fixture
def window(qt, monkeypatch):
    monkeypatch.setattr(app.excel, "is_excel_copy", lambda: False)
    clipboard = Mock()
    clipboard.ownsClipboard.return_value = True
    clipboard.setMimeData.side_effect = lambda mime: setattr(clipboard.text, "return_value", mime.text())
    monkeypatch.setattr(app, "clipboard_capture_allowed", lambda: True)
    fake = SimpleNamespace(clipboard=lambda: clipboard)
    for module in (app, paste_queue):
        monkeypatch.setattr(module, "QApplication", fake)
    for module in (app, win_input):
        monkeypatch.setattr(module, "foreground_window", lambda: 43210)
        monkeypatch.setattr(module, "clipboard_sequence", lambda: 55)
    monkeypatch.setattr(win_input, "external_window", lambda hwnd: bool(hwnd))
    monkeypatch.setattr(win_input, "window_focus", lambda hwnd: 0)
    monkeypatch.setattr(win_input, "modifiers_held", lambda: False)
    monkeypatch.setattr(win_input, "send_paste", Mock(return_value=True))
    monkeypatch.setattr(win_input, "send_post_key", Mock(return_value=True))
    monkeypatch.setattr(app.SplitPasteWindow, "_setup_tray", lambda self: None)
    monkeypatch.setattr(app, "read_windows_clipboard_history", Mock(return_value=[]))
    cfg = AppConfig(
        enable_hotkeys=False,
        auto_listen=False,
        ocr_clipboard_image=True,
        ocr_engine="windows",
        split_comma=True,
        split_newline=True,
    )
    widget = app.SplitPasteWindow(cfg, persist_config=False)
    yield widget
    widget._queue.cancel()
    widget._is_exiting = True
    widget._ocr_pool.clear()
    widget._ocr_pool.waitForDone(2000)
    widget.deleteLater()
    qt.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_clean_ocr_text_removes_cjk_spaces_and_preserves_english():
    lines = [
        "  张 三 , 李 四 ， Hello World  ",
        "",
        "SpIitPaste 12345 测 试",
        "（ 备 注 ： 测 试 ）",
    ]
    cleaned = ocr.clean_ocr_text(lines)
    assert cleaned == "张三, 李四，Hello World\nSpIitPaste 12345 测试\n（备注：测试）"


def test_prepare_image_for_ocr_scales_pads_and_inverts_dark_mode(qt):
    small = QImage(100, 50, QImage.Format.Format_ARGB32)
    small.fill(Qt.GlobalColor.transparent)
    upscaled = ocr.prepare_image_for_ocr(small, max_dim=2600, enhance_for_winrt=True, padding=20)
    assert upscaled.width() == 200 + 40
    assert upscaled.height() == 100 + 40
    # Transparent pixels flattened onto white background.
    assert upscaled.pixelColor(0, 0) == QColor(255, 255, 255)

    # Dark-mode image gets inverted to light background for Windows OCR, but stays dark for RapidOCR.
    dark = QImage(200, 80, QImage.Format.Format_ARGB32)
    dark.fill(QColor(20, 20, 20))
    winrt_img = ocr.prepare_image_for_ocr(dark, max_dim=2600, enhance_for_winrt=True, padding=10)
    rapid_img = ocr.prepare_image_for_ocr(dark, max_dim=2600, enhance_for_winrt=False, padding=10)
    assert winrt_img.pixelColor(winrt_img.width() // 2, winrt_img.height() // 2).red() > 200
    assert rapid_img.pixelColor(rapid_img.width() // 2, rapid_img.height() // 2).red() < 40

    large = QImage(4000, 1000, QImage.Format.Format_ARGB32)
    large.fill(Qt.GlobalColor.white)
    downscaled = ocr.prepare_image_for_ocr(large, max_dim=2000, enhance_for_winrt=False, padding=20)
    assert downscaled.width() <= 2000
    assert downscaled.height() <= 2000


@pytest.mark.skipif(sys.platform != "win32", reason="Windows WinRT OCR only")
@pytest.mark.parametrize("dark_mode", [False, True])
def test_recognize_image_windows_real_ocr_light_and_dark(qt, dark_mode):
    font_family = "Microsoft YaHei"
    for candidate in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(candidate):
            font_id = QFontDatabase.addApplicationFont(candidate)
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                font_family = families[0]
                break

    img = QImage(460, 140, QImage.Format.Format_ARGB32)
    img.fill(QColor(24, 24, 28) if dark_mode else Qt.GlobalColor.white)
    painter = QPainter(img)
    painter.setPen(QColor(240, 240, 240) if dark_mode else QColor("black"))
    painter.setFont(QFont(font_family, 26))
    painter.drawText(20, 55, "张三，李四")
    painter.drawText(20, 115, "SplitPaste 2026")
    painter.end()

    outcome = ocr.recognize_image(img, engine="windows")
    assert outcome.error == ""
    assert "张三" in outcome.text
    assert "李四" in outcome.text
    assert "Paste" in outcome.text
    assert "2026" in outcome.text


def _pin_test_zip(monkeypatch, archive):
    def sha(data):
        return hashlib.sha256(data).hexdigest()
    with zipfile.ZipFile(archive) as zf:
        files = {name: sha(zf.read(name)) for name in zf.namelist()}
    monkeypatch.setattr(ocr_pack.ocr_trust, "ARCHIVE_SHA256", {".zip": sha(archive.read_bytes())})
    monkeypatch.setattr(ocr_pack.ocr_trust, "PACK_FILE_SHA256", files)


def test_install_and_remove_rapidocr_zip_pack(tmp_path: Path, monkeypatch):
    archive = tmp_path / "RapidOCR-json.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("RapidOCR-json_v0.2.0/RapidOCR-json.exe", b"stub-exe")
        zf.writestr("RapidOCR-json_v0.2.0/models/ch_PP-OCRv4_det_infer.onnx", b"stub-model")

    monkeypatch.setattr(ocr_pack.ocr_trust, "ARCHIVE_SHA256", {})
    monkeypatch.setattr(ocr_pack.ocr_trust, "PACK_FILE_SHA256", {})
    assert not ocr_pack.is_rapidocr_installed()
    with pytest.raises(ValueError, match="可信"):
        ocr_pack.install_rapidocr_archive(archive)
    _pin_test_zip(monkeypatch, archive)
    installed = ocr_pack.install_rapidocr_archive(archive)
    assert installed.name == "RapidOCR-json.exe"
    assert ocr_pack.is_rapidocr_installed()
    assert ocr_pack.find_rapidocr_exe() == installed
    assert ocr_pack.verified_rapidocr_exe() == installed
    changed_file = installed.parent / "models" / "ch_PP-OCRv4_det_infer.onnx"
    changed_file.write_bytes(b"changed model")
    with pytest.raises(ValueError, match="SHA-256"):
        ocr_pack.verified_rapidocr_exe()
    changed_file.write_bytes(b"stub-model")
    new_archive = tmp_path / "different.zip"
    with zipfile.ZipFile(new_archive, "w") as zf:
        zf.writestr("readme.txt", b"unlisted edition")
    with pytest.raises(ValueError, match="SHA-256"):
        ocr_pack.install_rapidocr_archive(new_archive)
    assert ocr_pack.verified_rapidocr_exe() == installed

    ocr_pack.remove_rapidocr_pack()
    assert not ocr_pack.is_rapidocr_installed()


def test_install_rapidocr_rejects_invalid_archive(tmp_path: Path):
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("readme.txt", b"not rapidocr")
    with pytest.raises(ValueError):
        ocr_pack.install_rapidocr_archive(bad_zip)


def test_settings_requires_pack_before_enabling_rapidocr(qt, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ocr_pack.ocr_trust, "ARCHIVE_SHA256", {})
    monkeypatch.setattr(ocr_pack.ocr_trust, "PACK_FILE_SHA256", {})
    prompts = []
    monkeypatch.setattr(
        SettingsDialog,
        "_confirm_dialog",
        lambda self, title, text, **kwargs: (prompts.append(title), False)[1],
    )
    assert AppConfig().ocr_engine == "off"
    dialog = SettingsDialog(AppConfig())
    assert dialog._current_ocr_engine() == "off"
    assert dialog.log_folder_btn.text() == "打开日志目录"

    # Selecting rapidocr without a pack prompts and reverts to "off".
    rapid_idx = dialog.ocr_engine_combo.findData("rapidocr")
    dialog.ocr_engine_combo.setCurrentIndex(rapid_idx)
    assert not dialog.ocr_engine_combo.model().item(rapid_idx).isEnabled()
    assert not dialog.ocr_download_btn.isEnabled()
    assert not dialog.ocr_import_btn.isEnabled()
    assert prompts == []
    assert dialog._current_ocr_engine() == "off"

    # Switching to Windows OCR works without downloading a pack.
    win_idx = dialog.ocr_engine_combo.findData("windows")
    dialog.ocr_engine_combo.setCurrentIndex(win_idx)
    assert dialog._current_ocr_engine() == "windows"
    dialog.deleteLater()

    # Once pack is installed, RapidOCR can be selected and saved.
    archive = tmp_path / "RapidOCR-json.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("RapidOCR-json/RapidOCR-json.exe", b"stub")
        zf.writestr("RapidOCR-json/models/ppocr_keys_v1.txt", b"a\n")
    _pin_test_zip(monkeypatch, archive)
    ocr_pack.install_rapidocr_archive(archive)

    dialog2 = SettingsDialog(AppConfig())
    dialog2.ocr_engine_combo.setCurrentIndex(dialog2.ocr_engine_combo.findData("rapidocr"))
    assert dialog2._current_ocr_engine() == "rapidocr"
    dialog2.chk_auto_ocr.setChecked(True)
    dialog2._on_save()
    cfg = dialog2.result_config()
    assert cfg.ocr_engine == "rapidocr"
    assert cfg.ocr_clipboard_image is True
    dialog2.deleteLater()


def test_7z_offline_import_checks_local_helper_and_never_uses_network(tmp_path, monkeypatch):
    vendor = tmp_path / "publisher"
    vendor.mkdir()
    archive = vendor / "test.7z"
    archive.write_bytes(b"synthetic archive")
    helper = vendor / "7zr.exe"
    approved = b"synthetic approved helper, not executable"
    helper.write_bytes(b"not the approved helper")
    files = {"RapidOCR-json.exe": b"mock exe", "models/test.onnx": b"mock model"}

    def sha(data):
        return hashlib.sha256(data).hexdigest()

    monkeypatch.setattr(ocr_pack.ocr_trust, "ARCHIVE_SHA256", {".7z": sha(archive.read_bytes())})
    monkeypatch.setattr(ocr_pack.ocr_trust, "PACK_FILE_SHA256", {k: sha(v) for k, v in files.items()})
    monkeypatch.setattr(ocr_pack.ocr_trust, "EXTRACTOR_SHA256", sha(approved))
    untouchable_download = Mock(side_effect=OSError("network disabled in test"))
    monkeypatch.setattr(ocr_pack, "_download_file_winhttp", untouchable_download)

    def extract(command, **kwargs):
        assert Path(command[0]) != helper and Path(command[0]).read_bytes() == approved
        dest = Path(command[3][2:])
        for name, data in files.items():
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return Mock(returncode=0)

    subprocess_mock = Mock(side_effect=extract)
    monkeypatch.setattr(ocr_pack.subprocess, "run", subprocess_mock)
    data_dir = tmp_path / "data"
    with pytest.raises(OSError, match="network disabled"):
        ocr_pack.install_rapidocr_archive(archive, ocr_dir=data_dir)
    subprocess_mock.assert_not_called()
    untouchable_download.reset_mock()
    helper.write_bytes(approved)
    assert ocr_pack.install_rapidocr_archive(archive, ocr_dir=data_dir).is_file()
    subprocess_mock.assert_called_once()
    untouchable_download.assert_not_called()


def test_official_rapidocr_v4_recognizer_filename(tmp_path):
    for name in ("ch_PP-OCRv4_det_infer.onnx", "rec_ch_PP-OCRv4_infer.onnx",
                 "ch_ppocr_mobile_v2.0_cls_infer.onnx", "ppocr_keys_v1.txt"):
        (tmp_path / name).touch()
    assert ocr._rapidocr_model_args(tmp_path) == [
        "--det=ch_PP-OCRv4_det_infer.onnx", "--rec=rec_ch_PP-OCRv4_infer.onnx",
        "--cls=ch_ppocr_mobile_v2.0_cls_infer.onnx", "--keys=ppocr_keys_v1.txt",
    ]


def test_rapidocr_timeout_reaps_a_mock_helper(tmp_path: Path, monkeypatch):
    runner = ocr.RapidOcrRunner()
    released = threading.Event()
    proc = Mock()
    proc.poll.return_value = None
    proc.kill.side_effect = released.set
    monkeypatch.setattr(ocr, "verified_rapidocr_exe", lambda cancel: tmp_path / "mock.exe")
    monkeypatch.setattr(ocr, "OCR_TIMEOUT_SECONDS", 0.03)
    monkeypatch.setattr(ocr.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(runner, "_exchange", lambda *args: released.wait(1))
    image = QImage(32, 32, QImage.Format.Format_ARGB32)
    image.fill(0xFFFFFFFF)
    assert "超时" in runner.recognize(image).error
    proc.kill.assert_called_once()
    proc.wait.assert_called_once_with(timeout=1)
    proc.stdin.close.assert_called_once()
    proc.stdout.close.assert_called_once()


def test_error_only_logging_file_and_console(tmp_path: Path, capsys, monkeypatch):
    log_dir = tmp_path / "logs"
    monkeypatch.delattr(sys, "frozen", raising=False)
    logger = logging_setup.setup_error_logging(log_dir=log_dir, force=True)

    logger.info("info should be ignored")
    logger.warning("warning should be ignored")
    assert not (log_dir / "error.log").exists()
    assert capsys.readouterr().err == ""

    logger.error("boom error detail")
    for h in logger.handlers:
        h.flush()
    log_text = (log_dir / "error.log").read_text(encoding="utf-8")
    assert "boom error detail" in log_text
    assert "info should be ignored" not in log_text
    assert "boom error detail" in capsys.readouterr().err

    # Frozen mode writes only to file, not console.
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    frozen_logger = logging_setup.setup_error_logging(log_dir=log_dir, force=True)
    frozen_logger.error("frozen error")
    for h in frozen_logger.handlers:
        h.flush()
    assert "frozen error" in (log_dir / "error.log").read_text(encoding="utf-8")
    assert capsys.readouterr().err == ""


def test_clipboard_image_auto_ocr_splits_and_pastes(window, qt, monkeypatch):
    monkeypatch.setattr(
        ocr,
        "recognize_image",
        lambda _img, engine="windows", **kwargs: ocr.OcrOutcome(text="张三, 李四\n王五"),
    )
    clipboard = app.QApplication.clipboard()
    img = QImage(80, 40, QImage.Format.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    mime = QMimeData()
    mime.setImageData(img)
    clipboard.mimeData.return_value = mime
    clipboard.text.return_value = ""

    entry = window.load_from_clipboard(force=True)
    assert entry is not None
    assert entry.media is not None
    assert window._ocr_pool.waitForDone(3000)
    qt.processEvents()

    assert entry.ocr_status == "done"
    assert entry.ocr_text == "张三, 李四\n王五"
    assert [window._target_texts[k] for k in window._flat_targets] == [
        entry.media.label,
        "张三",
        "李四",
        "王五",
    ]
    assert window._next_target == (entry.entry_id, 1)

    window.paste_next_item()
    clipboard.setText.assert_not_called()
    assert clipboard.setMimeData.call_args.args[0].text() == "张三"
    assert window._queue.jobs[0].media is None
    assert window._queue.jobs[0].post_key == window._config.post_key
    window._queue.cancel()

    window.paste_target(entry.entry_id, 0)
    assert window._queue.jobs[0].media == entry.media
    assert window._queue.jobs[0].post_key == "none"
    window._queue.cancel()

    window.btn_comma.setChecked(False)
    assert [window._target_texts[k] for k in window._flat_targets] == [
        entry.media.label,
        "张三, 李四",
        "王五",
    ]


def test_clipboard_image_manual_ocr_when_auto_disabled(window, qt, monkeypatch):
    window._config.ocr_clipboard_image = False
    monkeypatch.setattr(
        ocr,
        "recognize_image",
        lambda _img, engine="windows", **kwargs: ocr.OcrOutcome(text="A;B"),
    )
    clipboard = app.QApplication.clipboard()
    img = QImage(64, 32, QImage.Format.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    mime = QMimeData()
    mime.setImageData(img)
    clipboard.mimeData.return_value = mime
    clipboard.text.return_value = ""

    entry = window.load_from_clipboard(force=True)
    assert entry is not None
    assert entry.ocr_status == ""
    assert len(window._flat_targets) == 1

    from PySide6.QtWidgets import QPushButton
    button = next(b for b in window.items_container.findChildren(QPushButton) if b.text() == "识别文字")
    button.click()
    assert window._ocr_pool.waitForDone(3000)
    qt.processEvents()
    assert entry.ocr_status == "done"
    assert [window._target_texts[k] for k in window._flat_targets] == [
        entry.media.label,
        "A",
        "B",
    ]


def test_clipboard_image_ocr_error_handling(window, qt, monkeypatch):
    monkeypatch.setattr(
        ocr,
        "recognize_image",
        lambda _img, engine="windows", **kwargs: ocr.OcrOutcome(error="未下载高精度识别资源包，请在设置中下载"),
    )
    clipboard = app.QApplication.clipboard()
    img = QImage(64, 32, QImage.Format.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    mime = QMimeData()
    mime.setImageData(img)
    clipboard.mimeData.return_value = mime
    clipboard.text.return_value = ""

    entry = window.load_from_clipboard(force=True)
    assert entry is not None
    assert window._ocr_pool.waitForDone(3000)
    qt.processEvents()
    assert entry.ocr_status == "error"
    assert "未下载高精度识别资源包" in entry.ocr_error
    assert len(window._flat_targets) == 1



def test_ocr_pending_budget_delete_and_clear(window, qt, monkeypatch):
    from splitpaste.media import Media

    permit = threading.Event()
    events = []
    def recognize(img, **kwargs):
        events.append(kwargs["cancel_event"])
        assert permit.wait(1.5)
        return ocr.OcrOutcome(text="A,B")

    monkeypatch.setattr(ocr, "recognize_image", recognize)
    monkeypatch.setattr(app, "OCR_MAX_PENDING", 2)
    monkeypatch.setattr(app, "OCR_MAX_IMAGE_BYTES", 900)
    monkeypatch.setattr(app, "OCR_MAX_PENDING_BYTES", 900)
    def add(side, label):
        img = QImage(side, side, QImage.Format_ARGB32)
        img.fill(0xFFFFFFFF)
        return window.add_clipboard_text(label, media=Media(image=img))

    try:
        running = add(10, "running")
        pending = add(10, "pending")
        full = add(10, "full")
        too_large = add(30, "too large")
        assert running.ocr_status == pending.ocr_status == "pending"
        assert "队列已满" in full.ocr_error and "图片超过" in too_large.ocr_error
        assert list(window._ocr_jobs) == [running.entry_id, pending.entry_id]
        window._delete_history_entry(pending.entry_id)
        assert pending.entry_id not in window._ocr_jobs
        window._trigger_image_ocr(full.entry_id)
        assert full.entry_id in window._ocr_jobs
        window._clear_history()
        assert window._ocr_jobs[running.entry_id][0].is_set()
        assert len(window._ocr_jobs) == 1
    finally:
        permit.set()
        assert window._ocr_pool.waitForDone(2200)
        qt.processEvents()
    assert len(events) == 1 and not window._ocr_jobs
    assert not window._history.entries and not running.ocr_text


def test_ocr_result_correction_rebuilds_only_affected_group(window, qt, monkeypatch):
    from PySide6.QtCore import QTimer
    from splitpaste.media import Media

    monkeypatch.setattr(ocr, "recognize_image", lambda *args, **kw: ocr.OcrOutcome(text="Old,Text"))
    prior = window.add_clipboard_text("Other,Batch")
    image = QImage(8, 8, QImage.Format_ARGB32)
    image.fill(0xFFFFFFFF)
    entry = window.add_clipboard_text("Image", media=Media(image=image))
    assert window._ocr_pool.waitForDone(2200)
    qt.processEvents()
    prior_frame = window._group_frames[prior.entry_id][1]
    entry.pasted_indices.add(1)
    def edit_dialog():
        dialog = window._settings_dialog
        assert dialog is not None and dialog.parent() is None
        assert dialog.objectName() == "SettingsDialog"
        dialog.findChild(app.QPlainTextEdit).setPlainText("Corrected,Entry")
        dialog.accept()

    QTimer.singleShot(0, edit_dialog)
    window._edit_ocr_text(entry.entry_id)
    assert entry.ocr_text == "Corrected,Entry"
    assert not entry.pasted_indices
    assert window._target_texts[entry.entry_id, 1] == "Corrected"
    assert window._group_frames[prior.entry_id][1] is prior_frame


def test_local_ocr_pack_enforces_size_and_deadline_and_cleans_stage(tmp_path, monkeypatch):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("RapidOCR-json/RapidOCR-json.exe", b"test")
        zf.writestr("RapidOCR-json/models/ppocr_keys_v1.txt", b"a\n")
    _pin_test_zip(monkeypatch, archive)
    data = tmp_path / "ocr"
    monkeypatch.setattr(ocr_pack, "PACK_MAX_BYTES", 8)
    with pytest.raises(ValueError, match="过大"):
        ocr_pack.install_rapidocr_archive(archive, ocr_dir=data)
    assert not list(data.iterdir())
    with pytest.raises(TimeoutError, match="超时"):
        ocr_pack.install_rapidocr_archive(archive, ocr_dir=data, deadline=ocr_pack.monotonic() - 1)
    assert not list(data.iterdir())



def test_ocr_wait_cancels_pending_winrt_operation():
    import asyncio

    async def check():
        running = asyncio.Event()
        cancel = threading.Event()

        async def stall():
            running.set()
            await asyncio.Future()

        class Operation:
            cancel = Mock()

            def __await__(self):
                return stall().__await__()

        operation = Operation()
        task = asyncio.create_task(ocr._await_winrt_recognition(operation, cancel))
        await asyncio.wait_for(running.wait(), timeout=1)
        cancel.set()
        with pytest.raises(InterruptedError):
            await asyncio.wait_for(task, timeout=1)
        operation.cancel.assert_called_once()

    asyncio.run(check())


@pytest.mark.parametrize("valid_mirror", [True, False])
def test_7z_helper_only_runs_after_verified_mirror(tmp_path, monkeypatch, valid_mirror):
    from time import monotonic

    approved = b"verified test fixture"
    monkeypatch.setattr(ocr_pack.ocr_trust, "EXTRACTOR_SHA256", hashlib.sha256(approved).hexdigest())
    urls = tuple(f"https://example.test/{n}" for n in range(1, 4))
    monkeypatch.setattr(ocr_pack, "SEVEN_ZIP_EXTRACTOR_URLS", urls)
    tried = []

    def download(url, path, **options):
        tried.append(url)
        assert options["max_bytes"] == ocr_pack.EXTRACTOR_MAX_BYTES
        if url == urls[0]:
            raise TimeoutError("synthetic network timeout")
        path.write_bytes(approved if valid_mirror and url == urls[-1] else b"wrong bytes")

    def execute(args, **kwargs):
        assert Path(args[0]).read_bytes() == approved
        return Mock(returncode=0)

    monkeypatch.setattr(ocr_pack, "_download_file_winhttp", download)
    spawn = Mock(side_effect=execute)
    monkeypatch.setattr(ocr_pack.subprocess, "run", spawn)
    args = tmp_path/"fake.7z", tmp_path/"out", tmp_path, ()
    if valid_mirror:
        ocr_pack._extract_7z(*args, deadline=monotonic()+10)
        spawn.assert_called_once()
    else:
        with pytest.raises(OSError):
            ocr_pack._extract_7z(*args, deadline=monotonic()+10)
        spawn.assert_not_called()
        assert not (tmp_path/"7zr.exe").exists()
    assert tried == list(urls)
