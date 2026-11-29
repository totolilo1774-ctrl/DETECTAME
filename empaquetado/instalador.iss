; Instalador de Detectame para Windows (Inno Setup 6).
; Instalación por usuario (sin pedir permisos de administrador).
; IMPORTANTE: el desinstalador NO borra %APPDATA%\Detectame (base, biblioteca, modelo ni claves).

#ifndef Version
  #define Version "0.1.0"
#endif

[Setup]
AppId={{8C7F9C1E-5B6E-4B18-9A4F-1F6A4A2D8E10}
AppName=Detectame
AppVersion={#Version}
AppVerName=Detectame {#Version}
AppPublisher=Detectame
DefaultDirName={localappdata}\Programs\Detectame
DefaultGroupName=Detectame
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\instalador
OutputBaseFilename=Detectame-Instalador-{#Version}
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\Detectame.exe
UninstallDisplayName=Detectame
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Detectame\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Detectame\Detectame"; Filename: "{app}\Detectame.exe"; IconFilename: "{app}\Detectame.exe"
Name: "{autoprograms}\Detectame\Desinstalar Detectame"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Detectame"; Filename: "{app}\Detectame.exe"; IconFilename: "{app}\Detectame.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Detectame.exe"; Description: "{cm:LaunchProgram,Detectame}"; Flags: nowait postinstall skipifsilent
