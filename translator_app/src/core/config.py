"""
Configuration settings for AI Audio Translator (M1 - M8 Architecture)
SOICT / HUST - Edge-Cloud Multimedia & AI Project

Cơ chế quản lý cấu hình đạt chuẩn xuất bản ứng dụng Desktop:
1. Zero-Config: Khởi chạy ngoại tuyến không phụ thuộc file .env.
2. Tách bạch User Settings (lưu trong settings.json qua QStandardPaths)
   và Secret Keys (lưu trong OS Keyring / .secrets.json qua SecretManager).
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from src.core.paths import get_user_config_path, get_user_cache_dir
from src.core.secret_manager import SecretManager

logger = logging.getLogger("AppConfig")


class DefaultEndpoints:
    """Các URL tĩnh công khai chuẩn hóa theo nhà cung cấp dịch vụ."""
    DEEPL_FREE: str = "https://api-free.deepl.com/v2"
    GEMINI_API_BASE: str = "https://generativelanguage.googleapis.com/v1beta"


@dataclass
class AudioConfig:
    sample_rate: int = 16000          # Tần số lấy mẫu đầu vào cho ASR (Hz)
    output_sample_rate: int = 48000   # Tần số mẫu cho PipeWire / playback (Hz)
    channels: int = 1                 # Kênh thu âm (mono)
    frame_duration_ms: int = 30       # Thời lượng mỗi frame PCM (ms)
    high_pass_filter: int = 80        # Hz - Cắt tần số thấp < 80Hz để lọc ồn và VAD nhạy hơn
    lock_mic_on_playback: bool = False # Không khóa mic khi phát âm thanh để thu liên tục (Full-duplex)
    
    @property
    def chunk_size(self) -> int:
        return int(self.sample_rate * (self.frame_duration_ms / 1000.0))


@dataclass
class VADConfig:
    silence_threshold: float = 0.04    # Ngưỡng năng lượng RMS
    silence_frames_limit: int = 17     # Ngưỡng dự phòng khi tắt dynamic_hangover (~510ms)
    min_speech_frames: int = 8         # Tối thiểu ~240ms để lọc bỏ tiếng quạt/thở
    max_segment_seconds: float = 9.0   # Ngưỡng trần (8-10s) kích hoạt Soft-split
    min_chunk_duration: float = 1.0    # Ngưỡng thời lượng tối thiểu khi dùng chế độ tĩnh
    micropause_frames_limit: int = 10  # Ngưỡng ngắt vi mô khi dùng chế độ tĩnh
    pre_speech_frames: int = 10        # Số frame đệm trước (~300ms) chống nuốt 1-2 từ đầu câu
    dynamic_hangover: bool = True      # Co giãn ngưỡng chờ im lặng động theo thời lượng câu
    hangover_early_ms: int = 700       # Đầu câu (0 - 3s): 650 - 750ms
    hangover_mid_ms: int = 400         # Giữa câu (3 - 6s): 350 - 450ms
    hangover_ceil_ms: int = 180        # Chạm trần (6 - 8s): 150 - 200ms
    soft_split_window_sec: float = 2.0 # Cửa sổ quét cực tiểu RMS trong 1.5 - 2.4s cuối


@dataclass
class ASRConfig:
    engine: str = "auto"              # "auto" | "sherpa_zipformer" | "sherpa_sensevoice" | "faster_whisper" | "funasr_onnx"
    model_size: str = "base"          # Mô hình faster-whisper (tiny / base / small)
    device: str = "cpu"
    compute_type: str = "int8"
    beam_size: int = 1
    num_threads: int = 2
    postprocess_mode: str = "auto"    # "auto" | "always" | "off" (khôi phục dấu câu & hoa/thường đa ngữ)
    restore_punctuation: bool = True
    restore_casing: bool = True
    download_root: Optional[str] = None  # Thư mục lưu cache model (~/.cache/...)
    hf_token: Optional[str] = None       # Hugging Face Access Token

    def __post_init__(self):
        if self.download_root is None:
            self.download_root = str(get_user_cache_dir())
        if not self.hf_token:
            self.hf_token = SecretManager.get_secret("hf_token")


@dataclass
class MTConfig:
    engine: str = "argos"             # Mặc định "argos" | "auto" | "marian_ct2" | "bergamot" | "nllb" | "m2m100" | "deepl" | "google_api"
    deepl_key: str = ""               # DeepL Free API Key (lưu trong OS Keyring)
    nllb_model_dir: Optional[str] = None
    offline_model_dir: Optional[str] = None
    enable_cache: bool = True

    def __post_init__(self):
        # Nạp khóa an toàn từ SecretManager (OS Keyring) nếu chưa gán thủ công
        if not self.deepl_key:
            self.deepl_key = SecretManager.get_secret("deepl_api_key")


# -------------------------------------------------------------------------
# Danh mục ngôn ngữ đầy đủ theo các nhóm module (Whisper, Argos, NLLB, M2M, DeepL, TTS)
# -------------------------------------------------------------------------
DEEPL_ALL_LANGUAGES: List[str] = [
    # 9 ngôn ngữ tiêu chuẩn của hệ thống
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    # 92 ngôn ngữ quốc tế mở rộng
    "af", "an", "ar", "as", "ay", "az", "ba", "be", "bg", "bn", "br", "bs",
    "ca", "cs", "cy", "da", "el", "eo", "et", "eu", "fa", "fi", "ga", "gl",
    "gn", "gu", "ha", "he", "hi", "hr", "ht", "hu", "hy", "id", "ig", "is",
    "it", "jv", "ka", "kk", "ky", "la", "lb", "ln", "lt", "lv", "mg", "mi",
    "mk", "ml", "mn", "mr", "ms", "mt", "my", "nb", "ne", "nl", "oc", "om",
    "pa", "pl", "ps", "pt", "qu", "ro", "sa", "sk", "sl", "sq", "sr", "st",
    "su", "sv", "sw", "ta", "te", "tg", "th", "tk", "tl", "tn", "tr", "ts",
    "tt", "uk", "ur", "uz", "wo", "xh", "yi", "zu"
]

EXTRA_MODULE_LANGUAGE_NAMES: Dict[str, str] = {
    "am": "አማርኛ (Amharic)",
    "ast": "Asturianu (Asturian)",
    "bo": "བོད་སྐད་ (Tibetan)",
    "ceb": "Cebuano",
    "ff": "Fulfulde (Fula)",
    "fo": "Føroyskt (Faroese)",
    "fy": "Frysk (Western Frisian)",
    "gd": "Gàidhlig (Scottish Gaelic)",
    "haw": "ʻŌlelo Hawaiʻi (Hawaiian)",
    "ilo": "Ilokano",
    "km": "ភាសាខ្មែរ (Khmer)",
    "kn": "ಕನ್ನಡ (Kannada)",
    "lg": "Luganda (Ganda)",
    "lo": "ພາສາລາວ (Lao)",
    "nn": "Norsk (nynorsk)",
    "no": "Norsk (Norwegian)",
    "ns": "Sesotho sa Leboa (Northern Sotho)",
    "or": "ଓଡ଼ିଆ (Odia)",
    "pb": "Português (Brasil)",
    "sd": "سنڌي (Sindhi)",
    "si": "සිංහල (Sinhala)",
    "sn": "chiShona (Shona)",
    "so": "Soomaali (Somali)",
    "ss": "siSwati (Swati)",
    "yo": "Yorùbá",
    "yue": "粵語 (Cantonese)",
    "zt": "中文繁體 (Traditional Chinese)",
}

# Danh sách ngôn ngữ thực tế theo từng engine/thư viện
FASTER_WHISPER_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    "af", "am", "ar", "as", "az", "ba", "be", "bg", "bn", "bo", "br", "bs",
    "ca", "cs", "cy", "da", "el", "et", "eu", "fa", "fi", "fo", "gl", "gu",
    "ha", "haw", "he", "hi", "hr", "ht", "hu", "hy", "id", "is", "it", "jv",
    "ka", "kk", "km", "kn", "la", "lb", "ln", "lo", "lt", "lv", "mg", "mi",
    "mk", "ml", "mn", "mr", "ms", "mt", "my", "ne", "nl", "nn", "no", "oc",
    "pa", "pl", "ps", "pt", "ro", "sa", "sd", "si", "sk", "sl", "sn", "so",
    "sq", "sr", "su", "sv", "sw", "ta", "te", "tg", "th", "tk", "tl", "tr",
    "tt", "uk", "ur", "uz", "yi", "yo", "yue",
]

ARGOS_SUPPORTED_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    "ar", "az", "bg", "bn", "ca", "cs", "da", "el", "eo", "et", "eu", "fa",
    "fi", "ga", "gl", "he", "hi", "hu", "id", "it", "ky", "lt", "lv", "ms",
    "nb", "nl", "pb", "pl", "pt", "ro", "sk", "sl", "sq", "sv", "sw", "th",
    "tl", "tr", "uk", "ur", "zt",
]

NLLB_SUPPORTED_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    "af", "am", "ar", "as", "ay", "az", "ba", "be", "bg", "bn", "bo", "bs",
    "ca", "ceb", "cs", "cy", "da", "el", "eo", "et", "eu", "fa", "fi", "fo",
    "ga", "gd", "gl", "gn", "gu", "ha", "he", "hi", "hr", "ht", "hu", "hy",
    "id", "ig", "is", "it", "jv", "ka", "kk", "km", "kn", "ky", "lb", "ln",
    "lo", "lt", "lv", "mg", "mi", "mk", "ml", "mn", "mr", "ms", "mt", "my",
    "nb", "ne", "nl", "nn", "no", "oc", "om", "pa", "pb", "pl", "ps", "pt",
    "qu", "ro", "sa", "sd", "si", "sk", "sl", "sn", "so", "sq", "sr", "st",
    "su", "sv", "sw", "ta", "te", "tg", "th", "tk", "tl", "tn", "tr", "ts",
    "tt", "uk", "ur", "uz", "wo", "xh", "yi", "yo", "yue", "zt", "zu",
]

M2M100_SUPPORTED_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    "af", "am", "ar", "ast", "az", "ba", "be", "bg", "bn", "br", "bs", "ca", "ceb",
    "cs", "cy", "da", "el", "et", "fa", "ff", "fi", "fy", "ga", "gd", "gl", "gu",
    "ha", "he", "hi", "hr", "ht", "hu", "hy", "id", "ig", "ilo", "is", "it", "jv",
    "ka", "kk", "km", "kn", "lb", "lg", "ln", "lo", "lt", "lv", "mg", "mk", "ml",
    "mn", "mr", "ms", "my", "nb", "ne", "nl", "no", "ns", "oc", "or", "pa", "pb",
    "pl", "ps", "pt", "ro", "sd", "si", "sk", "sl", "so", "sq", "sr", "ss", "su",
    "sv", "sw", "ta", "th", "tl", "tn", "tr", "uk", "ur", "uz", "wo", "xh", "yi",
    "yo", "zt", "zu",
]

BERGAMOT_SUPPORTED_LANGUAGES: List[str] = [
    "en", "fr", "de", "es", "ru", "bg", "ca", "cs", "da", "el", "et", "eu",
    "fa", "fi", "gl", "he", "hi", "hr", "hu", "id", "is", "it", "ja", "ko",
    "lt", "lv", "nb", "nl", "pl", "pt", "ro", "sk", "sl", "sq", "sr", "sv",
    "tr", "uk", "vi", "zh",
]

KOKORO_SUPPORTED_LANGUAGES: List[str] = ["en", "ja", "zh", "fr", "es", "it", "pt", "hi"]

EDGE_TTS_SUPPORTED_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "zt", "yue", "ko", "fr", "de", "es", "ru",
    "af", "am", "ar", "az", "bg", "bn", "bs", "ca", "cs", "cy", "da", "el",
    "et", "fa", "fi", "ga", "gl", "gu", "he", "hi", "hr", "hu", "id", "is",
    "it", "jv", "ka", "kk", "km", "kn", "lo", "lt", "lv", "mk", "ml", "mn",
    "mr", "ms", "mt", "my", "nb", "no", "ne", "nl", "pb", "pl", "ps", "pt",
    "ro", "si", "sk", "sl", "so", "sq", "sr", "su", "sv", "sw", "ta", "te",
    "th", "tl", "tr", "uk", "ur", "uz", "zu",
]

GOOGLE_TTS_SUPPORTED_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "zt", "yue", "ko", "fr", "de", "es", "ru",
    "af", "ar", "bg", "bn", "ca", "cs", "da", "el", "et", "eu", "fi", "gl",
    "gu", "he", "hi", "hr", "hu", "id", "is", "it", "kn", "lt", "lv", "ml",
    "mr", "ms", "nb", "nl", "pa", "pb", "pl", "pt", "ro", "sk", "sr", "sv",
    "ta", "te", "th", "tl", "tr", "uk", "ur",
]

ELEVENLABS_SUPPORTED_LANGUAGES: List[str] = [
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    "ar", "bg", "cs", "da", "el", "fi", "hi", "hr", "hu", "id", "it",
    "ms", "nb", "nl", "pl", "pt", "ro", "sk", "sv", "ta", "tl", "tr", "uk",
]

ALL_SUPPORTED_LANGUAGE_CODES: List[str] = list(
    dict.fromkeys(
        list(DEEPL_ALL_LANGUAGES) + list(EXTRA_MODULE_LANGUAGE_NAMES.keys())
    )
)

DEEPL_LANGUAGE_NAMES: Dict[str, str] = {
    "vi": "Tiếng Việt", "en": "English", "ja": "日本語 (Japanese)",
    "zh": "中文 (Chinese)", "ko": "한국어 (Korean)", "fr": "Français (French)",
    "de": "Deutsch (German)", "es": "Español (Spanish)", "ru": "Русский (Russian)",
    "af": "Afrikaans", "an": "Aragonese", "ar": "العربية (Arabic)",
    "as": "Assamese", "ay": "Aymara", "az": "Azerbaijani",
    "ba": "Bashkir", "be": "Belarusian", "bg": "Bulgarian",
    "bn": "বাংলা (Bengali)", "br": "Breton", "bs": "Bosnian",
    "ca": "Catalan", "cs": "Čeština (Czech)", "cy": "Welsh",
    "da": "Dansk (Danish)", "el": "Ελληνικά (Greek)", "eo": "Esperanto",
    "et": "Eesti (Estonian)", "eu": "Euskara (Basque)", "fa": "فارسی (Persian)",
    "fi": "Suomi (Finnish)", "ga": "Gaeilge (Irish)", "gl": "Galego (Galician)",
    "gn": "Guarani", "gu": "Gujarati", "ha": "Hausa",
    "he": "עברית (Hebrew)", "hi": "हिन्दी (Hindi)", "hr": "Hrvatski (Croatian)",
    "ht": "Haitian Creole", "hu": "Magyar (Hungarian)", "hy": "Հայերեն (Armenian)",
    "id": "Bahasa Indonesia", "ig": "Igbo", "is": "Íslenska (Icelandic)",
    "it": "Italiano (Italian)", "jv": "Basa Jawa (Javanese)", "ka": "ქართული (Georgian)",
    "kk": "Қазақша (Kazakh)", "ky": "Кыргызча (Kyrgyz)", "la": "Latina (Latin)",
    "lb": "Lëtzebuergesch", "ln": "Lingála (Lingala)", "lt": "Lietuvių (Lithuanian)",
    "lv": "Latviešu (Latvian)", "mg": "Malagasy", "mi": "Māori (Maori)",
    "mk": "Македонски (Macedonian)", "ml": "മലയാളം (Malayalam)", "mn": "Монгол (Mongolian)",
    "mr": "मराठी (Marathi)", "ms": "Bahasa Melayu (Malay)", "mt": "Malti (Maltese)",
    "my": "မြန်မာ (Burmese)", "nb": "Norsk (bokmål)", "ne": "नेपाली (Nepali)",
    "nl": "Nederlands (Dutch)", "oc": "Occitan", "om": "Oromo",
    "pa": "ਪੰਜਾਬੀ (Punjabi)", "pl": "Polski (Polish)", "ps": "پښتو (Pashto)",
    "pt": "Português (Portuguese)", "qu": "Quechua", "ro": "Română (Romanian)",
    "sa": "संस्कृतम् (Sanskrit)", "sk": "Slovenčina (Slovak)", "sl": "Slovenščina (Slovenian)",
    "sq": "Shqip (Albanian)", "sr": "Српски (Serbian)", "st": "Sesotho",
    "su": "Basa Sunda (Sundanese)", "sv": "Svenska (Swedish)", "sw": "Kiswahili (Swahili)",
    "ta": "தமிழ் (Tamil)", "te": "తెలుగు (Telugu)", "tg": "Тоҷикӣ (Tajik)",
    "th": "ไทย (Thai)", "tk": "Türkmençe (Turkmen)", "tl": "Tagalog / Filipino",
    "tn": "Setswana (Tswana)", "tr": "Türkçe (Turkish)", "ts": "Xitsonga (Tsonga)",
    "tt": "Татарча (Tatar)", "uk": "Українська (Ukrainian)", "ur": "اردو (Urdu)",
    "uz": "Oʻzbekcha (Uzbek)", "wo": "Wolof", "xh": "isiXhosa (Xhosa)",
    "yi": "ייִדיש (Yiddish)", "zu": "isiZulu (Zulu)",
}
ALL_LANGUAGE_NAMES = {**DEEPL_LANGUAGE_NAMES, **EXTRA_MODULE_LANGUAGE_NAMES}

EDGE_TTS_DEFAULT_VOICES: Dict[str, Dict[str, str]] = {
    "vi": {"id": "vi-VN-HoaiMyNeural", "name": "Edge-TTS - Hoài My (Nữ chuẩn)", "gender": "Female"},
    "en": {"id": "en-US-AriaNeural", "name": "Edge-TTS - Aria (US Nữ)", "gender": "Female"},
    "ja": {"id": "ja-JP-NanamiNeural", "name": "Edge-TTS - Nanami (Nữ)", "gender": "Female"},
    "zh": {"id": "zh-CN-XiaoxiaoNeural", "name": "Edge-TTS - Xiaoxiao (Nữ)", "gender": "Female"},
    "zt": {"id": "zh-TW-HsiaoChenNeural", "name": "Edge-TTS - HsiaoChen (TW Nữ)", "gender": "Female"},
    "yue": {"id": "zh-HK-HiuMaanNeural", "name": "Edge-TTS - HiuMaan (HK Nữ)", "gender": "Female"},
    "ko": {"id": "ko-KR-SunHiNeural", "name": "Edge-TTS - SunHi (Nữ)", "gender": "Female"},
    "fr": {"id": "fr-FR-DeniseNeural", "name": "Edge-TTS - Denise (Nữ)", "gender": "Female"},
    "de": {"id": "de-DE-KatjaNeural", "name": "Edge-TTS - Katja (Nữ)", "gender": "Female"},
    "es": {"id": "es-ES-ElviraNeural", "name": "Edge-TTS - Elvira (Nữ)", "gender": "Female"},
    "ru": {"id": "ru-RU-SvetlanaNeural", "name": "Edge-TTS - Svetlana (Nữ)", "gender": "Female"},
    "ar": {"id": "ar-SA-ZariyahNeural", "name": "Edge-TTS - Zariyah (Arabic)", "gender": "Female"},
    "bn": {"id": "bn-BD-NabanitaNeural", "name": "Edge-TTS - Nabanita (Bengali)", "gender": "Female"},
    "bg": {"id": "bg-BG-KalinaNeural", "name": "Edge-TTS - Kalina (Bulgarian)", "gender": "Female"},
    "ca": {"id": "ca-ES-JoanaNeural", "name": "Edge-TTS - Joana (Catalan)", "gender": "Female"},
    "cs": {"id": "cs-CZ-VlastaNeural", "name": "Edge-TTS - Vlasta (Czech)", "gender": "Female"},
    "da": {"id": "da-DK-ChristelNeural", "name": "Edge-TTS - Christel (Danish)", "gender": "Female"},
    "el": {"id": "el-GR-AthinaNeural", "name": "Edge-TTS - Athina (Greek)", "gender": "Female"},
    "fi": {"id": "fi-FI-NooraNeural", "name": "Edge-TTS - Noora (Finnish)", "gender": "Female"},
    "he": {"id": "he-IL-HilaNeural", "name": "Edge-TTS - Hila (Hebrew)", "gender": "Female"},
    "hi": {"id": "hi-IN-SwaraNeural", "name": "Edge-TTS - Swara (Hindi)", "gender": "Female"},
    "hr": {"id": "hr-HR-GabrijelaNeural", "name": "Edge-TTS - Gabrijela (Croatian)", "gender": "Female"},
    "hu": {"id": "hu-HU-NoemiNeural", "name": "Edge-TTS - Noemi (Hungarian)", "gender": "Female"},
    "id": {"id": "id-ID-GadisNeural", "name": "Edge-TTS - Gadis (Indonesian)", "gender": "Female"},
    "it": {"id": "it-IT-ElsaNeural", "name": "Edge-TTS - Elsa (Italian)", "gender": "Female"},
    "km": {"id": "km-KH-SreymomNeural", "name": "Edge-TTS - Sreymom (Khmer)", "gender": "Female"},
    "lo": {"id": "lo-LA-KeomanyNeural", "name": "Edge-TTS - Keomany (Lao)", "gender": "Female"},
    "ms": {"id": "ms-MY-YasminNeural", "name": "Edge-TTS - Yasmin (Malay)", "gender": "Female"},
    "my": {"id": "my-MM-NilarNeural", "name": "Edge-TTS - Nilar (Burmese)", "gender": "Female"},
    "nb": {"id": "nb-NO-PernilleNeural", "name": "Edge-TTS - Pernille (Norwegian)", "gender": "Female"},
    "no": {"id": "nb-NO-PernilleNeural", "name": "Edge-TTS - Pernille (Norwegian)", "gender": "Female"},
    "nl": {"id": "nl-NL-ColetteNeural", "name": "Edge-TTS - Colette (Dutch)", "gender": "Female"},
    "pb": {"id": "pt-BR-FranciscaNeural", "name": "Edge-TTS - Francisca (PT-BR)", "gender": "Female"},
    "pl": {"id": "pl-PL-ZofiaNeural", "name": "Edge-TTS - Zofia (Polish)", "gender": "Female"},
    "pt": {"id": "pt-PT-RaquelNeural", "name": "Edge-TTS - Raquel (Portuguese)", "gender": "Female"},
    "ro": {"id": "ro-RO-AlinaNeural", "name": "Edge-TTS - Alina (Romanian)", "gender": "Female"},
    "sk": {"id": "sk-SK-ViktoriaNeural", "name": "Edge-TTS - Viktoria (Slovak)", "gender": "Female"},
    "sl": {"id": "sl-SI-PetraNeural", "name": "Edge-TTS - Petra (Slovenian)", "gender": "Female"},
    "sr": {"id": "sr-RS-SophieNeural", "name": "Edge-TTS - Sophie (Serbian)", "gender": "Female"},
    "sv": {"id": "sv-SE-SofieNeural", "name": "Edge-TTS - Sofie (Swedish)", "gender": "Female"},
    "ta": {"id": "ta-IN-PallaviNeural", "name": "Edge-TTS - Pallavi (Tamil)", "gender": "Female"},
    "th": {"id": "th-TH-PremwadeeNeural", "name": "Edge-TTS - Premwadee (Thai)", "gender": "Female"},
    "tl": {"id": "fil-PH-BlessicaNeural", "name": "Edge-TTS - Blessica (Filipino)", "gender": "Female"},
    "tr": {"id": "tr-TR-EmelNeural", "name": "Edge-TTS - Emel (Turkish)", "gender": "Female"},
    "uk": {"id": "uk-UA-PolinaNeural", "name": "Edge-TTS - Polina (Ukrainian)", "gender": "Female"},
    "ur": {"id": "ur-PK-UzmaNeural", "name": "Edge-TTS - Uzma (Urdu)", "gender": "Female"},
}


@dataclass
class LanguageVoiceConfig:
    """
    Cấu hình quản lý tập trung toàn bộ các ngôn ngữ, mô hình và giọng đọc hỗ trợ.
    - Ánh xạ đầy đủ tất cả ngôn ngữ khả dụng theo từng nhóm module (ASR, MT, TTS).
    - Argos Translate là engine MT mặc định ban đầu (hỗ trợ trực tiếp hoặc bắc cầu qua 'en').
    """
    # 1. Toàn bộ ngôn ngữ được hệ thống hỗ trợ chuẩn hóa (9 core + tất cả ngôn ngữ mở rộng từ các module)
    SUPPORTED_LANGUAGES: Dict[str, str] = field(default_factory=lambda: {
        "vi": "Tiếng Việt",
        "en": "English",
        "ja": "日本語 (Japanese)",
        "zh": "中文 (Chinese)",
        "ko": "한국어 (Korean)",
        "fr": "Français (French)",
        "de": "Deutsch (German)",
        "es": "Español (Spanish)",
        "ru": "Русский (Russian)",
        **{c: name for c, name in ALL_LANGUAGE_NAMES.items()
           if c not in ("vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru")}
    })

    # Nhãn hiển thị trên giao diện người dùng
    LANGUAGE_LABELS: Dict[str, str] = field(default_factory=lambda: {
        "vi": "Tiếng Việt (vi)",
        "en": "English (en)",
        "ja": "日本語 (ja)",
        "zh": "中文 (zh)",
        "ko": "한국어 (ko)",
        "fr": "Français (fr)",
        "de": "Deutsch (de)",
        "es": "Español (es)",
        "ru": "Русский (ru)",
        **{c: f"{name} ({c})" if f"({c})" not in name else name
           for c, name in ALL_LANGUAGE_NAMES.items()
           if c not in ("vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru")}
    })

    # 2. Ánh xạ đầy đủ các ngôn ngữ có thể hỗ trợ theo từng mô hình dịch thuật (MT - Module M5)
    MT_MODEL_LANGUAGES: Dict[str, List[str]] = field(default_factory=lambda: {
        "argos": list(ARGOS_SUPPORTED_LANGUAGES),
        "auto": list(ALL_SUPPORTED_LANGUAGE_CODES),
        "marian_ct2": list(ALL_SUPPORTED_LANGUAGE_CODES),
        "bergamot": list(BERGAMOT_SUPPORTED_LANGUAGES),
        "nllb": list(NLLB_SUPPORTED_LANGUAGES),
        "m2m100": list(M2M100_SUPPORTED_LANGUAGES),
        "deepl": list(DEEPL_ALL_LANGUAGES),
        "google_api": list(ALL_SUPPORTED_LANGUAGE_CODES),
    })

    # 3. Ánh xạ đầy đủ các ngôn ngữ theo từng mô hình nhận diện giọng nói (ASR - Module M4)
    ASR_MODEL_LANGUAGES: Dict[str, List[str]] = field(default_factory=lambda: {
        "auto": list(dict.fromkeys(["vi", "en"] + FASTER_WHISPER_LANGUAGES + ["zt"])),
        "sherpa_zipformer": ["vi"],                                   # Chuyên biệt tiếng Việt RNN-T
        "sherpa_zipformer_en": ["en"],                                # Chuyên biệt tiếng Anh RNN-T
        "sherpa_sensevoice": ["zh", "en", "ja", "ko", "vi", "yue"],
        "faster_whisper": list(FASTER_WHISPER_LANGUAGES),             # 100 ngôn ngữ Whisper
        "funasr_onnx": ["zh", "en", "ja", "ko", "yue"],
    })

    # 4. Ánh xạ tổng hợp theo tên model (Model Name -> Danh sách mã ngôn ngữ hỗ trợ)
    MODEL_SUPPORTED_LANGUAGES: Dict[str, List[str]] = field(default_factory=lambda: {
        # MT Engines
        "argos": list(ARGOS_SUPPORTED_LANGUAGES),
        "auto": list(ALL_SUPPORTED_LANGUAGE_CODES),
        "marian_ct2": list(ALL_SUPPORTED_LANGUAGE_CODES),
        "bergamot": list(BERGAMOT_SUPPORTED_LANGUAGES),
        "nllb": list(NLLB_SUPPORTED_LANGUAGES),
        "m2m100": list(M2M100_SUPPORTED_LANGUAGES),
        "deepl": list(DEEPL_ALL_LANGUAGES),
        "google_api": list(ALL_SUPPORTED_LANGUAGE_CODES),
        # ASR Engines
        "sherpa_zipformer": ["vi"],
        "sherpa_zipformer_en": ["en"],
        "sherpa_sensevoice": ["zh", "en", "ja", "ko", "vi", "yue"],
        "faster_whisper": list(FASTER_WHISPER_LANGUAGES),
        "funasr_onnx": ["zh", "en", "ja", "ko", "yue"],
    })

    # 4.5. Bản đồ hỗ trợ đầy đủ của các Model Tổng hợp Giọng nói (TTS M6)
    TTS_MODEL_LANGUAGES: Dict[str, List[str]] = field(default_factory=lambda: {
        "auto": list(ALL_SUPPORTED_LANGUAGE_CODES),
        "elevenlabs": list(ELEVENLABS_SUPPORTED_LANGUAGES),
        "google_tts": list(GOOGLE_TTS_SUPPORTED_LANGUAGES),
        "piper": ["vi", "en"],
        "sherpa": ["vi", "en"],
        "kokoro": list(KOKORO_SUPPORTED_LANGUAGES),
        "edge_tts": list(EDGE_TTS_SUPPORTED_LANGUAGES),
    })

    ASR_MODEL_LABELS: Dict[str, str] = field(default_factory=lambda: {
        "auto": "Tự động (Tối ưu theo ngôn ngữ)",
        "sherpa_zipformer": "Sherpa Zipformer (Tiếng Việt)",
        "sherpa_zipformer_en": "Sherpa Zipformer (Tiếng Anh)",
        "sherpa_sensevoice": "Sherpa SenseVoice (Đa ngữ Đông Á)",
        "faster_whisper": "Faster-Whisper (OpenAI Whisper - 100 ngôn ngữ)",
        "funasr_onnx": "FunASR-ONNX (SenseVoice Alibaba)",
    })

    MT_MODEL_LABELS: Dict[str, str] = field(default_factory=lambda: {
        "argos": "Argos Translate (Mặc định Offline - Hỗ trợ bắc cầu)",
        "auto": "Tự động (Cache ➔ Argos ➔ Offline ➔ Cloud)",
        "marian_ct2": "MarianMT / OPUS-MT (CT2 INT8 Offline)",
        "bergamot": "Project Bergamot (intgemm8 Offline)",
        "nllb": "NLLB-200 INT8 (Offline 200+ ngôn ngữ)",
        "m2m100": "M2M-100 418M (Offline 100+ ngôn ngữ)",
        "deepl": "DeepL Translator (Cloud Free)",
        "google_api": "Google Translate API (Online)",
    })

    # Nhãn hiển thị mô hình TTS
    TTS_MODEL_LABELS: Dict[str, str] = field(default_factory=lambda: {
        "auto": "Tự động (Offline-First ➔ Cloud)",
        "elevenlabs": "ElevenLabs (Flash v2.5 Cloud)",
        "google_tts": "Google Cloud TTS (Neural2 / Chirp3)",
        "piper": "Piper TTS (Offline ONNX)",
        "sherpa": "Sherpa-ONNX (Offline C++)",
        "kokoro": "Kokoro-82M (Offline ONNX)",
        "edge_tts": "Edge-TTS (Cloud Neural)",
    })

    # 5. Danh mục giọng đọc (VOICE_MAP) ánh xạ chuẩn xác cho các ngôn ngữ phổ biến (cùng fallback động cho mọi ngôn ngữ khác)
    VOICE_MAP: Dict[str, List[Dict[str, str]]] = field(default_factory=lambda: {
        "vi": [
            {"id": "vi_VN-vais1000-medium", "name": "Tiếng Việt - Nữ VAIS (Piper / Sherpa Offline)", "gender": "Female", "engine": "piper"},
            {"id": "vi_VN-25hours_single-low", "name": "Tiếng Việt - Nữ 25Hours (Piper Offline)", "gender": "Female", "engine": "piper"},
            {"id": "eleven_sarah", "name": "ElevenLabs - Sarah (Nữ ấm áp, ngắt nhịp rõ)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_liam", "name": "ElevenLabs - Liam (Nam sáng giọng, rõ chữ)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "vi-VN-Neural2-A", "name": "Google Neural2 - Nữ miền Bắc chuẩn (Neural2-A)", "gender": "Female", "engine": "google_tts"},
            {"id": "vi-VN-HoaiMyNeural", "name": "Edge-TTS - Hoài My (Nữ chuẩn, dễ nghe)", "gender": "Female", "engine": "edge_tts"}
        ],
        "en": [
            {"id": "af_bella", "name": "English - Bella (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "af_heart", "name": "English - Heart (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "am_adam", "name": "English - Adam (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "bf_emma", "name": "English UK - Emma (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "en_US-lessac-medium", "name": "English - Female Lessac (Piper / Sherpa Offline)", "gender": "Female", "engine": "piper"},
            {"id": "eleven_jessica", "name": "ElevenLabs - Jessica (Nữ tươi tắn Anh-Mỹ)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_liam", "name": "ElevenLabs - Liam (Nam rõ ràng Anh-Mỹ)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "en-US-Neural2-F", "name": "Google Neural2 - US Female (Neural2-F)", "gender": "Female", "engine": "google_tts"},
            {"id": "en-US-AriaNeural", "name": "Edge-TTS - Aria (US Nữ hội thoại)", "gender": "Female", "engine": "edge_tts"}
        ],
        "ja": [
            {"id": "ja_JP-kokoro-yuki", "name": "Japanese - Yuki (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "jm_kumo", "name": "Japanese - Kumo (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "eleven_jessica", "name": "ElevenLabs - Jessica (Nữ nhẹ nhàng, mượt mà)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_eric", "name": "ElevenLabs - Eric (Nam trầm vừa, phát âm êm)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "ja-JP-Neural2-B", "name": "Google Neural2 - Nữ sáng mượt (Neural2-B)", "gender": "Female", "engine": "google_tts"},
            {"id": "ja-JP-NanamiNeural", "name": "Edge-TTS - Nanami (Nữ mượt mà)", "gender": "Female", "engine": "edge_tts"}
        ],
        "zh": [
            {"id": "zf_xiaoxiao", "name": "Chinese - Xiaoxiao (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "zm_yunxi", "name": "Chinese - Yunxi (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "eleven_laura", "name": "ElevenLabs - Laura (Nữ sắc nét chuẩn phổ thông)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_eric", "name": "ElevenLabs - Eric (Nam điềm đạm, tròn chữ)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "cmn-CN-Wavenet-A", "name": "Google WaveNet - Nữ phổ thông (WaveNet-A)", "gender": "Female", "engine": "google_tts"},
            {"id": "zh-CN-XiaoxiaoNeural", "name": "Edge-TTS - Xiaoxiao (Nữ truyền cảm)", "gender": "Female", "engine": "edge_tts"}
        ],
        "ko": [
            {"id": "eleven_sarah", "name": "ElevenLabs - Sarah (Nữ mềm mại, tự nhiên)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_liam", "name": "ElevenLabs - Liam (Nam nhịp điệu rõ ràng)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "ko-KR-Neural2-A", "name": "Google Neural2 - Nữ Seoul chuẩn (Neural2-A)", "gender": "Female", "engine": "google_tts"},
            {"id": "ko-KR-SunHiNeural", "name": "Edge-TTS - SunHi (Nữ Seoul tự nhiên)", "gender": "Female", "engine": "edge_tts"}
        ],
        "fr": [
            {"id": "ff_siwis", "name": "French - Siwis (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "eleven_alice", "name": "ElevenLabs - Alice (Nữ chuẩn mực, mượt mà)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_george", "name": "ElevenLabs - George (Nam trầm ấm, lịch lãm)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "fr-FR-Neural2-A", "name": "Google Neural2 - Nữ chuẩn (Neural2-A)", "gender": "Female", "engine": "google_tts"},
            {"id": "fr-FR-DeniseNeural", "name": "Edge-TTS - Denise (Nữ nối âm mượt)", "gender": "Female", "engine": "edge_tts"}
        ],
        "de": [
            {"id": "eleven_alice", "name": "ElevenLabs - Alice (Nữ rõ chữ, dứt khoát)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_roger", "name": "ElevenLabs - Roger (Nam trầm ấm, điềm tĩnh)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "de-DE-Neural2-F", "name": "Google Neural2 - Nữ tự nhiên (Neural2-F)", "gender": "Female", "engine": "google_tts"},
            {"id": "de-DE-KatjaNeural", "name": "Edge-TTS - Katja (Nữ nhả chữ dứt khoát)", "gender": "Female", "engine": "edge_tts"}
        ],
        "es": [
            {"id": "ef_dora", "name": "Spanish - Dora (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "em_alex", "name": "Spanish - Alex (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "eleven_laura", "name": "ElevenLabs - Laura (Nữ rõ ràng, ổn định)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "eleven_liam", "name": "ElevenLabs - Liam (Nam năng động, tròn tiếng)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "es-ES-Neural2-A", "name": "Google Neural2 - Nữ rõ ràng (Neural2-A)", "gender": "Female", "engine": "google_tts"},
            {"id": "es-ES-ElviraNeural", "name": "Edge-TTS - Elvira (Nữ Tây Ban Nha)", "gender": "Female", "engine": "edge_tts"}
        ],
        "ru": [
            {"id": "eleven_liam", "name": "ElevenLabs - Liam (Nam rõ ràng)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "eleven_sarah", "name": "ElevenLabs - Sarah (Nữ ấm áp)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "ru-RU-Wavenet-A", "name": "Google WaveNet - Nữ chuẩn (WaveNet-A)", "gender": "Female", "engine": "google_tts"},
            {"id": "ru-RU-Wavenet-B", "name": "Google WaveNet - Nam trầm (WaveNet-B)", "gender": "Male", "engine": "google_tts"},
            {"id": "ru-RU-SvetlanaNeural", "name": "Neural - Nữ rõ ràng (Svetlana Neural)", "gender": "Female", "engine": "edge_tts"},
            {"id": "ru-RU-DmitryNeural", "name": "Neural - Nam trầm ấm (Dmitry Neural)", "gender": "Male", "engine": "edge_tts"}
        ],
        "it": [
            {"id": "if_sara", "name": "Italian - Sara (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "im_nicola", "name": "Italian - Nicola (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "eleven_alice", "name": "ElevenLabs - Alice (Multilingual)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "it-IT-ElsaNeural", "name": "Edge-TTS - Elsa (Italian Female)", "gender": "Female", "engine": "edge_tts"}
        ],
        "pt": [
            {"id": "pf_dora", "name": "Portuguese - Dora (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "pm_alex", "name": "Portuguese - Alex (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "eleven_liam", "name": "ElevenLabs - Liam (Multilingual)", "gender": "Male", "engine": "elevenlabs"},
            {"id": "pt-PT-RaquelNeural", "name": "Edge-TTS - Raquel (Portuguese Female)", "gender": "Female", "engine": "edge_tts"}
        ],
        "hi": [
            {"id": "hf_alpha", "name": "Hindi - Alpha (Kokoro Offline)", "gender": "Female", "engine": "kokoro"},
            {"id": "hm_omega", "name": "Hindi - Omega (Kokoro Offline)", "gender": "Male", "engine": "kokoro"},
            {"id": "eleven_sarah", "name": "ElevenLabs - Sarah (Multilingual)", "gender": "Female", "engine": "elevenlabs"},
            {"id": "hi-IN-SwaraNeural", "name": "Edge-TTS - Swara (Hindi Female)", "gender": "Female", "engine": "edge_tts"}
        ],
    })

    def get_supported_languages_for_model(self, model_key: str, model_type: str = "mt") -> Dict[str, str]:
        """
        Trả về dictionary {mã_ngôn_ngữ: nhãn_hiển_thị} các ngôn ngữ được model hỗ trợ.
        model_type: 'mt' (Dịch thuật), 'asr' (Nhận diện giọng nói), hoặc 'tts' (Tổng hợp giọng nói)
        """
        m_type = model_type.lower()
        if m_type == "tts":
            mapping = self.TTS_MODEL_LANGUAGES
        elif m_type == "asr":
            mapping = self.ASR_MODEL_LANGUAGES
        else:
            mapping = self.MT_MODEL_LANGUAGES

        codes = mapping.get(model_key.lower(), list(self.SUPPORTED_LANGUAGES.keys()))
        return {code: self.LANGUAGE_LABELS.get(code, self.SUPPORTED_LANGUAGES.get(code, code))
                for code in codes if code in self.SUPPORTED_LANGUAGES}

    def get_supported_asr_models_for_language(self, lang_code: str) -> Dict[str, str]:
        """Trả về {model_key: nhãn_hiển_thị} các mô hình ASR hỗ trợ ngôn ngữ nguồn này."""
        code = lang_code.lower().split("-")[0].strip()
        result = {}
        for m_key, langs in self.ASR_MODEL_LANGUAGES.items():
            if code in langs:
                result[m_key] = self.ASR_MODEL_LABELS.get(m_key, m_key)
        return result

    def get_supported_mt_models_for_pair(self, src_lang: str, tgt_lang: str) -> Dict[str, str]:
        """Trả về {model_key: nhãn_hiển_thị} các mô hình dịch hỗ trợ cả ngôn ngữ nguồn và đích."""
        src = src_lang.lower().split("-")[0].strip()
        tgt = tgt_lang.lower().split("-")[0].strip()
        result = {}
        for m_key, langs in self.MT_MODEL_LANGUAGES.items():
            if src in langs and tgt in langs:
                result[m_key] = self.MT_MODEL_LABELS.get(m_key, m_key)
        return result

    def get_supported_tts_models_for_language(self, lang_code: str) -> Dict[str, str]:
        """Trả về {model_key: nhãn_hiển_thị} các mô hình TTS hỗ trợ ngôn ngữ đích này."""
        code = lang_code.lower().split("-")[0].strip()
        result = {}
        for m_key, langs in self.TTS_MODEL_LANGUAGES.items():
            if code in langs:
                result[m_key] = self.TTS_MODEL_LABELS.get(m_key, m_key)
        return result

    def _build_dynamic_voices(self, code: str) -> List[Dict[str, str]]:
        """Tạo danh sách giọng đọc chuẩn cho các ngôn ngữ mở rộng ngoài 9 ngôn ngữ cốt lõi."""
        voices: List[Dict[str, str]] = []
        if code in EDGE_TTS_DEFAULT_VOICES:
            ev = EDGE_TTS_DEFAULT_VOICES[code]
            voices.append({
                "id": ev["id"],
                "name": ev["name"],
                "gender": ev["gender"],
                "engine": "edge_tts",
            })
        if code in ELEVENLABS_SUPPORTED_LANGUAGES:
            voices.append({
                "id": "eleven_sarah",
                "name": f"ElevenLabs - Sarah (Multilingual {code.upper()})",
                "gender": "Female",
                "engine": "elevenlabs",
            })
        if not voices:
            voices.append({
                "id": "en-US-AriaNeural",
                "name": f"Edge-TTS - Fallback ({code.upper()})",
                "gender": "Female",
                "engine": "edge_tts",
            })
        return voices

    def get_voices_for_language(self, lang_code: str) -> List[Dict[str, str]]:
        """Lấy danh sách giọng đọc phù hợp cho ngôn ngữ đích được chọn."""
        code = lang_code.lower().split("-")[0].strip()
        if code in self.VOICE_MAP:
            return self.VOICE_MAP[code]
        return self._build_dynamic_voices(code)

    def get_voices_for_language_and_engine(self, lang_code: str, engine_key: str = "auto") -> List[Dict[str, str]]:
        """Lấy danh sách giọng đọc theo ngôn ngữ và model/engine TTS được chọn."""
        code = lang_code.lower().split("-")[0].strip()
        all_voices = self.VOICE_MAP.get(code) or self._build_dynamic_voices(code)
        if not engine_key or engine_key == "auto":
            return all_voices
        if engine_key in ("piper", "sherpa"):
            filtered = [v for v in all_voices if v.get("engine") in ("piper", "sherpa")]
        else:
            filtered = [v for v in all_voices if v.get("engine") == engine_key]
        return filtered if filtered else all_voices


@dataclass
class AppConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    vad: VADConfig = field(default_factory=VADConfig)
    asr: ASRConfig = field(default_factory=ASRConfig)
    mt: MTConfig = field(default_factory=MTConfig)
    voices: LanguageVoiceConfig = field(default_factory=LanguageVoiceConfig)
    
    theme: str = "dark"
    window_width: int = 820
    window_height: int = 520
    src_lang: str = "vi"
    tgt_lang: str = "en"
    selected_voice: str = "en-US-JennyNeural"
    tts_engine: str = "auto"          # "auto" | "piper" | "kokoro" | "edge_tts"
    tts_speed: float = 1.0            # 0.5 - 2.0
    volume: int = 80                  # 0 - 100%
    input_device: Optional[str] = None
    output_device: Optional[str] = None
    mock_mode: bool = False
    enable_voice_translation: bool = True
    confirm_before_exit: bool = True
    enable_echo_cancellation: bool = True
    elevenlabs_key: str = ""
    gemini_api_key: str = ""
    enable_auto_summary: bool = True
    summary_interval_sec: int = 35      # Chu kỳ tóm tắt hội thoại (30 - 45 giây)
    gemini_model: str = "gemini-flash-lite-latest"

    def save_user_settings(self):
        """Lưu các tùy chọn của người dùng vào settings.json và các khóa bí mật vào SecretManager."""
        try:
            config_path = get_user_config_path()
            data = {
                "src_lang": self.src_lang,
                "tgt_lang": self.tgt_lang,
                "selected_voice": self.selected_voice,
                "tts_engine": self.tts_engine,
                "tts_speed": self.tts_speed,
                "volume": self.volume,
                "input_device": self.input_device,
                "output_device": self.output_device,
                "theme": self.theme,
                "window_width": self.window_width,
                "window_height": self.window_height,
                "asr_engine": self.asr.engine,
                "asr_model_size": self.asr.model_size,
                "asr_postprocess_mode": self.asr.postprocess_mode,
                "asr_restore_punctuation": self.asr.restore_punctuation,
                "asr_restore_casing": self.asr.restore_casing,
                "mt_engine": self.mt.engine,
                "enable_cache": self.mt.enable_cache,
                "enable_voice_translation": self.enable_voice_translation,
                "confirm_before_exit": self.confirm_before_exit,
                "enable_echo_cancellation": self.enable_echo_cancellation,
                "enable_auto_summary": self.enable_auto_summary,
                "summary_interval_sec": max(30, min(45, int(self.summary_interval_sec))),
                "gemini_model": self.gemini_model,
            }
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            # Lưu các khóa bí mật vào OS Keyring qua SecretManager (chỉ ghi khi có giá trị, tránh vô tình xóa key)
            if self.mt.deepl_key:
                SecretManager.save_secret("deepl_api_key", self.mt.deepl_key)
            if self.elevenlabs_key:
                SecretManager.save_secret("elevenlabs_api_key", self.elevenlabs_key)
            if self.gemini_api_key:
                SecretManager.save_secret("gemini_api_key", self.gemini_api_key)
            if self.asr.hf_token:
                SecretManager.save_secret("hf_token", self.asr.hf_token)
        except Exception as e:
            logger.warning(f"[AppConfig] Không thể lưu cấu hình người dùng: {e}")

    def load_user_settings(self):
        """Đọc các tùy chọn đã lưu từ settings.json và nạp khóa bí mật từ SecretManager (OS Keyring)."""
        try:
            config_path = get_user_config_path()
            if config_path.is_file():
                with open(config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.src_lang = data.get("src_lang", self.src_lang)
                self.tgt_lang = data.get("tgt_lang", self.tgt_lang)
                self.selected_voice = data.get("selected_voice", self.selected_voice)
                self.tts_engine = data.get("tts_engine", self.tts_engine)
                self.tts_speed = float(data.get("tts_speed", self.tts_speed))
                self.volume = data.get("volume", self.volume)
                self.input_device = data.get("input_device", self.input_device)
                self.output_device = data.get("output_device", self.output_device)
                self.theme = data.get("theme", self.theme)
                self.window_width = data.get("window_width", self.window_width)
                self.window_height = data.get("window_height", self.window_height)
                self.enable_voice_translation = data.get("enable_voice_translation", self.enable_voice_translation)
                if "confirm_before_exit" in data:
                    self.confirm_before_exit = bool(data.get("confirm_before_exit", True))
                if "enable_echo_cancellation" in data:
                    self.enable_echo_cancellation = bool(data.get("enable_echo_cancellation", True))
                if "enable_auto_summary" in data:
                    self.enable_auto_summary = bool(data.get("enable_auto_summary", True))
                if "summary_interval_sec" in data:
                    try:
                        self.summary_interval_sec = max(30, min(45, int(data["summary_interval_sec"])))
                    except (TypeError, ValueError):
                        pass
                if data.get("gemini_model"):
                    loaded_model = str(data["gemini_model"]).strip()
                    # Tự động nâng cấp model cũ đã bị Google ngừng cấp cho user mới
                    if loaded_model in ("gemini-2.5-flash", "gemini-2.0-flash"):
                        loaded_model = "gemini-flash-lite-latest"
                    self.gemini_model = loaded_model

                if data.get("asr_engine"):
                    self.asr.engine = data["asr_engine"]
                if data.get("asr_model_size"):
                    self.asr.model_size = data["asr_model_size"]
                if data.get("asr_postprocess_mode"):
                    self.asr.postprocess_mode = str(data["asr_postprocess_mode"]).lower()
                if "asr_restore_punctuation" in data:
                    self.asr.restore_punctuation = bool(data.get("asr_restore_punctuation", True))
                if "asr_restore_casing" in data:
                    self.asr.restore_casing = bool(data.get("asr_restore_casing", True))
                if data.get("mt_engine"):
                    self.mt.engine = data["mt_engine"]
                if "enable_cache" in data:
                    self.mt.enable_cache = data["enable_cache"]

            # Nạp khóa bí mật an toàn từ SecretManager (OS Keyring)
            sec_deepl = SecretManager.get_secret("deepl_api_key")
            if sec_deepl:
                self.mt.deepl_key = sec_deepl
            sec_elevenlabs = SecretManager.get_secret("elevenlabs_api_key")
            if sec_elevenlabs:
                self.elevenlabs_key = sec_elevenlabs
            sec_gemini = SecretManager.get_secret("gemini_api_key")
            if sec_gemini:
                self.gemini_api_key = sec_gemini
            sec_hf = SecretManager.get_secret("hf_token")
            if sec_hf:
                self.asr.hf_token = sec_hf
        except Exception as e:
            logger.warning(f"[AppConfig] Lỗi nạp cấu hình người dùng: {e}")
