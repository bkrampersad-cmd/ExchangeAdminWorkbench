@echo off
REM Builds dist\Exchange Admin Workbench\Exchange Admin Workbench.exe (PyInstaller --onedir --windowed). Run ON WINDOWS.
REM Then run build_installer.bat to make "installer_output\Exchange Admin Workbench Setup vX.Y.Z.exe".
REM
REM Uses this project's own venv (creates it on first run), so it never picks up
REM whatever python/pip happen to be on PATH.
cd /d "%~dp0"

if not exist "venv\Scripts\activate.bat" (
    echo Creating venv in "%cd%\venv"...
    python -m venv venv
    if errorlevel 1 (
        echo Couldn't create the venv. Is Python 3.10+ installed and on PATH?
        pause
        exit /b 1
    )
)
call "venv\Scripts\activate.bat"
echo Checking the PowerShell scripts (tools\check_scripts.py)...
python tools\check_scripts.py
if errorlevel 1 (
    echo The script check found problems - see above. Not building.
    pause
    exit /b 1
)
echo Using:
where python
echo.

echo Installing/updating dependencies...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency install failed - see the error above. Not building.
    pause
    exit /b 1
)

echo.
echo Building the User Manual from help_content.py...
python generate_manual.py
python tools\make_version_info.py
if errorlevel 1 (
    echo Manual generation failed - see the error above. Not building.
    pause
    exit /b 1
)

echo.
pyinstaller --noconfirm --onedir --windowed ^
  --name "Exchange Admin Workbench" ^
  --icon "assets\icon.ico" ^
  --version-file version_info.txt ^
  --add-data "assets;assets" ^
  --add-data "User Manual.pdf;." ^
  --collect-data customtkinter ^
  --collect-data docx ^
  --hidden-import PIL._tkinter_finder ^
  --hidden-import core.demo ^
  --hidden-import core.demo_tenant ^
  --hidden-import core.saved_reports ^
  --hidden-import ui.compare ^
  --hidden-import ui.directory ^
  --hidden-import core.directory ^
  --hidden-import core.catalog_teams ^
  --hidden-import core.updates ^
  --hidden-import core.winfocus ^
  --hidden-import core.settings_io ^
  --hidden-import ui.backup ^
  --hidden-import ui.splash ^
  --hidden-import core.security ^
  --hidden-import openpyxl ^
  --hidden-import docx ^
  ExchangeAdminWorkbench.py
if errorlevel 1 (
    echo PyInstaller failed - see the error above.
    pause
    exit /b 1
)

echo.
echo Build complete: dist\Exchange Admin Workbench\Exchange Admin Workbench.exe
echo Next: run build_installer.bat
pause
