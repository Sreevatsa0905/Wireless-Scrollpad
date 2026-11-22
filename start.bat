@echo off
setlocal enabledelayedexpansion
title ScrollPad - Wireless Remote Scroll

echo ========================================================
echo               ScrollPad Server Launcher                 
echo ========================================================
echo.

cd /d "%~dp0"

:: 1. Locate or create Python virtual environment
set "PYTHON_EXE="

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist ".venv\bin\python.exe" (
    set "PYTHON_EXE=.venv\bin\python.exe"
) else (
    echo [*] Virtual environment not found. Creating .venv...
    where py >nul 2>nul
    if !errorlevel! equ 0 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )

    if exist ".venv\Scripts\python.exe" (
        set "PYTHON_EXE=.venv\Scripts\python.exe"
    ) else if exist ".venv\bin\python.exe" (
        set "PYTHON_EXE=.venv\bin\python.exe"
    ) else (
        echo [!] Error: Failed to create virtual environment. Ensure Python 3 is installed.
        pause
        exit /b 1
    )

    echo [*] Installing dependencies from requirements.txt...
    "%PYTHON_EXE%" -m pip install --upgrade pip
    "%PYTHON_EXE%" -m pip install -r requirements.txt
)

:: 2. Launch ScrollPad Server
echo [*] Starting ScrollPad server...
echo.
"%PYTHON_EXE%" server.py

if !errorlevel! neq 0 (
    echo.
    echo [!] Server exited with an error.
    pause
)
