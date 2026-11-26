"""
Path Management for AI Audio Translator (Desktop / PyInstaller Packaging)
Provides dynamic path resolution supporting both Development and Frozen (sys._MEIPASS) environments.
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_USER_MODELS_ROOT_CACHE: Dict[Tuple[str, str], Path] = {}
_USER_CONFIG_DIR_CACHE: Dict[Tuple[str, str, str], Path] = {}
_USER_CACHE_DIR_CACHE: Dict[str, Path] = {}
_QT_BINDING_CACHE: Optional[str] = None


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


def is_frozen_app() -> bool:
    """Kiểm tra ứng dụng có đang chạy ở chế độ đóng gói PyInstaller hay không."""
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def get_user_models_root() -> Path:
    """
    Thư mục lưu trữ mô hình AI ghi được của người dùng theo chuẩn hệ điều hành:
    - Linux: ~/.local/share/AIAudioTranslator/models
    - Windows: %LOCALAPPDATA%/AIAudioTranslator/models (hoặc AppData/Roaming)
    - macOS: ~/Library/Application Support/AIAudioTranslator/models
    """
    app_name = "AIAudioTranslator"
    if sys.platform == "win32":
        env_key = os.getenv("LOCALAPPDATA") or os.getenv("APPDATA") or str(Path.home())
    elif sys.platform == "darwin":
        env_key = str(Path.home())
    else:
        env_key = f"{os.getenv('XDG_DATA_HOME', '')}|{Path.home()}"

    cache_key = (sys.platform, env_key)
    cached = _USER_MODELS_ROOT_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if sys.platform == "win32":
        base = Path(os.getenv("LOCALAPPDATA") or os.getenv("APPDATA") or (Path.home() / "AppData" / "Local"))
        root = base / app_name / "models"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support" / app_name / "models"
    else:
        xdg_data = os.getenv("XDG_DATA_HOME")
        base = Path(xdg_data) if xdg_data else (Path.home() / ".local" / "share")
        root = base / app_name / "models"

    try:
        root.mkdir(parents=True, exist_ok=True)
        _USER_MODELS_ROOT_CACHE[cache_key] = root
        return root
    except OSError:
        fallback = Path("/tmp/ai_audio_translator/models")
        fallback.mkdir(parents=True, exist_ok=True)
        _USER_MODELS_ROOT_CACHE[cache_key] = fallback
        return fallback


def _is_dir_writable(path: Path) -> bool:
    """Kiểm tra thư mục (hoặc thư mục cha gần nhất) có quyền ghi hay không."""
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    return probe.exists() and os.access(probe, os.W_OK)


def get_writable_model_dir(category: str, subpath: str = "") -> Path:
    """
    Trả về thư mục ghi được để tải/cài đặt model theo nhóm (vad, asr, mt, translation, tts).
    - Khi chạy từ mã nguồn (dev): ưu tiên assets/models/<category>/<subpath> nếu ghi được.
    - Khi chạy bản đóng gói (frozen) hoặc thư mục app read-only: dùng get_user_models_root().
    """
    rel = Path(category) / subpath if subpath else Path(category)
    if not is_frozen_app():
        dev_dir = get_base_dir() / "assets" / "models" / rel
        if _is_dir_writable(dev_dir):
            try:
                dev_dir.mkdir(parents=True, exist_ok=True)
                return dev_dir
            except OSError:
                pass

    user_dir = get_user_models_root() / rel
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir


def get_candidate_model_dirs(category: str, subpath: str = "") -> List[Path]:
    """
    Trả về danh sách các thư mục ứng viên theo thứ tự ưu tiên:
    [user_writable_dir, bundled_assets_dir] (loại bỏ trùng lặp).
    """
    rel = Path(category) / subpath if subpath else Path(category)
    candidates: List[Path] = [
        get_user_models_root() / rel,
        get_base_dir() / "assets" / "models" / rel,
    ]
    unique: List[Path] = []
    for p in candidates:
        if p not in unique:
            unique.append(p)
    return unique


def get_asset_path(relative_path: str) -> str:
    """Lấy đường dẫn tuyệt đối tới file hoặc thư mục trong assets/."""
    full_path = get_base_dir() / "assets" / relative_path
    return str(full_path)


def get_vad_model_path() -> str:
    """Đường dẫn tới file silero_vad.onnx (ưu tiên file hợp lệ trong user dir hoặc bundle)."""
    for cand_dir in get_candidate_model_dirs("vad"):
        cand = cand_dir / "silero_vad.onnx"
        if cand.is_file() and cand.stat().st_size > 100_000:
            return str(cand)
    return get_asset_path("models/vad/silero_vad.onnx")


def get_sherpa_zipformer_dir(lang: str = "vi") -> str:
    """Đường dẫn tới thư mục mô hình Sherpa-ONNX Zipformer theo ngôn ngữ ('vi' hoặc 'en')."""
    folder_name = "sherpa_zipformer_en" if (lang or "").lower().startswith("en") else "sherpa_zipformer_vi"
    for cand in get_candidate_model_dirs("asr", folder_name):
        if cand.is_dir() and (cand / "tokens.txt").is_file():
            return str(cand)
    return str(get_base_dir() / "assets" / "models" / "asr" / folder_name)


def get_sherpa_zipformer_en_dir() -> str:
    """Đường dẫn tới thư mục mô hình Sherpa-ONNX Zipformer tiếng Anh."""
    return get_sherpa_zipformer_dir("en")


def get_sherpa_sensevoice_dir() -> str:
    """Đường dẫn tới thư mục mô hình Sherpa-ONNX SenseVoice đa ngôn ngữ."""
    for cand in get_candidate_model_dirs("asr", "sherpa_sensevoice"):
        if cand.is_dir() and (cand / "tokens.txt").is_file():
            return str(cand)
    return str(get_base_dir() / "assets" / "models" / "asr" / "sherpa_sensevoice")


def get_funasr_model_dir() -> str:
    """Đường dẫn tới thư mục mô hình FunASR SenseVoice ONNX."""
    for cand in get_candidate_model_dirs("asr", "funasr_sensevoice"):
        if cand.is_dir() and any(cand.glob("*.onnx")):
            return str(cand)
    # Fallback sang thư mục sherpa_sensevoice nếu có
    sv = Path(get_sherpa_sensevoice_dir())
    if sv.is_dir():
        return str(sv)
    return str(get_base_dir() / "assets" / "models" / "asr" / "funasr_sensevoice")


def get_asr_model_dir(model_size: str = "base") -> str:
    """
    Đường dẫn tới thư mục mô hình Faster-Whisper offline.
    Tìm kiếm cả user dir, assets/models/asr/ và cache legacy.
    """
    base_dir = get_base_dir()
    candidates = [
        get_user_models_root() / "asr" / f"whisper-{model_size}-int8",
        base_dir / "assets" / "models" / "asr" / f"whisper-{model_size}-int8",
        base_dir / "assets" / "models" / "asr" / model_size,
        get_user_cache_dir() / f"whisper-{model_size}-int8",
        base_dir / "models" / model_size,
    ]
    for path in candidates:
        if path.is_dir() and (path / "model.bin").is_file():
            return str(path)

    return str(candidates[1])


def get_user_config_dir() -> Path:
    """
    Thư mục cấu hình người dùng chuẩn theo hệ điều hành thông qua QStandardPaths:
    - Linux: ~/.config/AIAudioTranslator/
    - Windows: C:/Users/<User>/AppData/Roaming/AIAudioTranslator/
    - macOS: ~/Library/Application Support/AIAudioTranslator/
    """
    global _QT_BINDING_CACHE
    app_name = "AIAudioTranslator"
    cache_key = (sys.platform, str(Path.home()), os.getenv("XDG_CONFIG_HOME", ""))
    cached = _USER_CONFIG_DIR_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if _QT_BINDING_CACHE in (None, "pyside6"):
        try:
            from PySide6.QtCore import QStandardPaths, QCoreApplication
            _QT_BINDING_CACHE = "pyside6"
            if not QCoreApplication.applicationName():
                QCoreApplication.setApplicationName(app_name)
            loc = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
            if loc:
                p = Path(loc)
                if p.name != app_name:
                    p = p / app_name
                p.mkdir(parents=True, exist_ok=True)
                _USER_CONFIG_DIR_CACHE[cache_key] = p
                return p
        except Exception:
            _QT_BINDING_CACHE = "pyqt6"

    if _QT_BINDING_CACHE in (None, "pyqt6"):
        try:
            from PyQt6.QtCore import QStandardPaths, QCoreApplication
            _QT_BINDING_CACHE = "pyqt6"
            if not QCoreApplication.applicationName():
                QCoreApplication.setApplicationName(app_name)
            loc = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
            if loc:
                p = Path(loc)
                if p.name != app_name:
                    p = p / app_name
                p.mkdir(parents=True, exist_ok=True)
                _USER_CONFIG_DIR_CACHE[cache_key] = p
                return p
        except Exception:
            _QT_BINDING_CACHE = "none"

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
    _USER_CONFIG_DIR_CACHE[cache_key] = p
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
    home_key = str(Path.home())
    cached = _USER_CACHE_DIR_CACHE.get(home_key)
    if cached is not None:
        return cached
    try:
        cache_dir = Path.home() / ".cache" / "ai_audio_translator" / "models"
        cache_dir.mkdir(parents=True, exist_ok=True)
        _USER_CACHE_DIR_CACHE[home_key] = cache_dir
        return cache_dir
    except OSError:
        fallback_dir = Path("/tmp/ai_audio_translator/models")
        fallback_dir.mkdir(parents=True, exist_ok=True)
        _USER_CACHE_DIR_CACHE[home_key] = fallback_dir
        return fallback_dir


def get_translation_model_dir() -> Path:
    """
    Thư mục lưu trữ mô hình dịch thuật ngoại tuyến Argos (.argosmodel / packages).
    - Khi chạy dev: ưu tiên assets/models/translation/argos nếu ghi được.
    - Khi đóng gói frozen hoặc read-only: dùng get_user_models_root()/translation/argos.
    """
    if not is_frozen_app():
        asset_argos_dir = get_base_dir() / "assets" / "models" / "translation" / "argos"
        if asset_argos_dir.is_dir() and _is_dir_writable(asset_argos_dir):
            return asset_argos_dir

    return get_writable_model_dir("translation", "argos")


def get_translation_search_dirs() -> List[Path]:
    """Danh sách thư mục tìm kiếm gói dịch Argos (user writable + bundled)."""
    candidates = [
        get_user_models_root() / "translation" / "argos",
        get_base_dir() / "assets" / "models" / "translation" / "argos",
        Path.home() / ".local" / "share" / "ai-audio-translator" / "models" / "translation",
    ]
    unique: List[Path] = []
    for p in candidates:
        if p not in unique:
            unique.append(p)
    return unique


def get_mt_models_dir() -> Path:
    """
    Thư mục lưu trữ các model dịch cục bộ CTranslate2 (MarianMT / OPUS-MT, NLLB-200).
    """
    if not is_frozen_app():
        bundled = get_base_dir() / "assets" / "models" / "mt"
        if bundled.is_dir() and _is_dir_writable(bundled):
            return bundled

    return get_writable_model_dir("mt")


def get_nllb_model_dir() -> Path:
    """Đường dẫn tới thư mục mô hình NLLB-200 CTranslate2 INT8."""
    base_dir = get_base_dir()
    candidates = [
        get_user_models_root() / "mt" / "nllb-200-distilled-600M-int8",
        get_user_models_root() / "mt" / "nllb-200-distilled-600M-ct2-int8",
        base_dir / "assets" / "models" / "mt" / "nllb-200-distilled-600M-int8",
        base_dir / "assets" / "models" / "mt" / "nllb-200-distilled-600M-ct2-int8",
        base_dir / "assets" / "models" / "nllb-200-ct2-int8",
        Path.home() / ".cache" / "ai_audio_translator" / "models" / "nllb-200-ct2-int8",
    ]
    for path in candidates:
        if path.is_dir() and (path / "model.bin").is_file():
            return path

    return get_writable_model_dir("mt", "nllb-200-distilled-600M-int8")


def get_m2m100_model_dir() -> Path:
    """Đường dẫn tới thư mục mô hình M2M-100 418M CTranslate2."""
    base_dir = get_base_dir()
    candidates = [
        get_user_models_root() / "mt" / "m2m100_418m",
        base_dir / "assets" / "models" / "mt" / "m2m100_418m",
        Path.home() / ".cache" / "ai_audio_translator" / "models" / "m2m100_418m",
    ]
    for path in candidates:
        if path.is_dir() and (path / "model.bin").is_file():
            return path

    return get_writable_model_dir("mt", "m2m100_418m")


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


def get_tts_models_dirs() -> List[Path]:
    """Danh sách các thư mục tìm kiếm mô hình TTS (user writable + bundled + legacy cache)."""
    candidates = [
        get_user_models_root() / "tts",
        Path.home() / ".cache" / "ai_audio_translator" / "models" / "tts",
        get_base_dir() / "assets" / "models" / "tts",
    ]
    unique: List[Path] = []
    for p in candidates:
        if p not in unique:
            unique.append(p)
    return unique


def get_tts_models_dir() -> Path:
    """
    Thư mục lưu trữ ghi được cho mô hình giọng đọc TTS (.onnx, .bin).
    - Khi dev: ưu tiên assets/models/tts nếu ghi được.
    - Khi frozen hoặc read-only: dùng get_user_models_root()/tts.
    """
    if not is_frozen_app():
        bundle_dir = get_base_dir() / "assets" / "models" / "tts"
        if _is_dir_writable(bundle_dir):
            try:
                bundle_dir.mkdir(parents=True, exist_ok=True)
                return bundle_dir
            except OSError:
                pass

    return get_writable_model_dir("tts")


def get_punctuation_models_dir() -> Path:
    """Thư mục ghi được cho mô hình khôi phục dấu câu & viết hoa/thường đa ngữ."""
    if not is_frozen_app():
        bundle_dir = get_base_dir() / "assets" / "models" / "punctuation"
        if _is_dir_writable(bundle_dir):
            try:
                bundle_dir.mkdir(parents=True, exist_ok=True)
                return bundle_dir
            except OSError:
                pass
    return get_writable_model_dir("punctuation")


def get_punctuation_model_path(subpath: str = "multilingual_truecase_small") -> str:
    """Tìm thư mục mô hình khôi phục dấu câu & viết hoa theo user writable hoặc bundle."""
    for cand in get_candidate_model_dirs("punctuation", subpath):
        if cand.is_dir() and any(cand.rglob("*.onnx")):
            return str(cand)
    return str(get_writable_model_dir("punctuation", subpath))


def get_google_credentials_path() -> Optional[Path]:
    """
    Không đọc credentials từ biến môi trường hay file cấu hình trong thư mục app/.
    Google Service Account JSON được quản lý an toàn qua SecretManager (OS Keyring).
    """
    return None




