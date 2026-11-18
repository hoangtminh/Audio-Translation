"""
Module M6: ElevenLabs Text-to-Speech Engine (Multilingual v2)
AI Audio Translator (SOICT / HUST)

Tích hợp trực tiếp ElevenLabs TTS API qua chuẩn REST API với cơ chế xác thực bằng
API Key (xi-api-key). Hỗ trợ xuất âm thanh PCM 24000Hz trực tiếp giải mã bằng numpy.
"""

import os
import io
import time
import logging
from typing import Generator, Optional, Tuple, Dict, Any
import numpy as np
import requests

from .base import BaseTTSEngine, TTSAudioChunk, TTSConfig

logger = logging.getLogger("ElevenLabsTTSEngine")


class ElevenLabsTTSEngine(BaseTTSEngine):
    """
    Engine tổng hợp giọng nói cao cấp từ ElevenLabs.
    - Hỗ trợ hơn 29+ ngôn ngữ (bao gồm tiếng Việt) với mô hình eleven_multilingual_v2.
    - Đầu ra trực tiếp pcm_24000 (16-bit PCM little-endian), giải mã tức thì bằng numpy.
    - Hỗ trợ cả synthesize (nguyên câu) và synthesize_stream (streaming thời gian thực).
    """

    BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"

    # Bản đồ ánh xạ ID giọng đọc mặc định của ElevenLabs
    VOICE_ID_MAP: Dict[str, str] = {
        "eleven_george": "JBFqnCBsd6RMkjVDRZzb",    # George - Nam trầm ấm
        "eleven_alice": "Xb7hH8MSUJpSbSDYk0k2",     # Alice - Nữ biểu cảm, truyền cảm
        "eleven_lily": "pFZP5JQG7iQjIQuC4Bku",      # Lily - Nữ tự nhiên
        "eleven_daniel": "onwK4e9ZLuTAKqWW03F9",    # Daniel - Nam phóng sự / phát thanh
        "eleven_jessica": "cgSgspJ2msm6clMCkdW9",   # Jessica - Nữ trẻ trung
        "eleven_brian": "nPczCjzI2devNBz1zQrb",     # Brian - Nam trầm
        "eleven_sarah": "EXAVITQu4vr4xnSDxMaL",     # Sarah - Nữ sinh động
        "eleven_eric": "cjVigY5qzO86Huf0OWal",      # Eric - Nam năng động
        "eleven_callum": "N2lVS1w4EtoT3dr4eOWO",    # Callum - Nam trung niên
        "eleven_charlie": "IKne3meq5aSn9XLyUdCD",   # Charlie - Nam hội thoại
        "eleven_bill": "pqHfZKP75CvOlQylNhV4",      # Bill - Nam phát thanh
        "eleven_river": "SAz9YHcvj6GT2YYXdXww",     # River - Trung tính
        "eleven_will": "bIHbv24MWmeRgasZH58o",      # Will - Nam tự tin
        "eleven_matilda": "XrExE9yKIg1WjnnlVkGX",   # Matilda - Nữ ấm áp
    }

    DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"  # George

    def __init__(self, api_key: Optional[str] = None):
        self._explicit_key = api_key
        self._session = requests.Session()

    def _get_api_key(self) -> str:
        """Lấy ElevenLabs API Key từ tham số trực tiếp hoặc SecretManager (OS Keyring)."""
        if self._explicit_key:
            return self._explicit_key

        try:
            from ..core.secret_manager import SecretManager
            sec = SecretManager.get_secret("elevenlabs_api_key")
            if sec:
                return sec
        except Exception:
            try:
                from src.core.secret_manager import SecretManager
                sec = SecretManager.get_secret("elevenlabs_api_key")
                if sec:
                    return sec
            except Exception:
                pass

        return ""

    def is_voice_available(self, voice_id: str) -> bool:
        """Kiểm tra API Key đã được cấu hình hay chưa."""
        return bool(self._get_api_key())

    def _resolve_voice_id(self, config: TTSConfig) -> str:
        """Chuyển đổi voice_id từ cấu hình sang ElevenLabs Voice ID hợp lệ."""
        req_id = (config.voice_id or "").strip()
        if req_id in self.VOICE_ID_MAP:
            return self.VOICE_ID_MAP[req_id]

        # Nếu chính là 20-ký tự voice ID của ElevenLabs
        if len(req_id) >= 18 and "-" not in req_id and "_" not in req_id:
            return req_id

        # Mapping theo giới tính / ngôn ngữ
        return self.DEFAULT_VOICE_ID

    def synthesize(self, text: str, config: TTSConfig) -> Tuple[np.ndarray, int]:
        """
        Tổng hợp giọng nói từ văn bản bằng ElevenLabs Multilingual v2 API.
        Trả về: (pcm_array_float32, 24000).
        """
        text_clean = text.strip()
        if not text_clean:
            return np.array([], dtype=np.float32), 24000

        api_key = self._get_api_key()
        if not api_key:
            raise ValueError("Chưa thiết lập ElevenLabs API Key.")

        voice_id = self._resolve_voice_id(config)
        url = f"{self.BASE_URL}/{voice_id}?output_format=pcm_24000"

        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json"
        }

        # Model ElevenLabs Multilingual v2 hỗ trợ tiếng Việt và hơn 29 ngôn ngữ
        payload = {
            "text": text_clean,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }

        resp = self._session.post(url, headers=headers, json=payload, timeout=20)
        if resp.status_code != 200:
            err_msg = f"Lỗi ElevenLabs API ({resp.status_code}): {resp.text}"
            logger.error(f"[ElevenLabsTTS] {err_msg}")
            raise RuntimeError(err_msg)

        raw_bytes = resp.content
        if not raw_bytes:
            return np.array([], dtype=np.float32), 24000

        # Giải mã raw 16-bit PCM little-endian thành mảng float32 [-1.0, 1.0]
        pcm_arr = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        return pcm_arr, 24000

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        """
        Tổng hợp giọng nói theo luồng thời gian thực qua endpoint /stream của ElevenLabs.
        """
        text_clean = text.strip()
        if not text_clean:
            return

        api_key = self._get_api_key()
        if not api_key:
            raise ValueError("Chưa thiết lập ElevenLabs API Key.")

        voice_id = self._resolve_voice_id(config)
        url = f"{self.BASE_URL}/{voice_id}/stream?output_format=pcm_24000"

        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json"
        }

        payload = {
            "text": text_clean,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }

        resp = self._session.post(url, headers=headers, json=payload, stream=True, timeout=20)
        if resp.status_code != 200:
            err_msg = f"Lỗi ElevenLabs Stream API ({resp.status_code}): {resp.text}"
            logger.error(f"[ElevenLabsTTS] {err_msg}")
            raise RuntimeError(err_msg)

        # Đọc theo từng chunk PCM (4800 bytes = 2400 mẫu = 100ms âm thanh ở 24kHz)
        buf = b""
        chunk_target_bytes = 4800
        for data in resp.iter_content(chunk_size=chunk_target_bytes):
            if not data:
                continue
            buf += data
            # Đảm bảo độ dài byte là số chẵn (16-bit = 2 bytes / mẫu)
            aligned_len = (len(buf) // 2) * 2
            if aligned_len >= chunk_target_bytes:
                chunk_bytes = buf[:aligned_len]
                buf = buf[aligned_len:]
                pcm_arr = np.frombuffer(chunk_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                yield TTSAudioChunk(pcm_data=pcm_arr, sample_rate=24000, is_last=False)

        # Xử lý phần còn lại trong buffer
        if buf and len(buf) >= 2:
            aligned_len = (len(buf) // 2) * 2
            chunk_bytes = buf[:aligned_len]
            pcm_arr = np.frombuffer(chunk_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            yield TTSAudioChunk(pcm_data=pcm_arr, sample_rate=24000, is_last=True)
        else:
            # Chunk rỗng đánh dấu kết thúc
            yield TTSAudioChunk(pcm_data=np.array([], dtype=np.float32), sample_rate=24000, is_last=True)

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra tính hợp lệ của ElevenLabs API Key bằng request tổng hợp thử nghiệm."""
        try:
            api_key = self._get_api_key()
            if not api_key:
                return False, "Chưa nhập ElevenLabs API Key."

            url = f"{self.BASE_URL}/{self.DEFAULT_VOICE_ID}?output_format=pcm_24000"
            resp = self._session.post(
                url,
                headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                json={"text": "Hi", "model_id": "eleven_turbo_v2_5"},
                timeout=10
            )

            if resp.status_code == 200:
                return True, "Kết nối ElevenLabs thành công! Sẵn sàng tổng hợp giọng nói chất lượng cao."
            return False, f"ElevenLabs API trả về mã lỗi {resp.status_code}: {resp.text}"
        except Exception as e:
            return False, f"Lỗi kết nối ElevenLabs: {e}"

