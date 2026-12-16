"""Custom appearance configuration and rendering contracts."""
from dataclasses import replace
import os
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from splitpaste.appearance import Appearance
from splitpaste.config import AppConfig, load_config, save_config


def test_shared_default_and_independent_roundtrip(tmp_path):
    main = Appearance(image_path='main.png', font_color='#123456')
    settings = Appearance(image_path='settings.png', font_color='#abcdef')
    cfg = AppConfig(theme='custom', main_appearance=main, settings_appearance=settings)
    assert cfg.custom_shared is True
    assert cfg.appearance_for('settings') == main
    path = tmp_path / 'settings.json'
    save_config(replace(cfg, custom_shared=False), path)
    loaded = load_config(path)
    assert loaded.theme == 'custom'
    assert loaded.appearance_for('main') == main
    assert loaded.appearance_for('settings') == settings


def test_invalid_appearance_values_are_sanitized():
    cfg = AppConfig(theme='custom', main_appearance={
        'opacity': float('nan'), 'blur': 999, 'font_color': 'invalid',
        'crop_x': -1, 'crop_y': 2, 'crop_width': 5, 'crop_height': 0,
    }).sanitized()
    value = cfg.main_appearance
    assert value.opacity == 1.0
    assert value.blur == 40
    assert value.font_color == '#20243a'
    assert 0 <= value.crop_x < 1 and 0 <= value.crop_y < 1
    assert 0 < value.crop_width <= 1 - value.crop_x
    assert 0 < value.crop_height <= 1 - value.crop_y


@pytest.fixture(scope='module')
def qt():
    from PySide6.QtWidgets import QApplication
    application = QApplication.instance() or QApplication([])
    yield application


def test_background_crop_opacity_and_missing_file(qt, tmp_path):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QImage, QPainter
    from splitpaste.background import render_background

    source = QImage(100, 100, QImage.Format.Format_ARGB32)
    source.fill(QColor('red'))
    painter = QPainter(source)
    painter.fillRect(50, 0, 50, 100, QColor('blue'))
    painter.end()
    path = tmp_path / 'test.png'
    assert source.save(str(path))
    appearance = Appearance(image_path=str(path), crop_x=.5, crop_width=.5)
    assert render_background(appearance, QSize(50, 100)).pixelColor(25, 50) == QColor('blue')
    hidden = render_background(replace(appearance, opacity=0), QSize(50, 100))
    assert hidden.pixelColor(25, 50) == QColor('#F5F6FA')
    missing = render_background(Appearance(image_path='missing-file.png'), QSize(50, 100))
    assert missing.pixelColor(25, 50) == QColor('#F5F6FA')
    blurred = render_background(Appearance(image_path=str(path), blur=15), QSize(100, 100))
    assert blurred.pixelColor(49, 50) != source.pixelColor(49, 50)


def test_managed_import_survives_original_removal(qt, tmp_path):
    from PySide6.QtGui import QColor, QImage
    from splitpaste.background import import_background, load_image

    original = tmp_path / 'original.png'
    image = QImage(32, 20, QImage.Format.Format_RGB32)
    image.fill(QColor('green'))
    image.save(str(original))
    target = import_background(str(original), tmp_path / 'managed')
    assert import_background(str(original), tmp_path / 'managed') == target
    original.unlink()
    assert not load_image(target).isNull()


