; Instalador de Detectame para Windows (Inno Setup 6).
; Instalación por usuario (sin pedir permisos de administrador).
; El desinstalador NO borra por defecto %APPDATA%\Detectame (base, biblioteca, modelo) ni las claves del
; Administrador de credenciales; pregunta (con «No» marcado) si se quieren borrar las claves y, aparte, los datos.
; Con desinstalación silenciosa no se borra nada.

; La versión sale de la primera línea de detectame\__init__.py (__version__ = "x.y.z"), la única del programa.
; La construcción de GitHub la pasa además con /DVersion=..., leída del mismo sitio.
#ifndef Version
  #define FicheroVersion FileOpen(AddBackslash(SourcePath) + "..\detectame\__init__.py")
  #define LineaVersion FileRead(FicheroVersion)
  #expr FileClose(FicheroVersion)
  #define ComillaVersion Pos('"', LineaVersion)
  #define Version Copy(LineaVersion, ComillaVersion + 1, Len(LineaVersion) - ComillaVersion - 1)
  #if Pos("__version__", LineaVersion) != 1 || ComillaVersion == 0 || Version == ""
    #error No encuentro la versión en la primera línea de detectame\__init__.py
  #endif
#endif

[Setup]
AppId={{8C7F9C1E-5B6E-4B18-9A4F-1F6A4A2D8E10}
AppName=Detectame
AppVersion={#Version}
AppVerName=Detectame {#Version}
; [RELLENAR] antes de vender: nombre o marca comercial real del vendedor y sus direcciones web.
AppPublisher=Detectame
;AppPublisherURL=[RELLENAR: web del vendedor]
;AppSupportURL=[RELLENAR: página o correo de soporte]
; Condiciones de uso que el comprador acepta al instalar (versión .txt de docs\legal\condiciones.md,
; generada con scripts\generar_legal_txt.py; UTF-8 con BOM para que Inno Setup lea bien las tildes).
LicenseFile=..\docs\legal\condiciones.txt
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
Source: "..\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\legal\condiciones.txt"; DestDir: "{app}"; DestName: "Condiciones de uso.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Detectame\Detectame"; Filename: "{app}\Detectame.exe"; IconFilename: "{app}\Detectame.exe"
Name: "{autoprograms}\Detectame\Desinstalar Detectame"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Detectame"; Filename: "{app}\Detectame.exe"; IconFilename: "{app}\Detectame.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Detectame.exe"; Description: "{cm:LaunchProgram,Detectame}"; Flags: nowait postinstall skipifsilent

[Code]
{ Antes de quitar nada, el desinstalador ofrece borrar las claves de API (Administrador de credenciales
  de Windows) y, por separado, los datos del usuario. La respuesta por defecto es «No» en ambos casos. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Codigo: Integer;
  Datos: String;
begin
  if (CurUninstallStep <> usUninstall) or UninstallSilent then
    Exit;

  if MsgBox('¿Quieres borrar también tus claves de API (Anthropic y Pangram) guardadas en este equipo?',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    Exec(ExpandConstant('{app}\Detectame.exe'), '--borrar-claves', '', SW_HIDE, ewWaitUntilTerminated, Codigo);

  Datos := ExpandConstant('{userappdata}\Detectame');
  if DirExists(Datos) then
    if MsgBox('¿Quieres borrar también tus datos (base de referencia, biblioteca de libros y detector entrenado) en ' +
        Datos + '? No se puede deshacer.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Datos, True, True, True);
end;
