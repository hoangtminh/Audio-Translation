"""
Module M3: Tiền xử lý / VAD / Phân đoạn (Voice Activity Detection & Segmentation)
- Tích hợp mạng nơ-ron Silero VAD ONNX chạy cục bộ qua sherpa-onnx (độ trễ <1ms).
- Cơ chế Fallback sang bộ dò năng lượng RMS động khi không có tệp mô hình.
- Tự động phân đoạn câu thoại thành các segment có mã thứ tự (segment_id).
- Ghi nhận thời gian bắt đầu, kết thúc và độ trễ chờ phân đoạn (segmentation wait time).
"""

import os
import time
import logging
from pathlib import Path
from typing import Optional, List, Tuple
import numpy as np

from collections import deque
from src.core.events import SpeechSegment
try:
    from src.core.paths import get_vad_model_path
except ImportError:
    get_vad_model_path = None

logger = logging.getLogger("M3_VAD")

__all__ = ["VoiceActivityDetector", "SpeechSegment"]


class VoiceActivityDetector:
    def __init__(
        self,
        sample_rate: int = 16000,
        silence_threshold: float = 0.04,       # Ngưỡng năng lượng RMS dự phòng
        silence_frames_limit: int = 17,        # Số frame im lặng liên tiếp (~500ms tại 30ms/frame) để chốt đoạn ngắt quãng
        min_speech_frames: int = 8,            # Tối thiểu ~240ms để lọc bỏ hoàn toàn tiếng ồn thoáng qua
        max_duration_seconds: float = 2.0,     # Tách câu dài thành các đoạn PCM vừa đủ khoảng 1-2s để giảm độ trễ
        min_chunk_duration: float = 1.0,       # Ngưỡng thời lượng tối thiểu (1.0s) trước khi cho phép ngắt vi mô
        micropause_frames_limit: int = 4,      # Số frame ngắt nhẹ (~120ms) trong dải [1.0s - 2.0s] để tách tự nhiên
        pre_speech_frames: int = 10,           # Bộ đệm đệm trước ~300ms chống nuốt 1-2 từ đầu câu
        model_path: Optional[str] = None
    ):
        self.sample_rate = sample_rate
        self.silence_threshold = silence_threshold
        self.silence_frames_limit = silence_frames_limit
        self.min_speech_frames = min_speech_frames
        self.max_duration_seconds = max_duration_seconds
        self.min_chunk_duration = min_chunk_duration
        self.micropause_frames_limit = micropause_frames_limit
        self.pre_speech_frames = max(1, pre_speech_frames)
        self.pre_speech_buffer: deque = deque(maxlen=self.pre_speech_frames)

        # Khởi tạo mô hình mạng nơ-ron Silero VAD ONNX
        self._silero_detector = None
        self._init_silero_vad(model_path)

        self.reset_session()

    def _init_silero_vad(self, custom_model_path: Optional[str] = None):
        """Khởi tạo Silero VAD ONNX qua sherpa-onnx."""
        candidate_path = custom_model_path
        if not candidate_path and get_vad_model_path:
            candidate_path = get_vad_model_path()

        if candidate_path and os.path.isfile(candidate_path):
            try:
                import sherpa_onnx
                config = sherpa_onnx.VadModelConfig()
                config.silero_vad.model = str(candidate_path)
                config.silero_vad.threshold = 0.5
                config.silero_vad.min_silence_duration = 0.5
                config.silero_vad.min_speech_duration = 0.15
                config.sample_rate = self.sample_rate
                self._silero_detector = sherpa_onnx.VoiceActivityDetector(
                    config, buffer_size_in_seconds=max(10.0, self.max_duration_seconds * 2)
                )
                logger.info(f"[M3 VAD] Đã nạp thành công Silero VAD ONNX từ: {candidate_path}")
            except Exception as e:
                logger.warning(f"[M3 VAD] Không thể khởi tạo Silero VAD: {e}. Sẽ dùng bộ dò RMS.")
                self._silero_detector = None
        else:
            logger.info("[M3 VAD] Chưa tìm thấy tệp silero_vad.onnx. Sử dụng bộ dò năng lượng RMS mặc định.")

    @property
    def is_silero_active(self) -> bool:
        """Kiểm tra xem mạng nơ-ron Silero VAD có đang hoạt động hay không."""
        return self._silero_detector is not None

    def reset(self):
        """Reset trạng thái phát hiện câu nói hiện tại (không reset bộ đếm segment_counter)."""
        self.current_speech_frames: List[np.ndarray] = []
        self.silence_count: int = 0
        self.is_speaking: bool = False
        self.speech_start_time: float = 0.0
        if hasattr(self, "pre_speech_buffer"):
            self.pre_speech_buffer.clear()
        if self._silero_detector is not None:
            try:
                self._silero_detector.reset()
            except Exception:
                pass

    def reset_session(self):
        """Khởi tạo lại toàn bộ phiên thu âm mới, bao gồm cả bộ đếm thứ tự phân đoạn."""
        self.reset()
        self.segment_counter = 0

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

        # Phát hiện tiếng nói qua Silero VAD hoặc bộ dò RMS
        is_speech = False
        if self._silero_detector is not None:
            try:
                samples = np.ascontiguousarray(pcm_frame, dtype=np.float32)
                if samples.ndim > 1:
                    samples = samples[:, 0]
                self._silero_detector.accept_waveform(samples)
                is_speech = self._silero_detector.is_speech_detected()
                while not self._silero_detector.empty():
                    self._silero_detector.pop()
            except Exception:
                is_speech = (rms > self.silence_threshold)
        else:
            is_speech = (rms > self.silence_threshold)

        if is_speech:
            if not self.is_speaking:
                self.is_speaking = True
                frame_dur = len(pcm_frame) / float(self.sample_rate) if self.sample_rate > 0 else 0.03
                self.speech_start_time = max(0.0, frame_time - (len(self.pre_speech_buffer) * frame_dur))
                # Phục hồi toàn bộ các frame đệm trước để không bao giờ bị nuốt 1-2 từ đầu câu
                self.current_speech_frames = list(self.pre_speech_buffer)
                self.pre_speech_buffer.clear()
            
            self.silence_count = 0
            self.current_speech_frames.append(pcm_frame)
            vad_state = "SPEECH DETECTED"

            # Tách câu dài thành các đoạn PCM vừa đủ (khoảng 1-2s) để giảm độ trễ
            current_duration = len(self.current_speech_frames) * (len(pcm_frame) / self.sample_rate)
            if current_duration >= self.max_duration_seconds:
                completed_segment = self._finalize_segment(session_id, frame_time)

        elif self.is_speaking:
            # Đang trong câu nói nhưng gặp khoảng lặng ngắn
            self.current_speech_frames.append(pcm_frame)
            self.silence_count += 1
            vad_state = "SPEECH DETECTED"

            current_duration = len(self.current_speech_frames) * (len(pcm_frame) / self.sample_rate)

            # 1. Tách câu tự nhiên tại khoảng lặng vi mô giữa các từ/vế câu trong khoảng [1.0s - 2.0s]
            if current_duration >= self.min_chunk_duration and self.silence_count >= self.micropause_frames_limit:
                completed_segment = self._finalize_segment(session_id, frame_time)
                vad_state = "STANDBY"
            # 2. Hoặc đạt ngưỡng ngắt quãng 500ms để chốt câu khi dừng nói
            elif self.silence_count >= self.silence_frames_limit:
                completed_segment = self._finalize_segment(session_id, frame_time)
                vad_state = "STANDBY"
        else:
            # Khi đang ở trạng thái im lặng (STANDBY), liên tục ghi vào Ring Buffer đệm trước
            self.pre_speech_buffer.append(pcm_frame)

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
