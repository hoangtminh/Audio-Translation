"""
Sổ đăng ký tập trung toàn bộ Model AI & Thư viện Python theo từng ngôn ngữ và nhóm module (M3/M4/M5/M6).
Là nguồn sự thật duy nhất (Single Source of Truth) cho Modal UI, CLI downloader và kiểm tra trạng thái runtime.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from src.core.config import (
    ALL_LANGUAGE_NAMES,
    ALL_SUPPORTED_LANGUAGE_CODES,
    ARGOS_SUPPORTED_LANGUAGES,
    BERGAMOT_SUPPORTED_LANGUAGES,
    DEEPL_ALL_LANGUAGES,
    EDGE_TTS_SUPPORTED_LANGUAGES,
    ELEVENLABS_SUPPORTED_LANGUAGES,
    FASTER_WHISPER_LANGUAGES,
    GOOGLE_TTS_SUPPORTED_LANGUAGES,
    KOKORO_SUPPORTED_LANGUAGES,
    M2M100_SUPPORTED_LANGUAGES,
    NLLB_SUPPORTED_LANGUAGES,
    LanguageVoiceConfig,
)
from src.core.paths import (
    get_asr_model_dir,
    get_base_dir,
    get_candidate_model_dirs,
    get_m2m100_model_dir,
    get_nllb_model_dir,
    get_sherpa_sensevoice_dir,
    get_sherpa_zipformer_dir,
    get_translation_search_dirs,
    get_tts_catalog_path,
    get_tts_models_dirs,
    get_user_models_root,
    get_vad_model_path,
)
from src.core.runtime_cache import (
    compute_dirs_signature,
    get_cache_section,
    invalidate_cache_section,
    set_cache_section,
)

CORE_LANGUAGE_ORDER: List[str] = ["vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru"]
DEFAULT_BUNDLED_LANGUAGES: Set[str] = {"vi", "en"}

# 88 ngôn ngữ hỗ trợ chuẩn hóa dấu câu & viết hoa/thường trong mô hình Horizon-Labs
HORIZON_88_LANGUAGES: Tuple[str, ...] = (
    "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru",
    "af", "am", "ar", "az", "be", "bg", "bn", "bs", "ca", "ckb", "cs", "cy",
    "da", "el", "eo", "et", "eu", "fa", "fi", "fo", "ga", "gl", "gu", "ha",
    "he", "hi", "hr", "hu", "hy", "id", "is", "it", "jv", "ka", "kk", "kn",
    "ky", "lb", "lt", "lv", "mk", "ml", "mn", "mr", "ms", "mt", "nb", "ne",
    "nl", "no", "or", "pa", "pb", "pl", "ps", "pt", "ro", "rw", "sd", "si",
    "sk", "sl", "so", "sq", "sr", "su", "sv", "sw", "ta", "te", "tg", "tl",
    "tr", "tt", "ug", "uk", "ur", "uz", "xh", "yo", "zt", "zu",
)


@dataclass(frozen=True)
class LibrarySpec:
    """Đặc tả một nhóm thư viện Python tùy chọn theo engine/module."""
    key: str
    label: str
    pip_packages: Tuple[str, ...]
    import_names: Tuple[str, ...]
    approx_size_mb: float
    description: str
    no_deps_packages: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelPackSpec:
    """Đặc tả một gói mô hình AI offline hoặc cặp mô hình."""
    pack_id: str
    category: str               # "vad" | "asr" | "punct" | "mt" | "tts"
    engine: str                 # "silero_vad" | "sherpa_zipformer" | ...
    name: str
    description: str
    languages: Tuple[str, ...]
    shared: bool
    required_libs: Tuple[str, ...]
    size_mb: float
    source_type: str            # "http_file" | "tar_bz2" | "argos_bridge" | "hf_snapshot" | "faster_whisper" | "local_only"
    source_urls: Tuple[str, ...] = ()
    repo_id: str = ""
    category_subdir: str = ""
    subpath: str = ""
    files: Tuple[str, ...] = ()
    argos_lang: str = ""
    allow_patterns: Tuple[str, ...] = ()


LIBRARY_SPECS: Dict[str, LibrarySpec] = {
    "sherpa_onnx": LibrarySpec(
        key="sherpa_onnx",
        label="Sherpa-ONNX & ONNX Runtime",
        pip_packages=("sherpa-onnx>=2.0.1", "onnxruntime>=1.17.0"),
        import_names=("sherpa_onnx", "onnxruntime"),
        approx_size_mb=55.0,
        description="Runtime C++/ONNX cho Silero VAD, Zipformer Vi/En và SenseVoice.",
    ),
    "piper_tts": LibrarySpec(
        key="piper_tts",
        label="Piper TTS",
        pip_packages=("piper-tts>=1.8.0", "onnx>=1.16.0", "espeakng-loader", "pathvalidate"),
        import_names=("piper", "onnx"),
        approx_size_mb=35.0,
        description="Tổng hợp giọng nói offline siêu nhẹ cho Tiếng Việt & Tiếng Anh.",
    ),
    "kokoro_onnx": LibrarySpec(
        key="kokoro_onnx",
        label="Kokoro-ONNX",
        pip_packages=("kokoro-onnx>=0.4.7",),
        import_names=("kokoro_onnx",),
        approx_size_mb=25.0,
        description="TTS offline tự nhiên hỗ trợ en, ja, zh, fr, es, it, pt, hi.",
    ),
    "argos_translate": LibrarySpec(
        key="argos_translate",
        label="Argos Translate (Không PyTorch)",
        pip_packages=("ctranslate2>=4.0.0", "sentencepiece>=0.2.0", "minisbd>=0.9.0", "sacremoses>=0.1.0", "packaging>=23.0"),
        no_deps_packages=("argostranslate>=1.9.6",),
        import_names=("argostranslate", "ctranslate2", "sentencepiece", "minisbd"),
        approx_size_mb=65.0,
        description="Engine dịch offline mặc định (CTranslate2 + MiniSBD), tránh kéo PyTorch.",
    ),
    "ctranslate2_mt": LibrarySpec(
        key="ctranslate2_mt",
        label="CTranslate2 + SentencePiece + HF Hub",
        pip_packages=("ctranslate2>=4.0.0", "sentencepiece>=0.2.0", "huggingface_hub>=0.24.0"),
        import_names=("ctranslate2", "sentencepiece", "huggingface_hub"),
        approx_size_mb=55.0,
        description="Runtime cho NLLB-200 INT8, M2M-100 và MarianMT CT2.",
    ),
    "faster_whisper": LibrarySpec(
        key="faster_whisper",
        label="Faster-Whisper",
        pip_packages=("faster-whisper>=1.0.0", "ctranslate2>=4.0.0"),
        import_names=("faster_whisper", "ctranslate2"),
        approx_size_mb=95.0,
        description="ASR đa ngữ 100 ngôn ngữ (bắt buộc offline cho fr, de, es, ru và các ngôn ngữ mở rộng).",
    ),
    "funasr_onnx": LibrarySpec(
        key="funasr_onnx",
        label="FunASR-ONNX",
        pip_packages=("funasr-onnx>=0.4.0",),
        import_names=("funasr_onnx",),
        approx_size_mb=120.0,
        description="Tùy chọn nhận diện SenseVoice từ Alibaba DAMO Academy.",
    ),
    "punct_tokenizers": LibrarySpec(
        key="punct_tokenizers",
        label="Tokenizers + ONNX Runtime (Hậu xử lý ASR)",
        pip_packages=("tokenizers>=0.19.0", "onnxruntime>=1.17.0"),
        import_names=("tokenizers", "onnxruntime"),
        approx_size_mb=18.0,
        description="Tokenizer Rust & ONNX Runtime cho khôi phục dấu câu + viết hoa/thường 88 ngôn ngữ (không PyTorch).",
    ),
}


def _load_tts_catalog_entries() -> Dict[str, dict]:
    catalog_path = get_tts_catalog_path()
    if not catalog_path.is_file():
        return {}
    try:
        with open(catalog_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {v["id"]: v for v in data.get("voices", []) if "id" in v}
    except Exception:
        return {}


def _build_model_pack_specs() -> Dict[str, ModelPackSpec]:
    tts_catalog = _load_tts_catalog_entries()
    vais_files = tuple(tts_catalog.get("vi_VN-vais1000-medium", {}).get("files", [
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx.json",
    ]))
    h25_files = tuple(tts_catalog.get("vi_VN-25hours_single-low", {}).get("files", [
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/25hours_single/low/vi_VN-25hours_single-low.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/25hours_single/low/vi_VN-25hours_single-low.onnx.json",
    ]))
    lessac_files = tuple(tts_catalog.get("en_US-lessac-medium", {}).get("files", [
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
    ]))

    specs: Dict[str, ModelPackSpec] = {
        "vad_silero": ModelPackSpec(
            pack_id="vad_silero",
            category="vad",
            engine="silero_vad",
            name="Silero VAD ONNX",
            description="Phát hiện giọng nói siêu nhẹ (~2.3 MB) dùng chung cho mọi ngôn ngữ.",
            languages=tuple(ALL_SUPPORTED_LANGUAGE_CODES),
            shared=True,
            required_libs=("sherpa_onnx",),
            size_mb=2.3,
            source_type="http_file",
            source_urls=("https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx",),
            category_subdir="vad",
            files=("silero_vad.onnx",),
        ),
        "asr_zipformer_vi": ModelPackSpec(
            pack_id="asr_zipformer_vi",
            category="asr",
            engine="sherpa_zipformer",
            name="Sherpa Zipformer Tiếng Việt (30M int8)",
            description="ASR chuyên biệt Tiếng Việt kháng nhiễu cao, độ trễ thấp.",
            languages=("vi",),
            shared=False,
            required_libs=("sherpa_onnx",),
            size_mb=33.0,
            source_type="tar_bz2",
            source_urls=("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09.tar.bz2",),
            category_subdir="asr",
            subpath="sherpa_zipformer_vi",
            files=("encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx", "tokens.txt"),
        ),
        "asr_zipformer_en": ModelPackSpec(
            pack_id="asr_zipformer_en",
            category="asr",
            engine="sherpa_zipformer_en",
            name="Sherpa Zipformer Tiếng Anh (Small int8)",
            description="ASR chuyên biệt Tiếng Anh RNN-T tốc độ cao.",
            languages=("en",),
            shared=False,
            required_libs=("sherpa_onnx",),
            size_mb=118.0,
            source_type="tar_bz2",
            source_urls=("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2",),
            category_subdir="asr",
            subpath="sherpa_zipformer_en",
            files=("tokens.txt",),
        ),
        "asr_sensevoice": ModelPackSpec(
            pack_id="asr_sensevoice",
            category="asr",
            engine="sherpa_sensevoice",
            name="Sherpa SenseVoice Small (Đa ngữ Đông Á)",
            description="Dùng chung cho Tiếng Trung (zh), Nhật (ja), Hàn (ko), Quảng Đông (yue), Anh (en).",
            languages=("zh", "ja", "ko", "yue", "en", "vi"),
            shared=True,
            required_libs=("sherpa_onnx",),
            size_mb=230.0,
            source_type="tar_bz2",
            source_urls=("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17.tar.bz2",),
            category_subdir="asr",
            subpath="sherpa_sensevoice",
            files=("model.int8.onnx", "tokens.txt"),
        ),
        "asr_funasr": ModelPackSpec(
            pack_id="asr_funasr",
            category="asr",
            engine="funasr_onnx",
            name="FunASR-ONNX SenseVoice (Cục bộ)",
            description="Biến thể Alibaba FunASR cho zh, ja, ko, en, yue (nạp cục bộ nếu có).",
            languages=("zh", "ja", "ko", "yue", "en"),
            shared=True,
            required_libs=("funasr_onnx",),
            size_mb=231.0,
            source_type="local_only",
            category_subdir="asr",
            subpath="funasr_sensevoice",
            files=("model_quant.onnx",),
        ),
        "asr_whisper_tiny": ModelPackSpec(
            pack_id="asr_whisper_tiny",
            category="asr",
            engine="faster_whisper",
            name="Faster-Whisper Tiny INT8 (100 ngôn ngữ)",
            description="Mô hình Whisper siêu gọn hỗ trợ 100 ngôn ngữ (tốc độ nhanh).",
            languages=tuple(FASTER_WHISPER_LANGUAGES),
            shared=True,
            required_libs=("faster_whisper",),
            size_mb=75.0,
            source_type="faster_whisper",
            repo_id="tiny",
            category_subdir="asr",
            subpath="whisper-tiny-int8",
            files=("model.bin",),
        ),
        "asr_whisper_base": ModelPackSpec(
            pack_id="asr_whisper_base",
            category="asr",
            engine="faster_whisper",
            name="Faster-Whisper Base INT8 (100 ngôn ngữ)",
            description="ASR chuẩn cho Pháp, Đức, Tây Ban Nha, Nga và hơn 90 ngôn ngữ mở rộng.",
            languages=tuple(FASTER_WHISPER_LANGUAGES),
            shared=True,
            required_libs=("faster_whisper",),
            size_mb=142.0,
            source_type="faster_whisper",
            repo_id="base",
            category_subdir="asr",
            subpath="whisper-base-int8",
            files=("model.bin",),
        ),
        "mt_nllb_200": ModelPackSpec(
            pack_id="mt_nllb_200",
            category="mt",
            engine="nllb",
            name="NLLB-200 Distilled 600M INT8",
            description="Dịch trực tiếp 200+ ngôn ngữ không qua trung gian (tùy chọn nâng cao).",
            languages=tuple(NLLB_SUPPORTED_LANGUAGES),
            shared=True,
            required_libs=("ctranslate2_mt",),
            size_mb=601.0,
            source_type="hf_snapshot",
            repo_id="mijuanlo/nllb-200-distilled-600M-ct2-int8",
            category_subdir="mt",
            subpath="nllb-200-distilled-600M-int8",
            files=("model.bin",),
        ),
        "mt_m2m100": ModelPackSpec(
            pack_id="mt_m2m100",
            category="mt",
            engine="m2m100",
            name="M2M-100 418M INT8 (Cục bộ)",
            description="Dịch đa ngữ trực tiếp 100 ngôn ngữ (chỉ nhận diện/gỡ bản có sẵn trên đĩa).",
            languages=tuple(M2M100_SUPPORTED_LANGUAGES),
            shared=True,
            required_libs=("ctranslate2_mt",),
            size_mb=472.0,
            source_type="local_only",
            category_subdir="mt",
            subpath="m2m100_418m",
            files=("model.bin", "sentencepiece.model"),
        ),
        "tts_piper_vi_vais": ModelPackSpec(
            pack_id="tts_piper_vi_vais",
            category="tts",
            engine="piper",
            name="Piper Tiếng Việt - VAIS1000 Medium",
            description="Giọng nữ Tiếng Việt offline qua Piper / Sherpa-ONNX.",
            languages=("vi",),
            shared=False,
            required_libs=("piper_tts",),
            size_mb=60.3,
            source_type="http_file",
            source_urls=vais_files,
            category_subdir="tts",
            files=("vi_VN-vais1000-medium.onnx", "vi_VN-vais1000-medium.onnx.json"),
        ),
        "tts_piper_vi_25h": ModelPackSpec(
            pack_id="tts_piper_vi_25h",
            category="tts",
            engine="piper",
            name="Piper Tiếng Việt - 25Hours Low",
            description="Giọng nữ Tiếng Việt offline phụ (25Hours).",
            languages=("vi",),
            shared=False,
            required_libs=("piper_tts",),
            size_mb=60.1,
            source_type="http_file",
            source_urls=h25_files,
            category_subdir="tts",
            files=("vi_VN-25hours_single-low.onnx", "vi_VN-25hours_single-low.onnx.json"),
        ),
        "tts_piper_en_lessac": ModelPackSpec(
            pack_id="tts_piper_en_lessac",
            category="tts",
            engine="piper",
            name="Piper English - Lessac Medium",
            description="Giọng nữ Tiếng Anh offline qua Piper / Sherpa-ONNX.",
            languages=("en",),
            shared=False,
            required_libs=("piper_tts",),
            size_mb=38.2,
            source_type="http_file",
            source_urls=lessac_files,
            category_subdir="tts",
            files=("en_US-lessac-medium.onnx", "en_US-lessac-medium.onnx.json"),
        ),
        "tts_kokoro_base": ModelPackSpec(
            pack_id="tts_kokoro_base",
            category="tts",
            engine="kokoro",
            name="Kokoro-82M v1.0 (Đa ngữ tự nhiên)",
            description="Giọng đọc tự nhiên offline dùng chung cho en, ja, zh, fr, es, it, pt, hi.",
            languages=tuple(KOKORO_SUPPORTED_LANGUAGES),
            shared=True,
            required_libs=("kokoro_onnx",),
            size_mb=338.0,
            source_type="http_file",
            source_urls=(
                "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
                "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
            ),
            category_subdir="tts",
            files=("kokoro-v1.0.onnx", "voices-v1.0.bin"),
        ),
        "punct_multi_truecase_small": ModelPackSpec(
            pack_id="punct_multi_truecase_small",
            category="punct",
            engine="horizon_truecase_small",
            name="Multilingual Punctuation & Truecasing Small (88 ngôn ngữ)",
            description="Một mô hình ONNX INT8 thống nhất (~27ms/câu) khôi phục đồng thời dấu câu (. , ? :) & viết hoa/thường chuẩn cho 88 ngôn ngữ.",
            languages=HORIZON_88_LANGUAGES,
            shared=True,
            required_libs=("punct_tokenizers",),
            size_mb=289.0,
            source_type="hf_snapshot",
            repo_id="Horizon-Labs/multilingual-punctuation-truecase-small",
            category_subdir="punctuation",
            subpath="multilingual_truecase_small",
            files=("onnx/model_quantized.onnx", "tokenizer.json", "config.json"),
            allow_patterns=(
                "onnx/model_quantized.onnx",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "config.json",
            ),
        ),
        "punct_multi_truecase_base": ModelPackSpec(
            pack_id="punct_multi_truecase_base",
            category="punct",
            engine="horizon_truecase_base",
            name="Multilingual Punctuation & Truecasing Base 307M (Tùy chọn nâng cao)",
            description="Phiên bản mở rộng 307M tham số tăng độ chính xác tên riêng hiếm cho 88 ngôn ngữ.",
            languages=HORIZON_88_LANGUAGES,
            shared=True,
            required_libs=("punct_tokenizers",),
            size_mb=644.0,
            source_type="hf_snapshot",
            repo_id="Horizon-Labs/multilingual-punctuation-truecase-base",
            category_subdir="punctuation",
            subpath="multilingual_truecase_base",
            files=("onnx/model_quantized.onnx", "tokenizer.json", "config.json"),
            allow_patterns=(
                "onnx/model_quantized.onnx",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "config.json",
            ),
        ),
    }

    # Sinh tự động gói Argos Translate cầu nối (en <-> lang) cho tất cả 49 ngôn ngữ Argos ngoài 'en'
    for lang in ARGOS_SUPPORTED_LANGUAGES:
        if lang == "en":
            continue
        lang_label = ALL_LANGUAGE_NAMES.get(lang, lang.upper())
        specs[f"mt_argos_{lang}"] = ModelPackSpec(
            pack_id=f"mt_argos_{lang}",
            category="mt",
            engine="argos",
            name=f"Argos Translate: English ↔ {lang_label}",
            description=f"Cặp dịch offline mặc định en↔{lang}; tự động bắc cầu sang mọi ngôn ngữ Argos khác.",
            languages=(lang, "en"),
            shared=False,
            required_libs=("argos_translate",),
            size_mb=150.0,
            source_type="argos_bridge",
            category_subdir="translation",
            subpath="argos",
            argos_lang=lang,
        )

    return specs


MODEL_PACK_SPECS: Dict[str, ModelPackSpec] = _build_model_pack_specs()


# Bảng tổng hợp năng lực tất cả ngôn ngữ có thể có theo từng nhóm module
MODULE_CAPABILITY_MATRIX: Dict[str, Dict[str, dict]] = {
    "M4_ASR": {
        "sherpa_zipformer": {
            "label": "Sherpa Zipformer (Việt)",
            "languages": ["vi"],
            "offline": True,
            "libs": ["sherpa_onnx"],
        },
        "sherpa_zipformer_en": {
            "label": "Sherpa Zipformer (Anh)",
            "languages": ["en"],
            "offline": True,
            "libs": ["sherpa_onnx"],
        },
        "sherpa_sensevoice": {
            "label": "Sherpa SenseVoice",
            "languages": ["zh", "en", "ja", "ko", "yue", "vi"],
            "offline": True,
            "libs": ["sherpa_onnx"],
        },
        "funasr_onnx": {
            "label": "FunASR-ONNX",
            "languages": ["zh", "en", "ja", "ko", "yue"],
            "offline": True,
            "libs": ["funasr_onnx"],
        },
        "faster_whisper": {
            "label": "Faster-Whisper (OpenAI Whisper)",
            "languages": list(FASTER_WHISPER_LANGUAGES),
            "offline": True,
            "libs": ["faster_whisper"],
        },
    },
    "M4_POST": {
        "horizon_truecase_small": {
            "label": "Multilingual Punctuation & Truecasing Small (140M INT8)",
            "languages": list(HORIZON_88_LANGUAGES),
            "offline": True,
            "libs": ["punct_tokenizers"],
        },
        "horizon_truecase_base": {
            "label": "Multilingual Punctuation & Truecasing Base (307M INT8)",
            "languages": list(HORIZON_88_LANGUAGES),
            "offline": True,
            "libs": ["punct_tokenizers"],
        },
    },
    "M5_MT": {
        "argos": {
            "label": "Argos Translate (Mặc định Offline, trực tiếp & bắc cầu)",
            "languages": list(ARGOS_SUPPORTED_LANGUAGES),
            "offline": True,
            "libs": ["argos_translate"],
        },
        "nllb": {
            "label": "NLLB-200 INT8",
            "languages": list(NLLB_SUPPORTED_LANGUAGES),
            "offline": True,
            "libs": ["ctranslate2_mt"],
        },
        "m2m100": {
            "label": "M2M-100 418M",
            "languages": list(M2M100_SUPPORTED_LANGUAGES),
            "offline": True,
            "libs": ["ctranslate2_mt"],
        },
        "marian_ct2": {
            "label": "MarianMT / OPUS-MT CT2",
            "languages": list(ALL_SUPPORTED_LANGUAGE_CODES),
            "offline": True,
            "libs": ["ctranslate2_mt"],
        },
        "bergamot": {
            "label": "Project Bergamot",
            "languages": list(BERGAMOT_SUPPORTED_LANGUAGES),
            "offline": True,
            "libs": [],
        },
        "deepl": {
            "label": "DeepL Free API",
            "languages": list(DEEPL_ALL_LANGUAGES),
            "offline": False,
            "libs": [],
        },
        "google_api": {
            "label": "Google Translate API",
            "languages": list(ALL_SUPPORTED_LANGUAGE_CODES),
            "offline": False,
            "libs": [],
        },
    },
    "M6_TTS": {
        "piper": {
            "label": "Piper TTS (ONNX)",
            "languages": ["vi", "en"],
            "offline": True,
            "libs": ["piper_tts"],
        },
        "sherpa": {
            "label": "Sherpa-ONNX TTS",
            "languages": ["vi", "en"],
            "offline": True,
            "libs": ["sherpa_onnx", "piper_tts"],
        },
        "kokoro": {
            "label": "Kokoro-82M (ONNX)",
            "languages": list(KOKORO_SUPPORTED_LANGUAGES),
            "offline": True,
            "libs": ["kokoro_onnx"],
        },
        "edge_tts": {
            "label": "Edge-TTS Neural",
            "languages": list(EDGE_TTS_SUPPORTED_LANGUAGES),
            "offline": False,
            "libs": [],
        },
        "google_tts": {
            "label": "Google Cloud TTS",
            "languages": list(GOOGLE_TTS_SUPPORTED_LANGUAGES),
            "offline": False,
            "libs": [],
        },
        "elevenlabs": {
            "label": "ElevenLabs Cloud TTS",
            "languages": list(ELEVENLABS_SUPPORTED_LANGUAGES),
            "offline": False,
            "libs": [],
        },
    },
}


class LanguagePackRegistry:
    """Quản lý ánh xạ ngôn ngữ -> model/thư viện, kiểm tra trạng thái cài đặt & dung lượng trên đĩa."""

    _lib_installed_cache: Dict[str, bool] = {}
    _lib_size_cache: Dict[str, float] = {}

    def __init__(self, lang_config: Optional[LanguageVoiceConfig] = None):
        self.lang_config = lang_config or LanguageVoiceConfig()
        self._argos_installed_pairs_cache: Optional[Set[Tuple[str, str]]] = None
        self._pack_installed_cache: Dict[str, bool] = {}
        self._pack_size_cache: Dict[str, float] = {}
        self._total_models_mb_cache: Optional[float] = None
        self._snapshot_loaded: bool = False
        self._snapshot_sig: Optional[str] = None

    def invalidate_cache(self):
        self._argos_installed_pairs_cache = None
        self._pack_installed_cache.clear()
        self._pack_size_cache.clear()
        self._total_models_mb_cache = None
        self._snapshot_loaded = False
        self._snapshot_sig = None
        LanguagePackRegistry._lib_installed_cache.clear()
        LanguagePackRegistry._lib_size_cache.clear()
        invalidate_cache_section("registry_snapshot")

    @staticmethod
    def _current_dirs_signature() -> str:
        dirs: List[Path] = [get_user_models_root(), get_base_dir() / "assets" / "models"]
        for d in get_translation_search_dirs():
            if d not in dirs:
                dirs.append(d)
        return compute_dirs_signature(dirs)

    def _ensure_snapshot_loaded(self) -> None:
        if self._snapshot_loaded:
            return
        self._snapshot_loaded = True
        sig = self._current_dirs_signature()
        self._snapshot_sig = sig
        snap = get_cache_section("registry_snapshot")
        if not isinstance(snap, dict) or snap.get("version") != 2 or snap.get("signature") != sig:
            return

        raw_pairs = snap.get("argos_pairs")
        if isinstance(raw_pairs, (list, tuple)):
            self._argos_installed_pairs_cache = {
                (str(p[0]), str(p[1])) for p in raw_pairs if isinstance(p, (list, tuple)) and len(p) == 2
            }
        raw_inst = snap.get("pack_installed")
        if isinstance(raw_inst, dict):
            self._pack_installed_cache.update({str(k): bool(v) for k, v in raw_inst.items()})
        raw_sizes = snap.get("pack_sizes")
        if isinstance(raw_sizes, dict):
            self._pack_size_cache.update({str(k): float(v) for k, v in raw_sizes.items()})
        if isinstance(snap.get("total_mb"), (int, float)):
            self._total_models_mb_cache = float(snap["total_mb"])

    def _persist_snapshot(self) -> None:
        if self._snapshot_sig is None:
            self._snapshot_sig = self._current_dirs_signature()
        payload = {
            "version": 2,
            "signature": self._snapshot_sig,
            "argos_pairs": (
                [[a, b] for a, b in sorted(self._argos_installed_pairs_cache)]
                if self._argos_installed_pairs_cache is not None
                else None
            ),
            "pack_installed": dict(self._pack_installed_cache),
            "pack_sizes": dict(self._pack_size_cache),
            "total_mb": self._total_models_mb_cache,
        }
        set_cache_section("registry_snapshot", payload)

    @staticmethod
    def is_library_installed(lib_key: str) -> bool:
        if lib_key in LanguagePackRegistry._lib_installed_cache:
            return LanguagePackRegistry._lib_installed_cache[lib_key]
        spec = LIBRARY_SPECS.get(lib_key)
        if not spec:
            return True
        ok = all(importlib.util.find_spec(mod) is not None for mod in spec.import_names)
        LanguagePackRegistry._lib_installed_cache[lib_key] = ok
        return ok

    def get_missing_libraries(self, pack_ids: List[str]) -> List[str]:
        missing: List[str] = []
        seen: Set[str] = set()
        for pid in pack_ids:
            spec = MODEL_PACK_SPECS.get(pid)
            if not spec:
                continue
            for lib_key in spec.required_libs:
                if lib_key not in seen:
                    seen.add(lib_key)
                    if not self.is_library_installed(lib_key):
                        missing.append(lib_key)
        return missing

    def _get_installed_argos_direct_pairs(self) -> Set[Tuple[str, str]]:
        self._ensure_snapshot_loaded()
        if self._argos_installed_pairs_cache is not None:
            return self._argos_installed_pairs_cache

        pairs: Set[Tuple[str, str]] = set()
        # 1. Quét metadata.json trực tiếp trên đĩa trong các thư mục search dirs (tránh import argostranslate nặng)
        for sdir in get_translation_search_dirs():
            if not sdir.is_dir():
                continue
            for entry in sdir.iterdir():
                if entry.is_dir():
                    meta_file = entry / "metadata.json"
                    if meta_file.is_file():
                        try:
                            meta = json.loads(meta_file.read_text(encoding="utf-8"))
                            fc = meta.get("from_code")
                            tc = meta.get("to_code")
                            if fc and tc:
                                pairs.add((fc, tc))
                        except Exception:
                            pass
                elif entry.is_file() and entry.name.endswith(".argosmodel"):
                    parts = entry.name.replace("translate-", "").split("-")[0].split("_")
                    if len(parts) == 2:
                        pairs.add((parts[0], parts[1]))

        # 2. Chỉ fallback sang argostranslate.package khi trên đĩa không tìm thấy gói nào
        if not pairs and self.is_library_installed("argos_translate"):
            try:
                import argostranslate.package
                for p in argostranslate.package.get_installed_packages():
                    pairs.add((p.from_code, p.to_code))
            except Exception:
                pass

        self._argos_installed_pairs_cache = pairs
        return pairs

    def is_argos_pair_ready(self, src_lang: str, tgt_lang: str) -> Tuple[bool, str]:
        """
        Kiểm tra cặp dịch Argos có sẵn sàng hay không.
        Trả về: (ready, mode: 'same' | 'direct' | 'pivot' | 'missing')
        """
        s = src_lang.lower().split("-")[0].strip()
        t = tgt_lang.lower().split("-")[0].strip()
        if s == t:
            return True, "same"
        direct_pairs = self._get_installed_argos_direct_pairs()
        if (s, t) in direct_pairs:
            return True, "direct"
        if s != "en" and t != "en" and (s, "en") in direct_pairs and ("en", t) in direct_pairs:
            return True, "pivot"
        return False, "missing"

    def find_pack_locations(self, pack_id: str) -> List[Path]:
        """Tìm tất cả đường dẫn thực tế trên đĩa đang chứa pack này."""
        spec = MODEL_PACK_SPECS.get(pack_id)
        if not spec:
            return []

        locations: List[Path] = []
        if pack_id == "vad_silero":
            p = Path(get_vad_model_path())
            if p.is_file():
                locations.append(p)
            return locations

        if pack_id == "asr_zipformer_vi":
            p = Path(get_sherpa_zipformer_dir("vi"))
            if p.is_dir() and (p / "tokens.txt").is_file() and any(p.glob("encoder*.onnx")):
                locations.append(p)
            return locations

        if pack_id == "asr_zipformer_en":
            p = Path(get_sherpa_zipformer_dir("en"))
            if p.is_dir() and (p / "tokens.txt").is_file() and any(p.glob("encoder*.onnx")):
                locations.append(p)
            return locations

        if pack_id == "asr_sensevoice":
            p = Path(get_sherpa_sensevoice_dir())
            if p.is_dir() and (p / "tokens.txt").is_file() and any(p.glob("model*.onnx")):
                locations.append(p)
            return locations

        if pack_id == "asr_funasr":
            for cand in get_candidate_model_dirs("asr", "funasr_sensevoice"):
                if cand.is_dir() and any(cand.glob("*.onnx")):
                    locations.append(cand)
            return locations

        if pack_id in ("asr_whisper_tiny", "asr_whisper_base"):
            size_name = "tiny" if pack_id.endswith("tiny") else "base"
            p = Path(get_asr_model_dir(size_name))
            if p.is_dir() and (p / "model.bin").is_file():
                locations.append(p)
            return locations

        if pack_id == "mt_nllb_200":
            p = get_nllb_model_dir()
            if p.is_dir() and (p / "model.bin").is_file():
                locations.append(p)
            return locations

        if pack_id == "mt_m2m100":
            p = get_m2m100_model_dir()
            if p.is_dir() and (p / "model.bin").is_file() and (p / "sentencepiece.model").is_file():
                locations.append(p)
            return locations

        if spec.source_type == "argos_bridge":
            lang = spec.argos_lang
            for sdir in get_translation_search_dirs():
                if not sdir.is_dir():
                    continue
                for entry in sdir.iterdir():
                    if entry.is_dir() and (entry / "metadata.json").is_file():
                        try:
                            meta = json.loads((entry / "metadata.json").read_text(encoding="utf-8"))
                            fc, tc = meta.get("from_code"), meta.get("to_code")
                            if (fc == "en" and tc == lang) or (fc == lang and tc == "en"):
                                locations.append(entry)
                        except Exception:
                            pass
            return locations

        if spec.category == "tts" and spec.files:
            for d in get_tts_models_dirs():
                if all((d / fn).is_file() for fn in spec.files):
                    for fn in spec.files:
                        locations.append(d / fn)
                    break
            return locations

        if spec.category == "punct" and spec.subpath and spec.files:
            for cand in get_candidate_model_dirs("punctuation", spec.subpath):
                if cand.is_dir() and all((cand / fn).is_file() for fn in spec.files):
                    locations.append(cand)
            return locations

        return locations

    def is_pack_installed(self, pack_id: str) -> bool:
        self._ensure_snapshot_loaded()
        if pack_id in self._pack_installed_cache:
            return self._pack_installed_cache[pack_id]
        spec = MODEL_PACK_SPECS.get(pack_id)
        if not spec:
            return False
        if spec.source_type == "argos_bridge":
            direct = self._get_installed_argos_direct_pairs()
            lang = spec.argos_lang
            installed = ("en", lang) in direct and (lang, "en") in direct
        else:
            installed = len(self.find_pack_locations(pack_id)) > 0
        self._pack_installed_cache[pack_id] = installed
        return installed

    def get_pack_disk_size_mb(self, pack_id: str) -> float:
        self._ensure_snapshot_loaded()
        if pack_id in self._pack_size_cache:
            return self._pack_size_cache[pack_id]
        locs = self.find_pack_locations(pack_id)
        if not locs:
            self._pack_size_cache[pack_id] = 0.0
            return 0.0
        total_bytes = 0
        seen: Set[Path] = set()
        for loc in locs:
            resolved = loc.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            if loc.is_file():
                total_bytes += loc.stat().st_size
            elif loc.is_dir():
                for f in loc.rglob("*"):
                    if f.is_file():
                        total_bytes += f.stat().st_size
        size_mb = round(total_bytes / (1024 * 1024), 1)
        self._pack_size_cache[pack_id] = size_mb
        return size_mb

    def get_default_packs_for_language(self, lang_code: str) -> List[str]:
        """Trả về danh sách pack_id chuẩn mặc định cho ngôn ngữ (ưu tiên Argos cho MT)."""
        code = lang_code.lower().split("-")[0].strip()
        packs: List[str] = []

        # 1. ASR
        if code == "vi":
            packs.append("asr_zipformer_vi")
        elif code == "en":
            packs.append("asr_zipformer_en")
        elif code in ("zh", "ja", "ko", "yue"):
            packs.append("asr_sensevoice")
        elif code in FASTER_WHISPER_LANGUAGES:
            packs.append("asr_whisper_base")

        # 1.5 Hậu xử lý dấu câu & viết hoa/thường đa ngữ thống nhất (88 ngôn ngữ)
        if code in HORIZON_88_LANGUAGES and "punct_multi_truecase_small" in MODEL_PACK_SPECS:
            packs.append("punct_multi_truecase_small")

        # 2. MT (Argos luôn là mặc định ban đầu cho mọi ngôn ngữ Argos hỗ trợ)
        if code != "en":
            if f"mt_argos_{code}" in MODEL_PACK_SPECS:
                packs.append(f"mt_argos_{code}")
            elif code in NLLB_SUPPORTED_LANGUAGES:
                packs.append("mt_nllb_200")

        # 3. TTS
        if code == "vi":
            packs.append("tts_piper_vi_vais")
        elif code == "en":
            packs.append("tts_piper_en_lessac")
        elif code in KOKORO_SUPPORTED_LANGUAGES:
            packs.append("tts_kokoro_base")

        return packs

    def get_optional_packs_for_language(self, lang_code: str) -> List[str]:
        """Trả về các gói model tùy chọn/nâng cao hỗ trợ ngôn ngữ này."""
        code = lang_code.lower().split("-")[0].strip()
        defaults = set(self.get_default_packs_for_language(code))
        opts: List[str] = []

        if code == "vi":
            candidates = ["tts_piper_vi_25h", "asr_sensevoice", "asr_whisper_tiny", "asr_whisper_base", "mt_nllb_200", "mt_m2m100"]
        elif code == "en":
            candidates = ["tts_kokoro_base", "asr_sensevoice", "asr_funasr", "asr_whisper_tiny", "asr_whisper_base", "mt_nllb_200", "mt_m2m100"]
        else:
            candidates = []
            if code in ("zh", "ja", "ko", "yue"):
                candidates.append("asr_funasr")
            if code in FASTER_WHISPER_LANGUAGES:
                candidates.extend(["asr_whisper_tiny", "asr_whisper_base"])
            if code in NLLB_SUPPORTED_LANGUAGES:
                candidates.append("mt_nllb_200")
            if code in M2M100_SUPPORTED_LANGUAGES:
                candidates.append("mt_m2m100")
            if code in KOKORO_SUPPORTED_LANGUAGES:
                candidates.append("tts_kokoro_base")

        if code in HORIZON_88_LANGUAGES:
            candidates.append("punct_multi_truecase_base")

        for pid in candidates:
            if pid not in defaults and pid in MODEL_PACK_SPECS and pid not in opts:
                opts.append(pid)
        return opts

    def get_language_profile(self, lang_code: str) -> dict:
        """Trả về hồ sơ chi tiết (model mặc định, tùy chọn, thư viện, module hỗ trợ và trạng thái cài)."""
        code = lang_code.lower().split("-")[0].strip()
        label = self.lang_config.LANGUAGE_LABELS.get(code, ALL_LANGUAGE_NAMES.get(code, code))
        default_packs = self.get_default_packs_for_language(code)
        optional_packs = self.get_optional_packs_for_language(code)
        all_packs = default_packs + optional_packs

        asr_engines = list(self.lang_config.get_supported_asr_models_for_language(code).keys())
        mt_engines = [k for k, langs in self.lang_config.MT_MODEL_LANGUAGES.items() if code in langs and k != "auto"]
        tts_engines = [k for k, langs in self.lang_config.TTS_MODEL_LANGUAGES.items() if code in langs and k != "auto"]

        def _stage_ready(cat: str) -> Tuple[bool, bool]:
            # (ready_offline, has_offline_option)
            cat_packs = [p for p in all_packs if MODEL_PACK_SPECS[p].category == cat]
            if not cat_packs:
                if code == "en" and cat == "mt":
                    return True, True
                return False, False
            return any(self.is_pack_installed(p) for p in cat_packs), True

        asr_ready, asr_has_offline = _stage_ready("asr")
        mt_ready, mt_has_offline = _stage_ready("mt")
        tts_ready, tts_has_offline = _stage_ready("tts")

        missing_libs = self.get_missing_libraries(default_packs)
        installed_defaults = [p for p in default_packs if self.is_pack_installed(p)]
        missing_defaults = [p for p in default_packs if p not in installed_defaults]

        if not default_packs:
            overall = "cloud_only"
        elif not missing_defaults and not missing_libs:
            overall = "installed"
        elif installed_defaults or any(self.is_pack_installed(p) for p in optional_packs):
            overall = "partial"
        else:
            overall = "not_installed"

        # Tránh cộng trùng kích thước shared packs khi hiển thị nhanh theo ngôn ngữ
        installed_size_mb = round(sum(
            self.get_pack_disk_size_mb(p) for p in default_packs if self.is_pack_installed(p)
        ), 1)
        default_download_mb = round(sum(
            MODEL_PACK_SPECS[p].size_mb for p in missing_defaults
        ), 1)

        return {
            "code": code,
            "label": label,
            "is_core_9": code in CORE_LANGUAGE_ORDER,
            "is_default_bundle": code in DEFAULT_BUNDLED_LANGUAGES,
            "default_packs": default_packs,
            "optional_packs": optional_packs,
            "installed_defaults": installed_defaults,
            "missing_defaults": missing_defaults,
            "missing_libs": missing_libs,
            "asr_engines": [e for e in asr_engines if e != "auto"],
            "mt_engines": mt_engines,
            "tts_engines": tts_engines,
            "asr_ready": asr_ready,
            "asr_has_offline": asr_has_offline,
            "mt_ready": mt_ready,
            "mt_has_offline": mt_has_offline,
            "tts_ready": tts_ready,
            "tts_has_offline": tts_has_offline,
            "overall_status": overall,
            "installed_size_mb": installed_size_mb,
            "default_download_mb": default_download_mb,
        }

    def list_all_language_profiles(self, include_extended: bool = True) -> List[dict]:
        """Liệt kê hồ sơ các ngôn ngữ theo thứ tự ưu tiên: 9 core -> Argos/Offline mở rộng -> Cloud mở rộng."""
        ordered_codes = self.list_ordered_language_codes(include_extended=include_extended)
        profiles = [self.get_language_profile(c) for c in ordered_codes]
        self._persist_snapshot()
        return profiles

    def list_ordered_language_codes(self, include_extended: bool = True) -> List[str]:
        """Trả về thứ tự mã ngôn ngữ chuẩn (không tính profile nặng cho tới khi lọc xong)."""
        ordered_codes: List[str] = list(CORE_LANGUAGE_ORDER)
        if include_extended:
            offline_ext = sorted(
                set(ARGOS_SUPPORTED_LANGUAGES) | set(FASTER_WHISPER_LANGUAGES) | set(KOKORO_SUPPORTED_LANGUAGES)
            )
            for c in offline_ext:
                if c not in ordered_codes and c in self.lang_config.SUPPORTED_LANGUAGES:
                    ordered_codes.append(c)
            for c in ALL_SUPPORTED_LANGUAGE_CODES:
                if c not in ordered_codes and c in self.lang_config.SUPPORTED_LANGUAGES:
                    ordered_codes.append(c)
        return ordered_codes

    def can_safely_remove_pack(self, pack_id: str, excluding_lang: Optional[str] = None) -> Tuple[bool, List[str]]:
        """
        Kiểm tra xem một gói dùng chung có đang được ngôn ngữ đã cài khác sử dụng hay không.
        Trả về (can_remove, [danh_sach_lang_khac_dang_dung]).
        """
        spec = MODEL_PACK_SPECS.get(pack_id)
        if not spec or not spec.shared:
            return True, []

        ex = (excluding_lang or "").lower().split("-")[0].strip()
        other_users: List[str] = []
        for lang in spec.languages:
            if lang == ex:
                continue
            # Chỉ tính ngôn ngữ khác nếu ngôn ngữ đó có gói riêng/mặc định đang cài
            if lang in DEFAULT_BUNDLED_LANGUAGES:
                if any(self.is_pack_installed(p) for p in self.get_default_packs_for_language(lang) if not MODEL_PACK_SPECS[p].shared):
                    other_users.append(lang)
            else:
                argos_pid = f"mt_argos_{lang}"
                if argos_pid in MODEL_PACK_SPECS and self.is_pack_installed(argos_pid):
                    other_users.append(lang)
        return len(other_users) == 0, other_users

    def get_shared_packs(self) -> List[dict]:
        """Trả về thông tin tất cả các gói dùng chung / đa ngữ kèm trạng thái hiện tại."""
        shared_ids = [
            "vad_silero",
            "punct_multi_truecase_small",
            "punct_multi_truecase_base",
            "asr_sensevoice",
            "asr_whisper_tiny",
            "asr_whisper_base",
            "asr_funasr",
            "tts_kokoro_base",
            "mt_nllb_200",
            "mt_m2m100",
        ]
        items = []
        for pid in shared_ids:
            spec = MODEL_PACK_SPECS[pid]
            installed = self.is_pack_installed(pid)
            missing_libs = self.get_missing_libraries([pid])
            items.append({
                "pack_id": pid,
                "spec": spec,
                "installed": installed,
                "disk_size_mb": self.get_pack_disk_size_mb(pid) if installed else 0.0,
                "missing_libs": missing_libs,
            })
        return items

    def get_total_installed_models_mb(self) -> float:
        """Tính tổng dung lượng các model thực tế trên đĩa (tránh đếm trùng thư mục)."""
        self._ensure_snapshot_loaded()
        if self._total_models_mb_cache is not None:
            return self._total_models_mb_cache

        roots: List[Path] = []
        for p in [get_user_models_root(), get_base_dir() / "assets" / "models"]:
            if p.is_dir() and p not in roots:
                roots.append(p)

        total_bytes = 0
        seen: Set[Path] = set()
        for root in roots:
            for f in root.rglob("*"):
                if f.is_file():
                    rf = f.resolve()
                    if rf not in seen:
                        seen.add(rf)
                        total_bytes += f.stat().st_size
        total_mb = round(total_bytes / (1024 * 1024), 1)
        self._total_models_mb_cache = total_mb
        self._persist_snapshot()
        return total_mb

    # Ánh xạ metadata UI cho các card trong từng tab Module (ASR / MT / TTS)
    _MODULE_CARD_META: Dict[str, Dict[str, dict]] = {
        "M4_ASR": {
            "sherpa_zipformer": {
                "pack_ids": ["asr_zipformer_vi"],
                "description": "ASR chuyên biệt Tiếng Việt kháng nhiễu cao, độ trễ thấp.",
                "card_type": "single_pack",
            },
            "sherpa_zipformer_en": {
                "pack_ids": ["asr_zipformer_en"],
                "description": "ASR chuyên biệt Tiếng Anh RNN-T tốc độ cao.",
                "card_type": "single_pack",
            },
            "sherpa_sensevoice": {
                "pack_ids": ["asr_sensevoice"],
                "description": "Mô hình SenseVoice dùng chung cho Đông Á & Anh/Việt.",
                "card_type": "single_pack",
            },
            "faster_whisper": {
                "pack_ids": ["asr_whisper_tiny", "asr_whisper_base"],
                "description": "OpenAI Whisper INT8 (100 ngôn ngữ, hỗ trợ đa ngôn ngữ châu Âu & mở rộng).",
                "card_type": "multi_pack",
            },
            "funasr_onnx": {
                "pack_ids": ["asr_funasr"],
                "description": "Biến thể FunASR-ONNX Alibaba (nạp cục bộ nếu có model trên đĩa).",
                "card_type": "local_only",
            },
        },
        "M5_MT": {
            "argos": {
                "pack_ids": [],  # Điền động tất cả mt_argos_<lang>
                "description": "Engine dịch offline mặc định; tự động dịch trực tiếp hoặc bắc cầu qua English.",
                "card_type": "argos",
            },
            "nllb": {
                "pack_ids": ["mt_nllb_200"],
                "description": "Dịch đa ngữ trực tiếp 200+ ngôn ngữ không qua trung gian (600M INT8).",
                "card_type": "single_pack",
            },
            "m2m100": {
                "pack_ids": ["mt_m2m100"],
                "description": "Mô hình đa ngữ M2M-100 418M INT8 (nhận diện bản cục bộ nếu có trên đĩa).",
                "card_type": "local_only",
            },
            "marian_ct2": {
                "pack_ids": [],
                "description": "Hỗ trợ các cặp mô hình MarianMT / OPUS-MT chuyển đổi sang CTranslate2 cục bộ.",
                "card_type": "runtime_lib",
                "check_module": "ctranslate2",
            },
            "bergamot": {
                "pack_ids": [],
                "description": "Engine dịch nhanh phía client Project Bergamot (yêu cầu gói bergamot).",
                "card_type": "runtime_lib",
                "check_module": "bergamot",
            },
            "deepl": {
                "pack_ids": [],
                "description": "Dịch thuật chất lượng cao qua DeepL Free API (cần API Key).",
                "card_type": "cloud_api",
                "cloud_service": "deepl",
            },
            "google_api": {
                "pack_ids": [],
                "description": "Google Translate API trực tuyến (không cần tải model hay API Key).",
                "card_type": "cloud_api",
                "cloud_service": "google_free",
            },
        },
        "M6_TTS": {
            "piper": {
                "pack_ids": ["tts_piper_vi_vais", "tts_piper_vi_25h", "tts_piper_en_lessac"],
                "description": "Tổng hợp giọng nói ONNX siêu nhẹ cho Tiếng Việt & Tiếng Anh.",
                "card_type": "multi_pack",
            },
            "sherpa": {
                "pack_ids": ["tts_piper_vi_vais", "tts_piper_vi_25h", "tts_piper_en_lessac"],
                "description": "Runtime Sherpa-ONNX C++ dùng chung bộ giọng Piper ONNX trên đĩa.",
                "card_type": "shared_voice_runtime",
            },
            "kokoro": {
                "pack_ids": ["tts_kokoro_base"],
                "description": "Giọng đọc tự nhiên Kokoro-82M ONNX hỗ trợ đa ngôn ngữ offline.",
                "card_type": "single_pack",
            },
            "edge_tts": {
                "pack_ids": [],
                "description": "Giọng Neural Microsoft Edge-TTS trực tuyến miễn phí (không cần API Key).",
                "card_type": "cloud_api",
                "cloud_service": "edge_tts",
            },
            "google_tts": {
                "pack_ids": [],
                "description": "Google Cloud TTS Neural2 / Chirp3 hoặc fallback gTTS trực tuyến.",
                "card_type": "cloud_api",
                "cloud_service": "google_tts",
            },
            "elevenlabs": {
                "pack_ids": [],
                "description": "Giọng AI tự nhiên Flash v2.5 qua ElevenLabs Cloud API (cần API Key).",
                "card_type": "cloud_api",
                "cloud_service": "elevenlabs",
            },
        },
    }

    def get_module_engine_cards(
        self,
        module_key: str,
        cloud_status: Optional[Dict[str, bool]] = None,
    ) -> List[dict]:
        """Trả về dữ liệu chuẩn hóa cho lưới card Thư viện / API / Model của module (M4_ASR, M5_MT, M6_TTS)."""
        engines = MODULE_CAPABILITY_MATRIX.get(module_key, {})
        meta_map = self._MODULE_CARD_META.get(module_key, {})
        cards: List[dict] = []

        for eng_key, info in engines.items():
            meta = meta_map.get(eng_key, {})
            card_type = meta.get("card_type", "single_pack")
            if eng_key == "argos":
                pack_ids = [f"mt_argos_{c}" for c in ARGOS_SUPPORTED_LANGUAGES if c != "en" and f"mt_argos_{c}" in MODEL_PACK_SPECS]
            else:
                pack_ids = [pid for pid in meta.get("pack_ids", []) if pid in MODEL_PACK_SPECS]

            libs = list(info.get("libs", []))
            missing_libs = [lk for lk in libs if not self.is_library_installed(lk)]
            installed_packs = [pid for pid in pack_ids if self.is_pack_installed(pid)]

            disk_mb = 0.0
            for pid in installed_packs:
                disk_mb += self.get_pack_disk_size_mb(pid)
            disk_mb = round(disk_mb, 1)

            est_mb = round(sum(MODEL_PACK_SPECS[pid].size_mb for pid in pack_ids), 1)
            if card_type == "argos":
                est_mb = 150.0  # Mỗi cặp en<->lang ~150MB

            cloud_service = meta.get("cloud_service", "")
            cloud_configured: Optional[bool] = None
            if not info.get("offline", True):
                if cloud_service in ("google_free", "edge_tts"):
                    cloud_configured = True
                elif cloud_status and cloud_service in cloud_status:
                    cloud_configured = bool(cloud_status[cloud_service])
                else:
                    cloud_configured = False
                status_state = "cloud_ready" if cloud_configured else "cloud_no_key"
            elif card_type == "runtime_lib":
                mod_name = meta.get("check_module", "")
                lib_ok = (len(missing_libs) == 0) and (
                    not mod_name or importlib.util.find_spec(mod_name) is not None
                )
                status_state = "installed" if lib_ok else "missing_lib"
            elif missing_libs and not installed_packs:
                status_state = "missing_lib"
            elif pack_ids:
                if card_type in ("argos", "multi_pack", "shared_voice_runtime"):
                    if len(installed_packs) == len(pack_ids) and not missing_libs:
                        status_state = "installed"
                    elif installed_packs:
                        status_state = "partial"
                    else:
                        status_state = "not_installed"
                else:
                    status_state = "installed" if (installed_packs and not missing_libs) else ("partial" if installed_packs else "not_installed")
            else:
                status_state = "installed" if not missing_libs else "missing_lib"

            cards.append({
                "module_key": module_key,
                "engine_key": eng_key,
                "label": info["label"],
                "description": meta.get("description", ""),
                "offline": bool(info.get("offline", True)),
                "languages": list(info.get("languages", [])),
                "libs": libs,
                "missing_libs": missing_libs,
                "pack_ids": pack_ids,
                "installed_packs": installed_packs,
                "disk_size_mb": disk_mb,
                "est_size_mb": est_mb,
                "card_type": card_type,
                "cloud_service": cloud_service,
                "cloud_configured": cloud_configured,
                "status_state": status_state,
            })

        return cards

    @staticmethod
    def get_library_disk_size_mb(lib_key: str) -> float:
        """Tính dung lượng thực tế trên đĩa (MB) của thư viện Python đã cài đặt."""
        if lib_key in LanguagePackRegistry._lib_size_cache:
            return LanguagePackRegistry._lib_size_cache[lib_key]
        lspec = LIBRARY_SPECS.get(lib_key)
        if not lspec:
            return 0.0
        total_bytes = 0
        seen: Set[Path] = set()
        for mod in lspec.import_names:
            try:
                spec = importlib.util.find_spec(mod)
                if spec is None:
                    continue
                if spec.submodule_search_locations:
                    for loc in spec.submodule_search_locations:
                        p = Path(loc)
                        if p.is_dir():
                            for f in p.rglob("*"):
                                if f.is_file():
                                    rf = f.resolve()
                                    if rf not in seen:
                                        seen.add(rf)
                                        total_bytes += f.stat().st_size
                elif spec.origin and spec.origin.endswith(".py"):
                    p = Path(spec.origin)
                    if p.is_file():
                        rf = p.resolve()
                        if rf not in seen:
                            seen.add(rf)
                            total_bytes += p.stat().st_size
            except Exception:
                pass
        size_mb = round(total_bytes / (1024 * 1024), 1) if total_bytes > 0 else lspec.approx_size_mb
        LanguagePackRegistry._lib_size_cache[lib_key] = size_mb
        return size_mb

    def get_installed_summary(self, ready_only: bool = True) -> dict:
        """Tổng hợp các Model AI & Thư viện đã cài đặt (mặc định chỉ lấy thành phần sẵn sàng chạy trong app)."""
        installed_packs: List[dict] = []
        for pid, spec in MODEL_PACK_SPECS.items():
            if not self.is_pack_installed(pid):
                continue
            missing_libs = self.get_missing_libraries([pid])
            if ready_only and missing_libs:
                continue
            installed_packs.append({
                "pack_id": pid,
                "spec": spec,
                "disk_size_mb": self.get_pack_disk_size_mb(pid),
                "missing_libs": missing_libs,
            })

        cat_order = {"asr": 0, "mt": 1, "tts": 2, "vad": 3, "punct": 4}
        installed_packs.sort(key=lambda item: (cat_order.get(item["spec"].category, 9), item["spec"].name))

        ready_lib_keys: Set[str] = set()
        for item in installed_packs:
            ready_lib_keys.update(item["spec"].required_libs)
            if item["spec"].category == "tts" and item["spec"].engine == "piper":
                ready_lib_keys.add("sherpa_onnx")

        installed_libs: List[dict] = []
        for lib_key, lspec in LIBRARY_SPECS.items():
            if not self.is_library_installed(lib_key):
                continue
            if ready_only and lib_key not in ready_lib_keys:
                continue
            installed_libs.append({
                "lib_key": lib_key,
                "spec": lspec,
                "disk_size_mb": self.get_library_disk_size_mb(lib_key),
            })

        return {
            "packs": installed_packs,
            "libraries": installed_libs,
            "total_mb": self.get_total_installed_models_mb(),
        }


