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
import re
import numpy as np
from typing import Callable, Optional, List, Dict
from src.core.device_utils import query_pipewire_devices


class AudioCapture:
    def __init__(
        self,
        sample_rate: int = 16000,
        frame_duration_ms: int = 30,
        channels: int = 1,
        on_volume_callback: Optional[Callable[[int, float], None]] = None
    ):
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.channels = channels
        self.chunk_size = int(self.sample_rate * (self.frame_duration_ms / 1000.0))
        self.bytes_per_chunk = self.chunk_size * 2 * self.channels  # 16-bit PCM = 2 bytes / sample
        self.on_volume = on_volume_callback

        self.frame_queue = queue.Queue(maxsize=1000)
        self.is_recording = False
        self.is_muted = False
        self.current_device_id = None
        self._record_process: Optional[subprocess.Popen] = None
        self._read_thread: Optional[threading.Thread] = None

    @staticmethod
    def list_input_devices(retries: int = 3, delay: float = 0.15) -> List[Dict]:
        """
        Liệt kê các thiết bị Microphone thật trên hệ thống Linux (PipeWire / ALSA).
        Thực hiện retry nhiều lần để đảm bảo bắt được các thiết bị phần cứng vừa cắm hoặc vừa khởi động.
        """
        return query_pipewire_devices(device_type="source", retries=retries, delay=delay)

    def start(self, device_id: Optional[str] = None):
        """
        Bắt đầu thu âm trực tiếp từ thiết bị microphone thật.
        Khởi chạy tiến trình pw-record hoặc arecord đọc trực tiếp luồng PCM.
        """
        if self.is_recording:
            return

        self.is_recording = True
        self.current_device_id = device_id

        # Xác định target microphone
        target_id = None
        if device_id:
            cleaned = str(device_id).strip()
            # Trích xuất số ID nếu chuỗi có dạng "[58] Built-in..."
            m = re.match(r"^\[?(\d+)\]?", cleaned)
            if m:
                target_id = m.group(1)
            elif not cleaned.lower().startswith("default") and not cleaned.lower().startswith("auto"):
                target_id = cleaned

        cmd = [
            "pw-record",
            "--raw",
            "--rate", str(self.sample_rate),
            "--channels", str(self.channels),
            "--format", "s16"
        ]
        if target_id:
            cmd.extend(["--target", str(target_id)])
        cmd.append("-")

        try:
            self._record_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=self.bytes_per_chunk * 4
            )
        except Exception as e:
            # Nếu pw-record thất bại, thử sang arecord cho ALSA thật
            try:
                alsa_cmd = [
                    "arecord",
                    "-f", "S16_LE",
                    "-r", str(self.sample_rate),
                    "-c", str(self.channels),
                    "-t", "raw"
                ]
                if target_id and target_id.startswith("hw:"):
                    alsa_cmd.extend(["-D", target_id])
                alsa_cmd.append("-")
                self._record_process = subprocess.Popen(
                    alsa_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=self.bytes_per_chunk * 4
                )
            except Exception as e2:
                self.is_recording = False
                raise RuntimeError(f"Không thể khởi động luồng thu âm thiết bị thật: {e} / {e2}")

        self._read_thread = threading.Thread(target=self._capture_worker, daemon=True)
        self._read_thread.start()

    def _capture_worker(self):
        """Luồng liên tục đọc luồng PCM nhị phân thật từ stdout của tiến trình thu âm."""
        proc = self._record_process
        if not proc or not proc.stdout:
            self.is_recording = False
            return

        bytes_needed = self.bytes_per_chunk

        while self.is_recording:
            try:
                raw_chunk = proc.stdout.read(bytes_needed)
                if not raw_chunk or len(raw_chunk) < bytes_needed:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.005)
                    continue

                now = time.time()

                if self.is_muted:
                    pcm = np.zeros(self.chunk_size, dtype=np.float32)
                    volume = 0
                    rms = 0.0
                else:
                    # Chuyển đổi 16-bit PCM sang chuẩn hóa float32 [-1.0, 1.0]
                    raw_int16 = np.frombuffer(raw_chunk, dtype=np.int16)
                    pcm = (raw_int16.astype(np.float32) / 32768.0)
                    if pcm.ndim > 1:
                        pcm = pcm[:, 0]

                    rms = float(np.sqrt(np.mean(pcm ** 2)))
                    # Đo thang đo volume 0-100% dựa trên RMS thật
                    volume = int(min(rms * 250.0, 100.0))

                if self.on_volume:
                    self.on_volume(volume, rms)

                try:
                    self.frame_queue.put_nowait((now, pcm, rms))
                except queue.Full:
                    try:
                        self.frame_queue.get_nowait()
                        self.frame_queue.put_nowait((now, pcm, rms))
                    except Exception:
                        pass

            except Exception:
                break

        self.is_recording = False

    def stop(self):
        """Dừng tiến trình thu âm và giải phóng tài nguyên."""
        self.is_recording = False
        if self._record_process:
            try:
                self._record_process.terminate()
                self._record_process.wait(timeout=0.5)
            except Exception:
                try:
                    self._record_process.kill()
                except Exception:
                    pass
            self._record_process = None

        if self._read_thread and self._read_thread.is_alive():
            self._read_thread.join(timeout=0.5)
            self._read_thread = None

        while not self.frame_queue.empty():
            try:
                self.frame_queue.get_nowait()
            except Exception:
                break

    def set_muted(self, muted: bool):
        self.is_muted = muted
