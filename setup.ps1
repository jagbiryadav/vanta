$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$wingetLinks = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"
if (Test-Path $wingetLinks) {
    $env:PATH = "$wingetLinks;$env:PATH"
}

$python = "py -3.10"
try {
    py -3.10 --version | Out-Null
} catch {
    $python = "python"
}

if (Test-Path ".venv") {
    Write-Host "Using existing .venv"
} else {
    Write-Host "Creating Python virtual environment"
    Invoke-Expression "$python -m venv .venv"
}

& .\.venv\Scripts\python.exe -m ensurepip --upgrade
& .\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
& .\.venv\Scripts\python.exe .\bootstrap.py
& .\.venv\Scripts\python.exe -m assistant.main --diagnostics
& .\.venv\Scripts\python.exe -m unittest discover assistant/tests

Write-Host ""
Write-Host "Vanta setup complete. Start with:"
Write-Host ".\vanta.cmd"
