"""
Module M6: ElevenLabs Text-to-Speech Engine (Multilingual v2)
AI Audio Translator (SOICT / HUST)

Tích hợp trực tiếp ElevenLabs TTS API qua chuẩn REST API với cơ chế xác thực bằng
API Key (xi-api-key). Hỗ trợ xuất âm thanh PCM 24000Hz trực tiếp giải mã bằng numpy.
"""

import logging
from typing import Generator, Optional, Tuple, Dict
import numpy as np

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

    # Bản đồ ánh xạ Voice ID Premade hoạt động thực tế trên ElevenLabs Free API (HTTP 200 với eleven_flash_v2_5)
    VOICE_ID_MAP: Dict[str, str] = {
        "eleven_sarah": "EXAVITQu4vr4xnSDxMaL",     # Sarah - Nữ ấm áp, nhẹ nhàng
        "eleven_liam": "TX3LPaxmHKxFdv7VOQHJ",      # Liam - Nam sáng giọng, rõ chữ
        "eleven_jessica": "cgSgspJ2msm6clMCkdW9",   # Jessica - Nữ tươi tắn, tự nhiên
        "eleven_eric": "cjVigY5qzO86Huf0OWal",      # Eric - Nam trầm vừa, thân thiện
        "eleven_alice": "Xb7hH8MSUJpSbSDYk0k2",     # Alice - Nữ chuẩn mực, mượt mà
        "eleven_george": "JBFqnCBsd6RMkjVDRZzb",    # George - Nam trầm ấm, lịch lãm
        "eleven_laura": "FGY2WhTYpPnrIDTdsKH5",     # Laura - Nữ sắc nét, rõ ràng
        "eleven_roger": "CwhRBWXzGAHq8TQ4Fs17",     # Roger - Nam điềm tĩnh
        "eleven_lily": "pFZP5JQG7iQjIQuC4Bku",      # Lily - Nữ tự nhiên
        "eleven_daniel": "onwK4e9ZLuTAKqWW03F9",    # Daniel - Nam phát thanh
        "eleven_brian": "nPczCjzI2devNBz1zQrb",     # Brian - Nam trầm
        # Alias sang các giọng Free hoạt động để không bị lỗi 402
        "eleven_talia": "EXAVITQu4vr4xnSDxMaL",
        "eleven_lawrence": "TX3LPaxmHKxFdv7VOQHJ",
        "eleven_jade": "cgSgspJ2msm6clMCkdW9",
        "eleven_eddie": "cjVigY5qzO86Huf0OWal",
        "eleven_alicia": "Xb7hH8MSUJpSbSDYk0k2",
        "eleven_eldrin": "JBFqnCBsd6RMkjVDRZzb",
        "eleven_elara": "FGY2WhTYpPnrIDTdsKH5",
        "eleven_darian": "CwhRBWXzGAHq8TQ4Fs17",
    }

    DEFAULT_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"  # Sarah (Free Premade Default)

    def __init__(self, api_key: Optional[str] = None):
        self._explicit_key = api_key
        self._session_obj = None

    @property
    def _session(self):
        if self._session_obj is None:
            import requests
            self._session_obj = requests.Session()
        return self._session_obj

    @_session.setter
    def _session(self, val):
        self._session_obj = val

    def _get_api_key(self) -> str:
        """Lấy ElevenLabs API Key từ tham số trực tiếp hoặc SecretManager (OS Keyring)."""
        if self._explicit_key:
            return self._explicit_key

        try:
            sm = self._import_secret_manager()
            for key_name in ("elevenlabs_api_key", "elevenlabs_key"):
                sec = sm.get_secret(key_name)
                if sec:
                    return sec
        except Exception:
            pass
        return ""

    @staticmethod
    def _import_secret_manager():
        try:
            from ..core.secret_manager import SecretManager
            return SecretManager
        except Exception:
            from src.core.secret_manager import SecretManager
            return SecretManager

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

    @staticmethod
    def _decode_pcm16(raw_bytes: bytes) -> np.ndarray:
        return np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0

    def _post_tts(self, text_clean: str, config: TTSConfig, stream: bool = False):
        api_key = self._get_api_key()
        if not api_key:
            raise ValueError("Chưa thiết lập ElevenLabs API Key.")

        voice_id = self._resolve_voice_id(config)
        suffix = "/stream" if stream else ""
        url = f"{self.BASE_URL}/{voice_id}{suffix}?output_format=pcm_24000"
        headers = {"xi-api-key": api_key, "Content-Type": "application/json"}
        payload = {
            "text": text_clean,
            "model_id": "eleven_flash_v2_5",
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
        }
        resp = self._session.post(url, headers=headers, json=payload, stream=stream, timeout=20)
        if resp.status_code != 200:
            kind = "Stream API" if stream else "API"
            err_msg = f"Lỗi ElevenLabs {kind} ({resp.status_code}): {resp.text}"
            logger.error(f"[ElevenLabsTTS] {err_msg}")
            raise RuntimeError(err_msg)
        return resp

    def synthesize(self, text: str, config: TTSConfig) -> Tuple[np.ndarray, int]:
        """
        Tổng hợp giọng nói từ văn bản bằng ElevenLabs Multilingual v2 API.
        Trả về: (pcm_array_float32, 24000).
        """
        text_clean = text.strip()
        if not text_clean:
            return np.array([], dtype=np.float32), 24000

        resp = self._post_tts(text_clean, config, stream=False)
        if not resp.content:
            return np.array([], dtype=np.float32), 24000
        return self._decode_pcm16(resp.content), 24000

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        """
        Tổng hợp giọng nói theo luồng thời gian thực qua endpoint /stream của ElevenLabs.
        """
        text_clean = text.strip()
        if not text_clean:
            return

        resp = self._post_tts(text_clean, config, stream=True)

        # Đọc theo từng chunk PCM (4800 bytes = 2400 mẫu = 100ms âm thanh ở 24kHz)
        buf = b""
        chunk_target_bytes = 4800
        for data in resp.iter_content(chunk_size=chunk_target_bytes):
            if not data:
                continue
            buf += data
            aligned_len = (len(buf) // 2) * 2
            if aligned_len >= chunk_target_bytes:
                chunk_bytes, buf = buf[:aligned_len], buf[aligned_len:]
                yield TTSAudioChunk(pcm_data=self._decode_pcm16(chunk_bytes), sample_rate=24000, is_last=False)

        if len(buf) >= 2:
            aligned_len = (len(buf) // 2) * 2
            yield TTSAudioChunk(pcm_data=self._decode_pcm16(buf[:aligned_len]), sample_rate=24000, is_last=True)
        else:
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
                json={"text": "Hi", "model_id": "eleven_flash_v2_5"},
                timeout=10
            )

            if resp.status_code == 200:
                return True, "Kết nối ElevenLabs thành công! Sẵn sàng tổng hợp giọng nói chất lượng cao."
            return False, f"ElevenLabs API trả về mã lỗi {resp.status_code}: {resp.text}"
        except Exception as e:
            return False, f"Lỗi kết nối ElevenLabs: {e}"