def test_custom_editor_sharing_independence_save_and_cancel(qt, tmp_path):
    from splitpaste.settings_dialog import SettingsDialog

    original = AppConfig(theme='custom', enable_hotkeys=False)
    dialog = SettingsDialog(original)
    assert dialog.chk_custom_shared.isChecked()
    assert not dialog.custom_target.isEnabled()
    dialog.appearance_editor.opacity_slider.setValue(45)
    dialog.appearance_editor.color_edit.setText('#123456')
    dialog.appearance_editor._validate_color()
    dialog._refresh_custom_previews()
    assert dialog.main_preview.appearance == dialog.settings_preview.appearance
    dialog.chk_custom_shared.setChecked(False)
    assert dialog._settings_appearance.font_color == '#123456'
    dialog.custom_target.setCurrentIndex(1)
    dialog.appearance_editor.color_edit.setText('#abcdef')
    dialog.appearance_editor._validate_color()
    dialog.appearance_editor.blur_slider.setValue(8)
    dialog._refresh_custom_previews()
    assert dialog.main_preview.appearance.font_color == '#123456'
    assert dialog.settings_preview.appearance.font_color == '#abcdef'
    dialog.chk_custom_shared.setChecked(True)
    assert dialog.custom_target.currentData() == 'main'
    dialog.chk_custom_shared.setChecked(False)
    dialog.custom_target.setCurrentIndex(1)
    assert dialog.appearance_editor.appearance().font_color == '#abcdef'
    dialog._on_save()
    result = dialog.result_config()
    assert result.main_appearance.font_color == '#123456'
    assert result.settings_appearance.font_color == '#abcdef'
    assert not result.custom_shared
    assert original.main_appearance == Appearance()
    path = tmp_path / 'settings.json'
    save_config(result, path)
    assert load_config(path) == result
    dialog.deleteLater()
    canceled = SettingsDialog(result)
    canceled.appearance_editor.blur_slider.setValue(35)
    canceled.reject()
    assert canceled.result_config() == result
    canceled.deleteLater()


def test_crop_drag_wheel_and_numeric_size(qt, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QImage
    from splitpaste.appearance_editor import CropDialog

    path = tmp_path / 'crop.png'
    image = QImage(100, 80, QImage.Format.Format_RGB32)
    image.fill(QColor('red'))
    image.save(str(path))
    value = Appearance(image_path=str(path))
    dialog = CropDialog(value)
    canvas = dialog.canvas
    canvas.resize(500, 400)
    canvas.set_selection(QRectF(.2, .2, .4, .4))
    center = canvas.view_selection().center()
    canvas.mousePressEvent(SimpleNamespace(button=lambda: Qt.MouseButton.LeftButton, position=lambda: center))
    canvas.mouseMoveEvent(SimpleNamespace(position=lambda: center+QPointF(25, 0)))
    canvas.mouseReleaseEvent(None)
    assert canvas.selection.x() > .2
    width = canvas.selection.width()
    canvas.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, 120), accept=Mock()))
    assert canvas.selection.width() < width
    dialog.width_spin.setValue(60)
    dialog.height_spin.setValue(50)
    result = dialog.result_appearance(value)
    assert result.crop_width == pytest.approx(.6)
    assert result.crop_height == pytest.approx(.5)
    assert not canvas.grab().isNull()
    dialog.deleteLater()


def test_contain_preserves_image_and_renderer_cache(qt, tmp_path, monkeypatch):
    from unittest.mock import Mock
    from PySide6.QtCore import QRectF, QSize
    from PySide6.QtGui import QColor, QImage, QPainter
    import splitpaste.background as background

    path = tmp_path / 'wide.png'
    source = QImage(100, 50, QImage.Format.Format_RGB32)
    source.fill(QColor('red'))
    source.save(str(path))
    value = Appearance(image_path=str(path), fit_mode='contain')
    image = background.render_background(value, QSize(100, 100))
    assert image.pixelColor(50, 0) == QColor('#F5F6FA')
    assert image.pixelColor(50, 50) == QColor('red')
    renderer = background.BackgroundRenderer()
    draw = Mock(wraps=background.render_background)
    monkeypatch.setattr(background, 'render_background', draw)
    painter = QPainter(image)
    renderer.paint(painter, QRectF(0, 0, 100, 100), value)
    renderer.paint(painter, QRectF(0, 0, 100, 100), value)
    painter.end()
    assert draw.call_count == 1


