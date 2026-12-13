; Inno Setup Script for MOSS Studio Local
; Designed and built for Eng. Mohammed Shaheed Al-Ajeebi

#define MyAppName "MOSS Studio Local"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "ENG: Mohammed Shaheed Raheem"
#define MyAppExeName "MOSSStudioLocal.exe"

[Setup]
AppId={{C7B8E920-F5B1-4A59-8671-89D1C3C41480}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
; Install location defaults to per-user Program Files (changeable in the wizard).
; Application data still uses D:\MOSSStudioLocal\data (see mossstudio/storage.py).
DefaultDirName={autopf}\MOSSStudioLocal
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=dist\Installer
OutputBaseFilename=MOSSStudioLocal-Setup
SetupIconFile=assets\moss.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
DisableWelcomePage=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب (Create desktop shortcut)"; GroupDescription: "اختصارات إضافية (Shortcuts):"
Name: "autostart"; Description: "تشغيل التطبيق وبوت تلغرام تلقائياً عند إقلاع الكمبيوتر (Start automatically on Windows boot)"; GroupDescription: "بدء التشغيل التلقائي (Startup):"; Flags: checkedonce

[Files]
Source: "dist\MOSSStudioLocal-Patched\MOSSStudioLocal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--start-telegram"; Tasks: autostart

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MOSSStudioLocal"; ValueData: """{app}\{#MyAppExeName}"" --start-telegram"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل التطبيق الآن (Launch MOSS Studio Local)"; Flags: nowait postinstall skipifsilent

