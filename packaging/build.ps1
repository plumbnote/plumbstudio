<#
.SYNOPSIS
    Build and smoke-test the standalone Windows one-dir native desktop executable for PlumbStudio.
.DESCRIPTION
    Runs PyInstaller in --onedir --windowed mode using packaging/plumbstudio.ico and
    packaging/version_info.txt, bundles assets/ and demo/, and executes an offscreen
    --smoke-test against dist\PlumbStudio\PlumbStudio.exe unless -SkipSmokeTest is passed.
.PARAMETER Python
    Interpreter to build with. Defaults to the repo's .venv when it exists, else python on PATH
    (as on the release runner), so a local build does not pick up a random interpreter.
#>
param(
    [switch]$Clean,
    [switch]$SkipSmokeTest,
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot

try {
    if ($Clean) {
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue build, dist, PlumbStudio.spec
    }

    $IconPath = Join-Path $RepoRoot "packaging\plumbstudio.ico"
    $VersionFile = Join-Path $RepoRoot "packaging\version_info.txt"

    if (-not (Test-Path $IconPath)) {
        throw "Missing icon file: $IconPath"
    }
    if (-not (Test-Path $VersionFile)) {
        throw "Missing version info file: $VersionFile"
    }

    Write-Host "Building PlumbStudio Windows one-dir native desktop executable..." -ForegroundColor Cyan

    $pyinstallerArgs = @(
        "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--name", "PlumbStudio",
        "--icon", $IconPath,
        "--version-file", $VersionFile,
        "--add-data", "assets;assets",
        "--add-data", "demo;demo",
        "--collect-submodules", "plumbstudio",
        "plumbstudio/ui/app.py"
    )

    if (-not $Python) {
        $VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
        $Python = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
    }
    Write-Host "Using $Python" -ForegroundColor Cyan
    & $Python @pyinstallerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }

    $ExePath = Join-Path $RepoRoot "dist\PlumbStudio\PlumbStudio.exe"
    if (-not (Test-Path $ExePath)) {
        throw "Expected executable not found: $ExePath"
    }

    $ExeInfo = Get-Item $ExePath
    Write-Host "Build complete: $($ExeInfo.FullName) ($($ExeInfo.Length) bytes)" -ForegroundColor Green

    if (-not $SkipSmokeTest) {
        Write-Host "Running packaged executable smoke test (--smoke-test)..." -ForegroundColor Cyan
        $TempWs = Join-Path ([System.IO.Path]::GetTempPath()) "plumbstudio-smoke-$([Guid]::NewGuid().ToString('N'))\workspace.json"
        $prevPlatform = $env:QT_QPA_PLATFORM
        try {
            $env:QT_QPA_PLATFORM = "offscreen"
            $proc = Start-Process -FilePath $ExePath -ArgumentList @("--smoke-test", "--workspace", $TempWs) -Wait -PassThru -NoNewWindow
            if ($proc.ExitCode -ne 0) {
                throw "Packaged PlumbStudio.exe --smoke-test failed with exit code $($proc.ExitCode)"
            }
            Write-Host "Smoke test PASSED (exit code 0)." -ForegroundColor Green
        }
        finally {
            $env:QT_QPA_PLATFORM = $prevPlatform
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Split-Path $TempWs -Parent)
        }
    }
}
finally {
    Pop-Location
}
