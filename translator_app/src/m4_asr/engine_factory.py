"""
Module M4: Factory & Dispatcher for ASR Engines
Coordinates model loading and dynamic engine switching based on user settings and language.
"""

import logging
from typing import Dict, Optional

from src.core.config import normalize_lang_code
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
    _EAST_ASIAN_LANGS = ("zh", "ja", "ko", "yue", "zt")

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
        lang = normalize_lang_code(src_lang or "vi")
        if not engine_name or engine_name == "auto":
            if lang == "vi":
                return "sherpa_zipformer"
            if lang == "en":
                return "sherpa_zipformer_en"
            if lang in cls._EAST_ASIAN_LANGS:
                return "sherpa_sensevoice"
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
        lang = normalize_lang_code(src_lang or "vi")
        if engine_key == "sherpa_sensevoice":
            lang_code = lang if lang in ("en", "zh", "ja", "ko", "yue") else "auto"
            return SherpaSenseVoiceEngine(
                model_dir=get_sherpa_sensevoice_dir(),
                language=lang_code,
                num_threads=num_threads,
            )

        if engine_key == "funasr_onnx":
            return FunASRONNXEngine(model_dir=get_funasr_model_dir(), quantize=True)

        if engine_key == "faster_whisper":
            return FasterWhisperEngine(model_size=model_size, device="cpu", compute_type="int8")

        zf_lang = "en" if (engine_key == "sherpa_zipformer_en" or (engine_key != "sherpa_zipformer" and lang == "en")) else "vi"
        return SherpaZipformerEngine(
            model_dir=get_sherpa_zipformer_dir(zf_lang),
            num_threads=num_threads,
            language=zf_lang,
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
        lang = normalize_lang_code(src_lang or "vi")
        if lang == "en":
            chain = ["sherpa_zipformer_en", "sherpa_sensevoice", "faster_whisper", "sherpa_zipformer"]
        elif lang in cls._EAST_ASIAN_LANGS:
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
