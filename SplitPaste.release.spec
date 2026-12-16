# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)

hiddenimports = []
hiddenimports += collect_submodules('winrt')

datas = [
    (str(ROOT / 'docs' / 'custom-themes.md'), 'docs'),
    (str(ROOT / 'assets' / 'jade-coast.json'), 'assets'),
    (str(ROOT / 'assets' / 'themes'), 'assets/themes'),
]

a = Analysis(
    [str(ROOT / 'main.py')],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtQml',
        'PySide6.QtQuick',
        'PySide6.QtQuickWidgets',
        'PySide6.QtSql',
        'PySide6.QtTest',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'PySide6.QtSvg',
        'PySide6.QtSvgWidgets',
        'PySide6.QtDBus',
        'PySide6.QtXml',
        'PySide6.QtPrintSupport',
        'PySide6.QtMultimedia',
        'ssl',
        '_ssl',
        'tkinter',
        'pytest',
    ],
    noarchive=False,
    optimize=0,
)

# Trim unused Qt/OpenSSL/Conda runtime binaries and Qt translations.
_DROP_EXACT = {
    'pyside6/opengl32sw.dll',
    'pyside6/qt6svg.dll',
    'pyside6/plugins/platforms/qdirect2d.dll',
    'pyside6/plugins/platforms/qoffscreen.dll',
    'pyside6/plugins/platforms/qminimal.dll',
    'pyside6/plugins/iconengines/qsvgicon.dll',
    'pyside6/plugins/imageformats/qtiff.dll',
    'pyside6/plugins/imageformats/qwebp.dll',
    'pyside6/plugins/imageformats/qsvg.dll',
    'pyside6/plugins/imageformats/qicns.dll',
    'pyside6/plugins/imageformats/qtga.dll',
    'pyside6/plugins/imageformats/qwbmp.dll',
    'pyside6/plugins/generic/qtuiotouchplugin.dll',
    # Duplicate VC++ runtimes already bundled at the archive root.
    'pyside6/msvcp140.dll',
    'shiboken6/msvcp140.dll',
    'pyside6/vcruntime140.dll',
    'shiboken6/vcruntime140.dll',
    'pyside6/vcruntime140_1.dll',
    'shiboken6/vcruntime140_1.dll',
    # Win10/Win11 inbox UCRT.
    'ucrtbase.dll',
}


def _should_drop(dest_name: str) -> bool:
    norm = dest_name.replace('\\', '/').lower()
    if norm in _DROP_EXACT:
        return True
    if norm.startswith('pyside6/translations/'):
        return True
    base = norm.rsplit('/', 1)[-1]
    if base.startswith('api-ms-win-'):
        return True
    if base.startswith(('libcrypto-', 'libssl-')) and base.endswith('.dll'):
        return True
    return False


a.binaries = [entry for entry in a.binaries if not _should_drop(entry[0])]
a.datas = [entry for entry in a.datas if not _should_drop(entry[0])]

pyz = PYZ(a.pure)

icon_path = ROOT / 'assets' / 'SplitPaste.ico'
version_path = ROOT / 'assets' / 'version.txt'

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SplitPaste',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(icon_path)] if icon_path.exists() else None,
    version=str(version_path) if version_path.exists() else None,
)
