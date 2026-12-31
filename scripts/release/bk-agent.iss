; The installer of BK-Agent (docs/packaging_plan.md, 8e). scripts/release/installer.py compiles it and gives it:
;   Source   the folder build.py made       Longest   what its paths need of the 260 characters Windows allows
;   Version  of the app                     Texts     Inno Setup's messages in Vietnamese
;   Pictures the folder of the app's logo for the windows of Setup
;
; The app never writes in its own folder, so a new version replaces all of it. It arrives beside the version that is here,
; which runs on; then the two change places in a moment (Swap). Cancelled, failed or cut short, an installation leaves the
; version that was here. What belongs to the user is in the app's data folder (DataFolder): an installation only leaves a copy
; of itself there, in updates, for the app to go back to this version (app/core/updates/opening.py), and the uninstaller asks
; before it deletes anything but updates.
;
; Besides Inno Setup's own switches (/VERYSILENT, /DIR=...):
;   /OPEN=1       open the app at the end of a silent installation
;   /OPEN=tray    the same, without its window
;   /IFCLOSED=1   never ask an open app to quit: it stays, and so does its version

#ifdef Trial
  ; To Windows another app, so that a trial on the developer's computer leaves the shortcuts of the real one alone.
  #define Name "BK-Agent thử"
  #define Id "{{219E0610-9131-4599-9958-5E7DE7159F3F}"
#else
  ; Never another Id: Windows would take the next version for a second app.
  #define Name "BK-Agent"
  #define Id "{{8395FD11-51C9-4CC4-B611-35B22C078740}"
#endif

