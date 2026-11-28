@echo off
setlocal
cd /d "%~dp0"
title Gents and Gambits

rem Gents & Gambits from the source folder. Just want to play? Use GentsAndGambits.exe instead (no Python needed):
rem https://github.com/mylesVDH/gents-and-gambits-private/releases/latest

rem 1. a built exe next to this file: just start that
if exist "GentsAndGambits.exe" (
    start "" "GentsAndGambits.exe"
    exit /b 0
)

rem 2. a real Python (the "python" that only opens the Microsoft Store doesn't count)
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

rem 3. the first time: install the one library the game needs (pygame-ce)
%PY% -c "import pygame" >nul 2>&1
if errorlevel 1 (
    echo Installing pygame-ce, the library the game needs. This happens only once...
    %PY% -m pip install --user -r requirements.txt
    if errorlevel 1 goto pipfail
)
%PY% main.py
if errorlevel 1 pause
exit /b

:nopython
echo.
echo   This folder is the game's SOURCE CODE, and running it needs Python.
echo.
echo   To just play: download GentsAndGambits.exe from the releases page
echo   (opening it in your browser now) and double-click it. No Python needed.
echo   https://github.com/mylesVDH/gents-and-gambits-private/releases/latest
echo.
echo   To run the source code instead: install Python 3.12 from python.org
echo   (tick "Add python.exe to PATH" in the installer), then run play.bat again.
echo.
if not defined GG_NO_BROWSER start "" "https://github.com/mylesVDH/gents-and-gambits-private/releases/latest"
pause
exit /b 1

:pipfail
echo.
echo   Couldn't install pygame-ce. Check the internet connection, or run:  %PY% -m pip install pygame-ce
pause
exit /b 1
