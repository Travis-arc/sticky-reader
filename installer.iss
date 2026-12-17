[Setup]
AppName=Sticky Reader
AppVersion=1.0.0
AppPublisher=Cosmas
DefaultDirName={autopf}\Sticky Reader
DefaultGroupName=Sticky Reader
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=StickyReader-Setup-1.0.0
SetupIconFile=app.ico
UninstallDisplayIcon={app}\Sticky Reader.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "dist\Sticky Reader\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Sticky Reader"; Filename: "{app}\Sticky Reader.exe"
Name: "{autodesktop}\Sticky Reader"; Filename: "{app}\Sticky Reader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Sticky Reader.exe"; Description: "Launch Sticky Reader"; Flags: nowait postinstall skipifsilent