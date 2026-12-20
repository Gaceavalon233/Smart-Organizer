; Smart Organizer 安装包脚本（Inno Setup 6.7+）
;
; 用法（仓库根目录，先跑 scripts\build_exe.py 生成 dist\SmartOrganizer）：
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" scripts\installer.iss
; 或用 scripts\build_installer.py 一步到位。
;
; 产物：dist\Smart-Organizer-Setup-x64-1.1.0.exe
;
; 注意：
; - PrivilegesRequired=lowest：默认装到 %LOCALAPPDATA%\Programs\Smart Organizer，
;   不弹 UAC，普通学生账号也能装；想要装到 Program Files 再改成 admin。
; - 程序数据在 %APPDATA%\SmartOrganizer\，卸载不会删，重装后历史记录和规则还在。
; - AppId 是升级判断依据，发布后不要再改；改了就变成一个新软件而不是覆盖升级。

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif

[Setup]
AppId={{62519B79-6FF2-4D79-89FA-5938B327C949}
AppName=Smart Organizer
AppVersion={#AppVersion}
AppVerName=Smart Organizer {#AppVersion}
AppPublisher=Smart Organizer
DefaultDirName={autopf}\Smart Organizer
DefaultGroupName=Smart Organizer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Smart-Organizer-Setup-x64-{#AppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\SmartOrganizer.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
VersionInfoVersion=1.1.0.0
VersionInfoProductName=Smart Organizer
VersionInfoProductVersion={#AppVersion}
VersionInfoDescription=Smart Organizer Setup
VersionInfoCompany=Smart Organizer

[Languages]
; 官方安装包不带简体中文，这个 isl 随仓库一起放（来自 jrsoftware/issrc）
Name: "chinesesimplified"; MessagesFile: "inno\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\SmartOrganizer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Smart Organizer"; Filename: "{app}\SmartOrganizer.exe"
Name: "{autodesktop}\Smart Organizer"; Filename: "{app}\SmartOrganizer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SmartOrganizer.exe"; Description: "{cm:LaunchProgram,Smart Organizer}"; Flags: nowait postinstall skipifsilent
