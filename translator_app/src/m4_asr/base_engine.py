"""
Module M4: Base ASR Engine Interface
Defines the standard interface and result structure for all speech recognition backends.
"""

from abc import ABC, abstractmethod
from typing import NamedTuple
import numpy as np


class ASRResult(NamedTuple):
    text: str              # Văn bản nhận diện đã được làm sạch
    language: str          # Ngôn ngữ nhận diện / chỉ định
    duration_sec: float    # Thời lượng âm thanh đầu vào (giây)
    latency_ms: float      # Thời gian xử lý nhận diện (mili-giây)
    engine_name: str = ""  # Tên engine thực thi


class BaseASREngine(ABC):
    """Lớp cơ sở trừu tượng cho mọi bộ nhận dạng giọng nói ASR trong hệ thống."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Tên định danh của Engine."""
        pass

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Kiểm tra xem mô hình/thư viện đã sẵn sàng hoạt động hay chưa."""
        pass

    @abstractmethod
    def transcribe(
        self,
        audio_data: np.ndarray,
        sample_rate: int = 16000,
        language: str = "vi"
    ) -> ASRResult:
        """
        Nhận vào mảng PCM float32 1D và trả về kết quả ASR chuẩn hoá.
        """
        pass
