"""
Module M3: Tiền xử lý / VAD / Phân đoạn (Voice Activity Detection & Segmentation)
- Tích hợp mạng nơ-ron Silero VAD ONNX chạy cục bộ qua sherpa-onnx (độ trễ <1ms).
- Cơ chế Fallback sang bộ dò năng lượng RMS động khi không có tệp mô hình.
- Ngưỡng chờ im lặng co giãn động (Dynamic Silence Hangover) theo thời lượng nói liên tục:
  * 0 - 3s: 650 - 750ms (mặc định 700ms) giữ mạch suy nghĩ, không cắt vụn ý.
  * 3 - 6s: 350 - 450ms (mặc định 400ms) bắt khoảng nghỉ giữa các mệnh đề.
  * >= 6s: tối thiểu 300ms để không cắt cụt giữa câu khi AEC nén âm thoáng qua.
  * > max_duration_seconds (8 - 10s, mặc định 9.0s): kích hoạt Soft-split tìm điểm RMS
    cực tiểu trong 1.5 - 2.4s cuối để cắt đúng khe hở giữa hai từ.
"""

import os
import logging
import threading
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
        min_speech_frames: int = 4,            # Tối thiểu ~120ms để giữ từ/đuôi câu ngắn mà vẫn lọc nhiễu thoáng qua
        max_duration_seconds: float = 9.0,     # Ngưỡng trần (8 - 10s) kích hoạt Soft-split
        min_chunk_duration: float = 1.0,       # Ngưỡng thời lượng tối thiểu khi dùng chế độ tĩnh
        micropause_frames_limit: int = 4,      # Ngưỡng ngắt vi mô khi dùng chế độ tĩnh
        pre_speech_frames: int = 16,           # Bộ đệm trước ~480ms chống nuốt từ đầu câu
        model_path: Optional[str] = None,
        dynamic_hangover: Optional[bool] = None,
        hangover_early_ms: int = 700,          # Giai đoạn 0 - 3s: 650 - 750ms
        hangover_mid_ms: int = 400,            # Giai đoạn 3 - 6s: 350 - 450ms
        hangover_ceil_ms: int = 300,           # Giai đoạn >= 6s: sàn tối thiểu 300ms
        soft_split_window_sec: float = 2.0,    # Cửa sổ quét cực tiểu RMS trong 1.5 - 2.4s cuối
        silero_threshold: float = 0.35,        # Ngưỡng xác suất Silero VAD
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
        self.silero_threshold = float(min(0.95, max(0.05, silero_threshold)))

        # Khởi tạo mô hình mạng nơ-ron Silero VAD ONNX
        self._lock = threading.RLock()
        self._speech_epoch: int = 0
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
                config.silero_vad.threshold = self.silero_threshold
                config.silero_vad.min_silence_duration = 0.5
                config.silero_vad.min_speech_duration = 0.10
                config.sample_rate = self.sample_rate
                self._silero_detector = sherpa_onnx.VoiceActivityDetector(
                    config, buffer_size_in_seconds=max(30.0, self.max_duration_seconds * 2)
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
        with self._lock:
            self._speech_epoch += 1
            self.current_speech_frames: List[np.ndarray] = []
            self.silence_count: int = 0
            self.is_speaking: bool = False
            self.speech_start_time: float = 0.0
            self.pre_speech_buffer.clear()
            if self._silero_detector is not None:
                try:
                    self._silero_detector.reset()
                except Exception:
                    pass

    def reset_session(self):
        """Khởi tạo lại toàn bộ phiên thu âm mới, bao gồm cả bộ đếm thứ tự phân đoạn."""
        with self._lock:
            self.reset()
            self.segment_counter = 0

    def flush_active_segment(self, session_id: str, end_time: Optional[float] = None) -> Optional[SpeechSegment]:
        """
        Ép chốt đoạn giọng nói đang thu dở (nếu có) khi người dùng bấm Tạm dừng,
        thay vì hủy bỏ phần âm thanh cuối cùng trước khi hết ngưỡng hangover.
        """
        with self._lock:
            self.pre_speech_buffer.clear()
            if not self.is_speaking:
                if self._silero_detector is not None:
                    try:
                        self._silero_detector.reset()
                    except Exception:
                        pass
                return None

            frame_dur = 0.03
            if self.current_speech_frames and self.sample_rate > 0 and len(self.current_speech_frames[0]) > 0:
                frame_dur = len(self.current_speech_frames[0]) / float(self.sample_rate)
            est_end = self.speech_start_time + (len(self.current_speech_frames) * frame_dur)
            resolved_end = est_end if end_time is None else max(est_end, float(end_time))
            segment = self._finalize_segment(session_id, resolved_end)
            if self._silero_detector is not None:
                try:
                    self._silero_detector.reset()
                except Exception:
                    pass
            return segment

    def set_max_duration_seconds(self, seconds: float):
        """Cập nhật ngưỡng trần thời lượng nói tối đa an toàn luồng."""
        with self._lock:
            self.max_duration_seconds = max(1.0, float(seconds))

    @staticmethod
    def _normalize_peak(audio: np.ndarray) -> np.ndarray:
        """Chuẩn hóa biên độ đỉnh về 0.95 nếu tín hiệu vượt ngưỡng nhiễu nền 0.01."""
        max_val = float(np.max(np.abs(audio))) if len(audio) > 0 else 0.0
        if max_val > 0.01:
            return audio / max_val * 0.95
        return audio

    @staticmethod
    def _frame_rms(frame: np.ndarray) -> float:
        if len(frame) == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(frame, dtype=np.float32))))

    def get_live_audio_snapshot(
        self, min_samples: int = 0
    ) -> Optional[Tuple[np.ndarray, float, int, int]]:
        """
        Chụp bản sao mảng PCM của đoạn đang nói hiện tại (không làm gián đoạn thu âm)
        để Streaming ASR nhận diện trực tiếp. Trả về `(audio_pcm, start_time, total_samples, speech_epoch)`.
        """
        with self._lock:
            if not self.is_speaking or len(self.current_speech_frames) < self.min_speech_frames:
                return None
            full_audio = np.concatenate(self.current_speech_frames, axis=0)
            total_samples = len(full_audio)
            if total_samples < min_samples:
                return None
            audio_copy = self._normalize_peak(full_audio.astype(np.float32, copy=True))
            return audio_copy, float(self.speech_start_time), total_samples, int(self._speech_epoch)

    def trim_committed_prefix(self, cut_sample: int, expected_epoch: int) -> bool:
        """
        Cắt bỏ `cut_sample` mẫu ở đầu buffer đang nói (thuộc câu đã chốt sau ASR)
        và giữ nguyên phần âm thanh dư (gồm cả các frame mới vừa thu thêm) cho câu kế tiếp.
        """
        with self._lock:
            if not self.is_speaking or self._speech_epoch != expected_epoch or cut_sample <= 0:
                return False
            if not self.current_speech_frames:
                return False

            frame_len = max(1, len(self.current_speech_frames[0]))
            full_audio = np.concatenate(self.current_speech_frames, axis=0)
            if cut_sample >= len(full_audio):
                return False

            remaining = full_audio[cut_sample:]

            # Chia lại thành các frame chuẩn để current_duration tiếp tục chính xác
            self.current_speech_frames = [
                remaining[idx:idx + frame_len]
                for idx in range(0, len(remaining), frame_len)
            ]
            self.speech_start_time += float(cut_sample) / float(self.sample_rate)
            self.silence_count = 0
            return True

    def get_dynamic_hangover_ms(self, speech_duration_sec: float) -> int:
        """
        Tính ngưỡng chờ im lặng động (ms) theo thời lượng đang nói liên tục:
        - 0 - 3s: 650 - 750ms (mặc định 700ms)
        - 3 - 6s: 350 - 450ms (mặc định 400ms)
        - >= 6s:  tối thiểu 300ms (mặc định 300ms)
        """
        if speech_duration_sec < 3.0:
            return self.hangover_early_ms
        if speech_duration_sec < 6.0:
            return self.hangover_mid_ms
        return self.hangover_ceil_ms

    @staticmethod
    def _prepare_silero_frame(pcm_frame: np.ndarray, frame_rms: Optional[float] = None) -> np.ndarray:
        """Chuẩn hóa gain mềm tối đa 5x (kèm tanh) cho frame đưa vào Silero VAD mà không biến dạng audio gốc."""
        samples = np.ascontiguousarray(pcm_frame, dtype=np.float32)
        if samples.ndim > 1:
            samples = samples[:, 0]
        if len(samples) == 0:
            return samples
        eff_rms = frame_rms if frame_rms is not None else VoiceActivityDetector._frame_rms(samples)
        frame_peak = float(np.max(np.abs(samples)))
        if eff_rms > 0.003 and 0.005 < frame_peak < 0.25:
            boost = min(5.0, 0.35 / frame_peak)
            return np.tanh(samples * boost).astype(np.float32)
        return samples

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
        with self._lock:
            vad_state = "STANDBY"
            completed_segment = None
            frame_dur = (len(pcm_frame) / float(self.sample_rate)) if (self.sample_rate > 0 and len(pcm_frame) > 0) else 0.03

            # Phát hiện tiếng nói qua Silero VAD hoặc bộ dò RMS
            is_speech = False
            if self._silero_detector is not None:
                try:
                    vad_frame = self._prepare_silero_frame(pcm_frame, frame_rms=rms)
                    self._silero_detector.accept_waveform(vad_frame)
                    is_speech = self._silero_detector.is_speech_detected()
                    while not self._silero_detector.empty():
                        self._silero_detector.pop()
                except Exception:
                    is_speech = (rms > self.silence_threshold)
            else:
                is_speech = (rms > self.silence_threshold)

            if is_speech:
                if not self.is_speaking:
                    self._speech_epoch += 1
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
                    should_finalize = self.silence_count >= required_silence_frames
                else:
                    should_finalize = (
                        (current_duration >= self.min_chunk_duration and self.silence_count >= self.micropause_frames_limit)
                        or self.silence_count >= self.silence_frames_limit
                    )

                if should_finalize:
                    completed_segment, vad_state = self._finalize_with_onset_recovery(
                        session_id, frame_time, frame_dur
                    )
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

        full_audio = self._normalize_peak(np.concatenate(frames, axis=0))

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

    def _split_at(
        self,
        split_idx: int,
        frame_dur: float,
        session_id: str,
    ) -> Optional[SpeechSegment]:
        """Tách current_speech_frames tại `split_idx`, chốt phần trái và giữ phần phải tiếp tục nói."""
        left_frames = self.current_speech_frames[:split_idx]
        right_frames = self.current_speech_frames[split_idx:]
        split_time = self.speech_start_time + (len(left_frames) * frame_dur)
        segment = self._build_segment(left_frames, self.speech_start_time, split_time, session_id)

        self.current_speech_frames = right_frames
        self.speech_start_time = split_time
        self.silence_count = 0
        self.is_speaking = True
        self._speech_epoch += 1
        return segment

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

        best_idx = min(
            range(search_start, min(search_end, total_frames)),
            key=lambda idx: self._frame_rms(self.current_speech_frames[idx]),
        )
        split_idx = min(best_idx + 1, total_frames - 1)
        return self._split_at(split_idx, frame_dur, session_id)

    def _finalize_with_onset_recovery(
        self,
        session_id: str,
        end_time: float,
        frame_dur: float,
        min_active_tail_frames: int = 3,
    ) -> Tuple[Optional[SpeechSegment], str]:
        """
        Chốt segment khi đạt ngưỡng hangover; nếu cuối buffer có khe lặng rồi mới bật lên
        âm đầu câu mới (do trễ cửa sổ Silero VAD), tách ngay tại khe lặng và chuyển phần âm mới
        sang `current_speech_frames` để không làm rơi âm đầu câu tiếp theo.
        """
        frames = self.current_speech_frames
        n = len(frames)
        scan_frames = min(max(0, n - self.min_speech_frames), max(10, int(round(0.75 / frame_dur))))
        if scan_frames < min_active_tail_frames + 3:
            return self._finalize_segment(session_id, end_time), "STANDBY"

        start_scan = n - scan_frames
        tail_rms = [self._frame_rms(frames[i]) for i in range(start_scan, n)]
        search_limit = len(tail_rms) - min_active_tail_frames
        if search_limit <= 1:
            return self._finalize_segment(session_id, end_time), "STANDBY"

        min_rel = min(range(search_limit), key=lambda k: tail_rms[k])
        valley_rms = tail_rms[min_rel]
        active_tail = tail_rms[min_rel + 1:]
        last_two_rms = float(np.mean(tail_rms[-2:]))
        quiet_ceiling = max(self.silence_threshold * 0.65, 0.015)
        speech_floor = max(self.silence_threshold * 1.35, valley_rms * 3.5, 0.05)

        if not (
            valley_rms <= quiet_ceiling
            and max(active_tail) >= speech_floor
            and last_two_rms >= self.silence_threshold
        ):
            return self._finalize_segment(session_id, end_time), "STANDBY"

        onset_rel = min_rel + 1
        while onset_rel < len(tail_rms) - 1 and tail_rms[onset_rel] <= quiet_ceiling * 1.5:
            onset_rel += 1
        split_idx = start_scan + max(min_rel, onset_rel - 2)
        if split_idx < self.min_speech_frames or (n - split_idx) < min_active_tail_frames:
            return self._finalize_segment(session_id, end_time), "STANDBY"

        return self._split_at(split_idx, frame_dur, session_id), "SPEECH DETECTED"

    def _finalize_segment(self, session_id: str, end_time: float) -> Optional[SpeechSegment]:
        frames = self.current_speech_frames
        start_time = self.speech_start_time
        self.current_speech_frames = []
        self.is_speaking = False
        self.silence_count = 0
        self._speech_epoch += 1
        return self._build_segment(frames, start_time, end_time, session_id)
