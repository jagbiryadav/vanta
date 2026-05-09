param([switch]$PortableOnly)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ReleaseRoot = Join-Path $Root "release"
$InstallerStage = Join-Path $ReleaseRoot "vanta-alpha-win64"
$PortableStage = Join-Path $ReleaseRoot "vanta-alpha-portable"
$PortableZip = Join-Path $ReleaseRoot "vanta-v0.1-alpha-portable-win64.zip"
$Version = "0.1-alpha"
$BuildLog = Join-Path $ReleaseRoot "portable-build-output.log"

function Invoke-QuietBuildCommand {
    param([Parameter(Mandatory = $true)][string[]]$Command)

    if ($env:VANTA_DEBUG_SETUP -eq "1") {
        & $Command[0] @($Command[1..($Command.Length - 1)])
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed: $($Command -join ' ')"
        }
        return
    }

    Add-Content -Path $BuildLog -Encoding UTF8 -Value "`n$ $($Command -join ' ')"
    & $Command[0] @($Command[1..($Command.Length - 1)]) *>> $BuildLog
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed. Details were saved to $BuildLog"
    }
}

function Copy-CleanTree($Destination) {
    if (Test-Path $Destination) {
        Remove-Item $Destination -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null

    robocopy $Root $Destination /MIR `
        /XD ".git" ".venv" "release" "dist" "__pycache__" "models" `
        /XF "*.pyc" "*.pyo" "*.log" "piper_test.wav" | Out-Null
    if ($LASTEXITCODE -gt 7) {
        throw "Failed to stage $Destination"
    }

    Get-ChildItem $Destination -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
    if (Test-Path (Join-Path $Destination "assistant\logs")) {
        Get-ChildItem (Join-Path $Destination "assistant\logs") -File | Where-Object { $_.Name -ne ".gitkeep" } | Remove-Item -Force
    }
    $GeminiRuntime = Join-Path $Destination "assistant\runtime\gemini"
    if (Test-Path $GeminiRuntime) {
        Get-ChildItem $GeminiRuntime -Force -Exclude ".gitkeep" | Remove-Item -Recurse -Force
    }
}

function Clear-ReleaseArtifacts($Destination) {
    Get-ChildItem $Destination -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
    Get-ChildItem $Destination -Recurse -File -Include "*.pyc", "*.pyo", "*.log" -ErrorAction SilentlyContinue | Remove-Item -Force
    $Logs = Join-Path $Destination "assistant\logs"
    if (Test-Path $Logs) {
        Get-ChildItem $Logs -File | Where-Object { $_.Name -ne ".gitkeep" } | Remove-Item -Force
    }
}

New-Item -ItemType Directory -Force -Path $ReleaseRoot | Out-Null
if (Test-Path $BuildLog) {
    Remove-Item $BuildLog -Force
}
if (-not $PortableOnly) {
    Copy-CleanTree $InstallerStage
}
Copy-CleanTree $PortableStage

Push-Location $PortableStage
try {
    Write-Host "[preparing portable runtime]"
    Invoke-QuietBuildCommand @("py", "-3.10", "-m", "venv", ".venv")
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", "-m", "ensurepip", "--upgrade")
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel")
    $env:VANTA_FORCE_CPU_TORCH = "1"
    Write-Host "[preparing voice runtime]"
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", ".\bootstrap.py", "--skip-system", "--skip-models")
    Remove-Item Env:\VANTA_FORCE_CPU_TORCH -ErrorAction SilentlyContinue
    Write-Host "[validating package]"
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", "-m", "compileall", "-q", "assistant", "vanta.py", "bootstrap.py")
    Clear-ReleaseArtifacts $PortableStage
} finally {
    Remove-Item Env:\VANTA_FORCE_CPU_TORCH -ErrorAction SilentlyContinue
    Pop-Location
}

@"
Vanta v$Version portable build

Run:
  .\vanta.cmd doctor
  .\vanta.cmd --push-to-talk

Large speech models are downloaded lazily on first launch.
"@ | Set-Content -Path (Join-Path $PortableStage "PORTABLE_README.txt") -Encoding UTF8

@"
Vanta v$Version installer build

Install:
  .\install.ps1

Then open a new terminal:
  vanta doctor
  vanta --push-to-talk
"@ | Set-Content -Path (Join-Path $InstallerStage "INSTALL_README.txt") -Encoding UTF8

if (Test-Path $PortableZip) {
    Remove-Item $PortableZip -Force
}
Write-Host "[packaging portable zip]"
Compress-Archive -Path (Join-Path $PortableStage "*") -DestinationPath $PortableZip

$manifest = [ordered]@{
    name = "Vanta"
    version = $Version
    platform = "win64"
    portable = $PortableStage
    installer = $InstallerStage
    portable_zip = $PortableZip
    built_at = (Get-Date).ToString("o")
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $ReleaseRoot "release-manifest.json") -Encoding UTF8

Write-Host "[vanta] release folder: $ReleaseRoot"
Write-Host "[vanta] installer folder: $InstallerStage"
Write-Host "[vanta] portable folder: $PortableStage"
Write-Host "[vanta] portable zip: $PortableZip"
