"""
Module M6: Google Cloud Text-to-Speech Engine (Neural2 / WaveNet / Chirp3 / Studio)
AI Audio Translator (SOICT / HUST)

Tích hợp trực tiếp Google Cloud Text-to-Speech v1 API thông qua REST API có xác thực
Service Account OAuth2 (JWT Bearer Token), không làm phình to dung lượng gói cài đặt.
"""

import io
import time
import json
import base64
import re
import logging
from pathlib import Path
from typing import Generator, Optional, Tuple, Dict, Any
import numpy as np

from .base import BaseTTSEngine, TTSAudioChunk, TTSConfig

logger = logging.getLogger("GoogleCloudTTSEngine")


class GoogleCloudTTSEngine(BaseTTSEngine):
    """
    Engine tổng hợp giọng nói cao cấp từ Google Cloud Text-to-Speech.
    - Hỗ trợ hơn 50+ ngôn ngữ với hàng trăm giọng đọc Neural2, WaveNet, Chirp3-HD, Studio.
    - Xác thực qua tệp Service Account JSON (OAuth2 JWT Bearer).
    - Caching token tự động giúp giảm thiểu tối đa độ trễ xác thực.
    - Không phụ thuộc vào SDK cồng kềnh, giữ dung lượng đóng gói ứng dụng siêu nhẹ.
    """

    GOOGLE_TTS_ENDPOINT = "https://texttospeech.googleapis.com/v1/text:synthesize"
    GOOGLE_VOICES_ENDPOINT = "https://texttospeech.googleapis.com/v1/voices"

    # Bản đồ ngôn ngữ tiêu chuẩn -> Google Language Code & Default Voice
    DEFAULT_VOICE_MAP: Dict[str, Dict[str, str]] = {
        "vi": {"code": "vi-VN", "voice": "vi-VN-Neural2-A"},
        "en": {"code": "en-US", "voice": "en-US-Neural2-F"},
        "ja": {"code": "ja-JP", "voice": "ja-JP-Neural2-B"},
        "zh": {"code": "cmn-CN", "voice": "cmn-CN-Wavenet-A"},
        "ko": {"code": "ko-KR", "voice": "ko-KR-Neural2-A"},
        "fr": {"code": "fr-FR", "voice": "fr-FR-Neural2-A"},
        "de": {"code": "de-DE", "voice": "de-DE-Neural2-F"},
        "es": {"code": "es-ES", "voice": "es-ES-Neural2-A"},
        "ru": {"code": "ru-RU", "voice": "ru-RU-Wavenet-A"},
    }

    def __init__(self, credentials_path: Optional[str] = None):
        self.credentials_path = credentials_path
        self._cached_token: Optional[str] = None
        self._token_expiry: float = 0.0
        self._sa_info: Optional[Dict[str, Any]] = None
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

    def _get_credentials_json_from_keyring(self) -> str:
        """Đọc JSON Google Service Account từ SecretManager (OS Keyring)."""
        try:
            from ..core.secret_manager import SecretManager
            return SecretManager.get_secret("google_credentials_json") or ""
        except Exception:
            try:
                from src.core.secret_manager import SecretManager
                return SecretManager.get_secret("google_credentials_json") or ""
            except Exception as e:
                logger.debug(f"[GoogleTTS] Lỗi đọc credentials từ SecretManager: {e}")
                return ""

    def _load_service_account_info(self) -> Dict[str, Any]:
        """Đọc và parse Google Service Account JSON (ưu tiên Keyring, không dùng env/app config)."""
        if self._sa_info is not None:
            return self._sa_info

        if self.credentials_path and Path(self.credentials_path).is_file():
            with open(self.credentials_path, "r", encoding="utf-8") as f:
                self._sa_info = json.load(f)
        else:
            raw_json = self._get_credentials_json_from_keyring()
            if not raw_json:
                raise FileNotFoundError(
                    "Chưa cấu hình Google Service Account JSON trong OS Keyring. "
                    "Vui lòng nhập tệp JSON qua hộp thoại Cấu hình API Đám Mây."
                )
            self._sa_info = json.loads(raw_json)

        required_keys = ["client_email", "private_key", "token_uri"]
        for k in required_keys:
            if k not in self._sa_info:
                raise ValueError(f"Service Account JSON thiếu trường bắt buộc: '{k}'.")

        return self._sa_info

    def _get_access_token(self) -> str:
        """
        Lấy Access Token từ Google OAuth2 bằng JWT Bearer flow.
        Tự động tái sử dụng token còn hạn để tối ưu tốc độ gọi API (~0ms).
        """
        now = time.time()
        if self._cached_token and now < (self._token_expiry - 60):
            return self._cached_token

        sa_info = self._load_service_account_info()
        now_int = int(now)

        header = {"alg": "RS256", "typ": "JWT"}
        payload = {
            "iss": sa_info["client_email"],
            "sub": sa_info["client_email"],
            "aud": sa_info.get("token_uri", "https://oauth2.googleapis.com/token"),
            "iat": now_int,
            "exp": now_int + 3600,
            "scope": "https://www.googleapis.com/auth/cloud-platform"
        }

        def b64url(data: bytes) -> str:
            return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")

        header_b64 = b64url(json.dumps(header).encode("utf-8"))
        payload_b64 = b64url(json.dumps(payload).encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")

        # Ký điện tử RS256 bằng private_key của Service Account (import lazy cryptography)
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.primitives.serialization import load_pem_private_key

        private_key = load_pem_private_key(sa_info["private_key"].encode("utf-8"), password=None)
        signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        signed_jwt = f"{header_b64}.{payload_b64}.{b64url(signature)}"

        # Đổi JWT lấy Bearer Token
        resp = self._session.post(
            sa_info.get("token_uri", "https://oauth2.googleapis.com/token"),
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": signed_jwt
            },
            timeout=10
        )

        if resp.status_code != 200:
            raise RuntimeError(f"Lỗi xác thực Google OAuth2 ({resp.status_code}): {resp.text}")

        resp_json = resp.json()
        self._cached_token = resp_json["access_token"]
        expires_in = resp_json.get("expires_in", 3600)
        self._token_expiry = now + expires_in
        return self._cached_token

    def is_voice_available(self, voice_id: str) -> bool:
        """Kiểm tra dịch vụ Google Cloud TTS và thông tin xác thực trong Keyring đã sẵn sàng hay chưa."""
        try:
            info = self._load_service_account_info()
            return bool(info and info.get("private_key") and info.get("client_email"))
        except Exception:
            return False

    def _resolve_voice_and_lang(self, config: TTSConfig) -> Tuple[str, str]:
        """
        Xác định mã ngôn ngữ và tên giọng đọc chuẩn của Google Cloud TTS.
        Ví dụ: ('vi-VN', 'vi-VN-Neural2-A')
        """
        short_lang = config.language.lower().split("-")[0].strip() if config.language else "vi"
        default_info = self.DEFAULT_VOICE_MAP.get(short_lang, {"code": "en-US", "voice": "en-US-Neural2-F"})

        voice_id = (config.voice_id or "").strip()

        # Nếu voice_id chính là tên chuẩn của Google (chứa Neural2, Wavenet, Chirp, Standard, Studio)
        google_indicators = ["Neural2", "Wavenet", "Chirp", "Standard", "Studio", "Polyglot", "Journey"]
        if any(ind.lower() in voice_id.lower() for ind in google_indicators):
            # Tách mã ngôn ngữ từ tên giọng, ví dụ 'vi-VN-Neural2-A' -> 'vi-VN'
            parts = voice_id.split("-")
            if len(parts) >= 2 and len(parts[0]) == 2 and len(parts[1]) == 2:
                lang_code = f"{parts[0]}-{parts[1]}"
            elif parts[0] == "cmn" and len(parts) >= 2:
                lang_code = f"{parts[0]}-{parts[1]}"
            else:
                lang_code = default_info["code"]
            return lang_code, voice_id

        # Fallback sang giọng mặc định theo ngôn ngữ đích
        return default_info["code"], default_info["voice"]

    def synthesize(self, text: str, config: TTSConfig) -> Tuple[np.ndarray, int]:
        """
        Tổng hợp toàn bộ câu nói bằng Google Cloud Text-to-Speech API.
        Trả về: (pcm_array_float32, sample_rate_hz).
        """
        text_clean = text.strip()
        if not text_clean:
            return np.array([], dtype=np.float32), 24000

        token = self._get_access_token()
        lang_code, voice_name = self._resolve_voice_and_lang(config)

        # Chuẩn hóa tốc độ đọc (Google API nhận từ 0.25 đến 4.0, mặc định 1.0)
        speed = max(0.25, min(4.0, float(getattr(config, "speed", 1.0) or 1.0)))

        # Chuẩn hóa pitch (-20.0 đến 20.0 semitones)
        pitch = float(getattr(config, "pitch", 1.0) or 1.0)
        pitch_semitones = (pitch - 1.0) * 10.0

        payload = {
            "input": {"text": text_clean},
            "voice": {
                "languageCode": lang_code,
                "name": voice_name
            },
            "audioConfig": {
                "audioEncoding": "LINEAR16",
                "sampleRateHertz": 24000,
                "speakingRate": speed,
                "pitch": pitch_semitones
            }
        }

        resp = self._session.post(
            self.GOOGLE_TTS_ENDPOINT,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=15
        )

        if resp.status_code != 200:
            err_msg = f"Lỗi Google Cloud TTS API ({resp.status_code}): {resp.text}"
            logger.error(f"[GoogleTTS] {err_msg}")
            raise RuntimeError(err_msg)

        resp_data = resp.json()
        audio_content_b64 = resp_data.get("audioContent", "")
        if not audio_content_b64:
            return np.array([], dtype=np.float32), 24000

        import soundfile as sf
        audio_bytes = base64.b64decode(audio_content_b64)
        data, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32")
        if data.ndim > 1:
            data = data[:, 0]

        return data.astype(np.float32), sr

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        """
        Sinh âm thanh theo luồng câu nhỏ (Sentence Chunking) để giảm độ trễ phát âm.
        """
        text_clean = text.strip()
        if not text_clean:
            return

        # Phân tách thành các câu ngắn bằng dấu ngắt câu
        sentences = [s.strip() for s in re.split(r"([.!?;:\n]+)", text_clean) if s.strip()]
        merged_sentences = []
        buf = ""
        for s in sentences:
            if re.match(r"^[.!?;:\n]+$", s):
                buf += s
                merged_sentences.append(buf.strip())
                buf = ""
            else:
                if buf:
                    merged_sentences.append(buf.strip())
                buf = s
        if buf:
            merged_sentences.append(buf.strip())

        if not merged_sentences:
            merged_sentences = [text_clean]

        total = len(merged_sentences)
        for i, sentence in enumerate(merged_sentences):
            if not sentence:
                continue
            is_last = (i == total - 1)
            chunk_data, sr = self.synthesize(sentence, config)
            if len(chunk_data) > 0:
                yield TTSAudioChunk(pcm_data=chunk_data, sample_rate=sr, is_last=is_last)

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra tính hợp lệ của Service Account và kết nối tới Google Cloud TTS."""
        try:
            token = self._get_access_token()
            resp = self._session.get(
                self.GOOGLE_VOICES_ENDPOINT,
                headers={"Authorization": f"Bearer {token}"},
                timeout=8
            )
            if resp.status_code == 200:
                voices = resp.json().get("voices", [])
                return True, f"Kết nối Google Cloud TTS thành công! Dự án hỗ trợ {len(voices)} giọng đọc."
            return False, f"Google Cloud TTS trả về mã lỗi {resp.status_code}: {resp.text}"
        except Exception as e:
            return False, f"Lỗi kết nối Google Cloud TTS: {e}"

