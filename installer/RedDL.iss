; Installateur de RedDL (Inno Setup 6) - compilé par build.py
; Le setup.exe produit contient tout : aucune autre installation n'est nécessaire sur le PC cible.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "RedDL"
#define AppExe "RedDL.exe"
#define Root ".."

[Setup]
AppId={{7C1B2E4A-5D3F-4B8E-9A61-2F0D8C4E7B93}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=RedDL
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Installation de RedDL - Téléchargeur audio et vidéo
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Installation pour l'utilisateur courant par défaut (pas besoin d'être administrateur),
; avec la possibilité de choisir « pour tous les utilisateurs ».
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Root}\dist
OutputBaseFilename=RedDL-Setup-{#AppVersion}
SetupIconFile={#Root}\assets\reddl.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=auto

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.Diagnostic=Tester RedDL (diagnostic)
en.Diagnostic=Test RedDL (diagnostics)
fr.ReadMe=Lisez-moi
en.ReadMe=Read me

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Root}\dist\RedDL\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; une ancienne version peut laisser des bibliothèques obsolètes
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\{#AppName} - {cm:Diagnostic}"; Filename: "{app}\Tester RedDL.bat"; IconFilename: "{app}\{#AppExe}"
Name: "{autoprograms}\{#AppName} - {cm:ReadMe}"; Filename: "{app}\LISEZMOI.txt"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; mise à jour lancée depuis l'application : on la relance une fois installée
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: RestartRequested

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Code]
function RestartRequested: Boolean;
begin
  Result := ExpandConstant('{param:RESTARTAPP|0}') = '1';
end;
