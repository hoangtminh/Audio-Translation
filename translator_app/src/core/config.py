"""
Configuration settings for AI Audio Translator (M1 - M8 Architecture)
SOICT / HUST - Edge-Cloud Multimedia & AI Project

Cơ chế quản lý cấu hình đạt chuẩn xuất bản ứng dụng Desktop:
1. Zero-Config: Khởi chạy ngoại tuyến không phụ thuộc file .env.
2. Tách bạch User Settings (lưu trong settings.json qua QStandardPaths)
   và Secret Keys (lưu trong OS Keyring / .secrets.json qua SecretManager).
"""

import os
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional
from src.core.paths import get_user_config_path, get_user_config_dir, get_user_cache_dir
from src.core.secret_manager import SecretManager

logger = logging.getLogger("AppConfig")


class DefaultEndpoints:
    """Các URL tĩnh công khai chuẩn hóa theo nhà cung cấp dịch vụ."""
    AZURE_TRANSLATOR: str = "https://api.cognitive.microsofttranslator.com"
    DEEPL_FREE: str = "https://api-free.deepl.com/v2"
    LIBRE_DEFAULT: str = "https://libretranslate.com"
    LIBRE_LOCAL: str = "http://localhost:5000"


@dataclass
class AudioConfig:
    sample_rate: int = 16000          # Tần số lấy mẫu đầu vào cho ASR (Hz)
    output_sample_rate: int = 48000   # Tần số mẫu cho PipeWire / playback (Hz)
    channels: int = 1                 # Kênh thu âm (mono)
    frame_duration_ms: int = 30       # Thời lượng mỗi frame PCM (ms)
    high_pass_filter: int = 80        # Hz - Cắt tần số thấp để VAD nhạy hơn
    
    @property
    def chunk_size(self) -> int:
        return int(self.sample_rate * (self.frame_duration_ms / 1000.0))


@dataclass
class VADConfig:
    silence_threshold: float = 0.04    # Ngưỡng năng lượng RMS
    silence_frames_limit: int = 10     # Số frame im lặng liên tiếp (~540ms) để chốt đoạn
    min_speech_frames: int = 15        # Tối thiểu ~450ms để lọc bỏ tiếng quạt/thở
    max_segment_seconds: float = 12.0  # Độ dài tối đa của 1 đoạn câu thoại tránh trễ


@dataclass
class ASRConfig:
    engine: str = "auto"              # "auto" | "sherpa_zipformer" | "sherpa_sensevoice" | "faster_whisper" | "funasr_onnx"
    model_size: str = "base"          # Mô hình faster-whisper (tiny / base / small)
    device: str = "cpu"
    compute_type: str = "int8"
    beam_size: int = 1
    num_threads: int = 2
    download_root: Optional[str] = None  # Thư mục lưu cache model (~/.cache/...)
    hf_token: Optional[str] = None       # Hugging Face Access Token

    def __post_init__(self):
        if self.download_root is None:
            self.download_root = str(get_user_cache_dir())
        if not self.hf_token:
            self.hf_token = SecretManager.get_secret("hf_token")


@dataclass
class MTConfig:
    engine: str = "auto"              # "auto" | "argos" | "nllb" | "bergamot" | "azure" | "deepl" | "libre" | "google_api"
    azure_key: str = ""               # Khóa xác thực Azure Translator F0 (32 ký tự hex)
    azure_region: str = "eastasia"    # Region (ví dụ: 'eastasia', 'southeastasia', 'global')
    azure_endpoint: str = DefaultEndpoints.AZURE_TRANSLATOR
    deepl_key: str = ""               # DeepL Free API Key
    libre_url: str = DefaultEndpoints.LIBRE_DEFAULT  # Server LibreTranslate (cục bộ hoặc mirror)
    libre_key: str = ""               # LibreTranslate API Key (nếu có)
    nllb_model_dir: Optional[str] = None
    offline_model_dir: Optional[str] = None
    enable_cache: bool = True

    def __post_init__(self):
        # Nạp khóa an toàn từ SecretManager nếu chưa gán thủ công
        if not self.azure_key:
            self.azure_key = SecretManager.get_secret("azure_api_key")
        if not self.deepl_key:
            self.deepl_key = SecretManager.get_secret("deepl_api_key")
        if not self.libre_key:
            self.libre_key = SecretManager.get_secret("libre_api_key")


