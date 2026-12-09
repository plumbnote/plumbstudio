<#
.SYNOPSIS
    One-line installer for the PlumbStudio Windows desktop app.

.DESCRIPTION
    Downloads the PlumbStudio Windows build from GitHub Releases, checks its
    SHA-256 against the release's SHA256SUMS.txt, installs it for the current
    user (no admin rights), runs the packaged smoke test, and adds a Start Menu
    shortcut plus an "Apps & features" uninstall entry.

    Install:
        irm https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.ps1 | iex

    Uninstall:
        $env:PLUMBSTUDIO_UNINSTALL = "1"; irm https://raw.githubusercontent.com/plumbnote/plumbstudio/main/install.ps1 | iex
    or from a saved copy:
        .\install.ps1 -Uninstall

    Settings (parameter, or environment variable when piped into iex):
        -Version        / PLUMBSTUDIO_VERSION        release to install (default 1.1.0)
        -InstallDir     / PLUMBSTUDIO_INSTALL_DIR    default %LOCALAPPDATA%\Programs\PlumbStudio
        -ReleaseBase    / PLUMBSTUDIO_RELEASE_BASE   URL or local folder holding the release assets
        -DesktopShortcut/ PLUMBSTUDIO_DESKTOP_SHORTCUT=1
        -NoShortcut     / PLUMBSTUDIO_NO_SHORTCUT=1   skip the Start Menu shortcut (the uninstall entry is still registered)
        -Uninstall      / PLUMBSTUDIO_UNINSTALL=1
