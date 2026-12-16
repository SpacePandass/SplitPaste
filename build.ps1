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

$SpecFile = Join-Path $PSScriptRoot "SplitPaste.spec"

$BuildArgs = @(
    "-m", "PyInstaller",
    "--distpath", $OutputDir,
    "--noconfirm",
    "--clean",
    $SpecFile
)

& $PythonExe @BuildArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

$OutExe = Join-Path $OutputDir "SplitPaste.exe"
$SizeMB = [math]::Round((Get-Item $OutExe).Length / 1MB, 2)
Write-Host "Build succeeded: $OutExe ($SizeMB MB)" -ForegroundColor Green
