"""
Bộ điều phối nguồn thu sạch WebRTC AEC3 cấp hệ điều hành (PipeWire C++ DSP)
kèm bộ lọc thông cao 80 Hz loại bỏ DC Offset và rung chấn tần số thấp cho Module M2.
"""

import math
import threading
from typing import Optional
import numpy as np

from src.core.device_utils import query_pipewire_devices


def _butterworth_hp2_sos_and_zi(cutoff_hz: float, sample_rate: int):
    """
    Tính chính xác bộ lọc thông cao Butterworth bậc 2 dạng SOS (1x6) và trạng thái đầu zi (1x2)
    bằng biến đổi song tuyến thuần NumPy (tránh cold-import ~1s của scipy.signal lúc khởi động).
    """
    k = math.tan(math.pi * float(cutoff_hz) / float(sample_rate))
    k2 = k * k
    sq2k = math.sqrt(2.0) * k
    denom = 1.0 + sq2k + k2
    b0 = 1.0 / denom
    b1 = -2.0 / denom
    b2 = 1.0 / denom
    a1 = 2.0 * (k2 - 1.0) / denom
    a2 = (1.0 - sq2k + k2) / denom
    sos = np.array([[b0, b1, b2, 1.0, a1, a2]], dtype=np.float64)

    rhs0 = b1 - a1 * b0
    rhs1 = b2 - a2 * b0
    z0 = (rhs0 + rhs1) / (1.0 + a1 + a2)
    z1 = rhs1 - a2 * z0
    zi = np.array([[z0, z1]], dtype=np.float64)
    return sos, zi


def _sosfilt_hp2_df2t(sos: np.ndarray, x: np.ndarray, zi: np.ndarray):
    """Thực thi lọc Direct Form II Transposed cho 1 tầng SOS thuần Python/NumPy."""
    b0 = float(sos[0, 0])
    b1 = float(sos[0, 1])
    b2 = float(sos[0, 2])
    a1 = float(sos[0, 4])
    a2 = float(sos[0, 5])
    z0 = float(zi[0, 0])
    z1 = float(zi[0, 1])

    out = [0.0] * len(x)
    for idx, xn in enumerate(x.tolist()):
        yn = b0 * xn + z0
        z0 = b1 * xn - a1 * yn + z1
        z1 = b2 * xn - a2 * yn
        out[idx] = yn

    new_zi = np.array([[z0, z1]], dtype=np.float64)
    return np.array(out, dtype=np.float32), new_zi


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
        self._sos_zi_template = None
        if self.highpass_hz > 0 and self.highpass_hz < (self.sample_rate * 0.5):
            try:
                self._sos, self._sos_zi_template = _butterworth_hp2_sos_and_zi(
                    self.highpass_hz,
                    self.sample_rate,
                )
                self._sos_zi = self._sos_zi_template.copy()
            except Exception:
                self._sos = None
                self._sos_zi = None
                self._sos_zi_template = None

    def reset_filter(self):
        """Đặt lại trạng thái bộ lọc thông cao."""
        with self._lock:
            if self._sos_zi_template is not None:
                self._sos_zi = self._sos_zi_template.copy()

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
                with self._lock:
                    if self._sos_zi is None:
                        self._sos_zi = (
                            self._sos_zi_template.copy()
                            if self._sos_zi_template is not None
                            else np.zeros((1, 2), dtype=np.float64)
                        )
                    filtered, self._sos_zi = _sosfilt_hp2_df2t(self._sos, centered, self._sos_zi)
                return filtered
            except Exception:
                return centered
        return centered


EchoAndVibrationGuard = FullDuplexEchoCanceller
