// BabelBooth.exe: chạy giao diện bằng bản Python nằm cạnh nó.
#include <windows.h>
#include <string>

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    wchar_t path[32768];
    GetModuleFileNameW(nullptr, path, 32768);
    std::wstring folder(path);
    folder.resize(folder.find_last_of(L'\\') + 1);
    std::wstring command = L"\"" + folder + L"python\\pythonw.exe\" -E -s -B -X utf8 \"" + folder + L"windows\\app.py\"";
    STARTUPINFOW startup{sizeof(startup)};
    PROCESS_INFORMATION process{};
    if (!CreateProcessW(nullptr, command.data(), nullptr, nullptr, FALSE, 0, nullptr, folder.c_str(), &startup, &process)) {
        MessageBoxW(nullptr, L"BabelBooth is damaged. Please install it again.", L"BabelBooth", MB_ICONERROR);
        return 1;
    }
    AllowSetForegroundWindow(process.dwProcessId);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
