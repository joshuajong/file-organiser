@echo off
echo ================================
echo  File Organizer - First Time Setup
echo ================================
echo.
echo Installing dependencies...
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo ERROR: Setup failed. Make sure Python is installed from python.org
    echo and "Add Python to PATH" was checked during installation.
    pause
    exit /b 1
)
echo.
echo Setup complete! You can now double-click "File Organizer.bat" to launch.
pause
