@echo off
REM Compiles installer.iss into "installer_output\Exchange Admin Workbench Setup vX.Y.Z.exe".
REM Run build_exe.bat FIRST. The version comes from version.py's APP_VERSION.
REM Requires Inno Setup 6 or 7: https://jrsoftware.org/isdl.php
cd /d "%~dp0"

for /f "tokens=3 delims= " %%v in ('findstr /b /c:"APP_VERSION = " version.py') do set APPVER=%%v
set APPVER=%APPVER:"=%
if "%APPVER%"=="" (
    echo Couldn't find APP_VERSION in version.py.
    pause
    exit /b 1
)

if not exist "dist\Exchange Admin Workbench\Exchange Admin Workbench.exe" (
    echo dist\Exchange Admin Workbench\Exchange Admin Workbench.exe not found. Run build_exe.bat first.
    pause
    exit /b 1
)
if not exist "User Manual.pdf" (
    echo User Manual.pdf not found. Run build_exe.bat ^(it builds the manual^) or python generate_manual.py.
    pause
    exit /b 1
)

REM Stop if any .py file is newer than the built exe (stale build).
powershell -NoProfile -Command "$exe=(Get-Item 'dist\Exchange Admin Workbench\Exchange Admin Workbench.exe').LastWriteTime; $new=Get-ChildItem -Recurse -Filter *.py -Path . | Where-Object { $_.FullName -notmatch '\\(venv|build|dist)\\' -and $_.LastWriteTime -gt $exe }; if ($new) { $new | ForEach-Object { Write-Host ('  newer: ' + $_.FullName) }; exit 1 } else { exit 0 }"
if errorlevel 1 (
    echo.
    echo STOP: source files above are newer than dist\Exchange Admin Workbench\Exchange Admin Workbench.exe.
    echo Run build_exe.bat first, then re-run this script.
    pause
    exit /b 1
)

set ISCC="C:\Program Files\Inno Setup 7\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files (x86)\Inno Setup 7\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (
    echo Inno Setup was not found. Install it from https://jrsoftware.org/isdl.php and re-run.
    pause
    exit /b 1
)

%ISCC% /DMyAppVersion=%APPVER% installer.iss
if errorlevel 1 (
    echo Inno Setup failed - see the error above.
    pause
    exit /b 1
)
echo.
echo Installer built: installer_output\Exchange Admin Workbench Setup v%APPVER%.exe
echo Installs per user to %%LOCALAPPDATA%%\Programs\Exchange Admin Workbench - no admin rights, no Python needed.
pause
