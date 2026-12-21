"""
PipeWire System Audio Router (M2 Speaker Loopback Isolation)
Tạo Loa trung gian ảo (Null Sink) và điều hướng luồng phát của hệ thống
(Zoom, Microsoft Teams, trình duyệt...) đi vào App để dịch mà không phát đè tiếng gốc
ra loa thật, đồng thời giữ nguyên đầu ra M8 (AIAudioTranslator_M8) phát tiếng dịch
ra Loa máy tính ở chế độ Full-Duplex 100%.

An toàn & chống kẹt loa hệ thống:
- Chỉ tạo Null Sink động theo phiên bằng `pw-loopback` (không sửa file cấu hình PipeWire vĩnh viễn).
- Tự lưu trạng thái khôi phục (`router_state.json`); nếu tiến trình dừng/crash, tự động trả lại
  loa mặc định hệ thống ban đầu khi khôi phục hoặc khởi động lại app.
"""

import atexit
import json
import logging
import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from src.core.paths import get_user_config_path
from src.core.device_utils import (
    _is_virtual_translator_sink,
    invalidate_wpctl_cache,
    query_pipewire_speaker_devices,
)

logger = logging.getLogger("SystemAudioRouter")

CAPTURE_SINK_NODE_NAME = "Translator_Speaker_Input_Sink"
CAPTURE_SINK_DESC = "AI Translator System Audio Input"
CAPTURE_OUT_NODE_NAME = "Translator_Speaker_Input_Sink_Out"
M8_APP_NAME = "AIAudioTranslator_M8"

_EXCLUDED_STREAM_TOKENS = (
    M8_APP_NAME.lower(),
    "translator_speaker_input",
    "ai translator system audio",
    "echo-cancel",
    "echo cancellation",
    "virtual_translator",
)


def get_router_state_path() -> Path:
    """Đường dẫn file trạng thái tạm để khôi phục loa mặc định nếu app từng thoát đột ngột."""
    return get_user_config_path().parent / "router_state.json"


