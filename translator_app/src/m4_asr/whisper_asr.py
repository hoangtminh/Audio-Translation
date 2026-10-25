"""
Module M4: ASR SpeechRecognizer Adapter (Backwards Compatibility)
Preserves the legacy SpeechRecognizer API while integrating with ASREngineFactory.
"""

from typing import Optional, Tuple
import numpy as np

from src.m4_asr.engine_factory import ASREngineFactory
from src.m4_asr.base_engine import BaseASREngine, ASRResult


class SpeechRecognizer:
    """
    Adapter tương thích ngược với API cũ:
    SpeechRecognizer(model_size=..., device=..., compute_type=...)
    Hỗ trợ chuyển đổi engine linh hoạt thông qua ASREngineFactory.
    """

    def __init__(
        self,
        engine_name: str = "auto",
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        download_root: Optional[str] = None,
        hf_token: Optional[str] = None
    ):
        self.engine_name = engine_name
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.download_root = download_root
        self.hf_token = hf_token

        self._active_engine: Optional[BaseASREngine] = None
        self._current_src_lang = "vi"
        self._load_engine()

    def _load_engine(self):
        self._active_engine = ASREngineFactory.create_engine(
            engine_name=self.engine_name,
            src_lang=self._current_src_lang,
            model_size=self.model_size
        )

    def set_engine(self, engine_name: str, src_lang: Optional[str] = None):
        """Thay đổi engine ASR hoặc ngôn ngữ nguồn đang hoạt động."""
        self.engine_name = engine_name
        if src_lang:
            self._current_src_lang = src_lang
        self._load_engine()

    @property
    def is_loaded(self) -> bool:
        return self._active_engine is not None and self._active_engine.is_available

    @property
    def active_engine_name(self) -> str:
        if self._active_engine:
            return self._active_engine.name
        return "None"

    def transcribe(
        self,
        audio_pcm: np.ndarray,
        sample_rate: int = 16000,
        language: str = "vi"
    ) -> Tuple[str, float]:
        """
        Nhận mảng audio float32 16kHz thật, trả về (transcribed_text, asr_duration_sec).
        Tương thích 100% với chữ ký hàm cũ của SpeechRecognizer.
        """
        if self._current_src_lang != language and self.engine_name == "auto":
            self._current_src_lang = language
            self._load_engine()

        if not self._active_engine or not self._active_engine.is_available:
            self._load_engine()

        if self._active_engine and self._active_engine.is_available:
            result: ASRResult = self._active_engine.transcribe(
                audio_data=audio_pcm,
                sample_rate=sample_rate,
                language=language
            )
            asr_duration_sec = result.latency_ms / 1000.0
            return result.text, asr_duration_sec

        return "", 0.0