def test_narrow_crop_never_creates_huge_intermediate(qt, tmp_path, monkeypatch):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QImage
    from splitpaste.background import render_background

    original_scaled = QImage.scaled

    def guarded_scaled(image, size, mode, transform):
        intermediate = image.size().scaled(size, mode)
        assert max(intermediate.width(), intermediate.height()) <= 8192, 'oversized crop intermediate'
        return original_scaled(image, size, mode, transform)

    monkeypatch.setattr(QImage, 'scaled', guarded_scaled)
    source = QImage(2048, 2048, QImage.Format.Format_RGB32)
    source.fill(QColor('red'))
    path = tmp_path / 'narrow.png'
    source.save(str(path))
    result = render_background(Appearance(image_path=str(path), crop_width=.001), QSize(256, 256))
    assert result.size() == QSize(256, 256)


def test_independent_default_survives_rejoin_save_reopen(qt):
    from splitpaste.settings_dialog import SettingsDialog

    cfg = AppConfig(theme='custom', enable_hotkeys=False, custom_shared=False,
                    main_appearance=Appearance(font_color='#ff0000'))
    first = SettingsDialog(cfg)
    first.chk_custom_shared.setChecked(True)
    first._on_save()
    saved = first.result_config()
    first.deleteLater()
    reopened = SettingsDialog(saved)
    reopened.chk_custom_shared.setChecked(False)
    assert reopened._settings_appearance == Appearance()
    reopened.deleteLater()


def test_custom_page_is_transparent_and_preview_uses_target_size(qt):
    from PySide6.QtCore import QSize
    from splitpaste.settings_dialog import SettingsDialog

    dialog = SettingsDialog(AppConfig(theme='custom'))
    scroll = dialog.tabs.widget(3)
    assert not scroll.widget().autoFillBackground()
    assert not scroll.viewport().autoFillBackground()
    assert dialog.settings_preview.target_size == dialog.size()
    dialog.resize(900, 600)
    dialog.show()
    qt.processEvents()
    assert dialog.settings_preview.target_size == QSize(900, 600)
    dialog.deleteLater()


def test_custom_images_imported_even_when_builtin_mode_active(qt, tmp_path, monkeypatch):
    from pathlib import Path
    from PySide6.QtGui import QColor, QImage
    import splitpaste.settings_dialog as settings

    source = tmp_path / 'original.png'
    image = QImage(20, 20, QImage.Format.Format_RGB32)
    image.fill(QColor('blue'))
    image.save(str(source))
    monkeypatch.setattr(settings, 'get_app_data_dir', lambda: tmp_path / 'app')
    dialog = settings.SettingsDialog(AppConfig(enable_hotkeys=False))
    dialog.appearance_editor.set_appearance(Appearance(image_path=str(source)))
    dialog._on_save()
    saved = Path(dialog.result_config().main_appearance.image_path)
    assert saved != source and saved.is_file()
    assert saved.parent == tmp_path / 'app' / 'backgrounds'
    dialog.deleteLater()


@pytest.mark.parametrize('font_color', ['#20243a', '#ffffff', '#808080', '#935998', '#ff0000'])
def test_custom_foregrounds_readable_on_control_and_state_surfaces(font_color):
    from splitpaste.styles import contrast_ratio, palette

    colors = palette('custom', Appearance(font_color=font_color))
    pairs = (
        ('ink', 'panel'), ('ink', 'canvas'), ('ink', 'hover'),
        ('active', 'tint'), ('done', 'mint'), ('queued', 'waiting'), ('danger', 'rose'),
        ('on', 'accent'), ('on', 'strong'), ('on', 'pressed'),
    )
    for foreground, background in pairs:
        assert contrast_ratio(colors[foreground], colors[background]) >= 4.5, (foreground, background)
    assert len({colors['canvas'], colors['mint'], colors['tint'], colors['waiting']}) == 4


