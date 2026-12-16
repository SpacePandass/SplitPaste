# Build script for SplitPaste Windows executable (Win10/Win11 x64)
# Usage: .\build.ps1

param(
    [string]$OutputDir = (Join-Path $PSScriptRoot "dist"),
    [string]$PythonExe = "python",
    [string]$ReleaseZip,
    [string]$WorkDir = (Join-Path $PSScriptRoot "build")
)

$ErrorActionPreference = "Stop"

$CondaEnvDir = & $PythonExe -c "import sys; print(sys.prefix)"
if ($LASTEXITCODE -ne 0) { throw "Cannot resolve Python environment" }
$CondaLibBin = Join-Path $CondaEnvDir "Library\bin"
if (Test-Path $CondaLibBin) {
    $env:PATH = "$CondaLibBin;$CondaEnvDir;$env:PATH"
}

Write-Host "Building SplitPaste.exe using $PythonExe ..." -ForegroundColor Cyan

$SpecFile = Join-Path $PSScriptRoot "SplitPaste.release.spec"
if (-not (Test-Path -LiteralPath $SpecFile -PathType Leaf)) { throw "Missing tracked release spec" }
if ($ReleaseZip -and [IO.Path]::GetExtension($ReleaseZip) -ne ".zip") { throw "Use a .zip release path" }
if ($ReleaseZip -and (Test-Path -LiteralPath $ReleaseZip)) { throw "Release ZIP already exists" }

$BuildArgs = @(
    "-m", "PyInstaller",
    "--distpath", $OutputDir,
    "--workpath", $WorkDir,
    "--noconfirm",
    "--clean",
    $SpecFile
)

& $PythonExe @BuildArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

$OutExe = Join-Path $OutputDir "SplitPaste.exe"
$SizeMB = [math]::Round((Get-Item -LiteralPath $OutExe).Length / 1MB, 2)
Write-Host "Build succeeded: $OutExe ($SizeMB MB)" -ForegroundColor Green

if ($ReleaseZip) {
    $releaseFiles = @($OutExe, (Join-Path $PSScriptRoot "LICENSE"), (Join-Path $PSScriptRoot "README.md"))
    $zipParent = Split-Path -Parent $ReleaseZip
    if ($zipParent -and -not (Test-Path -LiteralPath $zipParent -PathType Container)) {
        New-Item -ItemType Directory -Path $zipParent | Out-Null
    }
    Compress-Archive -LiteralPath $releaseFiles -DestinationPath $ReleaseZip
    Write-Host "Release archive (3 allowlisted files): $ReleaseZip" -ForegroundColor Green
}
