"""
Module M7: Chuẩn hóa & Lập lịch phát (Audio Normalization & Playback Scheduler)
- Đổi sample rate (resampling), số kênh và định dạng PCM.
- Đảm bảo thứ tự phát tuần tự đúng theo segment_id ngay cả khi suy luận ASR/TTS hoàn thành bất đồng bộ.
- Hủy bỏ các segment thuộc session_id cũ khi đổi cấu hình hoặc dừng phiên (invalidation).
- Điều chỉnh âm lượng (volume scaling) và xử lý quá tải hàng đợi (queue overflow protection).
"""

import threading
import numpy as np
from typing import Dict, Optional, Callable

class PlaybackScheduler:
    def __init__(
        self,
        target_sample_rate: int = 48000,
        target_channels: int = 2,
        on_playback_ready: Optional[Callable[[int, np.ndarray, float], None]] = None,
        on_buffer_overflow: Optional[Callable[[str], None]] = None,
    ):
        self.target_sample_rate = target_sample_rate
        self.target_channels = target_channels
        self.on_playback_ready = on_playback_ready
        self.on_buffer_overflow = on_buffer_overflow

        self.current_session_id = ""
        self.next_expected_segment_id = 1
        self.pending_segments: Dict[int, np.ndarray] = {}
        self.lock = threading.Lock()
        self._dispatch_lock = threading.Lock()
        self._in_dispatch = 0
        self._overflow_advanced = False
        self.is_active = False

    def start_session(self, session_id: str):
        """Khởi động phiên mới, xóa bỏ mọi phân đoạn của phiên cũ."""
        with self.lock:
            self.current_session_id = session_id
            self.next_expected_segment_id = 1
            self.pending_segments.clear()
            self._overflow_advanced = False
            self.is_active = True

    def stop_session(self):
        """Dừng phiên hiện tại và hủy toàn bộ hàng đợi chưa phát."""
        with self.lock:
            self.is_active = False
            self.pending_segments.clear()
            self.current_session_id = ""
            self._overflow_advanced = False

    def has_pending(self) -> bool:
        """Kiểm tra còn phân đoạn đang chờ ghép thứ tự để phát hay không."""
        with self.lock:
            return bool(self.pending_segments) or self._in_dispatch > 0

    def _emit_ready_and_overflow(self, ready_items, overflow_msg: Optional[str]) -> None:
        try:
            for seg_id, seg_to_play, duration in ready_items:
                if len(seg_to_play) > 0 and self.on_playback_ready:
                    try:
                        self.on_playback_ready(seg_id, seg_to_play, duration)
                    except Exception:
                        pass
        finally:
            if ready_items:
                with self.lock:
                    self._in_dispatch = max(0, self._in_dispatch - len(ready_items))

        if overflow_msg and self.on_buffer_overflow:
            try:
                self.on_buffer_overflow(overflow_msg)
            except Exception:
                pass

    def submit_segment(
        self,
        session_id: str,
        segment_id: int,
        audio_pcm: np.ndarray,
        sample_rate: int,
        volume_pct: int = 80
    ):
        """
        Đưa segment đã hoàn thành TTS vào bộ đệm sắp xếp thứ tự.
        Nếu thuộc phiên cũ hoặc đến muộn hơn phân đoạn đang phát, lập tức hủy bỏ.
        """
        ready_items = []
        overflow_msg = None
        with self._dispatch_lock:
            with self.lock:
                if not self.is_active or session_id != self.current_session_id:
                    return

                if segment_id < self.next_expected_segment_id:
                    # Van tự phục hồi: chỉ reset khi session mới/VAD reset và CHƯA từng overflow
                    if segment_id == 1 and not self._overflow_advanced:
                        self.next_expected_segment_id = 1
                        self.pending_segments.clear()
                    else:
                        return

                # 1. Resample sang target_sample_rate và chuẩn hóa kênh
                processed_audio = self._process_audio(audio_pcm, sample_rate, volume_pct)
                self.pending_segments[segment_id] = processed_audio

                # 2. Xếp hàng phát tuần tự theo đúng segment_id
                ready_items.extend(self._flush_ready_segments())

                # 3. Van an toàn chống kẹt hàng đợi (Queue Overflow & Head-of-Line Blocking Protection)
                if self.pending_segments and (max(self.pending_segments.keys()) - self.next_expected_segment_id >= 5):
                    overflow_msg = "Bộ đệm sắp xếp phát TTS bị đầy (bỏ qua phân đoạn trễ)"
                    self._overflow_advanced = True
                    self.next_expected_segment_id = min(self.pending_segments.keys())
                    ready_items.extend(self._flush_ready_segments())

                if ready_items:
                    self._in_dispatch += len(ready_items)

            self._emit_ready_and_overflow(ready_items, overflow_msg)

    def skip_segment(self, session_id: str, segment_id: int):
        """
        Thông báo bỏ qua một segment (khi ASR rỗng, không có giọng nói hoặc lỗi),
        giúp giải phóng hàng đợi và ngăn ngừa hiện tượng nghẽn đầu hàng (Head-of-Line Blocking).
        """
        ready_items = []
        with self._dispatch_lock:
            with self.lock:
                if not self.is_active or session_id != self.current_session_id:
                    return

                if segment_id == self.next_expected_segment_id:
                    self.next_expected_segment_id += 1
                    ready_items.extend(self._flush_ready_segments())
                elif segment_id > self.next_expected_segment_id:
                    # Đánh dấu bỏ qua trong pending_segments bằng mảng rỗng
                    self.pending_segments[segment_id] = np.zeros(0, dtype=np.float32)

                if ready_items:
                    self._in_dispatch += len(ready_items)

            if ready_items:
                self._emit_ready_and_overflow(ready_items, None)

    def _flush_ready_segments(self):
        """Thu thập tuần tự các phân đoạn liên tục đã sẵn sàng để phát ngoài lock."""
        ready = []
        while self.next_expected_segment_id in self.pending_segments:
            seg_to_play = self.pending_segments.pop(self.next_expected_segment_id)
            seg_id = self.next_expected_segment_id
            self.next_expected_segment_id += 1

            if len(seg_to_play) > 0 and self.is_active:
                duration = len(seg_to_play) / float(self.target_sample_rate)
                ready.append((seg_id, seg_to_play, duration))
        return ready

    def _process_audio(self, pcm: np.ndarray, in_sr: int, volume_pct: int) -> np.ndarray:
        if len(pcm) == 0:
            return np.zeros(0, dtype=np.float32)

        # Chuẩn hóa về mono trước khi resample
        if pcm.ndim > 1:
            pcm = pcm[:, 0]

        # Resample chất lượng cao bằng Polyphase Filter (chống méo hài / anti-aliasing)
        if in_sr != self.target_sample_rate and in_sr > 0:
            try:
                from math import gcd
                import scipy.signal as sps
                divisor = gcd(int(in_sr), int(self.target_sample_rate))
                pcm = sps.resample_poly(pcm, self.target_sample_rate // divisor, in_sr // divisor)
            except Exception:
                target_length = int((len(pcm) / float(in_sr)) * self.target_sample_rate)
                if target_length > 0:
                    x_old = np.linspace(0, 1, len(pcm), endpoint=False)
                    x_new = np.linspace(0, 1, target_length, endpoint=False)
                    pcm = np.interp(x_new, x_old, pcm)

        # Scale theo âm lượng cấu hình (0.0 - 1.0)
        gain = np.float32(max(0.0, min(float(volume_pct) / 100.0, 1.0)))
        pcm = np.asarray(pcm, dtype=np.float32) * gain

        # Chuẩn hóa số kênh (pcm đã là 1D mono ở trên)
        if self.target_channels == 2:
            pcm = np.column_stack((pcm, pcm))

        return pcm
