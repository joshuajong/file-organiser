@echo off
echo ========================================
echo  File Organizer - Update
echo ========================================
echo.
cd /d "%~dp0"
git pull
python -m pip install -r requirements.txt -q
echo.
echo Update complete!
pause
