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
set "BROWSER=--browser"
goto run

rem The app closes with code 3 when control.txt changes. See service/control.py.
:check
findstr /b /c:"stop" control.txt >nul 2>nul
if errorlevel 1 goto run
if not defined PAUSED echo Paused by control.txt. Waiting to be started again.
set "PAUSED=1"
ping -n 6 127.0.0.1 >nul
goto check

:run
set "PAUSED="
uv run --no-dev nba-picks start --phone %BROWSER%
set "CODE=%errorlevel%"
set "BROWSER=--no-browser"
if "%CODE%"=="0" goto end
if "%CODE%"=="3" goto check
echo The app stopped by itself. Trying again in 30 seconds. Close this window to stop it.
ping -n 31 127.0.0.1 >nul
goto check

:end
pause
