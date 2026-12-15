# Build script for SplitPaste Windows executable (Win10/Win11 x64)
# Usage: .\build.ps1

$ErrorActionPreference = "Stop"

$PythonExe = "D:\develop\python\envs\pypaste\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
} else {
    # Ensure conda Library\bin is on PATH so PyInstaller bundles ffi-8.dll and other runtime DLLs
    $CondaEnvDir = Split-Path -Parent $PythonExe
    $CondaLibBin = Join-Path $CondaEnvDir "Library\bin"
    if (Test-Path $CondaLibBin) {
        $env:PATH = "$CondaLibBin;$CondaEnvDir;$env:PATH"
    }
}

Write-Host "Building SplitPaste.exe using $PythonExe ..." -ForegroundColor Cyan

$IconPath = Join-Path $PSScriptRoot "assets\SplitPaste.ico"
$EntryScript = Join-Path $PSScriptRoot "main.py"

$Args = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--noconsole",
    "--onefile",
    "--name", "SplitPaste",
    "--collect-submodules", "winrt",
    "--exclude-module", "PySide6.QtNetwork",
    "--exclude-module", "PySide6.QtQml",
    "--exclude-module", "PySide6.QtQuick",
    "--exclude-module", "PySide6.QtQuickWidgets",
    "--exclude-module", "PySide6.QtSql",
    "--exclude-module", "PySide6.QtTest",
    "--exclude-module", "PySide6.QtOpenGL",
    "--exclude-module", "PySide6.QtOpenGLWidgets",
    "--exclude-module", "PySide6.QtSvg",
    "--exclude-module", "PySide6.QtSvgWidgets",
    "--exclude-module", "PySide6.QtDBus",
    "--exclude-module", "PySide6.QtXml",
    "--exclude-module", "PySide6.QtPrintSupport",
    "--exclude-module", "PySide6.QtMultimedia",
    "--exclude-module", "tkinter",
    "--exclude-module", "pytest"
)

if (Test-Path $IconPath) {
    $Args += @("--icon", $IconPath)
}

$Args += $EntryScript

& $PythonExe @Args
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

$OutExe = Join-Path $PSScriptRoot "dist\SplitPaste.exe"
$SizeMB = [math]::Round((Get-Item $OutExe).Length / 1MB, 2)
Write-Host "Build succeeded: $OutExe ($SizeMB MB)" -ForegroundColor Green