[Setup]
AppId={#Id}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher=BK-Agent
VersionInfoVersion={#Version}
VersionInfoDescription=Bộ cài {#Name}
; Only for this Windows account: no administrator rights.
PrivilegesRequired=lowest
DefaultDirName={userpf}\{#Name}
DisableProgramGroupPage=yes
DisableReadyPage=yes
ShowLanguageDialog=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
WizardStyle=modern
SetupIconFile={#Source}\desktop\assets\bk-agent.ico
WizardImageFile={#Pictures}\side.png
WizardSmallImageFile={#Pictures}\corner.png
UninstallDisplayIcon={app}\desktop\assets\bk-agent.ico
UninstallDisplayName={#Name}
UninstallLogMode=overwrite
SetupMutex=BK-Agent.Setup
; The running app is asked to quit in Swap, not closed by Windows.
CloseApplications=no
; WhyNot looks at the folder.
DirExistsWarning=no
UsedUserAreasWarning=no
; %TEMP%\Setup Log <date> #<number>.txt, for a student whose installation fails.
SetupLogging=yes
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes

[Languages]
Name: "vi"; MessagesFile: "{#Texts}"

[Messages]
SelectDirLabel3=[name] sẽ được cài vào thư mục này, chỉ cho tài khoản Windows của bạn.
SelectDirBrowseLabel=Bấm "Tiếp theo" để tiếp tục, hoặc "Duyệt" để chọn thư mục khác.
FinishedLabelNoIcons=Đã cài xong [name]. Lần mở đầu tiên, app giúp bạn chọn model AI để hỏi.
FinishedLabel=Đã cài xong [name]. Lần mở đầu tiên, app giúp bạn chọn model AI để hỏi.
ConfirmUninstall=Gỡ %1 khỏi máy này?

[Tasks]
Name: "desktopicon"; Description: "Tạo lối tắt trên màn hình nền"

[Files]
Source: "{#Source}\*"; DestDir: "{app}\.new"; Excludes: "\release.json"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef Broken
; For the trial of a failed installation: this file is not there.
Source: "{src}\khong-co.txt"; DestDir: "{app}\.new"; Flags: external
#endif
; The last file: all of the new version has arrived.
Source: "{#Source}\release.json"; DestDir: "{app}\.new"; Flags: ignoreversion; AfterInstall: Swap

[Icons]
Name: "{userprograms}\{#Name}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\bk_agent.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\assets\bk-agent.ico"; AppUserModelID: "BKAgent.Desktop"; Comment: "Trợ lý cá nhân cho sinh viên HUST"
Name: "{userdesktop}\{#Name}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\bk_agent.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\assets\bk-agent.ico"; AppUserModelID: "BKAgent.Desktop"; Comment: "Trợ lý cá nhân cho sinh viên HUST"; Tasks: desktopicon

[Run]
; Without a network this does nothing; the app looks again when it opens (desktop/webview2.py).
Filename: "{app}\webview2\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Đang cài Microsoft Edge WebView2, phần Windows dùng để hiện cửa sổ của app…"; Check: NeedsWebView2
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\bk_agent.py"""; WorkingDir: "{app}"; Description: "Mở {#Name}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\bk_agent.py"""; WorkingDir: "{app}"; Flags: nowait; Check: Asked('OPEN')
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\bk_agent.py"" --tray"; WorkingDir: "{app}"; Flags: nowait; Check: InTray

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  WebView2 = '\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  // Everything a version has at the top of its folder: scripts/release/scan.py TOP. A name stays here when a later version no
  // longer has it. The last one is the last to move, so the folder that has it holds a whole version (Settle).
  Parts = '__pycache__ app bk_agent.py config corpus desktop licenses mcp_servers python python-wasi run_local.py skills webview2 ' +
          'release.json';

var
  Folder: String;  // {app}, once it is chosen
  NotSwapped: String;  // why the new version could not take its place
  DeleteData: Boolean;

function Asked(Switch: String): Boolean;
begin
  Result := ExpandConstant('{param:' + Switch + '|0}') = '1';
end;

function InTray: Boolean;
begin
  Result := ExpandConstant('{param:OPEN|0}') = 'tray';
end;

// --- the data of the app -----------------------------------------------------------------------------------------------

function ChosenData: String;  // set for a trial, and by the app for its own programs (app/core/paths.py)
begin
  Result := Trim(GetEnv('BK_AGENT_HOME'));
end;

function DataFolder: String;
begin
  if ChosenData = '' then
    Result := ExpandConstant('{localappdata}\BK-Agent')
  else
    Result := RemoveBackslashUnlessRoot(ExpandFileName(ChosenData));
end;

function Updates: String;
begin
  Result := AddBackslash(DataFolder) + 'updates';
end;

// Inno Setup's own lowercase functions leave Vietnamese letters as they are or lose them.
function CharLowerBuff(Text: String; Length: Cardinal): Cardinal;
external 'CharLowerBuffW@user32.dll stdcall';

function Running: String;  // held by the app while it is open (desktop/single_instance.py)
var
  Path: String;
begin
  Result := 'Local\BK-Agent.Desktop.App';
  if ChosenData <> '' then begin
    Path := DataFolder + '';  // a copy: Windows changes it in place
    CharLowerBuff(Path, Length(Path));
    Result := 'Local\BK-Agent.Desktop.' + Copy(GetSHA256OfString(UTF8Encode(Path)), 1, 12);
  end;
end;

// --- the folder --------------------------------------------------------------------------------------------------------

function Coming: String;  // the new version, on its way
begin
  Result := Folder + '\.new';
end;

function Aside: String;  // the version that was here, while the two change places
begin
  Result := Folder + '\.old';
end;

function Trash: String;  // the version that was here, once the new one has its place
begin
  Result := Folder + '\.trash';
end;

function Has(Path: String): Boolean;
begin
  Result := FileExists(Path) or DirExists(Path);
end;

function IsOurs(Path: String): Boolean;
begin
  Result := FileExists(Path + '\release.json') or DirExists(Path + '\.new') or DirExists(Path + '\.old');
end;

function IsEmpty(Path: String): Boolean;
var
  Found: TFindRec;
begin
  Result := True;
  if FindFirst(Path + '\*', Found) then
  try
    repeat
      if (Found.Name <> '.') and (Found.Name <> '..') then
        Result := False;
    until not Result or not FindNext(Found);
  finally
    FindClose(Found);
  end;
end;

function WhyNot(Path: String): String;
begin
  Result := '';
  if Length(Path + '\.new\') + {#Longest} >= 260 then
    Result := 'Đường dẫn này dài quá mức Windows cho phép. Hãy chọn một thư mục khác, ví dụ:' + #13#10#13#10 + ExtractFileDrive(Path) + '\{#Name}'
  else if not IsOurs(Path) and not IsEmpty(Path) then
    Result := 'Thư mục này đang có tệp khác. Hãy chọn một thư mục trống, ví dụ:' + #13#10#13#10 + AddBackslash(Path) + '{#Name}';
end;

// Move and Erase try for 15 seconds: an antivirus may still be reading what the app or Setup has just let go of.
function Move(Source, Target: String): Boolean;
var
  Tries: Integer;
begin
  Result := RenameFile(Source, Target);
  for Tries := 1 to 30 do
    if not Result then begin
      Sleep(500);
      Result := RenameFile(Source, Target);
    end;
end;

function Erase(Path: String): Boolean;
var
  Tries: Integer;
begin
  for Tries := 0 to 30 do
    if Has(Path) then begin
      if Tries > 0 then
        Sleep(500);
      if DirExists(Path) then
        DelTree(Path, True, True, True)
      else
        DeleteFile(Path);  // DelTree leaves a file where it is
    end;
  Result := not Has(Path);
end;

function PartNames: TArrayOfString;
begin
  Result := StringSplit(Parts, [' '], stExcludeEmpty);
end;

function MoveParts(Source, Target: String): Boolean;
var
  Names: TArrayOfString;
  Index: Integer;
begin
  Names := PartNames;
  Result := ForceDirectories(Target);
  for Index := 0 to GetArrayLength(Names) - 1 do
    if Result and Has(Source + '\' + Names[Index]) then
      Result := Move(Source + '\' + Names[Index], Target + '\' + Names[Index]);
end;

function EraseParts: Boolean;
var
  Names: TArrayOfString;
  Index: Integer;
begin
  Names := PartNames;
  Result := True;
  for Index := 0 to GetArrayLength(Names) - 1 do
    Result := Erase(Folder + '\' + Names[Index]) and Result;
end;

// Leave one whole version, however far the change of places came: the new one when all of it is here, else the one before.
// It works from what it finds, so it also puts right an installation that was cut short.
procedure Settle;
begin
  Erase(Trash);
  if FileExists(Folder + '\release.json') and FileExists(Aside + '\release.json') then begin  // the new one is whole
    if Move(Aside, Trash) then
      Erase(Trash);
    exit;
  end;
  if not FileExists(Folder + '\release.json') then begin  // what is here is a part of the new one
    if not EraseParts then
      exit;  // the one before is whole in Aside, and stays there for the next time
    if FileExists(Aside + '\release.json') then
      if not Move(Aside + '\release.json', Folder + '\release.json') then
        exit;
  end;
  if MoveParts(Aside, Folder) then
    RemoveDir(Aside);
end;

// --- the app that is open ----------------------------------------------------------------------------------------------

// «Thoát hẳn» of its tray, asked by a second copy of it (desktop/shell.py --quit); it saves and ends its own programs.
function Quit: Boolean;
var
  Code, Tries: Integer;
begin
  if CheckForMutexes(Running) and FileExists(Folder + '\python\pythonw.exe') then
    Exec(Folder + '\python\pythonw.exe', '-X utf8 "' + Folder + '\bk_agent.py" --quit', Folder, SW_HIDE, ewWaitUntilTerminated, Code);
  for Tries := 1 to 20 do
    if CheckForMutexes(Running) then
      Sleep(500);
  Result := not CheckForMutexes(Running);
end;

// Buttons with words of their own: Windows writes «Yes» or «Có» in its own language.
function StillOpen(Buttons: Integer; Labels: TArrayOfString; Default: Integer): Integer;
begin
  Result := SuppressibleTaskDialogMsgBox('BK-Agent đang mở và chưa tắt được',
    'Bấm chuột phải vào biểu tượng BK-Agent ở góc phải dưới màn hình, chọn «Thoát hẳn», rồi thử lại.', mbError, Buttons, Labels, 0, Default);
end;

// --- installation ------------------------------------------------------------------------------------------------------

function HasWebView2(Root: Integer; Key: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, Key + WebView2, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function NeedsWebView2: Boolean;
begin
  Result := not HasWebView2(HKLM, 'SOFTWARE\WOW6432Node') and not HasWebView2(HKCU, 'Software');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Why: String;
begin
  Result := True;
  if CurPageID = wpSelectDir then begin
    Why := WhyNot(RemoveBackslashUnlessRoot(WizardDirValue));
    if Why <> '' then begin
      SuppressibleMsgBox(Why, mbError, MB_OK, IDOK);
      Result := False;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Folder := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  Result := WhyNot(Folder);
  if Result <> '' then
    exit;
  if DirExists(Aside) or DirExists(Trash) then  // the computer went off while two versions changed places
    Settle;
  Erase(Coming);
  if not ForceDirectories(Coming) then
    Result := 'Windows không cho ghi vào thư mục này:' + #13#10#13#10 + Folder + #13#10#13#10 + 'Hãy quay lại và chọn một thư mục khác.';
end;

// The app runs this copy when a later version does not open. Without it the app only has nothing to go back to, so an
// installation is no failure when the disk is full.
procedure KeepSetup;
var
  Kept: String;
begin
  Kept := Updates + '\BK-Agent-Setup-{#Version}.exe';
  if PathSame(ExpandFileName(ExpandConstant('{srcexe}')), Kept) then
    exit;
  if ForceDirectories(Updates) and CopyFile(ExpandConstant('{srcexe}'), Kept + '.part', False) then begin
    DeleteFile(Kept);
    if RenameFile(Kept + '.part', Kept) then
      exit;
  end;
  DeleteFile(Kept + '.part');
  Log('This installer could not be kept as ' + Kept);
end;

procedure Swap;
begin
  WizardForm.StatusLabel.Caption := 'Đang đổi sang bản mới…';
  while (NotSwapped = '') and CheckForMutexes(Running) do
    if Asked('IFCLOSED') then
      NotSwapped := 'BK-Agent đang mở.'
    else if not Quit then
      if StillOpen(MB_RETRYCANCEL, ['Thử lại', 'Để sau'], IDCANCEL) = IDCANCEL then
        NotSwapped := 'BK-Agent đang mở và chưa tắt được.';
  if NotSwapped = '' then begin
    if not MoveParts(Folder, Aside) or not MoveParts(Coming, Folder) then
      NotSwapped := 'Một chương trình khác đang mở tệp trong thư mục cài.';
    Settle;
  end;
  if NotSwapped = '' then
    KeepSetup
  else
    Log('The version that was here stays: ' + NotSwapped);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (NotSwapped <> '') then begin
    WizardForm.FinishedHeadingLabel.Caption := 'Chưa đổi được sang bản {#Version}';
    WizardForm.FinishedLabel.Caption := NotSwapped + ' Bản đang có vẫn dùng được. Đóng chương trình đó hoặc khởi động lại máy, rồi chạy lại bộ cài này.';
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  Result := 0;
  if NotSwapped <> '' then
    Result := 10;
end;

procedure DeinitializeSetup;
begin
  if (Folder <> '') and DirExists(Coming) then begin
    Erase(Coming);
    RemoveDir(Folder);  // only when it is empty: there was no version here
  end;
end;

// --- uninstallation ----------------------------------------------------------------------------------------------------

function Megabytes(Path: String): Extended;
var
  Found: TFindRec;
begin
  Result := 0;
  if FindFirst(Path + '\*', Found) then
  try
    repeat
      if Found.Attributes and FILE_ATTRIBUTE_DIRECTORY = 0 then
        Result := Result + (Found.SizeHigh * 4294967296.0 + Found.SizeLow) / 1000000
      else if (Found.Name <> '.') and (Found.Name <> '..') then
        Result := Result + Megabytes(Path + '\' + Found.Name);
    until not FindNext(Found);
  finally
    FindClose(Found);
  end;
end;

function InitializeUninstall: Boolean;
begin
  Folder := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  Result := Quit;
  if not Result then
    StillOpen(MB_OK, ['Đóng'], IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Value: String;
begin
  if CurUninstallStep = usUninstall then begin
    Erase(Updates);  // installers and the regulations on their way: of no use without the app
    RemoveDir(DataFolder);  // only when it is empty: the app was never opened, there is nothing to ask about
  end;
  if (CurUninstallStep = usUninstall) and DirExists(DataFolder) and not UninstallSilent then
    DeleteData := TaskDialogMsgBox('Giữ lại dữ liệu của bạn?',
      'Cuộc trò chuyện, lịch, ghi nhớ, key, skill đã cài và model đã tải nằm ở:' + #13#10 + DataFolder +
      Format(' (%.0n MB)', [Megabytes(DataFolder)]), mbConfirmation, MB_YESNO, ['Giữ lại' + #10 +
      'Cài BK-Agent lần nữa là dùng tiếp được.', 'Xóa hết' + #10 + 'Không lấy lại được.'], 0) = IDNO;
  if CurUninstallStep = usPostUninstall then begin
    EraseParts;
    Erase(Coming);
    Erase(Aside);
    Erase(Trash);
    RemoveDir(Folder);
    // «Chạy cùng Windows», only when it starts this copy of the app (desktop/autostart.py).
    if RegQueryStringValue(HKCU, RunKey, 'BK-Agent', Value) and (Pos(Lowercase(Folder + '\'), Lowercase(Value)) > 0) then
      RegDeleteValue(HKCU, RunKey, 'BK-Agent');
    if DeleteData then
      Erase(DataFolder);
  end;
end;
