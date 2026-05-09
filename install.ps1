$ErrorActionPreference = "Stop"

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$DefaultReleaseZipUrl = "https://github.com/jagbiryadav/vanta/releases/download/v0.1-alpha/vanta-v0.1-alpha-portable-win64.zip"
$ReleaseZipUrl = if ($env:VANTA_RELEASE_ZIP_URL) { $env:VANTA_RELEASE_ZIP_URL } else { $DefaultReleaseZipUrl }
$TempSourceRoot = $null
$SourceRoot = $ScriptRoot
if (!(Test-Path (Join-Path $SourceRoot "vanta.py")) -or !(Test-Path (Join-Path $SourceRoot "bootstrap.py"))) {
    Write-Host "[downloading Vanta]"
    $TempRoot = Join-Path $env:TEMP ("vanta-install-" + [guid]::NewGuid().ToString("N"))
    $ZipPath = Join-Path $TempRoot "vanta-portable.zip"
    New-Item -ItemType Directory -Force -Path $TempRoot | Out-Null
    Invoke-WebRequest -Uri $ReleaseZipUrl -OutFile $ZipPath
    Expand-Archive -Path $ZipPath -DestinationPath $TempRoot -Force
    $Candidates = Get-ChildItem $TempRoot -Directory | Where-Object { Test-Path (Join-Path $_.FullName "vanta.py") }
    if ($Candidates.Count -gt 0) {
        $SourceRoot = $Candidates[0].FullName
    } elseif (Test-Path (Join-Path $TempRoot "vanta.py")) {
        $SourceRoot = $TempRoot
    } else {
        throw "Downloaded Vanta package did not contain vanta.py"
    }
    $TempSourceRoot = $TempRoot
}
$InstallRoot = if ($env:VANTA_INSTALL_ROOT) { $env:VANTA_INSTALL_ROOT } else { Join-Path $env:LOCALAPPDATA "Vanta" }
$BinRoot = Join-Path $InstallRoot "bin"
$AppRoot = Join-Path $InstallRoot "app"
$BackupRoot = Join-Path $InstallRoot "app.previous"
$SetupLog = Join-Path $InstallRoot "install-output.log"
$DebugSetup = $env:VANTA_DEBUG_SETUP -eq "1"

function Invoke-VantaSetupCommand {
    param([Parameter(Mandatory = $true)][string[]]$Command)
    if ($DebugSetup) {
        & $Command[0] @($Command[1..($Command.Length - 1)])
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed: $($Command -join ' ')"
        }
        return
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $SetupLog) | Out-Null
    Add-Content -Path $SetupLog -Encoding UTF8 -Value "`n$ $($Command -join ' ')"
    & $Command[0] @($Command[1..($Command.Length - 1)]) *>> $SetupLog
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed. Details were saved to $SetupLog"
    }
}

Write-Host "[vanta] installing to $InstallRoot"
New-Item -ItemType Directory -Force -Path $BinRoot | Out-Null
if (Test-Path $BackupRoot) {
    Remove-Item $BackupRoot -Recurse -Force
}
if (Test-Path $AppRoot) {
    Move-Item $AppRoot $BackupRoot
}
New-Item -ItemType Directory -Force -Path $AppRoot | Out-Null

robocopy $SourceRoot $AppRoot /MIR /XD ".git" ".venv" "__pycache__" /XF "*.pyc" | Out-Null
if ($LASTEXITCODE -gt 7) {
    if (Test-Path $BackupRoot) {
        Remove-Item $AppRoot -Recurse -Force -ErrorAction SilentlyContinue
        Move-Item $BackupRoot $AppRoot
    }
    throw "Failed to copy Vanta files"
}

function Test-Command($Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

$python = "py -3.10"
try {
    py -3.10 --version | Out-Null
} catch {
    if (!(Test-Command "python")) {
        if (Test-Command "winget") {
            Write-Host "[vanta] installing Python runtime"
            winget install --id Python.Python.3.10 -e --accept-package-agreements --accept-source-agreements --silent
        } else {
            throw "Python 3.10+ is required and winget is unavailable for automatic installation."
        }
    }
    $python = "python"
}

Push-Location $AppRoot
try {
    if (!(Test-Path ".venv")) {
        Write-Host "[preparing runtime]"
        Invoke-Expression "$python -m venv .venv"
    }
    Invoke-VantaSetupCommand @(".\.venv\Scripts\python.exe", "-m", "ensurepip", "--upgrade")
    Invoke-VantaSetupCommand @(".\.venv\Scripts\python.exe", "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel")
    Invoke-VantaSetupCommand @(".\.venv\Scripts\python.exe", ".\bootstrap.py", "--skip-models")
} finally {
    Pop-Location
    if ($TempSourceRoot -and (Test-Path $TempSourceRoot)) {
        Remove-Item $TempSourceRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
if ($LASTEXITCODE -ne 0) {
    if (Test-Path $BackupRoot) {
        Remove-Item $AppRoot -Recurse -Force -ErrorAction SilentlyContinue
        Move-Item $BackupRoot $AppRoot
    }
    throw "Vanta bootstrap failed"
}

$CmdPath = Join-Path $BinRoot "vanta.cmd"
@"
@echo off
setlocal
"$AppRoot\.venv\Scripts\python.exe" "$AppRoot\vanta.py" %*
"@ | Set-Content -Path $CmdPath -Encoding ASCII

if ($env:VANTA_SKIP_PATH_UPDATE -ne "1") {
    $CurrentPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (($CurrentPath -split ";") -notcontains $BinRoot) {
        [Environment]::SetEnvironmentVariable("Path", "$CurrentPath;$BinRoot", "User")
        $env:Path = "$env:Path;$BinRoot"
    }
} else {
    $env:Path = "$env:Path;$BinRoot"
}

Write-Host "[vanta] installed"
Write-Host "[vanta] restart the terminal if needed, then run: vanta"