def test_crop_dialog_overrides_dark_system_surface(qt):
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QLabel, QDialogButtonBox
    from splitpaste.appearance_editor import CropDialog
    from splitpaste.styles import palette

    old_palette = qt.palette()
    dark_palette = QPalette(old_palette)
    dark_palette.setColor(QPalette.ColorRole.Window, QColor('#202020'))
    qt.setPalette(dark_palette)
    appearance = Appearance()
    colors = palette('custom', appearance)
    dialog = CropDialog(appearance)
    try:
        dialog.show()
        qt.processEvents()
        image = dialog.grab().toImage()
        assert image.pixelColor(2, 2) == QColor(colors['canvas'])
        assert dialog.findChild(QLabel).palette().color(QPalette.ColorRole.WindowText) == QColor(colors['ink'])
        button = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
        assert button.palette().color(QPalette.ColorRole.ButtonText) == QColor(colors['on'])
    finally:
        dialog.close()
        dialog.deleteLater()
        qt.setPalette(old_palette)


def test_blur_cover_has_no_edge_bleed_and_border_follows_theme(qt, tmp_path):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QImage
    from splitpaste.background import BackgroundWidget, render_background
    from splitpaste.styles import palette

    source = QImage(80, 80, QImage.Format.Format_RGB32)
    source.fill(QColor('#ff0000'))
    path = tmp_path / 'solid.png'
    source.save(str(path))
    blurred = render_background(Appearance(image_path=str(path), blur=20, fit_mode='cover'), QSize(80, 80))
    for pt in ((0, 0), (79, 79)):
        c = blurred.pixelColor(*pt)
        assert c.red() >= 250 and c.green() <= 10 and c.blue() <= 10

    dark_app = Appearance(font_color='#ffffff')
    widget = BackgroundWidget()
    widget.resize(100, 100)
    widget.set_appearance(dark_app)
    grabbed = widget.grab().toImage()
    assert grabbed.pixelColor(50, 0) == QColor(palette('custom', dark_app)['edge'])
    widget.deleteLater()


def test_responsive_custom_tab_and_enable_button(qt):
    from PySide6.QtWidgets import QBoxLayout
    from splitpaste.settings_dialog import SettingsDialog

    dialog = SettingsDialog(AppConfig(theme='light', enable_hotkeys=False))
    try:
        assert dialog.enable_custom_btn.isEnabled()
        assert dialog.enable_custom_btn.text() == '启用自定义'
        dialog.resize(800, 620)
        dialog.show()
        qt.processEvents()
        assert dialog._custom_body.direction() == QBoxLayout.Direction.LeftToRight
        dialog.resize(540, 620)
        qt.processEvents()
        assert dialog._custom_body.direction() == QBoxLayout.Direction.TopToBottom
        dialog.enable_custom_btn.click()
        qt.processEvents()
        assert not dialog.enable_custom_btn.isEnabled()
        assert dialog.enable_custom_btn.text() == '已启用自定义'
    finally:
        dialog.close()
        dialog.deleteLater()


def test_crop_target_aspect_ratio_and_editor_helpers(qt, tmp_path):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QImage
    from splitpaste.appearance_editor import CropDialog, _display_image_name

    path = tmp_path / 'wide.png'
    image = QImage(200, 100, QImage.Format.Format_RGB32)
    image.fill(QColor('green'))
    image.save(str(path))
    dialog = CropDialog(Appearance(image_path=str(path)), target_size=QSize(100, 100))
    try:
        assert dialog.chk_lock_ratio is not None
        dialog.chk_lock_ratio.setChecked(True)
        assert dialog.canvas.selection.width() == pytest.approx(0.5, abs=0.01)
        assert dialog.canvas.selection.height() == pytest.approx(1.0, abs=0.01)
    finally:
        dialog.deleteLater()

    hashed = tmp_path / 'backgrounds' / ('a' * 64 + '.png')
    assert _display_image_name(str(hashed)) == '已保存的背景图片 (.png)'
    assert _display_image_name('') == '未选择图片'


