"""
Module M6: Edge-TTS Engine (Online Neural Fallback)
AI Audio Translator (SOICT / HUST)
"""

import io
import asyncio
import logging
import numpy as np

from .base import BaseTTSEngine, TTSConfig

logger = logging.getLogger("EdgeTTS")


class EdgeTTSEngine(BaseTTSEngine):
    """
    Engine trực tuyến gọi Edge-TTS. Miễn phí, hỗ trợ đa ngôn ngữ chất lượng cao.
    Đóng vai trò Fallback khi hệ thống chưa có mô hình offline hoặc khi cần chất lượng cao.
    """

    def is_voice_available(self, voice_id: str) -> bool:
        # Giọng online luôn sẵn sàng nếu có kết nối mạng
        return True

    def _convert_rate_str(self, speed: float) -> str:
        # Chuyển hệ số speed: 1.2 -> '+20%', 0.85 -> '-15%'
        diff = int(round((speed - 1.0) * 100))
        return f"+{diff}%" if diff >= 0 else f"{diff}%"

    async def _async_synthesize(self, text: str, config: TTSConfig, max_retries: int = 2) -> bytes:
        import edge_tts
        rate_str = self._convert_rate_str(config.speed)
        
        last_err = None
        for attempt in range(max_retries):
            try:
                communicate = edge_tts.Communicate(
                    text=text,
                    voice=config.voice_id,
                    rate=rate_str
                )
                async def _collect() -> bytes:
                    audio_stream = io.BytesIO()
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            audio_stream.write(chunk["data"])
                    return audio_stream.getvalue()

                val = await asyncio.wait_for(_collect(), timeout=12.0)
                if val:
                    return val
            except Exception as e:
                last_err = e
                logger.warning(f"[EdgeTTS] Thử tổng hợp lần {attempt+1}/{max_retries} thất bại: {e}")
                await asyncio.sleep(0.2)

        if last_err:
            raise last_err
        return b""

    def synthesize(self, text: str, config: TTSConfig) -> tuple[np.ndarray, int]:
        text_clean = text.strip()
        if not text_clean:
            return np.array([], dtype=np.float32), 24000

        loop = asyncio.new_event_loop()
        try:
            mp3_bytes = loop.run_until_complete(self._async_synthesize(text_clean, config))
            if not mp3_bytes:
                return np.array([], dtype=np.float32), 24000

            import soundfile as sf
            data, sr = sf.read(io.BytesIO(mp3_bytes), dtype="float32")
            if data.ndim > 1:
                data = data[:, 0]
            return data.astype(np.float32), sr
        finally:
            loop.close()

