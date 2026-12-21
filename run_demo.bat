@echo off
REM Starts Exchange Admin Workbench from source, forced into Demo mode (fictional Contoso data, no PowerShell).
REM (The app itself can also switch between Live and Demo in Settings.)
REM Good for trying the screens without touching a real tenant.
cd /d "%~dp0"
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"
python ExchangeAdminWorkbench.py --demo
