@echo off
setlocal

set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"

if not exist .venv (
  py -3.10 -m venv .venv
)

.venv\Scripts\python.exe -m assistant.main %*
