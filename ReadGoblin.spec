# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller build specification for ReadGoblin Portable Windows Edition.
Produces a self-contained, high-performance offline document reader bundle.
"""

import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, collect_dynamic_libs

block_cipher = None

import importlib.util

# Asset data directories
datas = []
if os.path.isdir('resources'):
    datas.append(('resources', 'resources'))
if os.path.isdir('src/readgoblin/resources'):
    datas.append(('src/readgoblin/resources', 'readgoblin/resources'))
if os.path.isdir('piper_bin'):
    datas.append(('piper_bin', 'piper_bin'))
# Only the English starter voice ships with the portable build; anything else in the local voices/
# folder (tests, extra downloads, backups) is never bundled. The voice of the secondary language and
# any other voice are installed by the user from the first-run wizard or the Voice Manager.
PORTABLE_VOICES = ('en_US-ljspeech-medium',)
for _voice in PORTABLE_VOICES:
    for _suffix in ('.onnx', '.onnx.json'):
        _path = os.path.join('voices', _voice + _suffix)
        if not os.path.isfile(_path):
            raise SystemExit(f"{_path} missing: the portable build bundles the English starter voice.")
        datas.append((_path, 'voices'))
if os.path.isdir('argos_models'):
    datas.append(('argos_models', 'argos_models'))

if sys.platform == "win32" and not os.path.isfile("piper_bin/piper.exe"):
    raise SystemExit("piper_bin/piper.exe missing: download piper_windows_amd64.zip from rhasspy/piper releases before building.")

# Binaries: CTranslate2 native OpenMP (libiomp5md.dll), CUDA/CPU kernels, onnxruntime.dll
binaries = []
binaries += collect_dynamic_libs('ctranslate2')
binaries += collect_dynamic_libs('sherpa_onnx')

if sys.platform == "win32":
    ort_spec = importlib.util.find_spec("onnxruntime")
    if ort_spec and ort_spec.origin:
        ort_dll = os.path.join(os.path.dirname(ort_spec.origin), "capi", "onnxruntime.dll")
        if os.path.isfile(ort_dll):
            binaries += [(ort_dll, '.'), (ort_dll, 'sherpa_onnx/lib')]

# Hidden imports
hiddenimports = [
    'readgoblin',
    'readgoblin.main',
    'readgoblin.app.coordinator',
    'readgoblin.app.logging_config',
    'readgoblin.speech.audio',
    'readgoblin.speech.audio_cache',
    'readgoblin.speech.audio_player',
    'readgoblin.speech.voices',
    'readgoblin.speech.piper_engine',
    'readgoblin.speech.piper_service',
    'readgoblin.speech.pyttsx3_engine',
    'readgoblin.speech.sherpa_engine',
    'readgoblin.speech.win32_job',
    'readgoblin.translation.argos_translator',
    'readgoblin.ui.main_window',
    'readgoblin.ui.workers',
    'readgoblin.ui.seekbar',
    'readgoblin.ui.search_bar',
    'readgoblin.ui.theme',
    'readgoblin.ui.preview',
    'readgoblin.ui.translation_manager_dialog',
    'readgoblin.ui.voice_manager_dialog',
    'readgoblin.ui.first_run_setup_dialog',
    'pyttsx3.drivers',
    'pyttsx3.drivers.sapi5',
    'comtypes',
    'comtypes.stream',
    'argostranslate',
    'argostranslate.package',
    'argostranslate.translate',
    'ctranslate2',
    'sentencepiece',
    'sherpa_onnx',
    'pypdf',
    'docx',
    'markdown',
    'langdetect',
    'lameenc',
]
hiddenimports += collect_submodules('readgoblin')
hiddenimports += collect_submodules('pyttsx3')
hiddenimports += collect_submodules('argostranslate')

icon_path = 'resources/icons/readgoblin.ico'
if not os.path.exists(icon_path):
    icon_path = 'src/readgoblin/resources/icons/readgoblin.ico'
if not os.path.exists(icon_path):
    icon_path = None

a = Analysis(
    ['src/readgoblin/main.py'],
    pathex=['src'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'scipy', 'IPython', 'notebook', 'pytest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ReadGoblin',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='ReadGoblin',
)
