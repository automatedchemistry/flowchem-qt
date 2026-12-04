; Inno Setup 6 script for the FlowChem Manager Windows installer.
;
; scripts/build_installer.py stages the files and compiles this script with:
;   ISCC /DAppVersion=<version> /DFileVersion=<x.y.z> /DStageDir=<stage folder>
;        /DOutputDir=<dist folder> installer\flowchem-manager.iss
;
; The stage folder holds a private Python (python\) with FlowChem Manager and
; FlowChem in its site-packages, so users need nothing else installed.

#ifndef AppVersion
  #error Define AppVersion, for example ISCC /DAppVersion=1.2.3
#endif
#ifndef StageDir
  #error Define StageDir, the folder that scripts/build_installer.py stages
#endif
#ifndef FileVersion
  #define FileVersion AppVersion
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
; The longest install folder allowed, so that every installed file still fits in
; Windows' 259-character path limit (see MAX_APP_DIR_LENGTH in the build script).
#ifndef MaxAppDirLength
  #define MaxAppDirLength 120
#endif

#define AppName "FlowChem Manager"
#define RepoUrl "https://github.com/automatedchemistry/flowchem-qt"
; How the shortcuts start the GUI. -I keeps packages in the user's site-packages
; from shadowing the bundled ones (see PYTHON_FLAGS in app/bundle.py).
#define AppParameters "-I -m main"
; Must match _APP_ID in main.py, so the taskbar shows the app with its shortcut.
#define AppUserModelID "org.flowchem.gui"

[Setup]
; Never change AppId: upgrades and the uninstaller find the installed copy by it.
AppId={{A5BF5DE6-26AC-4FA1-AFFE-B21878192ED1}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=FlowChem
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases
VersionInfoVersion={#FileVersion}
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
; "All users" installs into Program Files and needs admin rights. "Just me"
; installs into %LOCALAPPDATA%\Programs and doesn't.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\LICENSE
SetupIconFile=..\resources\icons\flowchem_app_icon.ico
UninstallDisplayIcon={app}\flowchem_app_icon.ico
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename=FlowChem-Manager-{#AppVersion}-setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Upgrades start from a clean Python, so packages a newer version dropped don't linger.
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; IconFilename: "{app}\flowchem_app_icon.ico"; Comment: "Manage the FlowChem server"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; IconFilename: "{app}\flowchem_app_icon.ico"; Comment: "Manage the FlowChem server"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; After an update started from the app's update icon (setup /SILENT /RELAUNCH=1),
; start the new version again, as the user rather than as administrator.
Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; Flags: nowait runasoriginaluser; Check: RelaunchAfterUpdate

[UninstallDelete]
; Also remove what was created after installation, such as bytecode caches.
Type: filesandordirs; Name: "{app}\python"

[Code]
// The app's update icon passes /RELAUNCH=1 (see installer_command in app/updates.py).
function RelaunchAfterUpdate: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  // Deeper folders fail halfway through the installation instead.
  if (CurPageID = wpSelectDir) and (Length(WizardDirValue) > {#MaxAppDirLength}) then
  begin
    MsgBox('This folder''s path is too long: Windows couldn''t handle the paths of '
      + 'some FlowChem Manager files in it. Choose a folder whose path has at most '
      + IntToStr({#MaxAppDirLength}) + ' characters, such as the suggested one.',
      mbError, MB_OK);
    Result := False;
  end;
end;
