"""
Module M6: Piper TTS Engine (ONNX Runtime)
AI Audio Translator (SOICT / HUST)
"""

import os
import logging
import threading
from typing import Dict, Generator, Tuple, Any
import numpy as np

from .base import BaseTTSEngine, TTSAudioChunk, TTSConfig

logger = logging.getLogger("PiperTTS")

_PIPER_CACHE_LOCK = threading.Lock()
_SHARED_VOICE_CACHE: Dict[Tuple[str, str], Any] = {}


class PiperTTSEngine(BaseTTSEngine):
    """
    Engine TTS cục bộ sử dụng Piper TTS qua ONNX Runtime.
    Không yêu cầu PyTorch, tiêu thụ RAM thấp (<200MB).
    """

    def __init__(self, models_dir: str, extra_dirs: list | None = None):
        self.models_dir = str(models_dir)
        self.search_dirs = [self.models_dir]
        for d in (extra_dirs or []):
            sd = str(d)
            if sd not in self.search_dirs:
                self.search_dirs.append(sd)
        self._loaded_voices: dict = {}

    def reload(self):
        """Xóa cache voice đã nạp để đọc lại từ đĩa sau khi cài/gỡ."""
        self._loaded_voices.clear()
        with _PIPER_CACHE_LOCK:
            _SHARED_VOICE_CACHE.clear()

    def _get_model_paths(self, voice_id: str) -> tuple[str, str]:
        for base_dir in self.search_dirs:
            onnx_file = os.path.join(base_dir, f"{voice_id}.onnx")
            json_file = os.path.join(base_dir, f"{voice_id}.onnx.json")
            if os.path.isfile(onnx_file) and os.path.isfile(json_file):
                return onnx_file, json_file
        onnx_file = os.path.join(self.models_dir, f"{voice_id}.onnx")
        json_file = os.path.join(self.models_dir, f"{voice_id}.onnx.json")
        return onnx_file, json_file

    def is_voice_available(self, voice_id: str) -> bool:
        onnx_path, json_path = self._get_model_paths(voice_id)
        return os.path.isfile(onnx_path) and os.path.isfile(json_path)

    def _load_voice(self, voice_id: str):
        if voice_id in self._loaded_voices:
            return self._loaded_voices[voice_id]

        onnx_path, json_path = self._get_model_paths(voice_id)
        if not self.is_voice_available(voice_id):
            raise FileNotFoundError(f"Không tìm thấy file model cho giọng: {voice_id} tại {self.models_dir}")

        cache_key = (onnx_path, json_path)
        with _PIPER_CACHE_LOCK:
            cached = _SHARED_VOICE_CACHE.get(cache_key)
        if cached is not None:
            self._loaded_voices[voice_id] = cached
            return cached

        from piper import PiperVoice
        voice = PiperVoice.load(onnx_path, config_path=json_path)
        self._loaded_voices[voice_id] = voice
        with _PIPER_CACHE_LOCK:
            _SHARED_VOICE_CACHE[cache_key] = voice
        return voice

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        text_clean = text.strip()
        if not text_clean:
            return

        voice = self._load_voice(config.voice_id)

        # Chuyển đổi tốc độ sang length_scale (tỷ lệ nghịch)
        safe_speed = max(0.5, min(config.speed, 2.0))
        length_scale = 1.0 / safe_speed

        from piper.config import SynthesisConfig
        synth_config = SynthesisConfig(
            length_scale=length_scale,
            volume=config.volume,
            noise_scale=0.667,
            noise_w_scale=0.8
        )

        sample_rate = voice.config.sample_rate

        # Thu thập luồng raw audio từ PiperVoice
        for audio_chunk in voice.synthesize(text_clean, syn_config=synth_config):
            if hasattr(audio_chunk, "audio_int16_array"):
                chunk_int16 = audio_chunk.audio_int16_array
            elif hasattr(audio_chunk, "audio_int16_bytes"):
                chunk_int16 = np.frombuffer(audio_chunk.audio_int16_bytes, dtype=np.int16)
            else:
                chunk_int16 = np.frombuffer(bytes(audio_chunk), dtype=np.int16)

            chunk_float32 = chunk_int16.astype(np.float32) / 32768.0
            if len(chunk_float32) > 0:
                yield TTSAudioChunk(
                    pcm_data=chunk_float32,
                    sample_rate=sample_rate,
                    is_last=False
                )

        # Đánh dấu kết thúc câu
        yield TTSAudioChunk(
            pcm_data=np.array([], dtype=np.float32),
            sample_rate=sample_rate,
            is_last=True
        )

    def synthesize(self, text: str, config: TTSConfig) -> tuple[np.ndarray, int]:
        chunks = []
        sr = 22050
        for chunk in self.synthesize_stream(text, config):
            if len(chunk.pcm_data) > 0:
                chunks.append(chunk.pcm_data)
                sr = chunk.sample_rate
        if not chunks:
            return np.array([], dtype=np.float32), sr
        return np.concatenate(chunks), sr

