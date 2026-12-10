[Setup]
AppId=AAfruz.EISGoldStudio
AppName=EIS Gold Studio
AppVersion={#AppVersion}
AppPublisher=Ali Afruz and Maryam Kaffash Jamshid
AppPublisherURL=https://github.com/AliAfruz/EIS-studio
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\EIS Gold Studio
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\eis-gold-studio.exe
SetupIconFile=assets\eis_gold_studio.ico
SourceDir=..
OutputDir=dist
OutputBaseFilename=EIS-Gold-Studio-Setup-v{#AppVersion}-Windows-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "dist\eis-gold-studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\EIS Gold Studio"; Filename: "{app}\eis-gold-studio.exe"

[Run]
Filename: "{app}\eis-gold-studio.exe"; Description: "Launch EIS Gold Studio"; Flags: nowait postinstall skipifsilent
