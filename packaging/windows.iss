; Bộ cài Windows: mở lên là cài, xong thì tự chạy app. Không cần quyền quản trị.
; iscc /DVersion=0.11.0 packaging\windows.iss   (đọc từ build\windows, ghi ra build\Hearover-setup.exe)
[Setup]
AppId={{6E1B1B57-1C1F-4B0C-9D3E-BABE1B007400}
AppName=Hearover
AppVersion={#Version}
AppPublisher=nguyenvanlinh1902
AppPublisherURL=https://github.com/nguyenvanlinh1902/Hearover
DefaultDirName={localappdata}\Programs\Hearover
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 bản 2004 mới lấy được tiếng của máy mà bỏ qua tiếng của chính app.
MinVersion=10.0.19041
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
ShowLanguageDialog=no
CloseApplications=force
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Hearover.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir=..\build
OutputBaseFilename=Hearover-setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[InstallDelete]
; Dọn bản trước, để không sót thư viện cũ. Tới 0.10 app tên là BabelBooth và có thư mục ".venv" riêng, nay không dùng nữa.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\core"
Type: filesandordirs; Name: "{app}\windows"
Type: filesandordirs; Name: "{localappdata}\BabelBooth\.venv"

[Files]
Source: "..\build\windows\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Hearover"; Filename: "{app}\Hearover.exe"
Name: "{autodesktop}\Hearover"; Filename: "{app}\Hearover.exe"

[Run]
Filename: "{app}\Hearover.exe"; Flags: nowait; Check: not WizardSilent

[UninstallDelete]
; Gỡ app thì xoá model đã tải; bản ghi và cài đặt của người dùng vẫn giữ.
Type: filesandordirs; Name: "{localappdata}\Hearover\models"
Type: files; Name: "{localappdata}\Hearover\helper.log"
