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

try:
    binaries += collect_dynamic_libs('piper')
except Exception:
    pass

# Thu thập tài nguyên tĩnh & mô hình offline theo profile đóng gói:
# BUNDLE_PROFILE=minimal (mặc định): chỉ nhúng Core + Silero VAD + Việt/Anh (~450 MB),
# các ngôn ngữ khác và model đa ngữ tải qua Modal trong app.
# BUNDLE_PROFILE=full: đóng gói toàn bộ model đang có trong assets/models/.
BUNDLE_PROFILE = os.getenv("BUNDLE_PROFILE", "minimal").strip().lower()

datas = [
    ('assets/icons', 'assets/icons'),
    ('assets/fonts', 'assets/fonts'),
    ('assets/styles', 'assets/styles'),
]

if os.path.isfile('assets/models/vad/silero_vad.onnx'):
    datas.append(('assets/models/vad/silero_vad.onnx', 'assets/models/vad'))

if os.path.isfile('assets/tts_catalog.json'):
    datas.append(('assets/tts_catalog.json', 'assets'))

if BUNDLE_PROFILE == "full":
    if os.path.isdir('assets/models/asr'):
        datas.append(('assets/models/asr', 'assets/models/asr'))
    if os.path.isdir('assets/models/tts'):
        datas.append(('assets/models/tts', 'assets/models/tts'))
    if os.path.isdir('assets/models/mt'):
        datas.append(('assets/models/mt', 'assets/models/mt'))
    if os.path.isdir('assets/models/translation'):
        datas.append(('assets/models/translation', 'assets/models/translation'))
    if os.path.isdir('assets/models/punctuation'):
        datas.append(('assets/models/punctuation', 'assets/models/punctuation'))
else:
    # Minimal default bundle: Việt + Anh + Model khôi phục dấu câu & hoa/thường 88 ngôn ngữ
    if os.path.isdir('assets/models/asr/sherpa_zipformer_vi'):
        datas.append(('assets/models/asr/sherpa_zipformer_vi', 'assets/models/asr/sherpa_zipformer_vi'))
    if os.path.isdir('assets/models/asr/sherpa_zipformer_en'):
        datas.append(('assets/models/asr/sherpa_zipformer_en', 'assets/models/asr/sherpa_zipformer_en'))
    if os.path.isdir('assets/models/punctuation/multilingual_truecase_small'):
        datas.append(('assets/models/punctuation/multilingual_truecase_small', 'assets/models/punctuation/multilingual_truecase_small'))

    for tts_file in (
        'vi_VN-vais1000-medium.onnx',
        'vi_VN-vais1000-medium.onnx.json',
        'vi_VN-vais1000-medium.tokens.txt',
        'en_US-lessac-medium.onnx',
        'en_US-lessac-medium.onnx.json',
        'en_US-lessac-medium.tokens.txt',
    ):
        fpath = os.path.join('assets/models/tts', tts_file)
        if os.path.isfile(fpath):
            datas.append((fpath, 'assets/models/tts'))
    if os.path.isdir('assets/models/tts/espeak-ng-data'):
        datas.append(('assets/models/tts/espeak-ng-data', 'assets/models/tts/espeak-ng-data'))

    argos_root = 'assets/models/translation/argos'
    if os.path.isdir(argos_root):
        for entry in os.listdir(argos_root):
            epath = os.path.join(argos_root, entry)
            if ('en_vi' in entry or 'vi_en' in entry) and (os.path.isdir(epath) or os.path.isfile(epath)):
                datas.append((epath, f'assets/models/translation/argos/{entry}' if os.path.isdir(epath) else 'assets/models/translation/argos'))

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

try:
    datas += collect_data_files('qframelesswindow')
except Exception:
    pass

try:
    datas += collect_data_files('piper')
except Exception:
    pass

try:
    datas += collect_data_files('kokoro_onnx')
except Exception:
    pass

try:
    datas += collect_data_files('minisbd')
except Exception:
    pass

try:
    datas += collect_data_files('certifi')
except Exception:
    pass

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        'PyQt6',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'PyQt6.QtSvg',
        'PyQt6.sip',
        'qfluentwidgets',
        'qframelesswindow',
        'sounddevice',
        'soundfile',
        'sherpa_onnx',
        'funasr_onnx',
        'onnxruntime',
        'ctranslate2',
        'faster_whisper',
        'scipy',
        'scipy.signal',
        'soxr',
        'certifi',
        'packaging',
        'keyring',
        'keyring.backends',
        'keyring.backends.SecretService',
        'secretstorage',
        'jeepney',
        'dotenv',
        'src',
        'src.core.paths',
        'src.core.config',
        'src.core.events',
        'src.core.device_utils',
        'src.core.secret_manager',
        'src.core.runtime_cache',
        'src.core.language_registry',
        'src.core.language_installer',
        'src.core.system_audio_router',
        'src.m1_ui.controller',
        'src.m1_ui.main_window',
        'src.m1_ui.signals',
        'src.m1_ui.styles',
        'src.m1_ui.components',
        'src.m1_ui.components.header_bar',
        'src.m1_ui.components.media_controls',
        'src.m1_ui.components.mini_window',
        'src.m1_ui.components.settings_panel',
        'src.m1_ui.components.summary_panel',
        'src.m1_ui.components.transcript_panel',
        'src.m1_ui.components.footer_bar',
        'src.m1_ui.components.waveform_widget',
        'src.m1_ui.dialogs',
        'src.m1_ui.dialogs.app_settings_dialog',
        'src.m1_ui.dialogs.cloud_config_dialog',
        'src.m1_ui.dialogs.help_dialogs',
        'src.m1_ui.dialogs.language_manager_dialog',
        'src.m2_capture.audio_capture',
        'src.m2_capture.audio_recorder',
        'src.m2_capture.echo_guard',
        'src.m3_vad.vad',
        'src.m4_asr',
        'src.m4_asr.base_engine',
        'src.m4_asr.engine_factory',
        'src.m4_asr.sherpa_zipformer_engine',
        'src.m4_asr.sherpa_sensevoice_engine',
        'src.m4_asr.funasr_onnx_engine',
        'src.m4_asr.whisper_engine',
        'src.m4_asr.whisper_asr',
        'src.m4_asr.streaming_segmenter',
        'src.m4_asr.text_postprocessor',
        'tokenizers',
        'argostranslate',
        'minisbd',
        'sentencepiece',
        'sacremoses',
        'deep_translator',
        'requests',
        'src.m5_mt',
        'src.m5_mt.base_mt_engine',
        'src.m5_mt.cache',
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
        'src.m9_summary',
        'src.m9_summary.gemini_summarizer',
    ],
    excludes=[
        'PySide6',
        'PySide6_Addons',
        'PySide6_Essentials',
        'PySide6_Pdf',
        'PySide6_WebEngine',
        'shiboken6',
        'torch',
        'torchaudio',
        'torchvision',
        'matplotlib',
        'tkinter',
        'notebook',
        'pytest',
        'IPython',
        'tree_sitter',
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
    upx=False,
    console=False,
    icon='assets/icons/app_logo.png' if os.path.exists('assets/icons/app_logo.png') else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name='ai-audio-translator',
)

