$ErrorActionPreference = "Stop"

$wingetLinks = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"
if (Test-Path $wingetLinks) {
    $env:PATH = "$wingetLinks;$env:PATH"
}

if (!(Test-Path ".venv")) {
    py -3.10 -m venv .venv
}

& .\.venv\Scripts\python.exe .\vanta.py @args
