# Contributing to Vanta

Vanta is in early alpha. Contributions should keep the project terminal-native, lightweight, and focused on voice interaction for Gemini CLI.

## Local Setup

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe bootstrap.py --skip-models
.\.venv\Scripts\python.exe -m unittest discover assistant/tests
```

## Guidelines

- Keep Gemini CLI as the primary terminal UX.
- Avoid Electron and heavy GUI layers.
- Prefer small, testable changes.
- Do not commit local models, logs, config files, or generated release folders.
- Keep normal user output clean; route debug detail to logs or explicit debug modes.

## Before Opening a PR

```powershell
.\.venv\Scripts\python.exe -m compileall -q assistant vanta.py bootstrap.py
.\.venv\Scripts\python.exe -m unittest discover assistant/tests
```

For packaging changes:

```powershell
.\packaging\build-alpha-release.ps1 -PortableOnly
```
