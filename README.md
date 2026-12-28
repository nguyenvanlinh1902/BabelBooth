# Hearover

A simultaneous interpreter's booth on your computer. Play a video, a call or a film, and Hearover lowers the original sound, speaks the translation over it and shows bilingual captions in a corner of the screen.

Free, no API key. Everything runs on your machine: your audio never leaves it, and usage statistics in the bundled libraries are switched off. The network is only needed to download languages.

**29 languages, in any pair**: Spanish ⇄ English, French ⇄ Japanese, Vietnamese ⇄ Thai. The app downloads only what your pair needs. Add or remove languages later on the **Languages** page. Downloaded languages work offline.

[Tiếng Việt](README.vi.md)

## Status

| | macOS | Windows |
|---|---|---|
| Maturity | In daily use | **Experimental**: only tested automatically, on GitHub's Windows machines with a virtual sound card |
| Requires | Apple silicon, macOS 15 | 64-bit Windows 10 version 2004 or later |
| System audio | Yes | Yes |
| Microphone | Yes | Not yet |
| Memory in use | About 0.6–1.2 GB | About 0.6–1.5 GB |
| First download | About 0.15 GB for the app, then 0.9–1 GB for English with Spanish or Vietnamese | The app, then about 1.6 GB for Vietnamese and English |

8 GB of memory should be enough, but has not been tested; 16 GB is recommended.

## Install

