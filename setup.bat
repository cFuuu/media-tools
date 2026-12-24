@echo off
cd /d "%~dp0"
where uv >nul 2>nul || winget install --id astral-sh.uv -e --source winget
winget install --id Gyan.FFmpeg -e --source winget
where uv >nul 2>nul || (echo uv installed. Close this window and run setup.bat again. & pause & exit /b 1)
uv sync --group image --upgrade-package yt-dlp
if errorlevel 1 (echo Setup failed. & pause & exit /b 1)
echo Done. Run start.bat to begin.
pause
