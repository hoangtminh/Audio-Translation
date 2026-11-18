"""
Bộ điều phối nguồn thu sạch WebRTC AEC3 cấp hệ điều hành (PipeWire C++ DSP)
kèm bộ lọc thông cao 80 Hz loại bỏ DC Offset và rung chấn tần số thấp cho Module M2.
"""

import threading
from typing import Optional
import numpy as np

from src.core.device_utils import query_pipewire_devices


class FullDuplexEchoCanceller:
    """
    Điều phối nguồn thu micro sạch từ bộ xử lý C++ WebRTC AEC của PipeWire
    (`Echo Cancellation Source` / `Mic_Khu_Vong_AEC`) và lọc thông cao Butterworth bậc 2 tại 80 Hz.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_size: int = 480,
        highpass_hz: float = 80.0,
        enabled: bool = True,
    ):
        self.sample_rate = int(sample_rate)
        self.frame_size = int(frame_size)
        self.highpass_hz = float(highpass_hz) if highpass_hz else 80.0
        self.enabled = bool(enabled)

        self._lock = threading.RLock()

        # Bộ lọc thông cao Butterworth bậc 2 dạng SOS ổn định số (cắt DC & rung chấn < 80 Hz)
        self._sos = None
        self._sos_zi = None
        if self.highpass_hz > 0:
            try:
                import scipy.signal as sps
                self._sos = sps.butter(
                    2,
                    self.highpass_hz,
                    btype="highpass",
                    fs=self.sample_rate,
                    output="sos",
                )
                self._sos_zi = sps.sosfilt_zi(self._sos)
            except Exception:
                self._sos = None
                self._sos_zi = None

    def reset_filter(self):
        """Đặt lại trạng thái bộ lọc thông cao."""
        with self._lock:
            if self._sos is not None:
                try:
                    import scipy.signal as sps
                    self._sos_zi = sps.sosfilt_zi(self._sos)
                except Exception:
                    pass

    def reset(self):
        """Đặt lại trạng thái bộ lọc."""
        self.reset_filter()

    def resolve_input_device(self, device_id: Optional[str]) -> Optional[str]:
        """
        Tự động định tuyến M2 sang nguồn `Echo Cancellation Source` (WebRTC AEC3 C++ của PipeWire)
        khi bật khử vọng và người dùng chưa chỉ định cứng một thiết bị phần cứng cụ thể.
        """
        if not self.enabled:
            return device_id

        cleaned = str(device_id).strip().lower() if device_id is not None else ""
        is_default_selection = (
            not cleaned
            or cleaned.startswith("default")
            or cleaned.startswith("auto")
        )
        if not is_default_selection:
            return device_id

        try:
            devices = query_pipewire_devices(device_type="source", retries=1)
            for dev in devices:
                if dev.get("is_aec") and dev.get("id"):
                    return str(dev["id"])
        except Exception:
            pass

        return device_id

    def process_input_frame(self, mic_pcm: np.ndarray) -> np.ndarray:
        """Loại bỏ DC Offset và lọc thông cao 80 Hz trên khung PCM thu từ M2."""
        pcm_f32 = np.asarray(mic_pcm, dtype=np.float32)
        if len(pcm_f32) == 0:
            return pcm_f32

        centered = (pcm_f32 - np.mean(pcm_f32)).astype(np.float32)
        if self._sos is not None:
            try:
                import scipy.signal as sps
                with self._lock:
                    if self._sos_zi is None:
                        self._sos_zi = sps.sosfilt_zi(self._sos)
                    filtered, self._sos_zi = sps.sosfilt(self._sos, centered, zi=self._sos_zi)
                return filtered.astype(np.float32)
            except Exception:
                return centered
        return centered


EchoAndVibrationGuard = FullDuplexEchoCanceller
