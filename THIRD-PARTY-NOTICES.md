# Third-Party Notices

ReadGoblin is free software licensed under the GNU Affero General Public License v3 (see `LICENSE`).
The portable Windows build also contains the third-party components below. Each keeps its own
license; ReadGoblin does not change them.

## Included voice

**LJSpeech (Medium)**, `en_US-ljspeech-medium` (English, female)
- Model: Piper voice published in [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/v1.0.0/en/en_US/ljspeech/medium), redistributed unchanged.
- Training data: the [LJ Speech Dataset](https://keithito.com/LJ-Speech-Dataset/) (Keith Ito), public domain (recordings from LibriVox). According to its model card, the voice was trained from scratch on it.

Voices downloaded later from the Voice Manager are not part of the build. Each keeps the license of
its own recordings and of the voice it was fine-tuned from; the Voice Manager shows it for every voice.

## Speech engine (`piper_bin/`)

From the [Piper](https://github.com/rhasspy/piper) Windows release `2023.11.14-2` (the original,
MIT-licensed repository), unchanged:

| Component | License | Source |
|---|---|---|
| Piper (`piper.exe`) | MIT | https://github.com/rhasspy/piper |
| piper-phonemize (`piper_phonemize.dll`) | MIT | https://github.com/rhasspy/piper-phonemize |
| libtashkeel model (`libtashkeel_model.ort`) | MIT | https://github.com/mush42/libtashkeel |
| eSpeak NG (`espeak-ng.dll`, `espeak-ng-data/`) | GPL-3.0-or-later | https://github.com/rhasspy/espeak-ng |
| ONNX Runtime (`onnxruntime*.dll`) | MIT | https://github.com/microsoft/onnxruntime |

eSpeak NG is distributed under the GNU GPL v3: its complete source code is available at the address
above, and the license text is in `licenses/GPL-3.0.txt`.

## Fonts (`resources/fonts/`)

Literata, Share Tech Mono, Silkscreen and VT323 are licensed under the SIL Open Font License 1.1;
the license of each font is next to it (`OFL-*.txt`).

## Python and its packages

The build contains the Python runtime (PSF License) and a PyInstaller bootloader (GPL-2.0-or-later
with an exception that allows distributing the programs it builds). Main packages:

| Package | License |
|---|---|
| PySide6, shiboken6 (Qt for Python) | LGPL-3.0 (text in `licenses/LGPL-3.0.txt`) |
| lameenc (LAME MP3 encoder) | LGPL-3.0-or-later |
| Argos Translate | MIT |
| CTranslate2 | MIT |
| SentencePiece | Apache-2.0 |
| Stanza | Apache-2.0 |
| MiniSBD | AGPL-3.0 |
| spaCy and its helper packages | MIT |
| PyTorch | BSD-3-Clause and others, as declared in its metadata |
| sherpa-onnx | Apache-2.0 |
| ONNX Runtime | MIT |
| numpy | BSD-3-Clause and others |
| pypdf, Markdown, lxml | BSD-3-Clause |
| python-docx, fonttools | MIT |
| regex | Apache-2.0 and CNRI-Python |
| langdetect | MIT and Apache-2.0 (the package declares both) |
| pyttsx3 | MPL-2.0 |
| comtypes | MIT |
| pywin32 | PSF |
| certifi | MPL-2.0 |

The license each package declares, with the license texts the packages ship, is generated at build
time in `licenses/python-packages.txt` (it lists the whole build environment, a superset of the
bundle). Qt for Python and lameenc are used as unmodified, dynamically loaded libraries; their
sources are available from https://code.qt.io and https://github.com/chrisstaite/lameenc. The
MPL-2.0 packages are unmodified; their sources are on the Python Package Index.
