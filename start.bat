@echo off
cd /d "%~dp0"
uv run python web\server.py
if errorlevel 1 pause
