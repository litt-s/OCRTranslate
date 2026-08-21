; OCRTranslate 一键安装脚本 (Inno Setup)
; 策略: 安装永远完整解压; 卸载一律全删 (程序 + 用户数据 + 开机自启注册表项), 无任何询问框
#define MyAppName "OCRTranslate"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "OCRTranslate"
#define MyAppExeName "OCRTranslate.exe"

[Setup]
AppId={{8A2F4C1E-3B5D-4A6F-9C7E-OCRTRANSLATE}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\OCRTranslate
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=OCRTranslate-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "chinesesimp"; MessagesFile: "Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\OCRTranslate\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal\_seed"
Type: filesandordirs; Name: "{localappdata}\OCRTranslate"

[Code]
// 卸载时删除开机自启注册表项 (应用已删除, 残留项会指向失效路径)。
// 注意: 不能用 [Registry] 段做这件事 — 它会在安装时写入一个空值项
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'OCRTranslate');
end;
