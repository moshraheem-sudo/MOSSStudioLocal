; MOSS OCR Studio 1.0.0 — Inno Setup Installer Script
; Builds the offline-capable Setup executable from the validated portable stage.
; Offline package: all shipped models and runtimes are bundled in the stage
; (Tesseract, EasyOCR, RapidOCR, Waraqa, PaddleOCR, Squiddle, PaddleOCR-VL).
; OCRia-nano is not shipped. GPU runtimes are optional downloads.

#ifndef EditionName
  #define EditionName "Public"
#endif
#ifndef MyAppName
  #define MyAppName "MOSS OCR Studio"
#endif
#define MyAppVersion "1.0.0"
#define MyAppPublisher "MOSS OCR Studio"
#define MyAppExeName "Moss.Native.exe"
#ifndef Stage
  #define Stage "..\distribution\MOSS-OCR-Studio-1.0.0-Portable"
#endif
#ifndef OutFile
  #define OutFile "MOSS-OCR-Studio-1.0.0-Setup"
#endif

#if !FileExists(Stage + "\Moss.Native.exe") || !FileExists(Stage + "\moss-ocr-studio.exe") || !FileExists(Stage + "\data\runtimes\ocrgraft-py312\python.exe") || !FileExists(Stage + "\data\runtimes\paddle-vl-py312\python.exe")
  #error Portable stage is incomplete. Build distribution\MOSS-OCR-Studio-1.0.0-Portable first.
#endif

[Setup]
#if EditionName == "Research"
AppId={{9F5B3D2E-8A4C-4C0F-AB23-6D7E9F0A1B2C}
DefaultDirName={autopf}\MOSS OCR Studio Research
#else
AppId={{8E4A2C1D-7F3B-4B9E-9A12-5C6D8E9F0A1B}
DefaultDirName={autopf}\MOSS OCR Studio
#endif
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=auto
AllowNoIcons=yes
LicenseFile=..\LICENSES.md
OutputDir=..\dist
OutputBaseFilename={#OutFile}
SetupIconFile=..\native-wpf\Moss.Native\Assets\MDocr.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
UsePreviousTasks=no
UsePreviousGroup=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "Moss.Native.pdb,*.pyc,__pycache__\*,data\models\paddleocr-vl-1.8\*,data\models\ocria-nano\*"
#if EditionName == "Research"
Source: "..\distribution\MOSS-OCR-Studio-1.0.0-Research\Moss.Native.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\data\models\ocria-nano\*"; DestDir: "{app}\data\models\ocria-nano"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
Source: "..\data\corpus\verify-arabic.png"; DestDir: "{app}\resources\corpus"; Flags: ignoreversion
Source: "..\LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2ClientGuid = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function IsWebView2Installed(): Boolean;
var
  Value: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\' + WebView2ClientGuid, 'pv', Value) and (Value <> '')) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WebView2ClientGuid, 'pv', Value) and (Value <> '')) or
    (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\' + WebView2ClientGuid, 'pv', Value) and (Value <> ''));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
  TargetDir: String;
  ResultCode: Integer;
  Script: String;
begin
  if CurUninstallStep <> usUninstall then exit;
  DataDir := ExpandConstant('{app}\data');
  if not DirExists(DataDir) then exit;
  if MsgBox('Keep downloaded models and runtimes for a future reinstall? (Default: Yes)', mbConfirmation, MB_YESNO) <> IDYES then exit;
  TargetDir := ExpandConstant('{localappdata}\MossOCRStudio');
  Script := '$s = ''' + DataDir + '''; $t = ''' + TargetDir + '''; if (-not (Test-Path (Split-Path $t))) { New-Item -ItemType Directory -Path (Split-Path $t) -Force | Out-Null }; if (-not (Test-Path $t)) { Move-Item -Path $s -Destination $t }';
  Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "' + Script + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Script: String;
begin
  if CurStep <> ssPostInstall then exit;
  if IsWebView2Installed() then exit;
  if MsgBox('Microsoft Edge WebView2 Runtime was not detected. MOSS OCR Studio runs without it, but some legacy browser-based views need it.' + #13#10#13#10 +
            'Download and install WebView2 Runtime now (requires internet)?', mbConfirmation, MB_YESNO) <> IDYES then exit;
  Script := '$u = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"; $f = Join-Path $env:TEMP "MicrosoftEdgeWebView2Setup.exe"; ' +
            'try { Invoke-WebRequest -Uri $u -OutFile $f -UseBasicParsing; Start-Process -FilePath $f -ArgumentList "/silent /install" -Wait } catch { exit 1 }';
  Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "' + Script + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;
