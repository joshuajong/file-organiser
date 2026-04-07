@echo off
echo ========================================
echo  File Organizer - One-Time Installation
echo ========================================
echo.

:: Check if Python is already installed
python --version >nul 2>&1
if %errorlevel% equ 0 (
    echo Python is already installed.
    goto check_git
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

:check_git
:: Check if Git is already installed
git --version >nul 2>&1
if %errorlevel% equ 0 (
    echo Git is already installed.
    goto clone_repo
)

echo Git is not installed. Downloading Git installer...
echo.

powershell -Command "Invoke-WebRequest -Uri 'https://github.com/git-for-windows/git/releases/download/v2.44.0.windows.1/Git-2.44.0-64-bit.exe' -OutFile '%TEMP%\git-installer.exe'"
if %errorlevel% neq 0 (
    echo ERROR: Failed to download Git. Check your internet connection.
    pause
    exit /b 1
)

echo Installing Git (this may take a minute)...
"%TEMP%\git-installer.exe" /VERYSILENT /NORESTART /NOCANCEL /SP- /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS /o:PathOption=Cmd
if %errorlevel% neq 0 (
    echo ERROR: Git installation failed. Try running this script as administrator.
    pause
    exit /b 1
)

:: Refresh PATH so git is available in this session
set "PATH=%ProgramFiles%\Git\cmd;%PATH%"

echo Git installed successfully.
echo.

:clone_repo
:: Clone the repo if not already in it
if exist "%~dp0.git" (
    echo Repository already set up.
    goto install_deps
)

echo Downloading File Organizer...
git clone https://github.com/joshuajong/file-organiser.git "%USERPROFILE%\file-organizer"
if %errorlevel% neq 0 (
    echo ERROR: Failed to download the app. Check your internet connection.
    pause
    exit /b 1
)

echo.
echo App downloaded to: %USERPROFILE%\file-organizer
echo.

:install_deps
echo Installing dependencies...
if exist "%~dp0.git" (
    python -m pip install -r "%~dp0requirements.txt"
) else (
    python -m pip install -r "%USERPROFILE%\file-organizer\requirements.txt"
)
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
