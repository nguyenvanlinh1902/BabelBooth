# Đóng gói build\Hearover-setup.exe. Chạy trong "x64 Native Tools Command Prompt"; cần uv và Inno Setup 6.
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\.."
function Check { if ($LASTEXITCODE) { throw "failed: $LASTEXITCODE" } }
Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
$out = New-Item -ItemType Directory "build\windows\windows"
$app = "build\windows"

Push-Location windows
cl /nologo /EHsc /O2 /MT /W3 /D_WIN32_WINNT=0x0A00 loopback.cpp /Fe:loopback.exe ole32.lib mmdevapi.lib runtimeobject.lib; Check
rc /nologo launcher.rc; Check
cl /nologo /EHsc /O2 /MT /W3 /std:c++17 launcher.cpp launcher.res "/Fe:..\$app\Hearover.exe" user32.lib /link /SUBSYSTEM:WINDOWS; Check
Remove-Item *.obj, *.res
Copy-Item app.py, engine.py, pages.py, loopback.exe "..\$app\windows"
Pop-Location

New-Item -ItemType Directory "$app\core" | Out-Null
Copy-Item core\*.py, core\languages.json, core\vi_punctuation.bin "$app\core"
New-Item -ItemType Directory "$app\core\thai" | Out-Null
Copy-Item core\thai\*.py, core\thai\LICENSE "$app\core\thai"
Copy-Item LICENSE, docs\licences-desktop.md, packaging\GPL-3.0.txt $app
uv run -q --no-project --python 3.12 packaging\bundle_python.py "$app\python" windows\requirements.txt; Check
# Máy mới cài Windows chưa có thư viện C++ mà onnxruntime cần.
Copy-Item "$env:VCToolsRedistDir\x64\Microsoft.VC*.CRT\*.dll" "$app\python" -Force

$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
$version = python -c "import plistlib; print(plistlib.load(open('macos/Info.plist', 'rb'))['CFBundleShortVersionString'])"; Check
& $iscc /Qp "/DVersion=$version" packaging\windows.iss; Check
Get-ChildItem build\*.exe | Format-Table Name, @{n = "MB"; e = { [int]($_.Length / 1MB) } }
