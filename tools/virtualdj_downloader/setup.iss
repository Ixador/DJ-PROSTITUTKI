#define AppName "Music Downloader для VirtualDJ"
#define AppVersion "1.2.0"
#define AppExeName "VirtualDJ Music Downloader.exe"
[Setup]
AppId={{AB889F22-7010-442E-8D4C-52A46B7C9031}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=DJ PROSTITUTKI
AppComments=Отдельный загрузчик музыки для работы с VirtualDJ
DefaultDirName={localappdata}\Programs\Music Downloader
DefaultGroupName=Music Downloader
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=VirtualDJ_Music_Downloader_Setup_1.2.0
SetupIconFile=app.ico
LicenseFile=LICENSE
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки"
[Files]
Source: "dist_v1_2\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon
[Run]
Filename: "{app}\{#AppExeName}"; Description: "Запустить загрузчик"; Flags: nowait postinstall skipifsilent
