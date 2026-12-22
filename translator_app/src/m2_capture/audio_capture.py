"""
Module M2: Thu âm trực tiếp phần cứng (Audio Capture - Real Device Only)
- Đọc PCM trực tiếp từ phần cứng microphone thật qua PipeWire (pw-record) hoặc ALSA (arecord) / sounddevice.
- Loại bỏ hoàn toàn mock/giả lập dữ liệu âm thanh.
- Có cơ chế thử lại (retry) nhiều lần khi truy vấn danh sách thiết bị phần cứng hệ thống.
- Tính toán RMS và Volume thời gian thực trên tín hiệu PCM thật từ microphone.
"""

import time
import queue
import threading
import subprocess
import numpy as np
from typing import Callable, Optional, List, Dict, Tuple
from src.core.device_utils import (
    parse_pipewire_target_id,
    query_pipewire_devices,
    query_pipewire_speaker_devices,
)
from src.m2_capture.echo_guard import FullDuplexEchoCanceller


class AudioCapture:
    def __init__(
        self,
        sample_rate: int = 16000,
        frame_duration_ms: int = 30,
        channels: int = 1,
        high_pass_filter: int = 80,
        on_volume_callback: Optional[Callable[[int, float], None]] = None,
        on_audio_frame_callback: Optional[Callable[[np.ndarray], None]] = None,
        on_buffer_overflow_callback: Optional[Callable[[str], None]] = None,
        on_error_callback: Optional[Callable[[str], None]] = None,
    ):
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.channels = channels
        self.high_pass_filter = high_pass_filter
        self.chunk_size = int(self.sample_rate * (self.frame_duration_ms / 1000.0))
        self.bytes_per_chunk = self.chunk_size * 2 * self.channels  # 16-bit PCM = 2 bytes / sample
        self.on_volume = on_volume_callback
        self.on_audio_frame = on_audio_frame_callback
        self.on_buffer_overflow = on_buffer_overflow_callback
        self.on_error = on_error_callback
        self._last_overflow_report: float = 0.0

        # Bộ điều phối nguồn thu WebRTC AEC3 cấp hệ điều hành kèm lọc thông cao 80Hz
        self.echo_canceller = FullDuplexEchoCanceller(
            sample_rate=self.sample_rate,
            frame_size=self.chunk_size,
            highpass_hz=self.high_pass_filter or 80,
            enabled=True,
        )

        self.frame_queue = queue.Queue(maxsize=1000)
        self._queue_enabled: bool = True
        self._stop_requested: bool = False
        self.is_recording = False
        self.is_muted = False
        self.capture_mode: str = "mic"  # "mic" | "speaker"
        self.current_device_id = None
        self._record_process: Optional[subprocess.Popen] = None
        self._read_thread: Optional[threading.Thread] = None

    @property
    def _sos(self):
        return self.echo_canceller._sos

    @property
    def _sos_zi(self):
        return self.echo_canceller._sos_zi

    def set_capture_mode(self, mode: str) -> None:
        """Thiết lập chế độ nguồn thu: 'mic' (Microphone/AEC) hoặc 'speaker' (Âm thanh hệ thống từ Loa)."""
        self.capture_mode = "speaker" if str(mode or "").strip().lower() == "speaker" else "mic"

    def set_queue_enabled(self, enabled: bool) -> None:
        """Bật/tắt đẩy frame vào `frame_queue` (tắt khi chỉ ghi âm WAV độc lập để tránh đầy đệm sau 30s)."""
        self._queue_enabled = bool(enabled)
        if not self._queue_enabled:
            while not self.frame_queue.empty():
                try:
                    self.frame_queue.get_nowait()
                except queue.Empty:
                    break

    @staticmethod
    def _clean_numeric_or_node_id(device_id: Optional[str]) -> Optional[str]:
        return parse_pipewire_target_id(device_id)

    def _resolve_capture_target(self, device_id: Optional[str]) -> Tuple[str, Optional[str]]:
        """
        Xác định chế độ thu và target node PipeWire cho M2:
        - 'mic': ưu tiên định tuyến qua Echo Cancellation Source (WebRTC AEC3) nếu bật.
        - 'speaker': thu monitor của Audio/Sink hệ thống (bỏ qua Mic AEC).
        """
        if self.capture_mode == "speaker":
            target_id = parse_pipewire_target_id(device_id)
            if not target_id:
                try:
                    speakers = query_pipewire_speaker_devices(retries=1, delay=0.05)
                    if speakers:
                        target_id = str(speakers[0]["id"])
                except Exception:
                    target_id = None
            return "speaker", target_id

        effective_device = self.echo_canceller.resolve_input_device(device_id)
        return "mic", parse_pipewire_target_id(effective_device)

    @staticmethod
    def list_input_devices(retries: int = 3, delay: float = 0.15) -> List[Dict]:
        """
        Liệt kê các thiết bị Microphone thật trên hệ thống Linux (PipeWire / ALSA).
        Thực hiện retry nhiều lần để đảm bảo bắt được các thiết bị phần cứng vừa cắm hoặc vừa khởi động.
        """
        return query_pipewire_devices(device_type="source", retries=retries, delay=delay)

    def start(self, device_id: Optional[str] = None):
        """
        Bắt đầu thu âm trực tiếp từ Microphone hoặc luồng âm thanh phát ra từ Loa (PipeWire Sink Monitor).
        Khởi chạy tiến trình pw-record (hoặc arecord ở chế độ mic) đọc trực tiếp luồng PCM.
        """
        if self.is_recording:
            return

        self._stop_requested = False
        self.is_recording = True
        self.current_device_id = device_id

        # Khởi tạo lại bộ lọc thông cao
        self.echo_canceller.reset()

        mode, target_id = self._resolve_capture_target(device_id)

        cmd = [
            "pw-record",
            "--raw",
            "--rate", str(self.sample_rate),
            "--channels", str(self.channels),
            "--format", "s16",
            "--latency", f"{max(10, int(self.frame_duration_ms))}ms",
        ]
        if mode == "speaker":
            # Bắt monitor trực tiếp của PipeWire Sink đang chọn mà không tạo vòng lặp Mic AEC
            cmd.extend(["-P", "{ stream.capture.sink=true }"])
        if target_id:
            cmd.extend(["--target", str(target_id)])
        cmd.append("-")

        try:
            self._record_process = self._spawn_capture_process(cmd)
        except Exception as e:
            if mode == "speaker":
                self.is_recording = False
                raise RuntimeError(f"Không thể khởi động luồng thu âm thanh từ Loa (pw-record): {e}")
            # Nếu pw-record thất bại ở chế độ mic, thử sang arecord cho ALSA thật
            try:
                alsa_cmd = [
                    "arecord",
                    "-f", "S16_LE",
                    "-r", str(self.sample_rate),
                    "-c", str(self.channels),
                    "-t", "raw",
                ]
                if target_id and target_id.startswith("hw:"):
                    alsa_cmd.extend(["-D", target_id])
                alsa_cmd.append("-")
                self._record_process = self._spawn_capture_process(alsa_cmd)
            except Exception as e2:
                self.is_recording = False
                raise RuntimeError(f"Không thể khởi động luồng thu âm thiết bị thật: {e} / {e2}")

        self._read_thread = threading.Thread(target=self._capture_worker, daemon=True)
        self._read_thread.start()

    def _spawn_capture_process(self, cmd: List[str]) -> subprocess.Popen:
        return subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=self.bytes_per_chunk * 4,
        )

    def _capture_worker(self):
        """Luồng liên tục đọc luồng PCM nhị phân thật từ stdout của tiến trình thu âm."""
        proc = self._record_process
        if not proc or not proc.stdout:
            self.is_recording = False
            return

        bytes_needed = self.bytes_per_chunk
        pending_buf = bytearray()
        unexpected_exit = False

        while self.is_recording and not self._stop_requested:
            try:
                need = bytes_needed - len(pending_buf)
                raw_chunk = proc.stdout.read(need)
                if not raw_chunk:
                    if proc.poll() is not None:
                        unexpected_exit = (not self._stop_requested)
                        break
                    time.sleep(0.005)
                    continue

                pending_buf.extend(raw_chunk)
                if len(pending_buf) < bytes_needed:
                    if proc.poll() is not None:
                        unexpected_exit = (not self._stop_requested)
                        break
                    continue

                frame_bytes = bytes(pending_buf[:bytes_needed])
                del pending_buf[:bytes_needed]
                now = time.time()

                if self.is_muted:
                    pcm = np.zeros(self.chunk_size * self.channels, dtype=np.float32)
                    volume = 0
                    rms = 0.0
                else:
                    # Chuyển đổi 16-bit PCM sang chuẩn hóa float32 [-1.0, 1.0]
                    raw_int16 = np.frombuffer(frame_bytes, dtype=np.int16)
                    pcm = raw_int16.astype(np.float32) / 32768.0

                    # Áp dụng lọc DC Offset & thông cao 80Hz (khử vọng WebRTC AEC3 chạy ở PipeWire)
                    pcm = self.echo_canceller.process_input_frame(pcm)

                    rms = float(np.sqrt(np.mean(pcm ** 2)))
                    # Đo thang đo volume 0-100% dựa trên RMS thật
                    volume = int(min(rms * 250.0, 100.0))

                if self.on_volume:
                    self.on_volume(volume, rms)

                if self.on_audio_frame is not None:
                    try:
                        self.on_audio_frame(pcm)
                    except Exception:
                        pass

                if self._queue_enabled:
                    try:
                        self.frame_queue.put_nowait((now, pcm, rms))
                    except queue.Full:
                        try:
                            self.frame_queue.get_nowait()
                            self.frame_queue.put_nowait((now, pcm, rms))
                        except Exception:
                            pass
                        if self.on_buffer_overflow and (now - self._last_overflow_report) >= 3.0:
                            self._last_overflow_report = now
                            try:
                                self.on_buffer_overflow("Bộ đệm thu âm đầu vào bị đầy (quá tải hàng đợi frame)")
                            except Exception:
                                pass

            except Exception:
                unexpected_exit = (not self._stop_requested)
                break

        self.is_recording = False
        if unexpected_exit and self.on_error:
            try:
                self.on_error("Thiết bị thu âm đã ngắt kết nối hoặc luồng PipeWire dừng đột ngột")
            except Exception:
                pass

    def stop(self):
        """Dừng tiến trình thu âm và giải phóng tài nguyên."""
        self._stop_requested = True
        self.is_recording = False
        proc = self._record_process
        self._record_process = None
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=0.2)
                except Exception:
                    pass

        if self._read_thread and self._read_thread.is_alive():
            self._read_thread.join(timeout=0.5)
            self._read_thread = None

        if proc:
            for pipe in (proc.stdout, proc.stderr):
                if pipe:
                    try:
                        pipe.close()
                    except Exception:
                        pass

        while not self.frame_queue.empty():
            try:
                self.frame_queue.get_nowait()
            except Exception:
                break

    def set_muted(self, muted: bool):
        self.is_muted = muted
