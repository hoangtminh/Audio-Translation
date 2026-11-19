"""
Module M3: Tiền xử lý / VAD / Phân đoạn (Voice Activity Detection & Segmentation)
- Tích hợp mạng nơ-ron Silero VAD ONNX chạy cục bộ qua sherpa-onnx (độ trễ <1ms).
- Cơ chế Fallback sang bộ dò năng lượng RMS động khi không có tệp mô hình.
- Ngưỡng chờ im lặng co giãn động (Dynamic Silence Hangover) theo thời lượng nói liên tục:
  * 0 - 3s: 650 - 750ms (mặc định 700ms) giữ mạch suy nghĩ, không cắt vụn ý.
  * 3 - 6s: 350 - 450ms (mặc định 400ms) bắt khoảng nghỉ giữa các mệnh đề.
  * 6 - 8s: 150 - 200ms (mặc định 180ms) chốt nhanh ở khe hở lấy hơi siêu ngắn.
  * > max_duration_seconds (8 - 10s, mặc định 9.0s): kích hoạt Soft-split tìm điểm RMS
    cực tiểu trong 1.5 - 2.4s cuối để cắt đúng khe hở giữa hai từ.
"""

import os
import logging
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
        silence_frames_limit: Optional[int] = None,  # Nếu truyền tường minh và dynamic_hangover=None -> dùng chế độ tĩnh
        min_speech_frames: int = 8,            # Tối thiểu ~240ms để lọc bỏ hoàn toàn tiếng ồn thoáng qua
        max_duration_seconds: float = 9.0,     # Ngưỡng trần (8 - 10s) kích hoạt Soft-split
        min_chunk_duration: float = 1.0,       # Ngưỡng thời lượng tối thiểu khi dùng chế độ tĩnh
        micropause_frames_limit: int = 4,      # Ngưỡng ngắt vi mô khi dùng chế độ tĩnh
        pre_speech_frames: int = 10,           # Bộ đệm trước ~300ms chống nuốt 1-2 từ đầu câu
        model_path: Optional[str] = None,
        dynamic_hangover: Optional[bool] = None,
        hangover_early_ms: int = 700,          # Giai đoạn 0 - 3s: 650 - 750ms
        hangover_mid_ms: int = 400,            # Giai đoạn 3 - 6s: 350 - 450ms
        hangover_ceil_ms: int = 180,           # Giai đoạn 6 - 8s: 150 - 200ms
        soft_split_window_sec: float = 2.0,    # Cửa sổ quét cực tiểu RMS trong 1.5 - 2.4s cuối
    ):
        self.sample_rate = sample_rate
        self.silence_threshold = silence_threshold
        self.silence_frames_limit = 17 if silence_frames_limit is None else silence_frames_limit
        self.min_speech_frames = min_speech_frames
        self.max_duration_seconds = max_duration_seconds
        self.min_chunk_duration = min_chunk_duration
        self.micropause_frames_limit = micropause_frames_limit
        self.pre_speech_frames = max(1, pre_speech_frames)
        self.pre_speech_buffer: deque = deque(maxlen=self.pre_speech_frames)

        # Nếu caller không truyền cứng silence_frames_limit -> mặc định bật Dynamic Hangover
        self.dynamic_hangover = (silence_frames_limit is None) if dynamic_hangover is None else bool(dynamic_hangover)
        self.hangover_early_ms = int(hangover_early_ms)
        self.hangover_mid_ms = int(hangover_mid_ms)
        self.hangover_ceil_ms = int(hangover_ceil_ms)
        self.soft_split_window_sec = float(min(2.4, max(1.5, soft_split_window_sec)))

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

    def get_dynamic_hangover_ms(self, speech_duration_sec: float) -> int:
        """
        Tính ngưỡng chờ im lặng động (ms) theo thời lượng đang nói liên tục:
        - 0 - 3s: 650 - 750ms (mặc định 700ms)
        - 3 - 6s: 350 - 450ms (mặc định 400ms)
        - >= 6s:  150 - 200ms (mặc định 180ms)
        """
        if speech_duration_sec < 3.0:
            return self.hangover_early_ms
        if speech_duration_sec < 6.0:
            return self.hangover_mid_ms
        return self.hangover_ceil_ms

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
        frame_dur = (len(pcm_frame) / float(self.sample_rate)) if (self.sample_rate > 0 and len(pcm_frame) > 0) else 0.03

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
                self.speech_start_time = max(0.0, frame_time - (len(self.pre_speech_buffer) * frame_dur))
                # Phục hồi toàn bộ các frame đệm trước để không bao giờ bị nuốt 1-2 từ đầu câu
                self.current_speech_frames = list(self.pre_speech_buffer)
                self.pre_speech_buffer.clear()

            self.silence_count = 0
            self.current_speech_frames.append(pcm_frame)
            vad_state = "SPEECH DETECTED"

            current_duration = len(self.current_speech_frames) * frame_dur
            if current_duration >= self.max_duration_seconds:
                if self.dynamic_hangover:
                    completed_segment = self._soft_split_segment(session_id, frame_time, frame_dur)
                else:
                    completed_segment = self._finalize_segment(session_id, frame_time)

        elif self.is_speaking:
            # Đang trong câu nói nhưng gặp khoảng lặng
            self.current_speech_frames.append(pcm_frame)
            self.silence_count += 1
            vad_state = "SPEECH DETECTED"

            current_duration = len(self.current_speech_frames) * frame_dur

            if self.dynamic_hangover:
                hangover_ms = self.get_dynamic_hangover_ms(current_duration)
                required_silence_frames = max(1, int(round((hangover_ms / 1000.0) / frame_dur)))
                if self.silence_count >= required_silence_frames:
                    completed_segment = self._finalize_segment(session_id, frame_time)
                    vad_state = "STANDBY"
            else:
                if current_duration >= self.min_chunk_duration and self.silence_count >= self.micropause_frames_limit:
                    completed_segment = self._finalize_segment(session_id, frame_time)
                    vad_state = "STANDBY"
                elif self.silence_count >= self.silence_frames_limit:
                    completed_segment = self._finalize_segment(session_id, frame_time)
                    vad_state = "STANDBY"
        else:
            # Khi đang ở trạng thái im lặng (STANDBY), liên tục ghi vào Ring Buffer đệm trước
            self.pre_speech_buffer.append(pcm_frame)

        return completed_segment, vad_state

    def _build_segment(
        self,
        frames: List[np.ndarray],
        start_time: float,
        end_time: float,
        session_id: str,
    ) -> Optional[SpeechSegment]:
        """Nối danh sách frame thành SpeechSegment đã chuẩn hóa biên độ."""
        if len(frames) < self.min_speech_frames:
            return None

        full_audio = np.concatenate(frames, axis=0)
        max_val = np.max(np.abs(full_audio))
        if max_val > 0.01:
            full_audio = full_audio / max_val * 0.95

        self.segment_counter += 1
        duration = len(full_audio) / float(self.sample_rate)
        wait_time = max(end_time - start_time, duration)

        return SpeechSegment(
            segment_id=self.segment_counter,
            session_id=session_id,
            audio_pcm=full_audio,
            sample_rate=self.sample_rate,
            start_time=start_time,
            end_time=end_time,
            segmentation_wait_time=wait_time,
            duration=duration
        )

    def _soft_split_segment(
        self,
        session_id: str,
        end_time: float,
        frame_dur: float,
    ) -> Optional[SpeechSegment]:
        """
        Soft-split khi nói liên tục vượt trần (8 - 10s):
        Quét cửa sổ 1.5 - 2.4s cuối để tìm khung có năng lượng RMS cực tiểu (khe hở giữa hai từ),
        chốt phần trước làm đoạn dịch và giữ phần dư làm đầu đoạn tiếp theo.
        """
        total_frames = len(self.current_speech_frames)
        win_frames = max(2, int(round(self.soft_split_window_sec / frame_dur)))
        guard_tail = max(1, int(round(0.10 / frame_dur)))

        search_start = max(self.min_speech_frames, total_frames - win_frames)
        search_end = max(search_start + 1, total_frames - guard_tail)

        if search_start >= total_frames - 1:
            return self._finalize_segment(session_id, end_time)

        best_idx = search_start
        min_rms = float("inf")
        for idx in range(search_start, min(search_end, total_frames)):
            frame = self.current_speech_frames[idx]
            frame_rms = float(np.sqrt(np.mean(np.square(frame, dtype=np.float32)))) if len(frame) > 0 else 0.0
            if frame_rms < min_rms:
                min_rms = frame_rms
                best_idx = idx

        split_idx = min(best_idx + 1, total_frames - 1)
        left_frames = self.current_speech_frames[:split_idx]
        right_frames = self.current_speech_frames[split_idx:]

        split_end_time = self.speech_start_time + (len(left_frames) * frame_dur)
        segment = self._build_segment(left_frames, self.speech_start_time, split_end_time, session_id)

        self.current_speech_frames = right_frames
        self.speech_start_time = split_end_time
        self.silence_count = 0
        self.is_speaking = True
        return segment

    def _finalize_segment(self, session_id: str, end_time: float) -> Optional[SpeechSegment]:
        frames = self.current_speech_frames
        start_time = self.speech_start_time
        self.current_speech_frames = []
        self.is_speaking = False
        self.silence_count = 0
        return self._build_segment(frames, start_time, end_time, session_id)
