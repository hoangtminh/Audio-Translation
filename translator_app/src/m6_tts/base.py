"""
Module M6: Base TTS Engine & Data Structures
AI Audio Translator (SOICT / HUST)
"""

import abc
from dataclasses import dataclass
from typing import Generator, Iterable, List, Optional
import numpy as np


def build_search_dirs(primary: str, extra_dirs: Optional[Iterable] = None) -> List[str]:
    """Tạo danh sách thư mục tìm kiếm không trùng lặp, giữ nguyên thứ tự ưu tiên."""
    dirs = [str(primary)]
    for d in (extra_dirs or ()):
        sd = str(d)
        if sd not in dirs:
            dirs.append(sd)
    return dirs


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

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        """Sinh âm thanh theo luồng (mặc định cắt lát 100ms từ synthesize)."""
        text_clean = text.strip()
        if not text_clean:
            return
        data, sr = self.synthesize(text_clean, config)
        if len(data) == 0:
            return
        chunk_size = max(1, int(sr * 0.1))
        for i in range(0, len(data), chunk_size):
            yield TTSAudioChunk(pcm_data=data[i:i + chunk_size], sample_rate=sr, is_last=False)
        yield TTSAudioChunk(pcm_data=np.array([], dtype=np.float32), sample_rate=sr, is_last=True)

    @abc.abstractmethod
    def synthesize(self, text: str, config: TTSConfig) -> tuple[np.ndarray, int]:
        """Sinh toàn bộ âm thanh câu nói thành một mảng numpy duy nhất."""
        pass

    @abc.abstractmethod
    def is_voice_available(self, voice_id: str) -> bool:
        """Kiểm tra file model của giọng đọc đã có ở ổ đĩa cục bộ hay chưa."""
        pass

