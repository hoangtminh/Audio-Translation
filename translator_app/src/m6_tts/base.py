"""
Module M6: Base TTS Engine & Data Structures
AI Audio Translator (SOICT / HUST)
"""

import abc
from dataclasses import dataclass
from typing import Generator
import numpy as np


@dataclass
class TTSAudioChunk:
    """Khung âm thanh PCM được sinh ra từ engine TTS."""
    pcm_data: np.ndarray      # Mảng float32 [-1.0, 1.0] hoặc int16
    sample_rate: int          # Tần số lấy mẫu (vd: 16000, 22050, 24000 Hz)
    is_last: bool             # Đánh dấu chunk cuối cùng của câu


@dataclass
class TTSConfig:
    """Tham số điều khiển giọng đọc."""
    voice_id: str             # Tên giọng (vd: 'vi_VN-csa-medium', 'vi-VN-HoaiMyNeural')
    language: str = "vi"      # Mã ngôn ngữ (ISO 639-1)
    engine: str = "auto"      # "auto" | "piper" | "kokoro" | "edge_tts"
    speed: float = 1.0        # Tốc độ đọc (0.5 đến 2.0, mặc định 1.0)
    pitch: float = 1.0        # Cao độ (0.5 đến 1.5)
    volume: float = 1.0       # Âm lượng (0.0 đến 1.0)


class BaseTTSEngine(abc.ABC):
    """Lớp cơ sở trừu tượng cho tất cả các Engine TTS."""

    @abc.abstractmethod
    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        """Sinh âm thanh theo luồng (chunking) để giảm độ trễ phát âm."""
        pass

    @abc.abstractmethod
    def synthesize(self, text: str, config: TTSConfig) -> tuple[np.ndarray, int]:
        """Sinh toàn bộ âm thanh câu nói thành một mảng numpy duy nhất."""
        pass

    @abc.abstractmethod
    def is_voice_available(self, voice_id: str) -> bool:
        """Kiểm tra file model của giọng đọc đã có ở ổ đĩa cục bộ hay chưa."""
        pass