class PipeWireSystemAudioRouter:
    """
    Điều phối luồng phát máy tính -> Null Sink (`Translator_Speaker_Input_Sink`) -> App M2,
    tách biệt hoàn toàn khỏi luồng phát bản dịch M8 (`AIAudioTranslator_M8` -> Loa thật).
    """

    def __init__(self, poll_interval_sec: float = 1.2):
        self.poll_interval_sec = max(0.4, float(poll_interval_sec))
        self._lock = threading.RLock()
        self._loopback_proc: Optional[subprocess.Popen] = None
        self._watcher_thread: Optional[threading.Thread] = None
        self._watcher_stop = threading.Event()

        self._active: bool = False
        self._paused: bool = False
        self.capture_sink_id: Optional[str] = None
        self.capture_sink_serial: Optional[str] = None
        self.target_speaker_id: Optional[str] = None
        self.target_speaker_serial: Optional[str] = None
        self.orig_default_sink_id: Optional[str] = None
        self.orig_default_sink_name: Optional[str] = None
        self._moved_stream_ids: Set[str] = set()

        atexit.register(self._atexit_cleanup)

    def _atexit_cleanup(self):
        try:
            self.stop_routing()
        except Exception:
            pass

    def is_active(self) -> bool:
        with self._lock:
            return bool(self._active and not self._paused and self.capture_sink_id)

    def get_capture_sink_id(self) -> Optional[str]:
        with self._lock:
            return self.capture_sink_id if (self._active and not self._paused) else None

    def get_playback_target_id(self, configured_output_id: Optional[str] = None) -> Optional[str]:
        """
        Trả về node ID đầu ra an toàn cho M8 khi router đang hoạt động:
        - Nếu người dùng đã chọn đầu ra cụ thể (không phải capture sink), dùng đầu ra đó.
        - Nếu configured_output_id là None/default trong lúc Capture Sink đang là default OS sink,
          bắt buộc trỏ về loa vật lý ban đầu (`orig_default_sink_id`) để M8 không tự phát ngược vào Capture Sink.
        """
        if configured_output_id:
            cleaned = str(configured_output_id).strip()
            lower = cleaned.lower()
            if cleaned and not lower.startswith("default") and not lower.startswith("auto"):
                if self.capture_sink_id and cleaned == str(self.capture_sink_id):
                    return self.orig_default_sink_id or self.target_speaker_id
                return configured_output_id
        with self._lock:
            return self.orig_default_sink_id or self.target_speaker_id

    @staticmethod
    def _run_pw_dump(timeout: float = 1.5) -> List[Dict]:
        res = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=timeout)
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout)
        return data if isinstance(data, list) else []

    @staticmethod
    def _get_default_sink_name() -> Optional[str]:
        try:
            res = subprocess.run(
                ["pw-metadata", "0", "default.audio.sink"],
                capture_output=True,
                text=True,
                timeout=1.2,
            )
            if res.returncode == 0 and res.stdout:
                m = re.search(r'"name"\s*:\s*"([^"]+)"', res.stdout)
                if m:
                    return m.group(1)
        except Exception:
            pass
        return None

    @staticmethod
    def _find_sink_nodes(dump: List[Dict]) -> List[Dict]:
        return [
            obj for obj in dump
            if obj.get("type") == "PipeWire:Interface:Node"
            and obj.get("info", {}).get("props", {}).get("media.class") == "Audio/Sink"
        ]

    @staticmethod
    def _is_physical_sink_node(props: Dict) -> bool:
        combined = f"{props.get('node.name', '')} {props.get('node.description', '')}"
        return not _is_virtual_translator_sink(combined)

    @staticmethod
    def _is_excluded_playback_stream(props: Dict) -> bool:
        fields = " ".join(
            str(props.get(k, "") or "")
            for k in ("node.name", "application.name", "node.description", "application.process.binary")
        ).lower()
        return any(tok in fields for tok in _EXCLUDED_STREAM_TOKENS)

    def _resolve_restore_sink(
        self,
        dump: Optional[List[Dict]] = None,
        prefer_sink_id: Optional[str] = None,
    ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Tìm (id, node_name, serial) của loa thật để làm điểm khôi phục an toàn."""
        nodes = self._find_sink_nodes(dump) if dump is not None else []
        physical = [n for n in nodes if self._is_physical_sink_node(n.get("info", {}).get("props", {}))]

        if prefer_sink_id:
            for n in physical:
                if str(n.get("id")) == str(prefer_sink_id):
                    props = n.get("info", {}).get("props", {})
                    return str(n["id"]), props.get("node.name"), str(props.get("object.serial", ""))

        default_name = self._get_default_sink_name()
        if default_name and CAPTURE_SINK_NODE_NAME not in default_name:
            for n in physical:
                props = n.get("info", {}).get("props", {})
                if props.get("node.name") == default_name:
                    return str(n["id"]), default_name, str(props.get("object.serial", ""))

        if physical:
            n = physical[0]
            props = n.get("info", {}).get("props", {})
            return str(n["id"]), props.get("node.name"), str(props.get("object.serial", ""))

        speakers = query_pipewire_speaker_devices(retries=1, delay=0.05)
        if speakers:
            return str(speakers[0]["id"]), speakers[0].get("raw_name"), None
        return None, None, None

    def _save_state_file(self, pid: Optional[int]):
        try:
            state_path = get_router_state_path()
            state_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "pid": pid,
                "orig_default_sink_id": self.orig_default_sink_id,
                "orig_default_sink_name": self.orig_default_sink_name,
                "timestamp": time.time(),
            }
            state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as e:
            logger.debug(f"[SystemAudioRouter] Không thể ghi router_state.json: {e}")

    @staticmethod
    def _clear_state_file():
        try:
            state_path = get_router_state_path()
            if state_path.exists():
                state_path.unlink()
        except Exception:
            pass

    @staticmethod
    def _terminate_orphan_pid(pid: Optional[int]):
        if not pid or pid <= 0 or pid == os.getpid():
            return
        try:
            cmdline_path = Path(f"/proc/{int(pid)}/cmdline")
            if cmdline_path.exists():
                cmdline = cmdline_path.read_bytes().decode(errors="replace")
                if CAPTURE_SINK_NODE_NAME not in cmdline:
                    return
            os.kill(int(pid), signal.SIGTERM)
        except Exception:
            pass

    def recover_orphaned_routing(self) -> bool:
        """
        Kiểm tra khi khởi động app: nếu lần chạy trước thoát đột ngột và để kẹt
        `Translator_Speaker_Input_Sink` làm loa mặc định, tự động khôi phục về loa thật.
        """
        state_path = get_router_state_path()
        saved: Dict = {}
        if state_path.exists():
            try:
                saved = json.loads(state_path.read_text(encoding="utf-8"))
            except Exception:
                saved = {}

        default_name = self._get_default_sink_name()
        is_stuck_default = bool(default_name and CAPTURE_SINK_NODE_NAME in default_name)

        if not saved and not is_stuck_default:
            return False

        try:
            dump = self._run_pw_dump(timeout=1.2)
        except Exception:
            dump = []

        prefer_id = saved.get("orig_default_sink_id")
        restore_id, _, _ = self._resolve_restore_sink(dump, prefer_sink_id=prefer_id)

        if restore_id:
            subprocess.run(["wpctl", "set-default", str(restore_id)], capture_output=True, timeout=1.5, check=False)

        self._terminate_orphan_pid(saved.get("pid"))
        self._clear_state_file()
        invalidate_wpctl_cache()
        logger.info(f"[SystemAudioRouter] Đã khôi phục loa mặc định hệ thống (sink={restore_id}) sau phiên trước.")
        return True

    def _spawn_capture_sink(self) -> Tuple[Optional[str], Optional[str]]:
        cmd = [
            "pw-loopback",
            "-m",
            "[FL FR]",
            f'--capture-props={{ media.class = "Audio/Sink" node.name = "{CAPTURE_SINK_NODE_NAME}" node.description = "{CAPTURE_SINK_DESC}" priority.session = 10 node.pause-on-idle = false }}',
            f'--playback-props={{ media.class = "Stream/Output/Audio" node.name = "{CAPTURE_OUT_NODE_NAME}" node.autoconnect = false node.passive = true }}',
        ]
        self._loopback_proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if self._loopback_proc.poll() is not None:
                break
            try:
                dump = self._run_pw_dump(timeout=1.0)
                for node in self._find_sink_nodes(dump):
                    props = node.get("info", {}).get("props", {})
                    if props.get("node.name") == CAPTURE_SINK_NODE_NAME:
                        return str(node["id"]), str(props.get("object.serial", ""))
            except Exception:
                pass
            time.sleep(0.08)
        return None, None

    @staticmethod
    def _extract_outgoing_targets(dump: List[Dict]) -> Dict[str, Set[str]]:
        port_to_node: Dict[str, str] = {}
        for obj in dump:
            if obj.get("type") == "PipeWire:Interface:Port":
                node_id = obj.get("info", {}).get("props", {}).get("node.id")
                if node_id is not None:
                    port_to_node[str(obj["id"])] = str(node_id)

        outgoing_targets: Dict[str, Set[str]] = {}
        for obj in dump:
            if obj.get("type") != "PipeWire:Interface:Link":
                continue
            info = obj.get("info", {})
            out_n = info.get("output-node-id")
            in_n = info.get("input-node-id")
            if out_n is not None and in_n is not None:
                src_node, dst_node = str(out_n), str(in_n)
            else:
                out_p = info.get("output-port-id")
                in_p = info.get("input-port-id")
                if out_p is None or in_p is None:
                    continue
                src_node = port_to_node.get(str(out_p), "")
                dst_node = port_to_node.get(str(in_p), "")
            if src_node and dst_node:
                outgoing_targets.setdefault(src_node, set()).add(dst_node)
        return outgoing_targets

    def sync_playback_streams(self) -> int:
        """
        Quét các luồng phát đang hoạt động (Zoom, Teams, Chrome...) đang phát vào loa thật
        và chuyển `target.object` sang `Translator_Speaker_Input_Sink` (trừ M8 `AIAudioTranslator_M8`).
        """
        with self._lock:
            if not self._active or self._paused or not self.capture_sink_id or not self.capture_sink_serial:
                return 0
            cap_id = str(self.capture_sink_id)
            cap_serial = str(self.capture_sink_serial)
            watch_sink_ids: Set[str] = set()
            if self.target_speaker_id:
                watch_sink_ids.add(str(self.target_speaker_id))
            if self.orig_default_sink_id:
                watch_sink_ids.add(str(self.orig_default_sink_id))

        try:
            dump = self._run_pw_dump(timeout=1.2)
        except Exception:
            return 0

        if not dump:
            return 0

        sink_nodes = self._find_sink_nodes(dump)
        phys_sink_ids = {
            str(n["id"]) for n in sink_nodes
            if self._is_physical_sink_node(n.get("info", {}).get("props", {}))
        }
        if not watch_sink_ids:
            watch_sink_ids = phys_sink_ids

        outgoing_targets = self._extract_outgoing_targets(dump)

        moved_count = 0
        for obj in dump:
            if obj.get("type") != "PipeWire:Interface:Node":
                continue
            props = obj.get("info", {}).get("props", {})
            if props.get("media.class") != "Stream/Output/Audio":
                continue
            if self._is_excluded_playback_stream(props):
                continue

            stream_id = str(obj["id"])
            connected_sinks = outgoing_targets.get(stream_id, set())
            if cap_id in connected_sinks:
                continue

            should_move = bool(connected_sinks & watch_sink_ids)
            if not should_move:
                target_obj = str(props.get("target.object", "") or "")
                if target_obj and target_obj in {self.target_speaker_serial, *watch_sink_ids}:
                    should_move = True

            if not should_move:
                continue

            try:
                subprocess.run(
                    ["pw-metadata", stream_id, "target.object", cap_serial, "Spa:Id"],
                    capture_output=True,
                    timeout=1.2,
                    check=False,
                )
                with self._lock:
                    self._moved_stream_ids.add(stream_id)
                moved_count += 1
                logger.info(
                    f"[SystemAudioRouter] Đã chuyển luồng '{props.get('application.name') or props.get('node.name')}' "
                    f"(id={stream_id}) -> {CAPTURE_SINK_NODE_NAME} ({cap_id})"
                )
            except Exception as e:
                logger.debug(f"[SystemAudioRouter] Lỗi chuyển luồng {stream_id}: {e}")

        return moved_count

    def _start_watcher(self):
        self._stop_watcher()
        self._watcher_stop.clear()
        self._watcher_thread = threading.Thread(target=self._watcher_loop, daemon=True)
        self._watcher_thread.start()

    def _stop_watcher(self):
        self._watcher_stop.set()
        if self._watcher_thread and self._watcher_thread.is_alive() and self._watcher_thread is not threading.current_thread():
            self._watcher_thread.join(timeout=0.5)
        self._watcher_thread = None

    def _watcher_loop(self):
        while not self._watcher_stop.is_set():
            if self._watcher_stop.wait(timeout=self.poll_interval_sec):
                break
            try:
                self.sync_playback_streams()
            except Exception:
                pass

    def start_routing(self, target_speaker_id: Optional[str] = None) -> Optional[str]:
        """
        Khởi động Null Sink và điều hướng âm thanh máy tính đi qua App trước khi tới Loa thật.
        Trả về node ID của Capture Sink (dùng làm `--target` cho AudioCapture) hoặc None nếu thất bại.
        """
        with self._lock:
            if self._active and self.capture_sink_id:
                if self._paused:
                    self.resume_routing()
                return self.capture_sink_id

            try:
                dump = self._run_pw_dump(timeout=1.2)
            except Exception:
                dump = []

            orig_id, orig_name, orig_serial = self._resolve_restore_sink(dump, prefer_sink_id=None)
            tgt_id, _, tgt_serial = self._resolve_restore_sink(dump, prefer_sink_id=target_speaker_id)

            self.orig_default_sink_id = orig_id or tgt_id
            self.orig_default_sink_name = orig_name
            self.target_speaker_id = tgt_id or self.orig_default_sink_id
            self.target_speaker_serial = tgt_serial or orig_serial
            self._moved_stream_ids.clear()

            try:
                cap_id, cap_serial = self._spawn_capture_sink()
            except Exception as e:
                logger.warning(f"[SystemAudioRouter] Không thể tạo Capture Sink bằng pw-loopback: {e}")
                self._cleanup_loopback_proc()
                return None

            if not cap_id or not cap_serial:
                logger.warning("[SystemAudioRouter] Timeout chờ Capture Sink xuất hiện trong PipeWire.")
                self._cleanup_loopback_proc()
                return None

            self.capture_sink_id = cap_id
            self.capture_sink_serial = cap_serial
            self._active = True
            self._paused = False
            self._save_state_file(self._loopback_proc.pid if self._loopback_proc else None)

            try:
                subprocess.run(["wpctl", "set-default", cap_id], capture_output=True, timeout=1.5, check=False)
            except Exception as e:
                logger.warning(f"[SystemAudioRouter] Lỗi đặt wpctl set-default: {e}")

            invalidate_wpctl_cache()

        self.sync_playback_streams()
        self._start_watcher()
        return cap_id

    def _restore_default_and_streams(self):
        restore_id = self.orig_default_sink_id or self.target_speaker_id
        if not restore_id:
            try:
                dump = self._run_pw_dump(timeout=1.0)
                restore_id, _, _ = self._resolve_restore_sink(dump)
            except Exception:
                restore_id = None

        if restore_id:
            try:
                subprocess.run(["wpctl", "set-default", str(restore_id)], capture_output=True, timeout=1.5, check=False)
            except Exception:
                pass

        for stream_id in list(self._moved_stream_ids):
            try:
                subprocess.run(
                    ["pw-metadata", "-d", str(stream_id), "target.object"],
                    capture_output=True,
                    timeout=1.0,
                    check=False,
                )
            except Exception:
                pass
        self._moved_stream_ids.clear()

    def pause_routing(self):
        """Tạm trả loa mặc định và các stream về loa thật khi người dùng bấm Pause."""
        with self._lock:
            if not self._active or self._paused:
                return
            self._paused = True
        self._stop_watcher()
        with self._lock:
            self._restore_default_and_streams()
            invalidate_wpctl_cache()

    def resume_routing(self):
        """Khôi phục chặn/chuyển luồng máy tính vào Capture Sink khi bấm Resume."""
        with self._lock:
            if not self._active or not self._paused or not self.capture_sink_id:
                return
            self._paused = False
            cap_id = self.capture_sink_id
        try:
            subprocess.run(["wpctl", "set-default", str(cap_id)], capture_output=True, timeout=1.5, check=False)
        except Exception:
            pass
        invalidate_wpctl_cache()
        self.sync_playback_streams()
        self._start_watcher()

    def _cleanup_loopback_proc(self):
        proc = self._loopback_proc
        self._loopback_proc = None
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=0.3)
                except Exception:
                    pass

    def stop_routing(self):
        """Khôi phục loa mặc định, trả mọi stream đang chạy về loa thật và đóng Capture Sink."""
        self._stop_watcher()
        with self._lock:
            was_active = self._active or (self._loopback_proc is not None)
            self._active = False
            self._paused = False
            if was_active:
                self._restore_default_and_streams()
                self._cleanup_loopback_proc()
            self.capture_sink_id = None
            self.capture_sink_serial = None
            self.target_speaker_id = None
            self.target_speaker_serial = None
            self.orig_default_sink_id = None
            self.orig_default_sink_name = None
            self._clear_state_file()
            if was_active:
                invalidate_wpctl_cache()
