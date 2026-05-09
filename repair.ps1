$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$wingetLinks = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"
if (Test-Path $wingetLinks) {
    $env:PATH = "$wingetLinks;$env:PATH"
}

if (Test-Path ".venv") {
    Remove-Item ".venv" -Recurse -Force
}

if (Test-Path ".\assistant\logs") {
    Get-ChildItem ".\assistant\logs" -File -Exclude ".gitkeep" | Remove-Item -Force
}

py -3.10 -m venv .venv
& .\.venv\Scripts\python.exe -m ensurepip --upgrade
& .\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
& .\.venv\Scripts\python.exe .\bootstrap.py --force
& .\.venv\Scripts\python.exe -m assistant.main --diagnostics
& .\.venv\Scripts\python.exe -m assistant.main --fast-benchmark --no-tts
