; Inno Setup script for Exchange Admin Workbench.
; Build with build_installer.bat (it reads APP_VERSION from version.py and
; passes it in as MyAppVersion). Opening this file directly in the Inno Setup
; Compiler also works, but carries a placeholder 0.0.0 version.
;
; Per-user install, no admin rights: {localappdata}\Programs\Exchange Admin Workbench.
; User data (accounts, cases, logs) lives in %LOCALAPPDATA%\Exchange Admin Workbench, outside
; the install folder. Installing over an installed version only updates the app (the uninstaller
; doesn't run, so data is never touched). Uninstalling asks whether to also remove all settings
; (accounts and saved sign-ins, favorites, settings, cases, saved reports, logs and the demo);
; No (keep, for a reinstall) is the default. Silent uninstalls always keep them.

#define MyAppName "Exchange Admin Workbench"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppExeName "Exchange Admin Workbench.exe"

[Setup]
; Never change this AppId once released: Windows uses it to recognize upgrades.
AppId={{3C5A0201-812E-4DC9-917C-3FCA648CDF3D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Beeran Rampersad
AppCopyright=(c) 2026 Beeran Rampersad. All rights reserved.
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=auto
; 1.1.0 renamed the app (was ExoDeck): don't reuse the old install folder.
UsePreviousAppDir=no
; Upgrading installs over the existing folder: don't ask "The folder already exists".
DirExistsWarning=no
OutputDir=installer_output
; Versioned file name so a new build never overwrites an older one.
OutputBaseFilename=Exchange Admin Workbench Setup v{#MyAppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
; Backstop for PrepareToInstall below.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\Exchange Admin Workbench\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "User Manual.pdf"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\User Manual"; Filename: "{app}\User Manual.pdf"
Name: "{group}\License"; Filename: "{win}\notepad.exe"; Parameters: """{app}\LICENSE.md"""
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} now"; Flags: nowait postinstall skipifsilent
Filename: "{app}\User Manual.pdf"; Description: "Open the User Manual"; Flags: nowait postinstall skipifsilent unchecked shellexec

[Code]
// Exchange Admin Workbench has no tray icon (closing the window really exits), so Inno's
// CloseApplications normally works. This is the backstop: force-close any
// running Exchange Admin Workbench and its hidden PowerShell sessions (/T = whole process
// tree) before files are replaced, so nothing is left locked.
procedure CloseRunningApp();
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseRunningApp();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  CloseRunningApp();
  Result := True;
end;

// Same pattern as Family Vault's installer (works): after the program files are removed, ask whether to
// remove the user's data too. No (keep) is the default, so a reinstall picks everything up again.
// Data lives in %LOCALAPPDATA%\Exchange Admin Workbench (outside {app}), so the normal uninstall never
// touches it on its own. Upgrades don't run the uninstaller; silent uninstalls never ask and keep the data.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir, OldDir: String;
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent() then
  begin
    DataDir := ExpandConstant('{localappdata}\{#MyAppName}');
    OldDir := ExpandConstant('{localappdata}\ExoDeck');
    if DirExists(DataDir) or DirExists(OldDir) then
    begin
      if MsgBox('Also remove all your {#MyAppName} settings from this computer?' + #13#10 + #13#10 +
        'This deletes every saved account and sign-in (including saved passwords), favorites, all settings, ' +
        'Purge Wizard cases, tasks, saved reports, logs and the demo. Nothing in your Microsoft 365 tenant changes.' + #13#10 + #13#10 +
        'Choose No to keep your settings (recommended if you plan to reinstall or upgrade). ' +
        'Choose Yes only if you want them gone for good - this cannot be undone.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
        // 1.0.x data folder: removed too, or the next install would copy it back in.
        DelTree(OldDir, True, True, True);
      end;
    end;
  end;
end;
