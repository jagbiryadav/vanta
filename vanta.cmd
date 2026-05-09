@echo off
setlocal
set "VANTA_ROOT=%~dp0"
if exist "%VANTA_ROOT%.venv\Scripts\python.exe" (
  "%VANTA_ROOT%.venv\Scripts\python.exe" "%VANTA_ROOT%vanta.py" %*
) else (
  python "%VANTA_ROOT%vanta.py" %*
)
