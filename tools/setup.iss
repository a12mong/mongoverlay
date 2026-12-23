; One file that installs mongpoe2assist on another computer. Run it by make_setup.py, which needs Inno Setup (https://jrsoftware.org).
;
; It goes into the user's own profile: nobody has to be an administrator, and the program can keep its data beside itself.
; What the player has in the data folder is never packed, and a new version put over an old one leaves it as it is.

#ifndef Version
  #error Run tools/make_setup.py
#endif
#define Name "mongpoe2assist"

[Setup]
AppId={{985D65C8-9E0C-465B-BD6C-A72DEAAA30D4}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
; the program makes this mark while it runs: it has to be closed first
AppMutex={#Name}
DefaultDirName={autopf}\{#Name}
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern dynamic
SetupIconFile=..\{#Name}\assets\icon.ico
UninstallDisplayIcon={app}\{#Name}.exe
VersionInfoVersion={#Version}
VersionInfoDescription={#Name} setup
OutputDir=..\dist
OutputBaseFilename={#Name}-setup-{#Version}
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "th"; MessagesFile: "compiler:Languages\Thai.isl"

[Messages]
SetupAppRunningError=%1 เปิดอยู่%n%nปิดโปรแกรมก่อน แล้วกด ตกลง เพื่อติดตั้งต่อ
UninstallAppRunningError=%1 เปิดอยู่%n%nปิดโปรแกรมก่อน แล้วกด ตกลง เพื่อถอนการติดตั้งต่อ
SelectDirDesc=จะเก็บ [name] ไว้ที่ไหน
SelectDirLabel3=โปรแกรมและข้อมูลของคุณจะอยู่ในโฟลเดอร์นี้
SelectDirBrowseLabel=กด ถัดไป เพื่อทำต่อ หรือกด เรียกดู ถ้าอยากเลือกโฟลเดอร์อื่น
WizardSelectTasks=ทางลัด
SelectTasksDesc=นอกจาก Start Menu แล้ว อยากให้มีทางลัดที่อื่นด้วยไหม
SelectTasksLabel2=เลือกแล้วกด ถัดไป
ReadyLabel1=พร้อมติดตั้ง [name] แล้ว
ReadyLabel2a=กด ติดตั้ง เพื่อเริ่ม หรือกด กลับ ถ้าอยากเปลี่ยนอะไร
FinishedHeadingLabel=ติดตั้ง [name] เสร็จแล้ว
ConfirmUninstall=ถอนการติดตั้ง %1 หรือไม่
UninstalledAll=ถอนการติดตั้ง %1 เรียบร้อยแล้ว
FinishedLabel=เปิดโปรแกรมได้จาก Start Menu%n%nในเกมให้ตั้ง Options → Graphics เป็น Windowed หรือ Windowed Fullscreen แล้วกด Alt หรือ F6 เพื่อดูราคา%n%nเปิดครั้งแรกต้องต่ออินเทอร์เน็ต เพื่อโหลดราคาและรูปไอเทม

[CustomMessages]
RemoveData=ลบข้อมูลของคุณด้วยหรือไม่%n%nคือค่าที่ตั้งไว้ ราคาที่โหลดมา และแนวทางคราฟในสมองกลาง ลบแล้วกู้คืนไม่ได้%n%nถ้ากด ไม่ ข้อมูลจะยังอยู่ที่%n%1

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; parts of an older version that the new one no longer has
Type: filesandordirs; Name: "{app}\_internal"; Check: FileExists(ExpandConstant('{app}\{#Name}.exe'))

[Files]
Source: "..\dist\{#Name}\*"; DestDir: "{app}"; Excludes: "\data"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Name}.exe"; AppUserModelID: "{#Name}"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Name}.exe"; AppUserModelID: "{#Name}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Name}.exe"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  Data := ExpandConstant('{app}\data');
  if (Step = usPostUninstall) and DirExists(Data) then
    if SuppressibleMsgBox(FmtMessage(CustomMessage('RemoveData'), [Data]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    begin
      DelTree(Data, True, True, True);
      RemoveDir(ExpandConstant('{app}'));
    end;
end;
