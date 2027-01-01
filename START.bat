@echo off
cd /d "%~dp0"
py -3 -B spark.py serve
if errorlevel 1 pause
