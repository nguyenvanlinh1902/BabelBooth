# Licences in the Mac and Windows installers

Hearover's own code is MIT. The installers also contain Python 3.12 and the libraries below. Each library's full licence text is next to it, in `python/…/site-packages/<name>.dist-info`.

| Library | Licence |
|---|---|
| Python | PSF |
| ONNX Runtime, MLX, CTranslate2, faster-whisper, onnx-asr, Pydantic, Rich, Typer and other small ones | MIT |
| sherpa-onnx, VieNeu-TTS, sea-g2p, parakeet-mlx, Phonon (ptts), Tokenizers, Hugging Face Hub, kaldi-native-fbank | Apache-2.0 |
| NumPy, Protocol Buffers, SoundFile, HTTPX | BSD |
| fxtranslate, certifi | MPL-2.0 |
| FastThaiG2P, partly included in `core/thai` | Apache-2.0; the part from TLTK (Chulalongkorn University) is BSD |
| Qt and PySide6 (Windows only), soxr, libsndfile | LGPL. They are separate files, so you can replace them with your own build |
| eSpeak NG, compiled into sherpa-onnx | GPL-3.0, see [the text](../packaging/GPL-3.0.txt). Hearover does not call it. Source: [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) and [espeak-ng](https://github.com/espeak-ng/espeak-ng) |

Speech, translation and voice models are not in the installers. The app downloads them when you choose your languages; their licences are listed in the [README](../README.md#licence).
