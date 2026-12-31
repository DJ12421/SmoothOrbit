[Setup]
AppId=SmoothOrbit
AppName=SmoothOrbit
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\SmoothOrbit
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableFinishedPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0.19041
OutputBaseFilename=SmoothOrbit-Setup-{#AppVersion}-x64
UninstallDisplayIcon={app}\SmoothOrbit.exe
Compression=lzma2
SolidCompression=yes

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\SmoothOrbit"; Filename: "{app}\SmoothOrbit.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\SmoothOrbit"; Filename: "{app}\SmoothOrbit.exe"; WorkingDir: "{app}"
