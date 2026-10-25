"""
Event Data Models for AI Audio Translator (M1 - M8 Pipeline)
SOICT / HUST - Edge-Cloud Multimedia & AI Project
"""

import numpy as np
from dataclasses import dataclass, field
from typing import Dict, Any, Optional


@dataclass
class AudioFrame:
    """Frame âm thanh thô thu được từ M2 Audio Capture."""
    pcm: np.ndarray                 # Mảng float32 hoặc int16 16kHz
    rms: float                      # Biên độ năng lượng RMS phục vụ VAD & Oscilloscope
    timestamp: float                # Thời gian thu được frame (seconds)
    sample_rate: int = 16000
    channels: int = 1


@dataclass
class SpeechSegment:
    """Đoạn câu thoại hoàn chỉnh sau khi M3 VAD chốt câu."""
    segment_id: int
    session_id: str
    audio_pcm: np.ndarray           # Mảng float32 16kHz
    sample_rate: int
    start_time: float               # Timestamp khi bắt đầu phát hiện giọng nói
    end_time: float                 # Timestamp khi kết thúc đoạn âm thanh (chốt câu)
    segmentation_wait_time: float   # Thời gian phân đoạn = end_time - start_time
    duration: float                 # Thời lượng âm thanh thực tế (giây)


@dataclass
class TranslationResult:
    """Kết quả nhận diện và dịch câu thoại."""
    segment_id: int
    session_id: str
    src_text: str
    tgt_text: str
    metrics: Dict[str, Any] = field(default_factory=dict)
    audio_output: Optional[np.ndarray] = None
    sample_rate_output: int = 48000

