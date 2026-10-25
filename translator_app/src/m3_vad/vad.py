"""
Module M3: Tiền xử lý / VAD / Phân đoạn (Voice Activity Detection & Segmentation)
- Chuẩn hóa tín hiệu đầu vào.
- Phát hiện tiếng nói (VAD) dựa trên năng lượng RMS động và khoảng im lặng.
- Tự động phân đoạn câu thoại thành các segment có mã thứ tự (segment_id).
- Ghi nhận thời gian bắt đầu, kết thúc và độ trễ chờ phân đoạn (segmentation wait time).
"""

import time
import numpy as np
from typing import Optional, List, Tuple

from src.core.events import SpeechSegment

__all__ = ["VoiceActivityDetector", "SpeechSegment"]

class VoiceActivityDetector:
    def __init__(
        self,
        sample_rate: int = 16000,
        silence_threshold: float = 0.04,    # Nâng ngưỡng năng lượng RMS để tránh nhận diện nhầm tạp âm phòng
        silence_frames_limit: int = 10,     # Số frame im lặng liên tiếp (~540ms) để chốt đoạn
        min_speech_frames: int = 15,        # Tối thiểu ~450ms để lọc bỏ hoàn toàn tiếng động cơ quạt / thở nhẹ
        max_duration_seconds: float = 12.0  # Độ dài tối đa của 1 đoạn câu thoại tránh trễ
    ):
        self.sample_rate = sample_rate
        self.silence_threshold = silence_threshold
        self.silence_frames_limit = silence_frames_limit
        self.min_speech_frames = min_speech_frames
        self.max_duration_seconds = max_duration_seconds

        self.reset()

    def reset(self):
        self.current_speech_frames: List[np.ndarray] = []
        self.silence_count: int = 0
        self.is_speaking: bool = False
        self.speech_start_time: float = 0.0
        self.segment_counter: int = 0

    def process_frame(
        self,
        frame_time: float,
        pcm_frame: np.ndarray,
        rms: float,
        session_id: str
    ) -> Tuple[Optional[SpeechSegment], str]:
        """
        Nhận frame PCM, cập nhật trạng thái VAD và xuất ra SpeechSegment khi kết thúc câu.
        Trả về (segment_or_none, vad_state_str: 'STANDBY' | 'SPEECH DETECTED').
        """
        vad_state = "STANDBY"
        completed_segment = None

        if rms > self.silence_threshold:
            # Phát hiện năng lượng âm thanh
            if not self.is_speaking:
                self.is_speaking = True
                self.speech_start_time = frame_time
                self.current_speech_frames = []
            
            self.silence_count = 0
            self.current_speech_frames.append(pcm_frame)
            vad_state = "SPEECH DETECTED"

            # Kiểm tra nếu câu nói vượt quá độ dài tối đa cho phép
            current_duration = len(self.current_speech_frames) * (len(pcm_frame) / self.sample_rate)
            if current_duration >= self.max_duration_seconds:
                completed_segment = self._finalize_segment(session_id, frame_time)

        elif self.is_speaking:
            # Đang trong câu nói nhưng gặp khoảng lặng ngắn
            self.current_speech_frames.append(pcm_frame)
            self.silence_count += 1
            vad_state = "SPEECH DETECTED"

            # Đạt ngưỡng im lặng chốt câu
            if self.silence_count >= self.silence_frames_limit:
                completed_segment = self._finalize_segment(session_id, frame_time)
                vad_state = "STANDBY"

        return completed_segment, vad_state

    def _finalize_segment(self, session_id: str, end_time: float) -> Optional[SpeechSegment]:
        if len(self.current_speech_frames) < self.min_speech_frames:
            # Bỏ qua tạp âm quá ngắn (< 150ms)
            self.current_speech_frames = []
            self.is_speaking = False
            self.silence_count = 0
            return None

        # Nối các frame và chuẩn hóa
        full_audio = np.concatenate(self.current_speech_frames, axis=0)
        self.current_speech_frames = []
        self.is_speaking = False
        self.silence_count = 0

        # Chuẩn hóa biên độ (peak normalization nhẹ)
        max_val = np.max(np.abs(full_audio))
        if max_val > 0.01:
            full_audio = full_audio / max_val * 0.95

        self.segment_counter += 1
        duration = len(full_audio) / float(self.sample_rate)
        wait_time = max(end_time - self.speech_start_time, duration)

        return SpeechSegment(
            segment_id=self.segment_counter,
            session_id=session_id,
            audio_pcm=full_audio,
            sample_rate=self.sample_rate,
            start_time=self.speech_start_time,
            end_time=end_time,
            segmentation_wait_time=wait_time,
            duration=duration
        )
