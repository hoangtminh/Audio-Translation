"""
Module M4: ASR SpeechRecognizer Adapter (Backwards Compatibility)
Preserves the legacy SpeechRecognizer API while integrating with ASREngineFactory.
"""

import threading
from typing import Optional, Tuple
import numpy as np

from src.m4_asr.engine_factory import ASREngineFactory
from src.m4_asr.base_engine import BaseASREngine, ASRResult


class SpeechRecognizer:
    """
    Adapter tương thích ngược với API cũ:
    SpeechRecognizer(model_size=..., device=..., compute_type=...)
    Hỗ trợ lazy loading (chỉ nạp mô hình ONNX/CT2 khi thực sự nhận diện hoặc chuyển engine).
    """

    def __init__(
        self,
        engine_name: str = "auto",
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        download_root: Optional[str] = None,
        hf_token: Optional[str] = None,
        lazy: bool = True,
    ):
        self.engine_name = engine_name
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.download_root = download_root
        self.hf_token = hf_token

        self._lock = threading.RLock()
        self._active_engine: Optional[BaseASREngine] = None
        self._current_src_lang = "vi"
        if not lazy:
            self._load_engine()

    def _load_engine(self):
        with self._lock:
            self._active_engine = ASREngineFactory.create_engine(
                engine_name=self.engine_name,
                src_lang=self._current_src_lang,
                model_size=self.model_size
            )

    def ensure_loaded(self, language: Optional[str] = None) -> bool:
        """Đảm bảo engine ASR đã sẵn sàng trên RAM (chỉ nạp một lần theo yêu cầu)."""
        with self._lock:
            if language and self._current_src_lang != language and self.engine_name == "auto":
                self._current_src_lang = language
                self._load_engine()
            elif not self._active_engine or not self._active_engine.is_available:
                self._load_engine()
            return self.is_loaded

    def set_engine(self, engine_name: str, src_lang: Optional[str] = None):
        """Thay đổi engine ASR hoặc ngôn ngữ nguồn (nạp mới khi chuyển engine hoặc khi đã nạp)."""
        with self._lock:
            self.engine_name = engine_name
            if src_lang:
                self._current_src_lang = src_lang
            if self._active_engine is not None:
                self._load_engine()

    @property
    def is_loaded(self) -> bool:
        return self._active_engine is not None and self._active_engine.is_available

    @property
    def active_engine_name(self) -> str:
        if self._active_engine:
            return self._active_engine.name
        key = ASREngineFactory._resolve_engine_key(self.engine_name, self._current_src_lang)
        return ASREngineFactory.get_supported_engines().get(key, key)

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
        self.ensure_loaded(language=language)

        if self._active_engine and self._active_engine.is_available:
            result: ASRResult = self._active_engine.transcribe(
                audio_data=audio_pcm,
                sample_rate=sample_rate,
                language=language
            )
            asr_duration_sec = result.latency_ms / 1000.0
            return result.text, asr_duration_sec

        return "", 0.0
