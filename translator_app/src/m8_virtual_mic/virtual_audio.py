"""
Module M8: Kết nối Audio Output / Micro Ảo (Virtual Audio Endpoint - Real Device Only)
- Quản lý và kết nối với driver / cơ chế PipeWire trên Linux (pw-play, pw-loopback).
- Liệt kê các sink phát âm thanh thật trên hệ thống với cơ chế retry nhiều lần.
- Loại bỏ hoàn toàn mock data / sleep giả lập, phát âm thanh PCM thật.
"""

import os
import time
import subprocess
import threading
import numpy as np
from typing import List, Dict, Optional, Callable
from src.core.device_utils import (
    invalidate_wpctl_cache,
    parse_pipewire_target_id,
    query_pipewire_devices,
    run_wpctl_status_cached,
)


_M8_PW_PROPS = '{ application.name="AIAudioTranslator_M8" node.name="AIAudioTranslator_M8" }'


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

        self.is_playing = False
        self._pipewire_process = None
        self._stream_proc = None
        self._stream_lock = threading.Lock()
        self._play_proc = None
        self._play_target_id: Optional[str] = None
        self._play_lock = threading.Lock()
        self._play_stop_event = threading.Event()

    @staticmethod
    def list_output_devices(retries: int = 3, delay: float = 0.15) -> List[Dict]:
        """
        Liệt kê các thiết bị Output Sink thật trên hệ thống Linux (PipeWire / ALSA).
        Hỗ trợ retry nhiều lần để cập nhật tức thời khi thiết bị được cắm thêm.
        KHÔNG sử dụng danh sách giả lập.
        """
        return query_pipewire_devices(device_type="sink", retries=retries, delay=delay)

    @staticmethod
    def _restart_pipewire(delay_sec: float) -> None:
        subprocess.run(["systemctl", "--user", "restart", "pipewire"], check=False)
        invalidate_wpctl_cache()
        time.sleep(delay_sec)

    def ensure_pipewire_virtual_mic(self) -> bool:
        """
        Khởi tạo PipeWire Virtual Source / Sink nếu cần kết nối micro ảo sang ứng dụng chat.
        Tự động tạo file cấu hình chuẩn ~/.config/pipewire/pipewire.conf.d/virtual-mic.conf nếu chưa có.
        """
        config_dir = os.path.expanduser("~/.config/pipewire/pipewire.conf.d")
        conf_file = os.path.join(config_dir, "virtual-mic.conf")
        if VirtualAudioEndpoint._virtual_mic_checked and os.path.exists(conf_file):
            return True

        # 1. Kiểm tra xem Virtual_Translator_Sink đã tồn tại chưa
        try:
            stdout = run_wpctl_status_cached(timeout=1.0)
            if stdout and "Virtual_Translator_Sink" in stdout:
                VirtualAudioEndpoint._virtual_mic_checked = True
                return True
        except Exception:
            pass

        # 2. Tạo file cấu hình pipewire persistent nếu chưa có
        try:
            os.makedirs(config_dir, exist_ok=True)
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
                self._restart_pipewire(0.5)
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
        và nạp lại dịch vụ pipewire nếu nguồn Echo Cancellation Source chưa xuất hiện hoặc config thay đổi.
        """
        config_dir = os.path.expanduser("~/.config/pipewire/pipewire.conf.d")
        conf_file = os.path.join(config_dir, "echo-cancel.conf")
        desired_conf = '''context.modules = [
  {
    name = libpipewire-module-echo-cancel
    flags = [ nofail ]
    args = {
      library.name = aec/libspa-aec-webrtc
      monitor.mode = true
      aec.args = {
        webrtc.gain_control = true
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

        if VirtualAudioEndpoint._echo_cancel_checked and current_conf == desired_conf:
            return True

        aec_loaded = False
        try:
            stdout = run_wpctl_status_cached(timeout=1.0)
            if stdout and (
                "Echo Cancellation Source" in stdout or "Mic_Khu_Vong_AEC" in stdout
            ):
                aec_loaded = True
                if current_conf == desired_conf:
                    VirtualAudioEndpoint._echo_cancel_checked = True
                    return True
        except Exception:
            pass

        aec_module = "/usr/lib/x86_64-linux-gnu/pipewire-0.3/libpipewire-module-echo-cancel.so"
        if not os.path.exists(aec_module):
            return False

        try:
            os.makedirs(config_dir, exist_ok=True)
            config_changed = (current_conf != desired_conf)
            if config_changed:
                with open(conf_file, "w", encoding="utf-8") as f:
                    f.write(desired_conf)

            if not aec_loaded or config_changed:
                self._restart_pipewire(0.4)

            VirtualAudioEndpoint._echo_cancel_checked = True
            return True
        except Exception:
            return False

    @staticmethod
    def _parse_pw_target_id(device_id: Optional[str]) -> Optional[str]:
        return parse_pipewire_target_id(device_id)

    @staticmethod
    def _adapt_pcm_for_stream(
        pcm_data: np.ndarray,
        in_sr: int,
        stream_sr: int,
        stream_channels: int,
    ) -> bytes:
        """Chuẩn hóa PCM đầu vào về đúng định dạng int16/sample_rate/channels của luồng pw-play cố định."""
        if pcm_data.dtype == np.int16:
            f32 = pcm_data.astype(np.float32) / 32768.0
        else:
            f32 = np.asarray(pcm_data, dtype=np.float32)

        if in_sr > 0 and stream_sr > 0 and in_sr != stream_sr and len(f32) > 1:
            out_len = max(1, int(round(len(f32) * float(stream_sr) / float(in_sr))))
            x_old = np.linspace(0.0, 1.0, num=len(f32), endpoint=False, dtype=np.float64)
            x_new = np.linspace(0.0, 1.0, num=out_len, endpoint=False, dtype=np.float64)
            if f32.ndim == 1:
                f32 = np.interp(x_new, x_old, f32).astype(np.float32)
            else:
                cols = [np.interp(x_new, x_old, f32[:, c]) for c in range(f32.shape[1])]
                f32 = np.column_stack(cols).astype(np.float32)

        if stream_channels == 2:
            if f32.ndim == 1:
                arr = np.column_stack((f32, f32))
            elif f32.shape[1] == 1:
                arr = np.column_stack((f32[:, 0], f32[:, 0]))
            else:
                arr = f32[:, :2]
        else:
            arr = f32 if f32.ndim == 1 else np.mean(f32, axis=1, dtype=np.float32)

        pcm16 = (np.clip(arr, -1.0, 1.0) * 32767.0).astype(np.int16)
        return np.ascontiguousarray(pcm16).tobytes()

    def _close_proc_locked(self, proc: Optional[subprocess.Popen]):
        if not proc:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=0.3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    @staticmethod
    def _spawn_pw_play(
        rate: int,
        channels: int,
        latency_ms: int,
        target_id: Optional[str],
    ) -> subprocess.Popen:
        cmd = [
            "pw-play",
            "--raw",
            "--rate", str(int(rate)),
            "--channels", str(int(channels)),
            "--format", "s16",
            "--latency", f"{int(latency_ms)}ms",
            "-P", _M8_PW_PROPS,
        ]
        if target_id:
            cmd.extend(["--target", str(target_id)])
        cmd.append("-")
        return subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )

    def _spawn_play_proc(self, target_id: Optional[str]) -> subprocess.Popen:
        return self._spawn_pw_play(self.sample_rate, self.channels, 30, target_id)

    def _ensure_play_proc_locked(self, target_id: Optional[str]) -> bool:
        """Đảm bảo `_play_proc` còn sống và đúng `target_id`. Trả về True nếu vừa spawn mới."""
        if self._play_proc is not None and (
            self._play_target_id != target_id or self._play_proc.poll() is not None
        ):
            self._close_proc_locked(self._play_proc)
            self._play_proc = None
            self._play_target_id = None

        if self._play_proc is None:
            self._play_proc = self._spawn_play_proc(target_id)
            self._play_target_id = target_id
            return True
        return False

    def _write_pcm_chunks(self, proc: subprocess.Popen, pcm_out: bytes, chunk_bytes: int) -> bool:
        """Bơm PCM theo lát ~50ms để phản hồi nhanh nếu dừng phiên giữa chừng."""
        offset = 0
        total = len(pcm_out)
        while offset < total:
            if self._play_stop_event.is_set():
                return False
            end_off = min(total, offset + chunk_bytes)
            proc.stdin.write(pcm_out[offset:end_off])
            offset = end_off
        if self._play_stop_event.is_set():
            return False
        proc.stdin.flush()
        return True

    def is_playback_aborted(self) -> bool:
        """Kiểm tra luồng phát vừa được yêu cầu hủy có chủ đích hay không."""
        return self._play_stop_event.is_set()

    def stop_playback_stream(self):
        """Đóng tiến trình pw-play cố định dùng cho phát TTS."""
        self._play_stop_event.set()
        with self._play_lock:
            proc = self._play_proc
            self._play_proc = None
            self._play_target_id = None
        self._close_proc_locked(proc)

    def play_pcm(
        self,
        pcm_data: np.ndarray,
        duration_sec: float,
        device_id: Optional[str] = None,
        sample_rate: Optional[int] = None,
        channels: Optional[int] = None
    ) -> bool:
        """
        Phát âm thanh PCM qua một tiến trình pw-play cố định duy trì suốt phiên
        để PipeWire WebRTC AEC3 giữ nguyên ước lượng trễ loa -> mic, không nén gắt đầu câu TTS.
        """
        if len(pcm_data) == 0:
            return False

        stream_sr = int(self.sample_rate)
        stream_ch = int(self.channels)
        in_sr = int(sample_rate or stream_sr)
        target_id = parse_pipewire_target_id(device_id)
        pcm_out = self._adapt_pcm_for_stream(pcm_data, in_sr, stream_sr, stream_ch)
        if not pcm_out:
            return False

        bytes_per_sec = max(1, stream_sr * stream_ch * 2)
        expected_dur = float(duration_sec) if duration_sec and duration_sec > 0 else (len(pcm_out) / float(bytes_per_sec))
        frame_bytes = max(2, stream_ch * 2)
        chunk_bytes = max(frame_bytes, ((bytes_per_sec // 20) // frame_bytes) * frame_bytes)  # ~50ms mỗi gói

        self._play_stop_event.clear()
        self.is_playing = True
        try:
            with self._play_lock:
                spawned_here = self._ensure_play_proc_locked(target_id)
                t_start = time.monotonic()
                wrote_ok = False
                for attempt in range(2):
                    proc = self._play_proc
                    if not proc or not proc.stdin:
                        break
                    try:
                        wrote_ok = self._write_pcm_chunks(proc, pcm_out, chunk_bytes)
                        break
                    except (BrokenPipeError, OSError, ValueError):
                        # Dừng chủ đích (stop_playback_stream đóng stdin) -> thoát êm, không báo lỗi giả
                        self._close_proc_locked(proc)
                        self._play_proc = None
                        self._play_target_id = None
                        if self._play_stop_event.is_set():
                            return False
                        if attempt == 0 and not spawned_here:
                            self._play_proc = self._spawn_play_proc(target_id)
                            self._play_target_id = target_id
                            spawned_here = True
                            continue
                        raise

                if not wrote_ok:
                    return False

                # Giữ block theo thời lượng phát thực tế để is_tts_playing đồng bộ chính xác với loa ngoài
                remaining = expected_dur - (time.monotonic() - t_start)
                if remaining > 0.005:
                    self._play_stop_event.wait(timeout=remaining)
                return not self._play_stop_event.is_set()
        except Exception as e:
            if not self._play_stop_event.is_set() and self.on_error:
                self.on_error(f"Lỗi phát âm thanh PipeWire: {e}")
            return False
        finally:
            self.is_playing = False

    def start_stream(self, sample_rate: int = 16000, channels: int = 1, device_id: Optional[str] = None):
        """Khởi động luồng phát realtime trực tiếp (passthrough) sang Virtual Mic."""
        self.stop_playback_stream()
        self.stop_stream()
        target_id = parse_pipewire_target_id(device_id)

        with self._stream_lock:
            try:
                self._stream_proc = self._spawn_pw_play(sample_rate, channels, 40, target_id)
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
            proc = self._stream_proc
            self._stream_proc = None
        self._close_proc_locked(proc)

    def close(self):
        self.is_playing = False
        self.stop_playback_stream()
        self.stop_stream()
        if self._pipewire_process:
            try:
                self._pipewire_process.terminate()
            except Exception:
                pass
            self._pipewire_process = None
