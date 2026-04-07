@echo off
echo ========================================
echo  File Organizer - One-Time Installation
echo ========================================
echo.

:: Check if Python is already installed
python --version >nul 2>&1
if %errorlevel% equ 0 (
    echo Python is already installed.
    goto install_deps
)

echo Python is not installed. Downloading Python installer...
echo.

:: Download Python installer
powershell -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.3/python-3.12.3-amd64.exe' -OutFile '%TEMP%\python-installer.exe'"
if %errorlevel% neq 0 (
    echo ERROR: Failed to download Python. Check your internet connection.
    pause
    exit /b 1
)

echo Installing Python (this may take a minute)...
"%TEMP%\python-installer.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1
if %errorlevel% neq 0 (
    echo ERROR: Python installation failed. Try running this script as administrator.
    pause
    exit /b 1
)

:: Refresh PATH so python is available in this session
set "PATH=%LocalAppData%\Programs\Python\Python312\;%LocalAppData%\Programs\Python\Python312\Scripts\;%PATH%"

echo Python installed successfully.
echo.

:install_deps
echo Installing dependencies...
python -m pip install -r "%~dp0requirements.txt"
if %errorlevel% neq 0 (
    echo.
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

echo.
echo ========================================
echo  Installation complete!
echo  Double-click "File Organizer.bat" to launch.
echo ========================================
pause
