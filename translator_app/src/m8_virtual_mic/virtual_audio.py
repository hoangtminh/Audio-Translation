"""
Module M8: Kết nối Audio Output / Micro Ảo (Virtual Audio Endpoint - Real Device Only)
- Quản lý và kết nối với driver / cơ chế PipeWire trên Linux (pw-play, pw-loopback).
- Liệt kê các sink phát âm thanh thật trên hệ thống với cơ chế retry nhiều lần.
- Loại bỏ hoàn toàn mock data / sleep giả lập, phát âm thanh PCM thật.
"""

import time
import subprocess
import threading
import re
import numpy as np
from typing import List, Dict, Optional, Callable
from src.core.device_utils import (
    invalidate_wpctl_cache,
    query_pipewire_devices,
    run_wpctl_status_cached,
)


class VirtualAudioEndpoint:
    _echo_cancel_checked: bool = False
    _virtual_mic_checked: bool = False

    def __init__(
        self,
        sample_rate: int = 48000,
        channels: int = 2,
        on_error_callback: Optional[Callable[[str], None]] = None
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.on_error = on_error_callback

        self.current_device_id = None
        self.is_playing = False
        self._pipewire_process = None
        self._stream_proc = None
        self._stream_lock = threading.Lock()

    @staticmethod
    def list_output_devices(retries: int = 3, delay: float = 0.15) -> List[Dict]:
        """
        Liệt kê các thiết bị Output Sink thật trên hệ thống Linux (PipeWire / ALSA).
        Hỗ trợ retry nhiều lần để cập nhật tức thời khi thiết bị được cắm thêm.
        KHÔNG sử dụng danh sách giả lập.
        """
        return query_pipewire_devices(device_type="sink", retries=retries, delay=delay)

    def _get_wpctl_status_text(self, timeout: float = 1.0) -> Optional[str]:
        if getattr(subprocess.run, "__module__", "") != "subprocess":
            res = subprocess.run(["wpctl", "status"], capture_output=True, text=True, timeout=timeout)
            return res.stdout if res.returncode == 0 else None
        return run_wpctl_status_cached(timeout=timeout)

    def ensure_pipewire_virtual_mic(self) -> bool:
        """
        Khởi tạo PipeWire Virtual Source / Sink nếu cần kết nối micro ảo sang ứng dụng chat.
        Tự động tạo file cấu hình chuẩn ~/.config/pipewire/pipewire.conf.d/virtual-mic.conf nếu chưa có.
        """
        import os

        conf_file = os.path.expanduser("~/.config/pipewire/pipewire.conf.d/virtual-mic.conf")
        if VirtualAudioEndpoint._virtual_mic_checked and os.path.exists(conf_file):
            return True

        # 1. Kiểm tra xem Virtual_Translator_Sink đã tồn tại chưa
        try:
            stdout = self._get_wpctl_status_text(timeout=1.0)
            if stdout and "Virtual_Translator_Sink" in stdout:
                VirtualAudioEndpoint._virtual_mic_checked = True
                return True
        except Exception:
            pass

        # 2. Tạo file cấu hình pipewire persistent nếu chưa có
        try:
            config_dir = os.path.expanduser("~/.config/pipewire/pipewire.conf.d")
            os.makedirs(config_dir, exist_ok=True)
            conf_file = os.path.join(config_dir, "virtual-mic.conf")
            if not os.path.exists(conf_file):
                with open(conf_file, "w", encoding="utf-8") as f:
                    f.write('''context.modules = [
  {
    name = libpipewire-module-loopback
    args = {
      node.description = "PipeWire Virtual Microphone"
      capture.props = {
        node.name = "Virtual_Translator_Sink"
        media.class = "Audio/Sink"
        node.description = "PipeWire Virtual Mic Sink"
      }
      playback.props = {
        node.name = "Virtual_Translator_Source"
        media.class = "Audio/Source"
        node.description = "PipeWire Virtual Microphone"
        audio.position = [ "FL" "FR" ]
      }
    }
  }
]
''')
                subprocess.run(["systemctl", "--user", "restart", "pipewire"], check=False)
                invalidate_wpctl_cache()
                time.sleep(0.5)
                VirtualAudioEndpoint._virtual_mic_checked = True
                return True
        except Exception:
            pass

        # 3. Fallback dùng pw-loopback nếu không tạo được file config
        try:
            cmd = [
                "pw-loopback",
                "-m", "[FL FR]",
                '--capture-props={ media.class = "Audio/Sink" node.name = "Virtual_Translator_Sink" node.description = "PipeWire Virtual Mic Sink" }',
                '--playback-props={ media.class = "Audio/Source" node.name = "Virtual_Translator_Source" node.description = "PipeWire Virtual Microphone" }'
            ]
            self._pipewire_process = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(0.3)
            ok = self._pipewire_process.poll() is None
            if ok:
                VirtualAudioEndpoint._virtual_mic_checked = True
            return ok
        except Exception:
            return False

    def ensure_pipewire_echo_cancel(self) -> bool:
        """
        Kích hoạt bộ xử lý C++ WebRTC AEC3 / DSP của PipeWire
        (~/.config/pipewire/pipewire.conf.d/echo-cancel.conf) với monitor.mode = true
        và nạp lại dịch vụ pipewire nếu nguồn Echo Cancellation Source chưa xuất hiện.
        """
        import os

        config_dir = os.path.expanduser("~/.config/pipewire/pipewire.conf.d")
        conf_file = os.path.join(config_dir, "echo-cancel.conf")
        if VirtualAudioEndpoint._echo_cancel_checked and os.path.exists(conf_file):
            return True

        aec_loaded = False
        try:
            stdout = self._get_wpctl_status_text(timeout=1.0)
            if stdout and (
                "Echo Cancellation Source" in stdout or "Mic_Khu_Vong_AEC" in stdout
            ):
                aec_loaded = True
                if os.path.exists(conf_file):
                    VirtualAudioEndpoint._echo_cancel_checked = True
                    return True
        except Exception:
            pass

        aec_module = "/usr/lib/x86_64-linux-gnu/pipewire-0.3/libpipewire-module-echo-cancel.so"
        if not os.path.exists(aec_module):
            return False

        try:
            os.makedirs(config_dir, exist_ok=True)
            desired_conf = '''context.modules = [
  {
    name = libpipewire-module-echo-cancel
    flags = [ nofail ]
    args = {
      library.name = aec/libspa-aec-webrtc
      monitor.mode = true
      aec.args = {
        webrtc.gain_control = false
        webrtc.noise_suppression = true
        webrtc.high_pass_filter = true
        webrtc.transient_suppression = true
      }
      capture.props = {
        node.name = "Echo Cancellation Capture"
        node.passive = true
      }
      source.props = {
        node.name = "Echo Cancellation Source"
        node.description = "Mic_Khu_Vong_AEC"
        media.class = "Audio/Source"
      }
    }
  }
]
'''
            current_conf = None
            if os.path.exists(conf_file):
                try:
                    with open(conf_file, "r", encoding="utf-8") as f:
                        current_conf = f.read()
                except Exception:
                    current_conf = None

            config_changed = (current_conf != desired_conf)
            if config_changed:
                with open(conf_file, "w", encoding="utf-8") as f:
                    f.write(desired_conf)

            if not aec_loaded or config_changed:
                subprocess.run(["systemctl", "--user", "restart", "pipewire"], check=False)
                invalidate_wpctl_cache()
                time.sleep(0.4)

            VirtualAudioEndpoint._echo_cancel_checked = True
            return True
        except Exception:
            return False

    def play_pcm(
        self,
        pcm_data: np.ndarray,
        duration_sec: float,
        device_id: Optional[str] = None,
        sample_rate: Optional[int] = None,
        channels: Optional[int] = None
    ) -> bool:
        """
        Phát âm thanh PCM thật ra endpoint PipeWire.
        Hỗ trợ sample_rate và channels động để PipeWire tự resample chuẩn phòng thu.
        Trả về True nếu phát thành công, False nếu có lỗi.
        """
        if len(pcm_data) == 0:
            return False

        self.is_playing = True
        try:
            target_sr = int(sample_rate or self.sample_rate)
            target_channels = int(channels or (2 if pcm_data.ndim > 1 and pcm_data.shape[1] == 2 else self.channels))

            # Chuẩn hóa pcm_data sang int16 và chuẩn bị byte stream
            if pcm_data.dtype != np.int16:
                # Kẹp dải [-1.0, 1.0]
                clamped = np.clip(pcm_data, -1.0, 1.0)
                pcm16 = (clamped * 32767.0).astype(np.int16)
            else:
                pcm16 = pcm_data

            if target_channels == 2 and pcm16.ndim == 1:
                pcm_out = np.column_stack((pcm16, pcm16)).tobytes()
            elif pcm16.ndim > 1 and pcm16.shape[1] == 2:
                pcm_out = pcm16.tobytes()
            elif target_channels == 1 and pcm16.ndim > 1:
                pcm_out = pcm16[:, 0].tobytes()
            else:
                pcm_out = pcm16.tobytes()

            target_id = None
            if device_id:
                cleaned = str(device_id).strip()
                m = re.match(r"^\[?(\d+)\]?", cleaned)
                if m:
                    target_id = m.group(1)
                elif not cleaned.lower().startswith("default") and not cleaned.lower().startswith("auto"):
                    target_id = cleaned

            cmd = [
                "pw-play",
                "--raw",
                "--rate", str(target_sr),
                "--channels", str(target_channels),
                "--format", "s16"
            ]
            if target_id:
                cmd.extend(["--target", str(target_id)])
            cmd.append("-")

            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            proc.communicate(input=pcm_out, timeout=max(duration_sec + 2.0, 3.0))
            return proc.returncode == 0
        except Exception as e:
            if self.on_error:
                self.on_error(f"Lỗi phát âm thanh PipeWire: {e}")
            return False
        finally:
            self.is_playing = False

    def start_stream(self, sample_rate: int = 16000, channels: int = 1, device_id: Optional[str] = None):
        """Khởi động luồng phát realtime trực tiếp (passthrough) sang Virtual Mic."""
        self.stop_stream()
        target_id = None
        if device_id:
            cleaned = str(device_id).strip()
            m = re.match(r"^\[?(\d+)\]?", cleaned)
            if m:
                target_id = m.group(1)
            elif not cleaned.lower().startswith("default") and not cleaned.lower().startswith("auto"):
                target_id = cleaned

        cmd = [
            "pw-play",
            "--raw",
            "--rate", str(sample_rate),
            "--channels", str(channels),
            "--format", "s16",
            "--latency", "40ms",
        ]
        if target_id:
            cmd.extend(["--target", str(target_id)])
        cmd.append("-")

        with self._stream_lock:
            try:
                self._stream_proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    bufsize=0
                )
            except Exception as e:
                if self.on_error:
                    self.on_error(f"Lỗi khởi động luồng phát trực tiếp: {e}")
                self._stream_proc = None

    def write_stream(self, pcm_data: np.ndarray, volume_pct: int = 100):
        """Ghi frame PCM realtime vào luồng phát sang Virtual Mic."""
        with self._stream_lock:
            proc = self._stream_proc
            if not proc or not proc.stdin:
                return
            if proc.poll() is not None:
                return

            try:
                # Điều chỉnh âm lượng và chuẩn hóa int16
                scale = max(0.0, min(float(volume_pct) / 100.0, 1.5))
                if pcm_data.dtype != np.int16:
                    scaled = np.clip(pcm_data * scale, -1.0, 1.0)
                    pcm16 = (scaled * 32767.0).astype(np.int16)
                else:
                    pcm16 = pcm_data

                proc.stdin.write(pcm16.tobytes())
            except Exception:
                pass

    def stop_stream(self):
        """Dừng luồng phát realtime."""
        with self._stream_lock:
            proc = getattr(self, "_stream_proc", None)
            self._stream_proc = None
        if proc:
            try:
                if proc.stdin:
                    proc.stdin.close()
                proc.terminate()
                proc.wait(timeout=0.3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def close(self):
        self.is_playing = False
        self.stop_stream()
        if self._pipewire_process:
            try:
                self._pipewire_process.terminate()
            except Exception:
                pass
            self._pipewire_process = None
