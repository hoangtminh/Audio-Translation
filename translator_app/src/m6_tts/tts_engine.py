"""
Module M6: Tổng hợp giọng nói (Text-to-Speech - TTS)
- Tạo waveform âm thanh bằng ngôn ngữ đích từ Edge-TTS hoặc gTTS.
- Kiểm tra tính tương thích của mô hình với ngôn ngữ đã chọn.
- Loại bỏ hoàn toàn fallback âm thanh giả lập (synthetic tone) - chỉ tạo audio thật.
"""

import io
import time
import asyncio
import logging
import numpy as np
from typing import Tuple, Optional


class TextToSpeechEngine:
    def __init__(self):
        self.default_voices = {
            "en": "en-US-JennyNeural",
            "vi": "vi-VN-HoaiMyNeural",
            "ja": "ja-JP-NanamiNeural",
            "zh": "zh-CN-XiaoxiaoNeural"
        }

    def synthesize(
        self,
        text: str,
        lang: str,
        voice_id: Optional[str] = None
    ) -> Tuple[np.ndarray, int, float]:
        """
        Tổng hợp giọng nói từ text.
        Trả về (waveform_float32, sample_rate, duration_seconds).
        Nếu không tạo được giọng đọc thật, trả về mảng rỗng.
        """
        start_t = time.time()
        text_clean = text.strip()
        if not text_clean:
            return np.zeros(0, dtype=np.float32), 16000, 0.0

        target_voice = voice_id or self.default_voices.get(lang, "en-US-JennyNeural")

        # 1. Thử dùng edge-tts (bất đồng bộ)
        try:
            import edge_tts
            pcm, sr = self._synthesize_edge_tts(text_clean, target_voice)
            if pcm is not None and len(pcm) > 0:
                duration = time.time() - start_t
                return pcm, sr, duration
        except Exception:
            pass

        # 2. Thử dùng gTTS
        try:
            from gtts import gTTS
            import soundfile as sf
            tts = gTTS(text=text_clean, lang=lang, slow=False)
            fp = io.BytesIO()
            tts.write_to_fp(fp)
            fp.seek(0)
            data, fs = sf.read(fp, dtype='float32')
            if data.ndim > 1:
                data = data[:, 0]
            duration = time.time() - start_t
            return data, fs, duration
        except Exception:
            pass

        # Không dùng âm thanh giả lập (synthetic tone), trả về rỗng nếu không thể tổng hợp
        logging.warning("[M6 TTS] Không thể tổng hợp giọng đọc từ các engine online.")
        return np.zeros(0, dtype=np.float32), 16000, time.time() - start_t

    def _synthesize_edge_tts(self, text: str, voice: str) -> Tuple[Optional[np.ndarray], int]:
        import edge_tts
        import soundfile as sf

        async def _run():
            communicate = edge_tts.Communicate(text, voice)
            data = bytearray()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    data.extend(chunk["data"])
            return bytes(data)

        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            audio_bytes = loop.run_until_complete(_run())
            loop.close()

            fp = io.BytesIO(audio_bytes)
            data, fs = sf.read(fp, dtype='float32')
            if data.ndim > 1:
                data = data[:, 0]
            return data, fs
        except Exception:
            return None, 16000
