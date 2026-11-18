"""
Module M6: Audio Streamer & Playback Worker
AI Audio Translator (SOICT / HUST)
"""

import logging
from math import gcd
from typing import Optional
import numpy as np

# Qt Binding Fallback
try:
    from PyQt6.QtCore import QThread, pyqtSignal as Signal
except ImportError:
    try:
        from PySide6.QtCore import QThread, Signal
    except ImportError:
        class QThread:
            def __init__(self, *args, **kwargs): super().__init__()
            def start(self): self.run()
        class _Signal:
            def emit(self, *args, **kwargs): pass
            def connect(self, fn): pass
        def Signal(*types): return _Signal()

from .base import TTSConfig
from .manager import UnifiedTTSManager

logger = logging.getLogger("TTSStreamer")


class TTSPlaybackWorker(QThread):
    """
    Worker xử lý hàng đợi TTS, chạy ngầm để không nghẽn luồng giao diện M1.
    Đẩy dữ liệu PCM ra thiết bị ảo PipeWire (Module M8) hoặc SoundDevice.
    """
    status_signal = Signal(str)
    speech_started = Signal(str)
    speech_finished = Signal()

    def __init__(
        self,
        tts_manager: UnifiedTTSManager,
        output_device_id: Optional[int] = None,
        target_sample_rate: int = 48000
    ):
        super().__init__()
        self.tts_manager = tts_manager
        self.output_device_id = output_device_id
        self.target_sr = target_sample_rate
        self._current_text = ""
        self._current_config: Optional[TTSConfig] = None
        self._is_active = True

    def set_task(self, text: str, config: TTSConfig):
        self._current_text = text
        self._current_config = config

    def stop(self):
        self._is_active = False

    def _resample(self, pcm_data: np.ndarray, orig_sr: int) -> np.ndarray:
        """Module M7: Chuẩn hóa Sample Rate về chuẩn Virtual Mic (48kHz)."""
        if orig_sr == self.target_sr or len(pcm_data) == 0:
            return pcm_data
        try:
            from scipy.signal import resample_poly
            divisor = gcd(orig_sr, self.target_sr)
            up = self.target_sr // divisor
            down = orig_sr // divisor
            return resample_poly(pcm_data, up, down).astype(np.float32)
        except Exception:
            # Tuyến tính fallback nếu scipy lỗi
            duration = len(pcm_data) / float(orig_sr)
            target_length = int(duration * self.target_sr)
            x_old = np.linspace(0, 1, len(pcm_data), endpoint=False)
            x_new = np.linspace(0, 1, target_length, endpoint=False)
            return np.interp(x_new, x_old, pcm_data).astype(np.float32)

    def run(self):
        if not self._current_text or not self._current_config:
            return

        self.status_signal.emit("Đang tổng hợp giọng nói (TTS)...")
        self.speech_started.emit(self._current_text)

        try:
            import sounddevice as sd

            stream_gen = self.tts_manager.synthesize_stream(
                self._current_text, self._current_config
            )

            with sd.OutputStream(
                samplerate=self.target_sr,
                channels=1,
                dtype="float32",
                device=self.output_device_id
            ) as stream:
                for chunk in stream_gen:
                    if not self._is_active:
                        break
                    if len(chunk.pcm_data) > 0:
                        resampled_pcm = self._resample(chunk.pcm_data, chunk.sample_rate)
                        stream.write(resampled_pcm)

            self.status_signal.emit("Đã phát xong tới Micro ảo.")
        except Exception as e:
            logger.error(f"Lỗi phát âm thanh TTS: {e}")
            self.status_signal.emit(f"Lỗi TTS: {str(e)}")
        finally:
            self.speech_finished.emit()

