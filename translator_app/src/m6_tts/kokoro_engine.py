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

    VOICE_ALIAS_MAP = {
        "ja_JP-kokoro-yuki": "jf_alpha",
    }

    def __init__(self, model_path: str, voices_dir: str, extra_dirs: list | None = None):
        self.model_path = str(model_path)
        self.voices_dir = str(voices_dir)
        self.search_dirs = [self.voices_dir]
        for d in (extra_dirs or []):
            sd = str(d)
            if sd not in self.search_dirs:
                self.search_dirs.append(sd)
        self._kokoro = None
        self._lock = threading.Lock()

    def reload(self):
        """Giải phóng model Kokoro đã nạp để kiểm tra lại trên đĩa."""
        with self._lock:
            self._kokoro = None

    def _resolve_model_file(self) -> str:
        if os.path.isfile(self.model_path):
            return self.model_path
        for d in self.search_dirs:
            for fname in ("kokoro-v1.0.onnx", "kokoro-v0_19.onnx"):
                cand = os.path.join(d, fname)
                if os.path.isfile(cand):
                    return cand
        return self.model_path

    def _resolve_voices_file(self) -> str:
        if os.path.isfile(self.voices_dir):
            return self.voices_dir
        for d in self.search_dirs:
            combined = os.path.join(d, "voices-v1.0.bin")
            if os.path.isfile(combined):
                return combined
        return self.voices_dir

    def _resolve_voice_id(self, voice_id: str) -> str:
        vid = (voice_id or "").strip()
        return self.VOICE_ALIAS_MAP.get(vid, vid or "af_bella")

    def _ensure_model_loaded(self):
        with self._lock:
            if self._kokoro is None:
                from kokoro_onnx import Kokoro
                resolved_model = self._resolve_model_file()
                if not os.path.isfile(resolved_model):
                    raise FileNotFoundError(f"Chưa có tệp mô hình Kokoro: {resolved_model}")
                voices_file = self._resolve_voices_file()
                if not os.path.isfile(voices_file):
                    raise FileNotFoundError(f"Chưa có tệp giọng Kokoro: {voices_file}")
                self._kokoro = Kokoro(resolved_model, voices_path=voices_file)

    def is_voice_available(self, voice_id: str) -> bool:
        if not os.path.isfile(self._resolve_model_file()):
            return False
        voices_file = self._resolve_voices_file()
        if os.path.isfile(voices_file):
            return True
        resolved = self._resolve_voice_id(voice_id)
        return any(os.path.isfile(os.path.join(d, f"{resolved}.bin")) for d in self.search_dirs)

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        text_clean = text.strip()
        if not text_clean:
            return

        self._ensure_model_loaded()
        sample_rate = 24000
        safe_speed = max(0.5, min(config.speed, 2.0))

        # Ánh xạ ngôn ngữ chuẩn cho kokoro (ví dụ: en-us, fr-fr, ja, zh...)
        lang_raw = config.language.lower().split("-")[0]
        lang = {"en": "en-us", "fr": "fr-fr"}.get(lang_raw, lang_raw)

        chunk_queue = queue.Queue()

        def _run_stream():
            async def _consume():
                try:
                    async_stream = self._kokoro.create_stream(
                        text=text_clean,
                        voice=self._resolve_voice_id(config.voice_id),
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

