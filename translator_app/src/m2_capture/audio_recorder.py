"""
Module M2: Ghi âm luồng PCM đầu vào ra tệp WAV tạm và lưu theo yêu cầu người dùng.
- Ghi luồng PCM float32 trực tiếp từ AudioCapture (Microphone hoặc Loa).
- Hỗ trợ Bắt đầu / Tạm dừng / Tiếp tục / Dừng hẳn với tính thời lượng chính xác (không tính thời gian tạm dừng).
- Ghi trực tiếp ra file WAV tạm để tránh tốn RAM với bản ghi dài, xóa sạch nếu người dùng hủy lưu.
"""

import logging
import os
import shutil
import tempfile
import threading
import wave
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

logger = logging.getLogger("AudioRecorder")


class AudioRecorder:
    """Bộ ghi âm thanh PCM thành file WAV với chu trình idle -> recording <-> paused -> idle."""

    def __init__(self, sample_rate: int = 16000, channels: int = 1):
        self.sample_rate = max(8000, int(sample_rate or 16000))
        self.channels = max(1, min(2, int(channels or 1)))
        self._lock = threading.RLock()
        self.state: str = "idle"  # "idle" | "recording" | "paused"
        self._temp_path: Optional[Path] = None
        self._wav_file: Optional[wave.Wave_write] = None
        self._written_frames: int = 0

    def is_active(self) -> bool:
        with self._lock:
            return self.state in ("recording", "paused")

    def get_state(self) -> str:
        with self._lock:
            return self.state

    def get_elapsed_seconds(self) -> float:
        with self._lock:
            if self.sample_rate <= 0:
                return 0.0
            return float(self._written_frames) / float(self.sample_rate)

    def _close_wav_locked(self) -> None:
        wav_obj = self._wav_file
        self._wav_file = None
        if wav_obj is not None:
            try:
                wav_obj.close()
            except Exception as exc:
                logger.debug(f"[AudioRecorder] Lỗi đóng WAV handle: {exc}")

    @staticmethod
    def _safe_unlink(path: Optional[str | Path]) -> None:
        if path is None:
            return
        try:
            p = Path(path)
            if p.exists():
                p.unlink()
        except OSError as exc:
            logger.debug(f"[AudioRecorder] Không thể xóa file tạm {path}: {exc}")

    def start(self, sample_rate: Optional[int] = None, channels: Optional[int] = None) -> None:
        """Bắt đầu phiên ghi âm mới; nếu đang có phiên cũ chưa lưu sẽ dọn dẹp sạch trước."""
        with self._lock:
            self.discard()
            if sample_rate is not None and int(sample_rate) > 0:
                self.sample_rate = int(sample_rate)
            if channels is not None and int(channels) > 0:
                self.channels = max(1, min(2, int(channels)))

            fd, raw_path = tempfile.mkstemp(prefix="translator_rec_", suffix=".wav")
            os.close(fd)
            temp_path = Path(raw_path)
            try:
                wav_obj = wave.open(str(temp_path), "wb")
                wav_obj.setnchannels(self.channels)
                wav_obj.setsampwidth(2)  # 16-bit PCM
                wav_obj.setframerate(self.sample_rate)
            except Exception:
                self._safe_unlink(temp_path)
                raise

            self._temp_path = temp_path
            self._wav_file = wav_obj
            self._written_frames = 0
            self.state = "recording"

    def pause(self) -> bool:
        """Tạm dừng ghi thêm frame vào bản ghi hiện tại."""
        with self._lock:
            if self.state != "recording":
                return False
            self.state = "paused"
            return True

    def resume(self) -> bool:
        """Tiếp tục ghi tiếp vào bản ghi đang tạm dừng."""
        with self._lock:
            if self.state != "paused":
                return False
            self.state = "recording"
            return True

    def write_frame(self, pcm_frame: np.ndarray) -> None:
        """Ghi 1 khung PCM float32 [-1.0, 1.0] vào file WAV nếu đang ở trạng thái recording."""
        if pcm_frame is None:
            return
        with self._lock:
            if self.state != "recording" or self._wav_file is None:
                return
            arr = np.asarray(pcm_frame, dtype=np.float32)
            if arr.size == 0:
                return
            if arr.ndim > 1:
                arr = np.mean(arr, axis=1)

            frame_count = int(arr.shape[0])
            pcm_int16 = np.round(np.clip(arr, -1.0, 1.0) * 32767.0).astype("<i2")
            try:
                self._wav_file.writeframesraw(pcm_int16.tobytes())
                self._written_frames += frame_count
            except Exception as exc:
                logger.warning(f"[AudioRecorder] Lỗi ghi frame WAV: {exc}")

    def stop(self) -> Tuple[Optional[Path], float]:
        """
        Kết thúc đoạn ghi âm hiện tại và đóng header WAV.
        Trả về (đường_dẫn_file_tạm, thời_lượng_giây). Nếu không có frame nào sẽ trả (None, 0.0).
        """
        with self._lock:
            if self.state == "idle" and self._wav_file is None:
                return None, 0.0

            duration_sec = self.get_elapsed_seconds()
            frame_count = self._written_frames
            temp_path = self._temp_path

            self._close_wav_locked()
            self.state = "idle"
            self._temp_path = None
            self._written_frames = 0

            if frame_count <= 0 or temp_path is None or not temp_path.exists():
                self._safe_unlink(temp_path)
                return None, 0.0

            return temp_path, duration_sec

    @staticmethod
    def save_temp_wav(temp_path: str | Path, dest_path: str | Path) -> str:
        """Lưu file WAV tạm tới đích người dùng chọn (tự bổ sung đuôi .wav nếu thiếu)."""
        src = Path(temp_path)
        dst = Path(dest_path)
        if dst.suffix.lower() != ".wav":
            dst = dst.with_suffix(".wav")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        AudioRecorder._safe_unlink(src)
        return str(dst)

    def discard(self) -> None:
        """Hủy phiên ghi âm hiện tại hoặc file tạm chưa lưu."""
        with self._lock:
            self._close_wav_locked()
            self.state = "idle"
            self._written_frames = 0
            temp_path = self._temp_path
            self._temp_path = None
        self._safe_unlink(temp_path)