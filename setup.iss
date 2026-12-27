[Setup]
AppId=SmartPDFStudio.Kanhere
AppName=SmartPDF Studio
AppVersion=3.0.2
VersionInfoVersion=3.0.2.0
AppPublisher=Parmeshwar Kanhere
DefaultDirName={localappdata}\Programs\SmartPDF Studio
DefaultGroupName=SmartPDF Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
UninstallDisplayIcon={app}\3.0.2\SmartPDFStudio.exe
OutputDir=dist
OutputBaseFilename=SmartPDFStudio-Office-3.0.2
SetupIconFile=studio.ico
Compression=zip
InfoBeforeFile=NOTICE.txt
AllowNoIcons=yes
AppCopyright=Parmeshwar Kanhere 2026
DisableProgramGroupPage=yes
UsePreviousAppDir=no
DisableReadyPage=no
CloseApplications=no
Uninstallable=yes
CreateUninstallRegKey=CanRegister

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts"; Flags: unchecked

[Files]
Source: "dist\SmartPDFStudio\*"; DestDir: "{app}\3.0.2"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "NOTICE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "OFFICE.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD-PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "notices\*"; DestDir: "{app}\notices"; Flags: ignoreversion recursesubdirs
Source: "QuickStart.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\SmartPDF-source.zip"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\SmartPDF Studio"; Filename: "{app}\3.0.2\SmartPDFStudio.exe"
Name: "{group}\Quick start"; Filename: "{app}\QuickStart.txt"
Name: "{userdesktop}\SmartPDF Studio"; Filename: "{app}\3.0.2\SmartPDFStudio.exe"; Tasks: desktopicon

Name: "{group}\Uninstall SmartPDF Studio"; Filename: "{uninstallexe}"

Name: "{group}\License and source"; Filename: "{app}\NOTICE.txt"

[Run]
Filename: "{app}\3.0.2\SmartPDFStudio.exe"; Description: "Launch SmartPDF Studio"; Flags: nowait postinstall skipifsilent

[Code]
var
  CheckedRegistration, AllowRegistration: Boolean;

function CanRegister: Boolean;
var
  Key, Probe: String;
begin
  if ExpandConstant('{param:ISOLATED|0}') = '1' then begin Result := False; exit; end;
  if not CheckedRegistration then
  begin
    CheckedRegistration := True;
    Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartPDFStudio.Kanhere_is1';
    Probe := 'SmartPDFSetupWriteTest';
    AllowRegistration := False;
    try
      if not RegValueExists(HKCU, Key, Probe) then
      begin
        AllowRegistration := RegWriteStringValue(HKCU, Key, Probe, '1');
        if AllowRegistration then
        begin
          RegDeleteValue(HKCU, Key, Probe);
          RegDeleteKeyIfEmpty(HKCU, Key);
        end;
      end;
    except
      AllowRegistration := False;
    end;
    if not AllowRegistration then
      Log('Installed apps registration unavailable. Keeping the local uninstaller and Start menu shortcut.');
  end;
  Result := AllowRegistration;
end;


procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    if not (FileExists(ExpandConstant('{localappdata}\Programs\Tesseract-OCR\tesseract.exe')) or
            FileExists(ExpandConstant('{commonpf64}\Tesseract-OCR\tesseract.exe')) or
            FileExists(GetEnv('TESSERACT_CMD'))) then
    begin
      Log('Verify Tesseract 5 and English data before using OCR.');
      if not WizardSilent then
        MsgBox('OCR requires Tesseract 5 and English data. Check your PATH or see QuickStart.txt. Other tools work without it.', mbInformation, MB_OK);
    end;
end;

