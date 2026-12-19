@echo off
setlocal
cd /d "%~dp0"
echo Infra Triage - installs dependencies, local history, and automatic startup for this user.
python -m infrastructure.setup_windows
if errorlevel 1 pause