Download from [Releases](https://github.com/nguyenvanlinh1902/Hearover/releases). Nothing else needs to be installed.

- **Windows:** run `Hearover-setup.exe`. It installs without asking questions and opens the app.
- **Mac:** open `Hearover.dmg`, drag the app to Applications and open it. When macOS asks to record system audio, click **Allow**.

On the first start, choose your language and the language to translate, then press **Download and start**.

The installers are not signed yet, so the system warns you once. On Windows, click **More info → Run anyway**. On a Mac, open **System Settings → Privacy & Security** and click **Open Anyway**.

To build it yourself you need [uv](https://docs.astral.sh/uv/). On a Mac with the Command Line Tools, run `./macos/setup-ai.sh` once, then `./macos/build.sh`; `./macos/package.sh` makes the .dmg. On Windows, `packaging/windows.ps1` makes the installer.

The interface is in English or Vietnamese. It follows your system, or you can choose in the menu.

## iPhone app (preview)

Open `ios/Hearover.xcodeproj` in Xcode, pick your account under Signing and run it on iOS 18 or later. Two people talk into one phone and the translation comes out of the speaker or earphones. First run `ios/get-models.sh` once. Vietnamese is recognised on the phone. English, Chinese, Japanese, Korean and Thai also work offline, after the app fetches a 120–240 MB pack over Wi-Fi by itself. For other languages, speech is sent to Apple unless iOS can recognise them on the device. It has only been tried in the simulator, not on a real iPhone. A TestFlight version is being prepared. [Privacy](docs/privacy.md) · [Licences](docs/licences-iphone.md)

## Transcripts

The original words appear while they are being spoken. Translated sentences are kept on your machine under **Transcripts**, where you can search, export to .txt or .srt, or delete.

## Languages

You choose your own language and the one to translate; which of the two is being spoken is detected automatically. Mandarin, Japanese, Korean and Thai can be paired with each other or with any European language.

| Languages | Hears | Reads aloud |
|---|---|---|
| English, Vietnamese | Yes | Yes |
| French, German, Spanish, Italian, Portuguese, Dutch, Russian, Ukrainian, Polish, Czech, Slovak, Hungarian, Romanian, Bulgarian, Croatian, Swedish, Danish, Finnish, Estonian | Yes | Yes |
| Japanese, Korean | Yes | Yes |
| Chinese (Mandarin), Thai | Yes | Yes |
| Greek, Latvian, Slovenian, Lithuanian | Experimental: a third to half of the words were misheard in our small test, Lithuanian is untested | Experimental |

In the same test Swedish, Danish, Estonian, Romanian and Hungarian had about a quarter to a third of the words misheard; Russian, German, French, Spanish, Italian, Chinese and Thai were clearly better (1–11%).

The voices are about as clear to a speech recogniser as real speakers reading the same sentences. Finnish is the exception: it was misheard more often (14% against 2% of words, in four sentences).

To add a language to the project, edit one JSON file: [docs/languages.md](docs/languages.md) (in Vietnamese).

Everything except English is translated through English, so quality is below a direct translation. Short travel phrases come out well; long or literary sentences less so, and Japanese, Korean and Thai are weaker than the European languages.

## How it works

```
System audio ──► speech recognition ──► translation ──► voice ──► speakers
      │        (Parakeet, SenseVoice…)     (Firefox)         (VieNeu, Phonon, Supertonic…)
      └── lowered while speaking            └──► bilingual captions
```

- How the spoken language is detected depends on the pair: two European languages share one recogniser and are told apart by the words written, SenseVoice reports Chinese, Japanese and Korean itself, and Whisper decides for the rest. The first words after a change of speaker are sometimes taken for the wrong language, most often between related languages.
- Speech is cut at clauses instead of full sentences, as a human interpreter does.
- The app's own voice is excluded from what it hears.

`core/` holds the shared AI process, `macos/` the SwiftUI app and `windows/` the Qt app. Design notes, in Vietnamese: [docs/giai-phap.md](docs/giai-phap.md).

## Known limits

- Horns and street noise are filtered out, but several people talking at once is still often misheard.
- The translation runs a few seconds behind the speaker.
- Sentences mixing Vietnamese with English words are often misheard.
- The voice does not imitate the speaker's emotion.

## Roadmap

1. Real-world testing on Windows. Reports are very welcome.
2. Test the iPhone app on real phones then Android. Indonesian, Hindi, Khmer and Lao once good enough free models exist.
3. Signed installers.
4. Choose which app to translate.
5. Custom vocabulary, and the app's own menus in more languages.

## Licence

The code is MIT. Libraries inside the installers: [docs/licences-desktop.md](docs/licences-desktop.md). Models are downloaded separately, from Hugging Face or this project's [language pack release](https://github.com/nguyenvanlinh1902/Hearover/releases/tag/languages-1), under their own licences:

| Model | Used for | Licence |
|---|---|---|
| [Parakeet TDT-CTC 110M](https://huggingface.co/nvidia/parakeet-tdt_ctc-110m) | English recognition in quiet | CC-BY-4.0 |
| [Parakeet TDT 0.6b v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | European recognition, and English in noise | CC-BY-4.0 |
| [VieNeu-TTS v3 Turbo](https://github.com/pnnbao97/VieNeu-TTS) | Vietnamese voice | Apache-2.0 |
| [Phonon 31M](https://huggingface.co/gradium/phonon-31m-en) | English voice | Apache-2.0 |
| [Firefox Translations](https://github.com/mozilla/translations) | Translation | MPL-2.0 |
| [SenseVoice Small](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) by FunASR | Chinese, Japanese and Korean recognition | [FunASR Model License](https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE) |
| [Zipformer Thai](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-transducer/zipformer-transducer-models.html) | Thai recognition | Apache-2.0 |
| [Zipformer Vietnamese](https://huggingface.co/zzasdf/viet_iter3_pseudo_label) | Vietnamese recognition | Apache-2.0 |
| [Punctuation model](training/punctuation) | Vietnamese punctuation and capitals, trained for this app on [OpenSubtitles](https://www.opensubtitles.org) and Wikimedia text from [OPUS](https://opus.nlpl.eu) | MIT code, see its page for the data |
| [MeloTTS](https://github.com/myshell-ai/MeloTTS) | Chinese voice | MIT |
| [MakHam](https://huggingface.co/pythainlp/MakHamTTS) by PyThaiNLP, with [FastThaiG2P](https://github.com/awslabs/FastThaiG2P) | Thai voice | Apache-2.0 |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) | Voice for the other languages | OpenRAIL |
| [DPDFNet](https://github.com/ceva-ip/DPDFNet) by Ceva | Noise filter | Apache-2.0 |
| [Whisper tiny](https://huggingface.co/Systran/faster-whisper-tiny) | Spotting other languages | MIT |
