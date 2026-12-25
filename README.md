# BabelBooth

A simultaneous interpreter's booth on your computer. Play a video, a call or a film, and BabelBooth lowers the original sound, speaks the translation over it and shows bilingual captions in a corner of the screen.

Free, no API key. Everything runs on your machine: your audio never leaves it, and usage statistics in the bundled libraries are switched off. The network is only needed during setup.

**Languages today: English ⇄ Vietnamese.** More are planned, see [Roadmap](#roadmap).

[Tiếng Việt](README.vi.md)

## Status

| | macOS | Windows |
|---|---|---|
| Maturity | In daily use | **Experimental**: only tested automatically, on GitHub's Windows machines with a virtual sound card |
| Requires | Apple silicon, macOS 15 | 64-bit Windows 10 version 2004 or later |
| System audio | Yes | Yes |
| Microphone | Yes | Not yet |
| Memory in use | About 1.1–1.7 GB | About 1.4–2.2 GB |
| First download | About 6 GB | About 3 GB |

8 GB of memory should be enough, but has not been tested; 16 GB is recommended.

## Install on macOS

You need [uv](https://docs.astral.sh/uv/) and the Command Line Tools (`xcode-select --install`). Xcode is not required.

```bash
git clone https://github.com/nguyenvanlinh1902/BabelBooth.git
cd BabelBooth
./macos/setup-ai.sh     # downloads the models, once
./macos/build.sh
open macos/build/BabelBooth.app
```

The first time, macOS asks to record system audio: click **Allow**.

## Install on Windows

1. Download the zip from [Releases](https://github.com/nguyenvanlinh1902/BabelBooth/releases) and extract it.
2. Double-click `windows\setup.bat` and wait for the models.
3. Double-click `windows\BabelBooth.bat`.

The files are not signed yet, so SmartScreen may warn you.

The interface is in English or Vietnamese. It follows your system, or you can choose in the menu.

## How it works

```
System audio ──► speech recognition ──► translation ──► voice ──► speakers
      │          (Parakeet EN + VI)      (envit5)    (VieNeu / Phonon)
      └── lowered while speaking            └──► bilingual captions
```

- Two recognisers listen at once and the more confident one wins, so the language is detected even in very short sentences.
- Speech is cut at clauses instead of full sentences, as a human interpreter does.
- The app's own voice is excluded from what it hears.

`core/` holds the shared AI process, `macos/` the SwiftUI app and `windows/` the Qt app. Design notes, in Vietnamese: [docs/giai-phap.md](docs/giai-phap.md).

## Known limits

- The translation runs a few seconds behind the speaker.
- Sentences mixing Vietnamese with English words are often misheard.
- The voice does not imitate the speaker's emotion.

## Roadmap

1. Real-world testing on Windows. Reports are very welcome.
2. More languages, starting with those the English recogniser already understands.
3. One-click, signed installers.
4. Choose which app to translate.
5. Save captions, custom vocabulary, smaller download on macOS.

## Licence

The code is MIT. Models are downloaded separately from Hugging Face under their own licences:

| Model | Used for | Licence |
|---|---|---|
| [Parakeet TDT 0.6b v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | English recognition | CC-BY-4.0 |
| [Parakeet CTC 0.6b Vietnamese](https://huggingface.co/nvidia/parakeet-ctc-0.6b-Vietnamese) | Vietnamese recognition | NVIDIA Open Model License |
| [envit5-translation](https://huggingface.co/VietAI/envit5-translation) | Translation | OpenRAIL |
| [VieNeu-TTS v3 Turbo](https://github.com/pnnbao97/VieNeu-TTS) | Vietnamese voice | Apache-2.0 |
| [Phonon 31M](https://huggingface.co/gradium/phonon-31m-en) | English voice | Apache-2.0 |
| [Whisper tiny](https://huggingface.co/Systran/faster-whisper-tiny) | Spotting other languages | MIT |
