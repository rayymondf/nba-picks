@echo off
title NBA Picks
cd /d "%~dp0"
rem uv installs itself here, and Windows may not have noticed it yet.
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo This app needs a free tool called uv. Install it by running this in PowerShell:
  echo.
  echo   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  echo.
  echo Then start this file again.
  pause
  exit /b 1
)
if not exist .env (
  copy .env.example .env >nul
  echo Paste your PropLine key after PROPLINE_API_KEY= then save and close Notepad.
  notepad .env
)
uv run --no-dev nba-picks start --phone
pause
