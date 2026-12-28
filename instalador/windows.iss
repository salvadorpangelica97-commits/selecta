; Se instala solo para la persona que lo abre, sin pedir permisos de administrador.
[Setup]
AppId={{6E0B1C1B-7A0A-4C52-9C5C-5E1EC7A05A11}
AppName=Selecta
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\Selecta
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\programa\selecta.ico
UninstallDisplayIcon={app}\Selecta.exe
OutputDir=..
OutputBaseFilename=Selecta-Windows
WizardStyle=modern
[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
[Files]
Source: "..\dist\Selecta\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\Selecta"; Filename: "{app}\Selecta.exe"
Name: "{autodesktop}\Selecta"; Filename: "{app}\Selecta.exe"
[Run]
Filename: "{app}\Selecta.exe"; Description: "Abrir Selecta"; Flags: postinstall nowait skipifsilent
