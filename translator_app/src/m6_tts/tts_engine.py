"""
Module M6: Tổng hợp giọng nói (Text-to-Speech - TTS)
Facade Layer tương thích ngược 100% với PipelineCoordinator và UI.
Hỗ trợ chuyển đổi đa tầng: Piper TTS (Offline) -> Kokoro-82M (Offline) -> Edge-TTS (Cloud Fallback).
AI Audio Translator (SOICT / HUST)
"""

import time
import logging
from typing import Tuple, Optional, Generator
import numpy as np

from .base import TTSConfig, TTSAudioChunk
from .manager import UnifiedTTSManager

logger = logging.getLogger("M6_TTS_Engine")


class TextToSpeechEngine:
    """
    Facade bọc UnifiedTTSManager, duy trì API synthesize(text, lang, voice_id) -> (pcm, sr, dur)
    cho controller.py và UI của ứng dụng desktop.
    """

    def __init__(self, models_dir: Optional[str] = None, catalog_path: Optional[str] = None):
        self.manager = UnifiedTTSManager(models_dir=models_dir, catalog_path=catalog_path)
        self.last_error: Optional[str] = None
        self.default_voices = {
            "en": "en_US-lessac-medium",
            "vi": "vi_VN-csa-medium",
            "ja": "ja_JP-kokoro-yuki",
            "zh": "zh-CN-XiaoxiaoNeural"
        }

    @property
    def active_engine_name(self) -> str:
        """Tên engine TTS đang được kích hoạt thực tế."""
        return getattr(self.manager, "active_engine_name", "TTS")

    def synthesize(
        self,
        text: str,
        lang: str,
        voice_id: Optional[str] = None,
        speed: float = 1.0,
        engine: Optional[str] = "auto"
    ) -> Tuple[np.ndarray, int, float]:
        """
        Tổng hợp giọng nói từ văn bản.
        Trả về (waveform_float32, sample_rate, duration_seconds).
        Nếu không tạo được âm thanh, trả về mảng float32 rỗng.
        """
        start_t = time.time()
        self.last_error = None
        text_clean = text.strip()
        if not text_clean:
            return np.zeros(0, dtype=np.float32), 24000, 0.0

        target_voice = voice_id or self.default_voices.get(lang, "en-US-JennyNeural")

        config = TTSConfig(
            voice_id=target_voice,
            language=lang,
            engine=engine or "auto",
            speed=speed
        )

        try:
            pcm, sr = self.manager.synthesize(text_clean, config)
            self.last_error = getattr(self.manager, "last_error", None)
            duration = time.time() - start_t
            return pcm, sr, duration
        except Exception as e:
            self.last_error = str(e)
            logger.error(f"[M6 Facade] Lỗi tổng hợp TTS: {e}")
            duration = time.time() - start_t
            return np.zeros(0, dtype=np.float32), 24000, duration

    def synthesize_stream(
        self,
        text: str,
        lang: str,
        voice_id: Optional[str] = None,
        speed: float = 1.0,
        engine: Optional[str] = "auto"
    ) -> Generator[TTSAudioChunk, None, None]:
        """Tổng hợp stream âm thanh theo từng chunk nhỏ."""
        target_voice = voice_id or self.default_voices.get(lang, "en-US-JennyNeural")
        config = TTSConfig(
            voice_id=target_voice,
            language=lang,
            engine=engine or "auto",
            speed=speed
        )
        yield from self.manager.synthesize_stream(text, config)
