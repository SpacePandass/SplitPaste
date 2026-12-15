# Build script for SplitPaste Windows executable (Win10/Win11 x64)
# Usage: .\build.ps1

param(
    [string]$OutputDir = (Join-Path $PSScriptRoot "dist"),
    [string]$PythonExe = "python"
)

$ErrorActionPreference = "Stop"

$CondaEnvDir = & $PythonExe -c "import sys; print(sys.prefix)"
if ($LASTEXITCODE -ne 0) { throw "Cannot resolve Python environment" }
$CondaLibBin = Join-Path $CondaEnvDir "Library\bin"
if (Test-Path $CondaLibBin) {
    $env:PATH = "$CondaLibBin;$CondaEnvDir;$env:PATH"
}

Write-Host "Building SplitPaste.exe using $PythonExe ..." -ForegroundColor Cyan

$IconPath = Join-Path $PSScriptRoot "assets\SplitPaste.ico"
$EntryScript = Join-Path $PSScriptRoot "main.py"

$BuildArgs = @(
    "-m", "PyInstaller",
    "--distpath", $OutputDir,
    "--noconfirm",
    "--clean",
    "--noconsole",
    "--onefile",
    "--name", "SplitPaste",
    "--version-file", (Join-Path $PSScriptRoot "assets\version.txt"),
    "--add-data", "$(Join-Path $PSScriptRoot 'README.md');.",
    "--add-data", "$(Join-Path $PSScriptRoot 'assets\jade-coast.json');assets",
    "--collect-submodules", "winrt",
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
    $BuildArgs += @("--icon", $IconPath)
}

$BuildArgs += $EntryScript

& $PythonExe @BuildArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

$OutExe = Join-Path $OutputDir "SplitPaste.exe"
$SizeMB = [math]::Round((Get-Item $OutExe).Length / 1MB, 2)
Write-Host "Build succeeded: $OutExe ($SizeMB MB)" -ForegroundColor Green
