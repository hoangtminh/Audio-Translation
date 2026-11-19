"""
Path Management for AI Audio Translator (Desktop / PyInstaller Packaging)
Provides dynamic path resolution supporting both Development and Frozen (sys._MEIPASS) environments.
"""

import os
import sys
from pathlib import Path
from typing import Optional


def get_base_dir() -> Path:
    """
    Trả về thư mục gốc của ứng dụng:
    - Khi đóng gói PyInstaller: trỏ vào thư mục tạm/bundle (sys._MEIPASS).
    - Khi chạy code trực tiếp: trỏ về thư mục gốc dự án (chứa main.py và assets/).
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    # File nằm tại src/core/paths.py -> lùi 3 cấp ra thư mục gốc
    return Path(__file__).resolve().parent.parent.parent


def get_asset_path(relative_path: str) -> str:
    """Lấy đường dẫn tuyệt đối tới file hoặc thư mục trong assets/."""
    full_path = get_base_dir() / "assets" / relative_path
    return str(full_path)


def get_vad_model_path() -> str:
    """Đường dẫn tới file silero_vad.onnx."""
    return get_asset_path("models/vad/silero_vad.onnx")


def get_sherpa_zipformer_dir(lang: str = "vi") -> str:
    """Đường dẫn tới thư mục mô hình Sherpa-ONNX Zipformer theo ngôn ngữ ('vi' hoặc 'en')."""
    base_dir = get_base_dir()
    folder_name = "sherpa_zipformer_en" if (lang or "").lower().startswith("en") else "sherpa_zipformer_vi"
    p = base_dir / "assets" / "models" / "asr" / folder_name
    return str(p)


def get_sherpa_zipformer_en_dir() -> str:
    """Đường dẫn tới thư mục mô hình Sherpa-ONNX Zipformer tiếng Anh."""
    return get_sherpa_zipformer_dir("en")


def get_sherpa_sensevoice_dir() -> str:
    """Đường dẫn tới thư mục mô hình Sherpa-ONNX SenseVoice đa ngôn ngữ."""
    base_dir = get_base_dir()
    p = base_dir / "assets" / "models" / "asr" / "sherpa_sensevoice"
    return str(p)


def get_funasr_model_dir() -> str:
    """Đường dẫn tới thư mục mô hình FunASR SenseVoice ONNX."""
    base_dir = get_base_dir()
    p = base_dir / "assets" / "models" / "asr" / "funasr_sensevoice"
    if not p.is_dir():
        # Fallback sang thư mục sherpa_sensevoice nếu có
        p_sv = base_dir / "assets" / "models" / "asr" / "sherpa_sensevoice"
        if p_sv.is_dir():
            return str(p_sv)
    return str(p)


def get_asr_model_dir(model_size: str = "base") -> str:
    """
    Đường dẫn tới thư mục mô hình Faster-Whisper offline.
    Tìm kiếm theo thứ tự ưu tiên:
    1. assets/models/asr/whisper-{model_size}-int8
    2. assets/models/asr/{model_size}
    3. models/{model_size} (thư mục legacy)
    """
    base_dir = get_base_dir()
    p1 = base_dir / "assets" / "models" / "asr" / f"whisper-{model_size}-int8"
    if p1.is_dir() and (p1 / "model.bin").is_file():
        return str(p1)

    p2 = base_dir / "assets" / "models" / "asr" / model_size
    if p2.is_dir() and (p2 / "model.bin").is_file():
        return str(p2)

    p3 = base_dir / "models" / model_size
    if p3.is_dir() and (p3 / "model.bin").is_file():
        return str(p3)

    return str(p1)


def get_user_config_dir() -> Path:
    """
    Thư mục cấu hình người dùng chuẩn theo hệ điều hành thông qua QStandardPaths:
    - Linux: ~/.config/AIAudioTranslator/
    - Windows: C:/Users/<User>/AppData/Roaming/AIAudioTranslator/
    - macOS: ~/Library/Application Support/AIAudioTranslator/
    """
    app_name = "AIAudioTranslator"
    try:
        from PySide6.QtCore import QStandardPaths, QCoreApplication
        if not QCoreApplication.applicationName():
            QCoreApplication.setApplicationName(app_name)
        loc = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
        if loc:
            p = Path(loc)
            if p.name != app_name:
                p = p / app_name
            p.mkdir(parents=True, exist_ok=True)
            return p
    except Exception:
        pass

    try:
        from PyQt6.QtCore import QStandardPaths, QCoreApplication
        if not QCoreApplication.applicationName():
            QCoreApplication.setApplicationName(app_name)
        loc = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        if loc:
            p = Path(loc)
            if p.name != app_name:
                p = p / app_name
            p.mkdir(parents=True, exist_ok=True)
            return p
    except Exception:
        pass

    # Fallback cho môi trường không có GUI hoặc platform đặc thù
    if sys.platform == "win32":
        appdata = os.getenv("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        p = base / app_name
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / app_name
    else:
        p = Path.home() / ".config" / app_name

    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        p = Path("/tmp") / app_name
        p.mkdir(parents=True, exist_ok=True)
    return p


def get_user_config_path() -> Path:
    """
    Đường dẫn tệp cấu hình người dùng (settings.json).
    Tự động di chuyển từ config.json cũ nếu có để giữ nguyên thiết lập.
    """
    config_dir = get_user_config_dir()
    settings_file = config_dir / "settings.json"

    # Di chuyển tương thích nếu tệp legacy config.json tồn tại
    if not settings_file.is_file():
        legacy_candidates = [
            config_dir / "config.json",
            Path.home() / ".config" / "ai_audio_translator" / "config.json"
        ]
        for leg in legacy_candidates:
            if leg.is_file():
                try:
                    import shutil
                    shutil.copy2(leg, settings_file)
                    break
                except Exception:
                    pass

    return settings_file


def get_user_cache_dir() -> Path:
    """Thư mục lưu cache mô hình tải thêm của người dùng."""
    try:
        cache_dir = Path.home() / ".cache" / "ai_audio_translator" / "models"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir
    except OSError:
        fallback_dir = Path("/tmp/ai_audio_translator/models")
        fallback_dir.mkdir(parents=True, exist_ok=True)
        return fallback_dir


def get_translation_model_dir() -> Path:
    """
    Thư mục lưu trữ mô hình dịch thuật ngoại tuyến (.argosmodel).
    Ưu tiên 1: Thư mục assets nội bộ của ứng dụng (assets/models/translation/argos)
    Ưu tiên 2: Thư mục dữ liệu chuẩn người dùng (~/.local/share/ai-audio-translator/models/translation)
    """
    base_dir = get_base_dir()
    asset_argos_dir = base_dir / "assets" / "models" / "translation" / "argos"
    if asset_argos_dir.is_dir():
        return asset_argos_dir

    try:
        user_dir = Path.home() / ".local" / "share" / "ai-audio-translator" / "models" / "translation"
        user_dir.mkdir(parents=True, exist_ok=True)
        return user_dir
    except OSError:
        fallback_dir = Path("/tmp/ai_audio_translator/models/translation")
        fallback_dir.mkdir(parents=True, exist_ok=True)
        return fallback_dir


def get_mt_models_dir() -> Path:
    """
    Thư mục lưu trữ các model dịch cục bộ CTranslate2 (MarianMT / OPUS-MT, NLLB-200).
    Ưu tiên 1: assets/models/mt trong bundle ứng dụng (nếu có sẵn).
    Ưu tiên 2: ~/.local/share/AIAudioTranslator/models/mt
    """
    base_dir = get_base_dir()
    bundled = base_dir / "assets" / "models" / "mt"
    if bundled.is_dir():
        return bundled

    try:
        user_dir = Path.home() / ".local" / "share" / "AIAudioTranslator" / "models" / "mt"
        user_dir.mkdir(parents=True, exist_ok=True)
        return user_dir
    except OSError:
        fallback_dir = Path("/tmp/ai_audio_translator/models/mt")
        fallback_dir.mkdir(parents=True, exist_ok=True)
        return fallback_dir


def get_nllb_model_dir() -> Path:
    """Đường dẫn tới thư mục mô hình NLLB-200 CTranslate2 INT8."""
    base_dir = get_base_dir()
    candidates = [
        base_dir / "assets" / "models" / "mt" / "nllb-200-distilled-600M-int8",
        base_dir / "assets" / "models" / "mt" / "nllb-200-distilled-600M-ct2-int8",
        base_dir / "assets" / "models" / "nllb-200-ct2-int8",
        Path.home() / ".local" / "share" / "AIAudioTranslator" / "models" / "mt" / "nllb-200-distilled-600M-int8",
        Path.home() / ".local" / "share" / "AIAudioTranslator" / "models" / "mt" / "nllb-200-distilled-600M-ct2-int8",
        Path.home() / ".cache" / "ai_audio_translator" / "models" / "nllb-200-ct2-int8",
    ]
    for path in candidates:
        if path.is_dir() and (path / "model.bin").is_file():
            return path

    return candidates[0]


def get_m2m100_model_dir() -> Path:
    """Đường dẫn tới thư mục mô hình M2M-100 418M CTranslate2."""
    base_dir = get_base_dir()
    candidates = [
        base_dir / "assets" / "models" / "mt" / "m2m100_418m",
        Path.home() / ".local" / "share" / "AIAudioTranslator" / "models" / "mt" / "m2m100_418m",
        Path.home() / ".cache" / "ai_audio_translator" / "models" / "m2m100_418m",
    ]
    for path in candidates:
        if path.is_dir() and (path / "model.bin").is_file():
            return path

    return candidates[0]


def get_translation_cache_db() -> Path:
    """Đường dẫn tới cơ sở dữ liệu SQLite lưu cache bản dịch (Translation Cache đa tầng)."""
    base_dir = get_base_dir()
    data_dir = base_dir / "data"
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir / "translation_cache.db"
    except OSError:
        user_dir = Path.home() / ".local" / "share" / "ai-audio-translator" / "data"
        user_dir.mkdir(parents=True, exist_ok=True)
        return user_dir / "translation_cache.db"


def get_tts_catalog_path() -> Path:
    """Đường dẫn tới file danh mục giọng đọc TTS (tts_catalog.json)."""
    base_dir = get_base_dir()
    return base_dir / "assets" / "tts_catalog.json"


def get_tts_models_dir() -> Path:
    """
    Thư mục lưu trữ mô hình giọng đọc TTS (.onnx, .bin).
    Ưu tiên 1: assets/models/tts trong bundle ứng dụng.
    Ưu tiên 2: ~/.cache/ai_audio_translator/models/tts (chuẩn cache người dùng).
    """
    base_dir = get_base_dir()
    bundle_dir = base_dir / "assets" / "models" / "tts"

    if getattr(sys, "frozen", False):
        user_cache_tts = Path.home() / ".cache" / "ai_audio_translator" / "models" / "tts"
        try:
            user_cache_tts.mkdir(parents=True, exist_ok=True)
            return user_cache_tts
        except OSError:
            pass

    try:
        bundle_dir.mkdir(parents=True, exist_ok=True)
        return bundle_dir
    except OSError:
        user_cache_tts = Path.home() / ".cache" / "ai_audio_translator" / "models" / "tts"
        user_cache_tts.mkdir(parents=True, exist_ok=True)
        return user_cache_tts


def get_google_credentials_path() -> Optional[Path]:
    """
    Không đọc credentials từ biến môi trường hay file cấu hình trong thư mục app/.
    Google Service Account JSON được quản lý an toàn qua SecretManager (OS Keyring).
    """
    return None




