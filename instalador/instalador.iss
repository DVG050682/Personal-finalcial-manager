; Instalador para Windows (Inno Setup). No se usa a mano: lo llama construir.py con /DVersion=…
#define Nombre "Personal Finance Manager"
#define Programa "PersonalFinanceManager.exe"
#define Pagina "https://github.com/DVG050682/Personal-finalcial-manager"

[Setup]
; El identificador no debe cambiar nunca: con él se reconoce la versión anterior y se actualiza en su sitio.
AppId={{2739510D-B2C1-48A6-8BE2-739F316FB855}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
AppPublisher=DAVIDVG2K
AppPublisherURL={#Pagina}
VersionInfoVersion={#Version}
; Solo para el usuario actual: no pide permisos de administrador.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Personal Finance Manager
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=PersonalFinanceManagerDVG
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage
SourceDir=..
OutputDir=dist
OutputBaseFilename=PersonalFinanceManager-{#Version}-instalador
SetupIconFile=build\icono.ico
UninstallDisplayIcon={app}\{#Programa}
UninstallDisplayName={#Nombre}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[CustomMessages]
es.Conservado=Se ha quitado el programa.%n%nTus datos y sus copias se conservan, por si vuelves a instalarlo, en:%n%1
en.Conservado=The program has been removed.%n%nYour data and its backups are kept, in case you install it again, in:%n%1
zh.Conservado=程序已移除。%n%n您的数据及备份已保留，以便日后重新安装，位置：%n%1

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Al actualizar, que no queden piezas de la versión anterior. Aquí solo hay archivos del programa.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licencias"

[Files]
Source: "build\programa\PersonalFinanceManager\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Nombre}"; Filename: "{app}\{#Programa}"
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\{#Programa}"; Tasks: escritorio

[Run]
Filename: "{app}\{#Programa}"; Description: "{cm:LaunchProgram,{#Nombre}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(Paso: TUninstallStep);
begin
  if (Paso = usPostUninstall) and not UninstallSilent then
    MsgBox(FmtMessage(CustomMessage('Conservado'), [ExpandConstant('{localappdata}\PersonalFinanceManager')]), mbInformation, MB_OK);
end;
