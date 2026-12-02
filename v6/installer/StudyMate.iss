; StudyMate setup wizard (Inno Setup 6).
; Built by build_installer.ps1, which passes /DAppVersion=x.y.z. It packs ..\dist\StudyMate.
;
; Installs for the current user only (no admin prompt) into
;   C:\Users\<name>\AppData\Local\Programs\StudyMate
; Users' PDFs and videos stay in C:\Users\<name>\StudyMate and are never touched by install/uninstall.

#ifndef AppVersion
  #define AppVersion "1.0.4"
#endif
; full path of the built app (the script passes it; no "..\" so paths stay short)
#ifndef DistDir
  #define DistDir "..\dist\StudyMate"
#endif

[Setup]
; Keep this AppId the same forever: it is how Windows knows a new version is an upgrade.
AppId={{530E1569-7F8A-493D-B94D-F1E616883E5D}
AppName=StudyMate
AppVersion={#AppVersion}
AppVerName=StudyMate {#AppVersion}
AppPublisher=Collins Senaya and Louis
DefaultDirName={localappdata}\Programs\StudyMate
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=StudyMate-Setup-{#AppVersion}
SetupIconFile=studymate.ico
UninstallDisplayIcon={app}\studymate.ico
UninstallDisplayName=StudyMate
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; on upgrade, replace Python packages and the app code cleanly (downloaded voices and icons are kept)
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; pythonw.exe = no black console window behind the app
Name: "{autoprograms}\StudyMate"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\studymate.ico"
Name: "{autodesktop}\StudyMate"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\studymate.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,StudyMate}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; anything StudyMate added to its own install folder later (caches, __pycache__)
Type: filesandordirs; Name: "{app}"
