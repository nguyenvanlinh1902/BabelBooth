// Ghi mọi âm thanh đang phát trên máy, TRỪ một tiến trình (và tiến trình con), ra stdout: int16 mono 16 kHz.
// Dùng: loopback.exe <pid cần loại>. Cần Windows 10 bản 2004 trở lên.
// Phải loại chính BabelBooth ra, nếu không giọng dịch sẽ bị nghe và dịch lại mãi.
#include <windows.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <fcntl.h>
#include <io.h>
#include <mmdeviceapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <wrl/client.h>
#include <wrl/ftm.h>
#include <wrl/implements.h>

using namespace Microsoft::WRL;

class Activation : public RuntimeClass<RuntimeClassFlags<ClassicCom>, FtmBase, IActivateAudioInterfaceCompletionHandler> {
public:
    HANDLE done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    STDMETHOD(ActivateCompleted)(IActivateAudioInterfaceAsyncOperation*) override {
        SetEvent(done);
        return S_OK;
    }
};

static void check(HRESULT hr, const char* step) {
    if (FAILED(hr)) {
        fprintf(stderr, "%s: 0x%08lx\n", step, static_cast<unsigned long>(hr));
        exit(1);
    }
}

int main(int argc, char** argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: loopback.exe <pid>\n");
        return 2;
    }
    _setmode(_fileno(stdout), _O_BINARY);
    check(CoInitializeEx(nullptr, COINIT_MULTITHREADED), "CoInitializeEx");

    AUDIOCLIENT_ACTIVATION_PARAMS params = {};
    params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
    params.ProcessLoopbackParams.TargetProcessId = strtoul(argv[1], nullptr, 10);
    params.ProcessLoopbackParams.ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE;
    PROPVARIANT variant = {};
    variant.vt = VT_BLOB;
    variant.blob.cbSize = sizeof(params);
    variant.blob.pBlobData = reinterpret_cast<BYTE*>(&params);

    ComPtr<Activation> handler = Make<Activation>();
    ComPtr<IActivateAudioInterfaceAsyncOperation> operation;
    check(ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, __uuidof(IAudioClient), &variant,
                                      handler.Get(), &operation), "ActivateAudioInterfaceAsync");
    WaitForSingleObject(handler->done, INFINITE);
    HRESULT activated = E_FAIL;
    ComPtr<IUnknown> unknown;
    check(operation->GetActivateResult(&activated, &unknown), "GetActivateResult");
    check(activated, "Activate");
    ComPtr<IAudioClient> client;
    check(unknown.As(&client), "IAudioClient");

    WAVEFORMATEX format = {};
    format.wFormatTag = WAVE_FORMAT_PCM;
    format.nChannels = 1;
    format.nSamplesPerSec = 16000;
    format.wBitsPerSample = 16;
    format.nBlockAlign = 2;
    format.nAvgBytesPerSec = 32000;
    check(client->Initialize(AUDCLNT_SHAREMODE_SHARED,
                             AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK |
                                 AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                             200000, 0, &format, nullptr), "Initialize");
    HANDLE ready = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    check(client->SetEventHandle(ready), "SetEventHandle");
    ComPtr<IAudioCaptureClient> capture;
    check(client->GetService(IID_PPV_ARGS(&capture)), "GetService");
    check(client->Start(), "Start");
    fprintf(stderr, "ready\n");
    fflush(stderr);

    for (;;) {
        WaitForSingleObject(ready, 200);
        UINT32 frames = 0;
        while (SUCCEEDED(capture->GetNextPacketSize(&frames)) && frames > 0) {
            BYTE* data = nullptr;
            DWORD flags = 0;
            check(capture->GetBuffer(&data, &frames, &flags, nullptr, nullptr), "GetBuffer");
            size_t written;
            if (flags & AUDCLNT_BUFFERFLAGS_SILENT) {
                BYTE* silence = static_cast<BYTE*>(calloc(frames, 2));
                written = fwrite(silence, 2, frames, stdout);
                free(silence);
            } else {
                written = fwrite(data, 2, frames, stdout);
            }
            capture->ReleaseBuffer(frames);
            // App đóng ống dẫn nghĩa là đã tắt.
            if (written < frames || fflush(stdout) != 0) return 0;
        }
    }
}
