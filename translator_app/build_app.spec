# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller Spec Configuration for AI Audio Translator
Industrial Packaging in --onedir Mode (SOICT / HUST)
"""

import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

block_cipher = None

# Thu thập các thư viện động (.so / .dll) của Sherpa-ONNX, CTranslate2 và ONNX Runtime
binaries = []
try:
    binaries += collect_dynamic_libs('sherpa_onnx')
except Exception:
    pass

try:
    binaries += collect_dynamic_libs('ctranslate2')
except Exception:
    pass

try:
    binaries += collect_dynamic_libs('onnxruntime')
except Exception:
    pass

try:
    binaries += collect_dynamic_libs('bergamot')
except Exception:
    pass

# Đóng gói tài nguyên tĩnh & mô hình offline
datas = [
    ('assets/icons', 'assets/icons'),
    ('assets/fonts', 'assets/fonts'),
    ('assets/styles', 'assets/styles'),
]

if os.path.isdir('assets/models/asr/sherpa_zipformer_vi'):
    datas.append(('assets/models/asr/sherpa_zipformer_vi', 'assets/models/asr/sherpa_zipformer_vi'))

if os.path.isdir('assets/models/asr/sherpa_sensevoice'):
    datas.append(('assets/models/asr/sherpa_sensevoice', 'assets/models/asr/sherpa_sensevoice'))

if os.path.isdir('assets/models/asr/whisper-base-int8'):
    datas.append(('assets/models/asr/whisper-base-int8', 'assets/models/asr/whisper-base-int8'))

if os.path.isfile('assets/models/vad/silero_vad.onnx'):
    datas.append(('assets/models/vad/silero_vad.onnx', 'assets/models/vad'))

if os.path.isfile('assets/tts_catalog.json'):
    datas.append(('assets/tts_catalog.json', 'assets'))

if os.path.isdir('assets/models/tts'):
    datas.append(('assets/models/tts', 'assets/models/tts'))

if os.path.isdir('assets/models/mt'):
    datas.append(('assets/models/mt', 'assets/models/mt'))

if os.path.isdir('assets/models/translation'):
    datas.append(('assets/models/translation', 'assets/models/translation'))

try:
    datas += collect_data_files('faster_whisper')
except Exception:
    pass

try:
    datas += collect_data_files('argostranslate')
except Exception:
    pass

try:
    datas += collect_data_files('deep_translator')
except Exception:
    pass

try:
    datas += collect_data_files('qfluentwidgets')
except Exception:
    pass

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtSvg',
        'qfluentwidgets',
        'sounddevice',
        '_sounddevice_data',
        'sherpa_onnx',
        'funasr_onnx',
        'onnxruntime',
        'ctranslate2',
        'faster_whisper',
        'scipy.signal',
        'src',
        'src.core.paths',
        'src.core.config',
        'src.core.events',
        'src.core.device_utils',
        'src.core.secret_manager',
        'src.m1_ui.controller',
        'src.m1_ui.main_window',
        'src.m1_ui.signals',
        'src.m1_ui.styles',
        'src.m1_ui.dialogs',
        'src.m2_capture.audio_capture',
        'src.m3_vad.vad',
        'src.m4_asr',
        'src.m4_asr.base_engine',
        'src.m4_asr.engine_factory',
        'src.m4_asr.sherpa_zipformer_engine',
        'src.m4_asr.sherpa_sensevoice_engine',
        'src.m4_asr.funasr_onnx_engine',
        'src.m4_asr.whisper_engine',
        'src.m4_asr.whisper_asr',
        'argostranslate',
        'sentencepiece',
        'deep_translator',
        'requests',
        'src.m5_mt',
        'src.m5_mt.translator',
        'src.m5_mt.marian_ct2_engine',
        'src.m5_mt.bergamot_engine',
        'src.m5_mt.argos_engine',
        'src.m5_mt.google_api_engine',
        'src.m5_mt.deepl_engine',
        'src.m5_mt.nllb_engine',
        'src.m5_mt.m2m100_engine',
        'src.m5_mt.downloader_worker',
        'piper',
        'piper.config',
        'piper.voice',
        'kokoro_onnx',
        'edge_tts',
        'cryptography',
        'src.m6_tts',
        'src.m6_tts.base',
        'src.m6_tts.piper_engine',
        'src.m6_tts.kokoro_engine',
        'src.m6_tts.edge_tts_engine',
        'src.m6_tts.google_tts_engine',
        'src.m6_tts.elevenlabs_engine',
        'src.m6_tts.sherpa_engine',
        'src.m6_tts.voice_manager',
        'src.m6_tts.manager',
        'src.m6_tts.audio_streamer',
        'src.m6_tts.tts_engine',
        'src.m7_scheduler.playback_scheduler',
        'src.m8_virtual_mic.virtual_audio',
    ],
    excludes=[
        'torch',
        'torchaudio',
        'torchvision',
        'matplotlib',
        'tkinter',
        'notebook',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ai-audio-translator',
    debug=False,
    strip=False,
    upx=True,
    console=False,
    icon='assets/icons/app_logo.png' if os.path.exists('assets/icons/app_logo.png') else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    name='ai-audio-translator',
)

