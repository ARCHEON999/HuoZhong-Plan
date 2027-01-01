@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python -B -s launch.py
) else (
  py -3 -B -s launch.py
)
if errorlevel 1 pause