def test_control_opacity_persists_and_generates_translucent_qss(qt, tmp_path):
    from splitpaste.appearance_editor import AppearanceEditor
    from splitpaste.styles import get_stylesheet

    app = Appearance(control_opacity=0.45)
    cfg = AppConfig(theme='custom', main_appearance=app)
    path = tmp_path / 'settings.json'
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.main_appearance.control_opacity == pytest.approx(0.45)

    qss = get_stylesheet('custom', app)
    assert 'rgba(' in qss
    assert ', 115)' in qss

    editor = AppearanceEditor()
    editor.set_appearance(app)
    assert editor.control_opacity_slider.value() == 45
    assert editor.control_opacity_label.text() == '45%'
    editor.control_opacity_slider.setValue(70)
    assert editor.appearance().control_opacity == pytest.approx(0.7)
    editor.deleteLater()


def test_saved_custom_presets_roundtrip_and_settings_crud(qt, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    from splitpaste.appearance import CustomThemePreset
    from splitpaste.settings_dialog import SettingsDialog
    from splitpaste.styles import get_stylesheet

    preset_a = CustomThemePreset(
        preset_id='preset_a', name='主题 A', custom_shared=True,
        main_appearance=Appearance(font_color='#112233', control_opacity=0.6),
    )
    preset_b = CustomThemePreset(
        preset_id='preset_b', name='主题 B', custom_shared=False,
        main_appearance=Appearance(font_color='#445566'),
        settings_appearance=Appearance(font_color='#abcdef'),
    )
    cfg = AppConfig(
        theme=preset_b.theme_key,
        saved_custom_themes=[preset_a, preset_b],
        rotation_enabled=True,
        rotation_queue=[preset_a.theme_key, 'dark', preset_b.theme_key],
        rotation_trigger='interval',
        rotation_mode='random',
        rotation_interval_minutes=15,
    )
    path = tmp_path / 'settings.json'
    save_config(cfg, path)
    loaded = load_config(path)
    assert [p.name for p in loaded.saved_custom_themes] == ['主题 A', '主题 B']
    assert loaded.theme == preset_b.theme_key
    assert loaded.appearance_for('main').font_color == '#445566'
    assert loaded.appearance_for('settings').font_color == '#abcdef'
    assert 'rgba(' in get_stylesheet(preset_a.theme_key, loaded.appearance_for('main', preset_a.theme_key))

    dialog = SettingsDialog(loaded)
    try:
        assert dialog.custom_preset_combo.currentData() == 'preset_b'
        monkeypatch.setattr(QInputDialog, 'getText', staticmethod(lambda *a, **kw: ('我的新主题', True)))
        dialog._rename_current_preset()
        assert dialog.custom_preset_combo.currentText() == '我的新主题'
        dialog._delete_current_preset()
        assert len(dialog._saved_presets) == 1
        dialog._on_save()
        saved = dialog.result_config()
        assert [p.name for p in saved.saved_custom_themes] == ['主题 A']
        assert preset_b.theme_key not in saved.rotation_queue
    finally:
        dialog.deleteLater()


def test_theme_rotation_sequential_random_and_triggers(qt):
    from splitpaste.app import SplitPasteWindow
    from splitpaste.appearance import CustomThemePreset

    preset_a = CustomThemePreset(
        preset_id='pa', name='A', main_appearance=Appearance(font_color='#123456')
    )
    cfg = AppConfig(
        theme='light',
        auto_listen=False,
        enable_hotkeys=False,
        saved_custom_themes=[preset_a],
        rotation_enabled=True,
        rotation_queue=['light', 'dark', preset_a.theme_key],
        rotation_trigger='window_open',
        rotation_mode='sequential',
    )
    win = SplitPasteWindow(cfg, persist_config=False)
    try:
        win._advance_theme_rotation(save=False)
        assert win._config.theme == 'dark'
        win._advance_theme_rotation(save=False)
        assert win._config.theme == preset_a.theme_key
        win._advance_theme_rotation(save=False)
        assert win._config.theme == 'light'

        win._config.rotation_mode = 'random'
        for _ in range(5):
            prev = win._config.theme
            win._advance_theme_rotation(save=False)
            assert win._config.theme != prev

        win._config.rotation_trigger = 'interval'
        win._config.rotation_interval_minutes = 5
        win._sync_rotation_timer()
        assert win._rotation_timer.isActive()
        assert win._rotation_timer.interval() == 5 * 60_000
        win._config.rotation_enabled = False
        win._sync_rotation_timer()
        assert not win._rotation_timer.isActive()
    finally:
        win.close()
        win.deleteLater()


def test_system_settings_tab_language_autostart_exit_and_opacity(qt, monkeypatch, tmp_path):
    import splitpaste.settings_dialog as settings_mod

    called = []
    monkeypatch.setattr(settings_mod, "set_auto_start", lambda enabled: called.append(enabled) or True)
    cfg = AppConfig(language="zh_CN", auto_start=False, close_action="minimize", opacity=1.0, enable_hotkeys=False)
    dialog = settings_mod.SettingsDialog(cfg)
    try:
        assert dialog.tabs.count() == 5
        assert dialog.tabs.tabText(4) == "系统设置"
        dialog.language_combo.setCurrentIndex(dialog.language_combo.findData("en_US"))
        assert dialog.tabs.tabText(4) == "System"
        dialog.chk_auto_start.setChecked(True)
        dialog.close_action_combo.setCurrentIndex(dialog.close_action_combo.findData("exit"))
        dialog.opacity_slider.setValue(80)
        dialog._on_save()
        saved = dialog.result_config()
        assert saved.language == "en_US"
        assert saved.auto_start is True
        assert saved.close_action == "exit"
        assert saved.opacity == pytest.approx(0.8)
        assert called == [True]
        path = tmp_path / "settings.json"
        save_config(saved, path)
        assert load_config(path).language == "en_US"
        assert load_config(path).auto_start is True
    finally:
        dialog.deleteLater()



def test_restore_default_refreshes_light_theme_glyphs(qt, tmp_path, monkeypatch):
    from splitpaste.settings_dialog import SettingsDialog

    monkeypatch.setenv("APPDATA", str(tmp_path))
    dark = SettingsDialog(AppConfig(theme="dark"))
    light = SettingsDialog(AppConfig(theme="light"))
    try:
        def pixels(icon):
            return icon.pixmap(48, 48).toImage()

        assert pixels(dark.down) != pixels(light.down)
        dark.reset_defaults_btn.click()
        assert dark.theme_combo.currentData() == "light"
        assert all(pixels(getattr(dark, name)) == pixels(getattr(light, name))
                   for name in ("tick", "down", "up"))
    finally:
        dark.deleteLater()
        light.deleteLater()



def test_auto_start_checkbox_uses_current_registration_without_writing(qt, tmp_path, monkeypatch):
    from splitpaste import settings_dialog

    monkeypatch.setenv("APPDATA", str(tmp_path))
    updates = []
    monkeypatch.setattr(settings_dialog, "set_auto_start", lambda active: updates.append(active) or True)
    cfg = AppConfig(auto_start=True, enable_hotkeys=False)
    dialog = settings_dialog.SettingsDialog(cfg)
    try:
        dialog.sync_auto_start("")
        assert not dialog.chk_auto_start.isChecked()
        dialog._on_save()
        assert not dialog.result_config().auto_start and not updates
        dialog.sync_auto_start('"C:/Old/SplitPaste.exe"')
        assert dialog.chk_auto_start.isChecked()
        assert "SplitPaste.exe" not in dialog.chk_auto_start.toolTip()
        dialog.chk_auto_start.setChecked(False)
        dialog._on_save()
        assert updates == [False]
    finally:
        dialog.deleteLater()