@dataclass
class LanguageVoiceConfig:
    SUPPORTED_LANGUAGES: Dict[str, str] = field(default_factory=lambda: {
        "vi": "Tiếng Việt",
        "en": "English",
        "ja": "日本語 (Japanese)",
        "zh": "中文 (Chinese)"
    })
    
    VOICE_MAP: Dict[str, List[Dict[str, str]]] = field(default_factory=lambda: {
        "en": [
            {"id": "en-US-JennyNeural", "name": "Neural - Nữ tự nhiên (Jenny Multilingual)", "gender": "Female"},
            {"id": "en-US-GuyNeural", "name": "Neural - Nam trầm ấm (Guy Neural)", "gender": "Male"},
            {"id": "en-US-AriaNeural", "name": "Neural - Nữ truyền cảm (Aria Neural)", "gender": "Female"}
        ],
        "vi": [
            {"id": "vi-VN-HoaiMyNeural", "name": "Neural - Nữ truyền cảm (HoaiMy Neural)", "gender": "Female"},
            {"id": "vi-VN-NamMinhNeural", "name": "Neural - Nam ấm áp (NamMinh Neural)", "gender": "Male"}
        ],
        "ja": [
            {"id": "ja-JP-NanamiNeural", "name": "Neural - Nữ tự nhiên (Nanami Neural)", "gender": "Female"},
            {"id": "ja-JP-KeitaNeural", "name": "Neural - Nam tự nhiên (Keita Neural)", "gender": "Male"}
        ],
        "zh": [
            {"id": "zh-CN-XiaoxiaoNeural", "name": "Neural - Nữ ấm áp (Xiaoxiao Neural)", "gender": "Female"},
            {"id": "zh-CN-YunxiNeural", "name": "Neural - Nam tự nhiên (Yunxi Neural)", "gender": "Male"}
        ]
    })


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
    volume: int = 80                  # 0 - 100%
    input_device: Optional[str] = None
    output_device: Optional[str] = None
    mock_mode: bool = False
    enable_voice_translation: bool = False

    def save_user_settings(self):
        """Lưu các tùy chọn của người dùng vào settings.json và các khóa bí mật vào SecretManager."""
        try:
            config_path = get_user_config_path()
            data = {
                "src_lang": self.src_lang,
                "tgt_lang": self.tgt_lang,
                "selected_voice": self.selected_voice,
                "volume": self.volume,
                "input_device": self.input_device,
                "output_device": self.output_device,
                "theme": self.theme,
                "window_width": self.window_width,
                "window_height": self.window_height,
                "asr_engine": self.asr.engine,
                "asr_model_size": self.asr.model_size,
                "mt_engine": self.mt.engine,
                "azure_region": self.mt.azure_region,
                "azure_endpoint": self.mt.azure_endpoint,
                "libre_url": self.mt.libre_url,
                "enable_cache": self.mt.enable_cache,
                "enable_voice_translation": self.enable_voice_translation,
            }
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            # Lưu các khóa bí mật vào OS Keyring / file .secrets.json (chmod 600)
            SecretManager.save_secret("azure_api_key", self.mt.azure_key)
            SecretManager.save_secret("deepl_api_key", self.mt.deepl_key)
            SecretManager.save_secret("libre_api_key", self.mt.libre_key)
            if self.asr.hf_token:
                SecretManager.save_secret("hf_token", self.asr.hf_token)
        except Exception as e:
            logger.warning(f"[AppConfig] Không thể lưu cấu hình người dùng: {e}")

    def load_user_settings(self):
        """Đọc các tùy chọn đã lưu từ settings.json và nạp khóa bí mật từ SecretManager."""
        try:
            config_path = get_user_config_path()
            if config_path.is_file():
                with open(config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.src_lang = data.get("src_lang", self.src_lang)
                self.tgt_lang = data.get("tgt_lang", self.tgt_lang)
                self.selected_voice = data.get("selected_voice", self.selected_voice)
                self.volume = data.get("volume", self.volume)
                self.input_device = data.get("input_device", self.input_device)
                self.output_device = data.get("output_device", self.output_device)
                self.theme = data.get("theme", self.theme)
                self.window_width = data.get("window_width", self.window_width)
                self.window_height = data.get("window_height", self.window_height)
                self.enable_voice_translation = data.get("enable_voice_translation", self.enable_voice_translation)

                if data.get("asr_engine"):
                    self.asr.engine = data["asr_engine"]
                if data.get("asr_model_size"):
                    self.asr.model_size = data["asr_model_size"]
                if data.get("mt_engine"):
                    self.mt.engine = data["mt_engine"]
                if data.get("azure_region"):
                    self.mt.azure_region = data["azure_region"]
                if data.get("azure_endpoint"):
                    self.mt.azure_endpoint = data["azure_endpoint"]
                if data.get("libre_url"):
                    self.mt.libre_url = data["libre_url"]
                if "enable_cache" in data:
                    self.mt.enable_cache = data["enable_cache"]

                # Tương thích ngược: nếu file config cũ chứa key dạng plaintext
                if data.get("azure_key") and not self.mt.azure_key:
                    self.mt.azure_key = data["azure_key"]
                if data.get("deepl_key") and not self.mt.deepl_key:
                    self.mt.deepl_key = data["deepl_key"]
                if data.get("libre_key") and not self.mt.libre_key:
                    self.mt.libre_key = data["libre_key"]

            # Nạp khóa bí mật an toàn từ SecretManager (Keyring / .secrets.json)
            sec_azure = SecretManager.get_secret("azure_api_key")
            if sec_azure:
                self.mt.azure_key = sec_azure
            sec_deepl = SecretManager.get_secret("deepl_api_key")
            if sec_deepl:
                self.mt.deepl_key = sec_deepl
            sec_libre = SecretManager.get_secret("libre_api_key")
            if sec_libre:
                self.mt.libre_key = sec_libre
            sec_hf = SecretManager.get_secret("hf_token")
            if sec_hf:
                self.asr.hf_token = sec_hf
        except Exception as e:
            logger.warning(f"[AppConfig] Lỗi nạp cấu hình người dùng: {e}")