#>
param(
    [string]$Version = $(if ($env:PLUMBSTUDIO_VERSION) { $env:PLUMBSTUDIO_VERSION } else { "1.1.0" }),
    [string]$InstallDir = $(if ($env:PLUMBSTUDIO_INSTALL_DIR) { $env:PLUMBSTUDIO_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Programs\PlumbStudio" }),
    [string]$ReleaseBase = $env:PLUMBSTUDIO_RELEASE_BASE,
    [switch]$DesktopShortcut = ($env:PLUMBSTUDIO_DESKTOP_SHORTCUT -eq "1"),
    [switch]$NoShortcut = ($env:PLUMBSTUDIO_NO_SHORTCUT -eq "1"),
    [switch]$Uninstall = ($env:PLUMBSTUDIO_UNINSTALL -eq "1")
)

& {
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is much faster without the progress bar

$Repo = "plumbnote/plumbstudio"
$Version = $Version.TrimStart("v")
$Tag = "v$Version"
if (-not $ReleaseBase) { $ReleaseBase = "https://github.com/$Repo/releases/download/$Tag" }
if ($ReleaseBase -match '^http://') { throw "Refusing a plain http:// release base; use https:// or a local folder." }
$ZipName = "PlumbStudio-$Tag-windows-x64.zip"
$StartMenuLink = Join-Path ([Environment]::GetFolderPath("Programs")) "PlumbStudio.lnk"
$DesktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "PlumbStudio.lnk"
$UninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\PlumbStudio"

function Write-Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }

function Stop-IfRunning([string]$Dir) {
    $exe = Join-Path $Dir "PlumbStudio.exe"
    $running = Get-Process -Name "PlumbStudio" -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and ($_.Path -ieq $exe) }
    if ($running) {
        throw "PlumbStudio is running from $Dir. Close it and run the installer again."
    }
}

function Assert-SafeInstallDir([string]$Dir) {
    # Never delete a folder we didn't create: it must be missing, empty, or hold PlumbStudio.exe.
    if ((Test-Path $Dir) -and (Get-ChildItem -Force $Dir | Select-Object -First 1) -and
        -not (Test-Path (Join-Path $Dir "PlumbStudio.exe"))) {
        throw "$Dir already exists and is not a PlumbStudio install. Choose a new or empty folder, e.g. -InstallDir `"$(Join-Path $Dir 'PlumbStudio')`"."
    }
}

function Remove-PlumbStudio {
    Assert-SafeInstallDir $InstallDir
    Stop-IfRunning $InstallDir
    foreach ($link in @($StartMenuLink, $DesktopLink)) {
        if (Test-Path $link) { Remove-Item -Force $link }
    }
    if (Test-Path $UninstallKey) { Remove-Item -Recurse -Force $UninstallKey }
    if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }
    Write-Host "PlumbStudio was removed. Your workspaces and ~/.plumbnote settings were left in place." -ForegroundColor Green
}

function Get-ReleaseFile([string]$Name, [string]$Destination) {
    if ($ReleaseBase -match '^https?://') {
        Invoke-WebRequest -UseBasicParsing -Uri "$ReleaseBase/$Name" -OutFile $Destination
    } else {
        $source = Join-Path $ReleaseBase $Name
        if (-not (Test-Path $source)) { throw "Release file not found: $source" }
        Copy-Item -Force $source $Destination
    }
}

function Assert-Checksum([string]$Name, [string]$Path, [string]$SumsPath) {
    $expected = $null
    foreach ($line in Get-Content $SumsPath) {
        $parts = $line.Trim() -split '\s+\*?', 2
        if ($parts.Count -eq 2 -and $parts[1].TrimStart('*') -eq $Name) { $expected = $parts[0].ToLowerInvariant() }
    }
    if (-not $expected) { throw "SHA256SUMS.txt has no entry for $Name" }
    $actual = (Get-FileHash -Algorithm SHA256 $Path).Hash.ToLowerInvariant()
    if ($actual -ne $expected) {
        throw "Checksum mismatch for $Name (expected $expected, got $actual). Nothing was installed."
    }
    Write-Host "    $Name $actual  OK"
}

function New-Shortcut([string]$Path, [string]$Target) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($Path)
    $shortcut.TargetPath = $Target
    $shortcut.WorkingDirectory = [Environment]::GetFolderPath("MyDocuments")
    $shortcut.IconLocation = "$Target,0"
    $shortcut.Description = "PlumbStudio - draft, review and schedule marketing copy"
    $shortcut.Save()
}

if ($Uninstall) {
    Write-Step "Uninstalling PlumbStudio from $InstallDir"
    Remove-PlumbStudio
    return
}

if (-not [Environment]::Is64BitOperatingSystem) {
    throw "PlumbStudio's Windows build needs 64-bit Windows. On other systems install from source: pip install `"plumbstudio[gui]`""
}

# Windows PowerShell 5.1 may default to TLS 1.0, which GitHub rejects.
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch { }

$Work = Join-Path ([IO.Path]::GetTempPath()) ("plumbstudio-install-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force $Work | Out-Null

try {
    Write-Step "Downloading PlumbStudio $Version"
    $zipPath = Join-Path $Work $ZipName
    $sumsPath = Join-Path $Work "SHA256SUMS.txt"
    Get-ReleaseFile $ZipName $zipPath
    Get-ReleaseFile "SHA256SUMS.txt" $sumsPath

    Write-Step "Checking SHA-256"
    Assert-Checksum $ZipName $zipPath $sumsPath

    Write-Step "Unpacking"
    $staging = Join-Path $Work "PlumbStudio"
    Expand-Archive -Path $zipPath -DestinationPath $staging -Force
    $stagedExe = Join-Path $staging "PlumbStudio.exe"
    if (-not (Test-Path $stagedExe)) { throw "The download does not contain PlumbStudio.exe" }

    Write-Step "Running the smoke test"
    $smokeWs = Join-Path $Work "smoke\workspace.json"
    $prevPlatform = $env:QT_QPA_PLATFORM
    try {
        $env:QT_QPA_PLATFORM = "offscreen"
        $proc = Start-Process -FilePath $stagedExe -ArgumentList @("--smoke-test", "--workspace", "`"$smokeWs`"") -Wait -PassThru -WindowStyle Hidden
    } finally {
        $env:QT_QPA_PLATFORM = $prevPlatform
    }
    if ($proc.ExitCode -ne 0) { throw "Smoke test failed (exit code $($proc.ExitCode)). Nothing was installed." }
    Write-Host "    passed"

    Write-Step "Installing to $InstallDir"
    Assert-SafeInstallDir $InstallDir
    Stop-IfRunning $InstallDir
    # Copy next to the target first (works across drives), then swap by renaming,
    # so a failure at any point leaves the previous install untouched.
    New-Item -ItemType Directory -Force (Split-Path $InstallDir -Parent) | Out-Null
    $newDir = "$InstallDir.new"; $oldDir = "$InstallDir.old"
    foreach ($d in @($newDir, $oldDir)) { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }
    Copy-Item -Recurse $staging $newDir
    if (Test-Path $InstallDir) { Rename-Item $InstallDir (Split-Path $oldDir -Leaf) }
    try {
        Rename-Item $newDir (Split-Path $InstallDir -Leaf)
    } catch {
        if (Test-Path $oldDir) { Rename-Item $oldDir (Split-Path $InstallDir -Leaf) }
        throw
    }
    if (Test-Path $oldDir) { Remove-Item -Recurse -Force $oldDir }
    $exe = Join-Path $InstallDir "PlumbStudio.exe"

    if (-not $NoShortcut) {
        New-Shortcut $StartMenuLink $exe
        if ($DesktopShortcut) { New-Shortcut $DesktopLink $exe }
    }

    # Always register an uninstall entry, shortcuts or not. Keep a copy of this
    # installer for it; a downloaded copy must match SHA256SUMS.txt like the app.
    $selfCopy = Join-Path $InstallDir "uninstall.ps1"
    if ($PSCommandPath) {
        Copy-Item -Force $PSCommandPath $selfCopy
    } else {
        $downloaded = Join-Path $Work "install.ps1"
        Get-ReleaseFile "install.ps1" $downloaded
        Assert-Checksum "install.ps1" $downloaded $sumsPath
        Copy-Item -Force $downloaded $selfCopy
    }
    New-Item -Force $UninstallKey | Out-Null
    $size = [int]((Get-ChildItem -Recurse -File $InstallDir | Measure-Object Length -Sum).Sum / 1KB)
    $values = @{
        DisplayName     = "PlumbStudio"
        DisplayVersion  = $Version
        Publisher       = "Plumbnote"
        DisplayIcon     = "$exe,0"
        InstallLocation = $InstallDir
        URLInfoAbout    = "https://github.com/$Repo"
        UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$selfCopy`" -Uninstall -InstallDir `"$InstallDir`""
    }
    foreach ($k in $values.Keys) { Set-ItemProperty -Path $UninstallKey -Name $k -Value $values[$k] }
    Set-ItemProperty -Path $UninstallKey -Name EstimatedSize -Value $size -Type DWord
    Set-ItemProperty -Path $UninstallKey -Name NoModify -Value 1 -Type DWord
    Set-ItemProperty -Path $UninstallKey -Name NoRepair -Value 1 -Type DWord

    Write-Host ""
    Write-Host "PlumbStudio $Version is installed." -ForegroundColor Green
    if (-not $NoShortcut) { Write-Host "Open it from the Start Menu (PlumbStudio), or run:" }
    else { Write-Host "Run it with:" }
    Write-Host "    & `"$exe`""
}
finally {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $Work
}
}
