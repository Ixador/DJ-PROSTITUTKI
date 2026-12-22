#define AppName "DJ PROSTITUTKI"
#define AppVersion "6.1.0"
#define AppExeName "DJ PROSTITUTKI.exe"

[Setup]
AppId={{BB359274-69ED-46B7-AC64-42761D6332CC}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=DJ PROSTITUTKI
AppComments=Современный DJ-микшер для плавного сведения треков с автопоиском музыки
DefaultDirName={localappdata}\Programs\DJ PROSTITUTKI
DefaultGroupName=DJ PROSTITUTKI
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=DJ_PROSTITUTKI_Setup_6.1.0
SetupIconFile=app.ico
LicenseFile=LICENSE
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные ярлыки:"

[Files]
Source: "dist_v6_1\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Запустить DJ PROSTITUTKI"; Flags: nowait postinstall skipifsilent
