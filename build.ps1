<#
.SYNOPSIS
    Build a standalone Windows native desktop executable for PlumbStudio 1.0.0 using PyInstaller.
#>
param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"

if ($Clean) {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue build, dist, PlumbStudio.spec
}

Write-Host "Building PlumbStudio 1.0.0 native desktop application..." -ForegroundColor Cyan

$pyinstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--windowed",
    "--name", "PlumbStudio",
    "--add-data", "assets;assets",
    "--add-data", "demo;demo",
    "--collect-submodules", "plumbstudio",
    "plumbstudio/ui/app.py"
)

if (Test-Path "assets/logo.ico") {
    $pyinstallerArgs += @("--icon", "assets/logo.ico")
} elseif (Test-Path "assets/logo.png") {
    $pyinstallerArgs += @("--icon", "assets/logo.png")
}

python @pyinstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

Write-Host "Build complete: dist\PlumbStudio\PlumbStudio.exe" -ForegroundColor Green
