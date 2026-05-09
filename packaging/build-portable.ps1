$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Dist = Join-Path $Root "dist"
$Stage = Join-Path $Dist "vanta-portable"
$Zip = Join-Path $Dist "vanta-portable.zip"
$BuildLog = Join-Path $Dist "portable-build-output.log"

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

function Clear-ReleaseArtifacts($Destination) {
    Get-ChildItem $Destination -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
    Get-ChildItem $Destination -Recurse -File -Include "*.pyc", "*.pyo", "*.log" -ErrorAction SilentlyContinue | Remove-Item -Force
    $Logs = Join-Path $Destination "assistant\logs"
    if (Test-Path $Logs) {
        Get-ChildItem $Logs -File | Where-Object { $_.Name -ne ".gitkeep" } | Remove-Item -Force
    }
}

if (Test-Path $Stage) {
    Remove-Item $Stage -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
New-Item -ItemType Directory -Force -Path $Dist | Out-Null
if (Test-Path $BuildLog) {
    Remove-Item $BuildLog -Force
}

robocopy $Root $Stage /MIR /XD ".git" ".venv" "dist" "__pycache__" /XF "*.pyc" | Out-Null
if ($LASTEXITCODE -gt 7) {
    throw "Failed to stage portable package"
}

Push-Location $Stage
try {
    Write-Host "[preparing portable runtime]"
    Invoke-QuietBuildCommand @("py", "-3.10", "-m", "venv", ".venv")
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", "-m", "ensurepip", "--upgrade")
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel")
    Write-Host "[preparing voice runtime]"
    Invoke-QuietBuildCommand @(".\.venv\Scripts\python.exe", ".\bootstrap.py", "--skip-models")
    Clear-ReleaseArtifacts $Stage
} finally {
    Pop-Location
}

if (Test-Path $Zip) {
    Remove-Item $Zip -Force
}
Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $Zip
Write-Host "[vanta] portable package: $Zip"
