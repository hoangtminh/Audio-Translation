"""
Module M6: Kokoro-82M Engine (ONNX Runtime)
AI Audio Translator (SOICT / HUST)
"""

import os
import queue
import asyncio
import threading
import logging
from typing import Generator
import numpy as np

from .base import BaseTTSEngine, TTSAudioChunk, TTSConfig

logger = logging.getLogger("KokoroTTS")


class KokoroONNXEngine(BaseTTSEngine):
    """
    Engine Kokoro-82M qua kokoro-onnx.
    Tạo ra giọng nói tự nhiên hàng đầu, hỗ trợ đa giọng nói thông qua vector embedding (.bin).
    """

    def __init__(self, model_path: str, voices_dir: str):
        self.model_path = str(model_path)
        self.voices_dir = str(voices_dir)
        self._kokoro = None
        self._lock = threading.Lock()

    def _ensure_model_loaded(self):
        with self._lock:
            if self._kokoro is None:
                from kokoro_onnx import Kokoro
                if not os.path.isfile(self.model_path):
                    raise FileNotFoundError(f"Chưa có tệp mô hình Kokoro: {self.model_path}")
                self._kokoro = Kokoro(self.model_path, voices_path=self.voices_dir)

    def is_voice_available(self, voice_id: str) -> bool:
        voice_bin = os.path.join(self.voices_dir, f"{voice_id}.bin")
        return os.path.isfile(self.model_path) and os.path.isfile(voice_bin)

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        text_clean = text.strip()
        if not text_clean:
            return

        self._ensure_model_loaded()
        sample_rate = 24000
        safe_speed = max(0.5, min(config.speed, 2.0))

        # Ánh xạ ngôn ngữ chuẩn cho kokoro (ví dụ: en-us, ja, zh...)
        lang = config.language.lower()
        if lang == "en":
            lang = "en-us"

        chunk_queue = queue.Queue()

        def _run_stream():
            async def _consume():
                try:
                    async_stream = self._kokoro.create_stream(
                        text=text_clean,
                        voice=config.voice_id,
                        speed=safe_speed,
                        lang=lang
                    )
                    async for samples, sr in async_stream:
                        chunk_queue.put((samples.astype(np.float32), sr))
                except Exception as e:
                    chunk_queue.put(e)
                finally:
                    chunk_queue.put(None)

            asyncio.run(_consume())

        worker_thread = threading.Thread(target=_run_stream, daemon=True)
        worker_thread.start()

        while True:
            item = chunk_queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                raise item
            samples, sr = item
            if len(samples) > 0:
                yield TTSAudioChunk(
                    pcm_data=samples,
                    sample_rate=sr,
                    is_last=False
                )

        yield TTSAudioChunk(
            pcm_data=np.array([], dtype=np.float32),
            sample_rate=sample_rate,
            is_last=True
        )

    def synthesize(self, text: str, config: TTSConfig) -> tuple[np.ndarray, int]:
        text_clean = text.strip()
        if not text_clean:
            return np.array([], dtype=np.float32), 24000

        self._ensure_model_loaded()
        safe_speed = max(0.5, min(config.speed, 2.0))
        lang = config.language.lower()
        if lang == "en":
            lang = "en-us"

        samples, sr = self._kokoro.create(
            text=text_clean,
            voice=config.voice_id,
            speed=safe_speed,
            lang=lang
        )
        return samples.astype(np.float32), sr

