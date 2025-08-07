@echo off
REM Cross-platform setup script for Windows
REM SynteraIQ Engine Setup

echo ==========================================
echo SynteraIQ Engine - Windows Setup
echo ==========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.11+ from https://www.python.org
    pause
    exit /b 1
)

REM Run the cross-platform setup script
python scripts\setup_cross_platform.py %*

if %errorlevel% neq 0 (
    echo.
    echo Setup failed! Please check the errors above.
    pause
    exit /b 1
)

echo.
echo Setup completed successfully!
pause