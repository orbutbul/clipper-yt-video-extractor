#define MyAppName "Clipper"
#define MyAppVersion "1.8.0"
#define MyAppPublisher "Clipper"

[Setup]
AppId={{8B5E2A1C-4F7D-4C3A-9E18-6D4B0C7A2F55}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Clipper
DefaultGroupName=Clipper
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=ClipperSetup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
SetupIconFile=..\clipper.ico
UninstallDisplayIcon={app}\clipper.ico

[Files]
Source: "..\server.py"; DestDir: "{app}"
Source: "..\requirements.txt"; DestDir: "{app}"
Source: "..\pyproject.toml"; DestDir: "{app}"
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\README.md"; DestDir: "{app}"
Source: "..\Open Clipper.bat"; DestDir: "{app}"
Source: "..\clipper.ico"; DestDir: "{app}"
Source: "..\extension\*"; DestDir: "{app}\extension"; Flags: recursesubdirs ignoreversion
Source: "..\host\*.py"; DestDir: "{app}\host"; Flags: ignoreversion
Source: "..\host\*.cs"; DestDir: "{app}\host"; Flags: ignoreversion
Source: "..\host\host.bat"; DestDir: "{app}\host"; Flags: ignoreversion
Source: "..\scripts\build-native-host.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\setup-windows.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\uninstall.py"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\install.py"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\tool_snapshot.py"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\Uninstall Clipper.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\firefox\clipper.cfg"; DestDir: "{app}\firefox"; Flags: ignoreversion
Source: "..\firefox\clipper-autoconfig.js"; DestDir: "{app}\firefox"; Flags: ignoreversion
Source: "..\clips\.gitkeep"; DestDir: "{app}\clips"; Flags: ignoreversion
Source: "..\ui\dist\*"; DestDir: "{app}\ui\dist"; Flags: recursesubdirs ignoreversion
Source: "..\tools\yt-dlp.exe"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "..\tools\ffmpeg.exe"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "..\tools\qjs.exe"; DestDir: "{app}\tools"; Flags: ignoreversion

[Icons]
Name: "{group}\Clipper"; Filename: "{app}\Open Clipper.bat"; WorkingDir: "{app}"; IconFilename: "{app}\clipper.ico"
Name: "{autodesktop}\Clipper"; Filename: "{app}\Open Clipper.bat"; WorkingDir: "{app}"; IconFilename: "{app}\clipper.ico"

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\setup-windows.ps1"" -InstallDir ""{app}"" -Firefox"; StatusMsg: "Telling Firefox to load Clipper at startup..."; Flags: waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\setup-windows.ps1"" -InstallDir ""{app}"" -User"; StatusMsg: "Finishing Clipper setup..."; Flags: waituntilterminated runasoriginaluser

[UninstallDelete]
Type: files; Name: "{commonpf}\Mozilla Firefox\clipper.cfg"
Type: files; Name: "{commonpf}\Mozilla Firefox\defaults\pref\clipper-autoconfig.js"
Type: files; Name: "{commonpf32}\Mozilla Firefox\clipper.cfg"
Type: files; Name: "{commonpf32}\Mozilla Firefox\defaults\pref\clipper-autoconfig.js"

[UninstallRun]
Filename: "py.exe"; Parameters: "-3 ""{app}\scripts\uninstall.py"" --yes --from-setup"; Flags: waituntilterminated runasoriginaluser; RunOnceId: "ClipperUserCleanup"

[Messages]
FinishedLabel=Clipper is installed. Quit Firefox completely, then open it again. The add-on loads on its own from then on. Start Clipper from the desktop icon before you save a clip.
