"""
Module M4: Factory & Dispatcher for ASR Engines
Coordinates model loading and dynamic engine switching based on user settings and language.
"""

import logging
from typing import Dict, Optional

from src.core.paths import (
    get_sherpa_zipformer_dir,
    get_sherpa_sensevoice_dir,
    get_funasr_model_dir,
)
from src.m4_asr.base_engine import BaseASREngine
from src.m4_asr.sherpa_zipformer_engine import SherpaZipformerEngine
from src.m4_asr.sherpa_sensevoice_engine import SherpaSenseVoiceEngine
from src.m4_asr.funasr_onnx_engine import FunASRONNXEngine
from src.m4_asr.whisper_engine import FasterWhisperEngine


class ASREngineFactory:
    """Bộ điều phối nạp và quản lý vòng đời ASR Engine theo cấu hình."""

    _cached_engines: Dict[str, BaseASREngine] = {}

    @classmethod
    def clear_cache(cls):
        """Xóa cache các ASR Engine đã nạp để buộc nạp lại model mới sau khi cài/gỡ."""
        cls._cached_engines.clear()

    @classmethod
    def get_supported_engines(cls) -> Dict[str, str]:
        """Danh sách các engine hỗ trợ hiển thị trên UI."""
        return {
            "auto": "Tự động (Tối ưu theo ngôn ngữ)",
            "sherpa_zipformer": "Sherpa Zipformer (Tiếng Việt - Chống nhiễu)",
            "sherpa_zipformer_en": "Sherpa Zipformer (Tiếng Anh - Chống nhiễu)",
            "sherpa_sensevoice": "Sherpa SenseVoice (Đa ngôn ngữ - Siêu nhanh)",
            "faster_whisper": "Faster-Whisper (OpenAI Whisper int8)",
            "funasr_onnx": "FunASR-ONNX (SenseVoice Alibaba)",
        }

    @classmethod
    def create_engine(
        cls,
        engine_name: str = "auto",
        src_lang: str = "vi",
        model_size: str = "base",
        num_threads: int = 2,
        use_cache: bool = True
    ) -> BaseASREngine:
        """
        Khởi tạo hoặc lấy Engine từ cache phù hợp với cấu hình:
        - engine_name: "auto" | "sherpa_zipformer" | "sherpa_zipformer_en" | "sherpa_sensevoice" | "faster_whisper" | "funasr_onnx"
        - src_lang: "vi" | "en" | "zh" | "ja" ...
        """
        target_engine_key = cls._resolve_engine_key(engine_name, src_lang)

        if use_cache and target_engine_key in cls._cached_engines:
            cached = cls._cached_engines[target_engine_key]
            if cached.is_available:
                return cached

        engine = cls._instantiate_engine(target_engine_key, src_lang, model_size, num_threads)

        # Nếu engine được chọn không khả dụng, fallback tự động
        if not engine.is_available:
            logging.warning(
                f"[ASR Factory] Engine '{target_engine_key}' không khả dụng. Đang tìm engine dự phòng..."
            )
            fallback_engine = cls._fallback_engine(target_engine_key, src_lang, model_size, num_threads)
            if fallback_engine and fallback_engine.is_available:
                engine = fallback_engine

        if use_cache and engine.is_available:
            cls._cached_engines[target_engine_key] = engine

        return engine

    @classmethod
    def _resolve_engine_key(cls, engine_name: str, src_lang: str) -> str:
        lang = (src_lang or "vi").lower().split("-")[0].strip()
        if not engine_name or engine_name == "auto":
            # Chiến lược Auto:
            # Tiếng Việt -> Sherpa Zipformer Tiếng Việt
            if lang == "vi":
                return "sherpa_zipformer"
            # Tiếng Anh -> Sherpa Zipformer Tiếng Anh chuyên biệt
            if lang == "en":
                return "sherpa_zipformer_en"
            # Nhóm Đông Á (zh, ja, ko, yue) -> Sherpa SenseVoice
            if lang in ("zh", "ja", "ko", "yue", "zt"):
                return "sherpa_sensevoice"
            # Các ngôn ngữ châu Âu & còn lại (fr, de, es, ru, ...) -> Faster-Whisper
            return "faster_whisper"

        if engine_name == "sherpa_zipformer" and lang == "en":
            return "sherpa_zipformer_en"
        if engine_name == "sherpa_zipformer_en" and lang == "vi":
            return "sherpa_zipformer"
        return engine_name

    @classmethod
    def _instantiate_engine(
        cls,
        engine_key: str,
        src_lang: str,
        model_size: str,
        num_threads: int
    ) -> BaseASREngine:
        if engine_key == "sherpa_zipformer":
            return SherpaZipformerEngine(
                model_dir=get_sherpa_zipformer_dir("vi"),
                num_threads=num_threads,
                language="vi"
            )

        elif engine_key == "sherpa_zipformer_en":
            return SherpaZipformerEngine(
                model_dir=get_sherpa_zipformer_dir("en"),
                num_threads=num_threads,
                language="en"
            )

        elif engine_key == "sherpa_sensevoice":
            lang_code = "auto" if src_lang not in ["en", "zh", "ja", "ko", "yue"] else src_lang
            return SherpaSenseVoiceEngine(
                model_dir=get_sherpa_sensevoice_dir(),
                language=lang_code,
                num_threads=num_threads
            )

        elif engine_key == "funasr_onnx":
            return FunASRONNXEngine(
                model_dir=get_funasr_model_dir(),
                quantize=True
            )

        elif engine_key == "faster_whisper":
            return FasterWhisperEngine(
                model_size=model_size,
                device="cpu",
                compute_type="int8"
            )

        else:
            # Mặc định về Sherpa Zipformer theo ngôn ngữ nguồn
            is_en = (src_lang or "").lower().startswith("en")
            return SherpaZipformerEngine(
                model_dir=get_sherpa_zipformer_dir("en" if is_en else "vi"),
                num_threads=num_threads,
                language="en" if is_en else "vi"
            )

    @classmethod
    def _fallback_engine(
        cls,
        failed_key: str,
        src_lang: str,
        model_size: str,
        num_threads: int
    ) -> Optional[BaseASREngine]:
        """Thử lần lượt các engine dự phòng."""
        lang = (src_lang or "vi").lower().split("-")[0].strip()
        if lang.startswith("en"):
            chain = ["sherpa_zipformer_en", "sherpa_sensevoice", "faster_whisper", "sherpa_zipformer"]
        elif lang in ("zh", "ja", "ko", "yue", "zt"):
            chain = ["sherpa_sensevoice", "funasr_onnx", "faster_whisper"]
        elif lang == "vi":
            chain = ["sherpa_zipformer", "sherpa_sensevoice", "faster_whisper", "sherpa_zipformer_en"]
        else:
            chain = ["faster_whisper", "sherpa_sensevoice"]
        if failed_key in chain:
            chain.remove(failed_key)

        for candidate_key in chain:
            candidate = cls._instantiate_engine(candidate_key, src_lang, model_size, num_threads)
            if candidate.is_available:
                logging.info(f"[ASR Factory] Fallback thành công sang: {candidate.name}")
                return candidate

        return None
