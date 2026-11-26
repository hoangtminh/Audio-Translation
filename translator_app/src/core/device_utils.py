"""
Device Management Utilities for AI Audio Translator (M1 - M8 Architecture)
SOICT / HUST - Edge-Cloud Multimedia & AI Project

Centralized discovery and management of PipeWire (wpctl), ALSA, and system audio hardware.
Eliminates code duplication between AudioCapture (M2) and VirtualAudioEndpoint (M8).
"""

import time
import subprocess
import threading
import re
import logging
from typing import List, Dict, Optional, Set, Tuple

logger = logging.getLogger("DeviceUtils")

_WPCTL_CACHE_LOCK = threading.Lock()
_WPCTL_STATUS_CACHE: Optional[Tuple[float, str]] = None
_WPCTL_CACHE_TTL_SEC = 0.6


def invalidate_wpctl_cache() -> None:
    """Xóa cache wpctl status ngắn hạn (gọi sau khi restart PipeWire hoặc F5)."""
    global _WPCTL_STATUS_CACHE
    with _WPCTL_CACHE_LOCK:
        _WPCTL_STATUS_CACHE = None


def run_wpctl_status_cached(timeout: float = 1.5, force_refresh: bool = False) -> Optional[str]:
    """
    Chạy `wpctl status` và tái sử dụng snapshot trong 0.6s cho các lần hỏi liên tiếp lúc khởi động.
    Tự động bỏ qua cache nếu `subprocess.run` đang bị mock trong unit test.
    """
    global _WPCTL_STATUS_CACHE
    is_mocked = getattr(subprocess.run, "__module__", "") != "subprocess"
    if not is_mocked and not force_refresh:
        now = time.monotonic()
        with _WPCTL_CACHE_LOCK:
            if _WPCTL_STATUS_CACHE is not None and (now - _WPCTL_STATUS_CACHE[0]) <= _WPCTL_CACHE_TTL_SEC:
                return _WPCTL_STATUS_CACHE[1]

    res = subprocess.run(["wpctl", "status"], capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0:
        return None
    if not is_mocked:
        with _WPCTL_CACHE_LOCK:
            _WPCTL_STATUS_CACHE = (time.monotonic(), res.stdout)
    return res.stdout


def _clean_table_line(line: str) -> str:
    """Loại bỏ các ký tự phân tách bảng dạng box-drawing từ wpctl status."""
    return line.replace("│", "").replace("├─", "").replace("└─", "").strip()


def _is_blocked_loopback_source(name: str) -> bool:
    """Loại bỏ nguồn monitor/ảo của đầu ra để tránh tự thu vòng lặp."""
    lower = (name or "").strip().lower()
    blocked_tokens = (
        "virtual_translator",
        "monitor of",
        ".monitor",
        "echo cancellation sink",
        "echo-cancel-sink",
    )
    return any(tok in lower for tok in blocked_tokens)


def _is_aec_source(name: str) -> bool:
    """Nhận diện nguồn micro đã qua bộ khử vọng AEC của PipeWire."""
    lower = (name or "").strip().lower()
    return any(
        tok in lower
        for tok in (
            "echo cancellation source",
            "echo-cancel-source",
            "mic_khu_vong_aec",
            "mic khu vong aec",
        )
    )


def _parse_wpctl_devices(stdout: str, device_type: str = "source") -> List[Dict]:
    """Phân tích đầu ra `wpctl status` thành danh sách device dict cho 'source' hoặc 'sink'."""
    is_source = (device_type.lower() == "source")
    target_section_name = "sources" if is_source else "sinks"
    filter_tag = "[Audio/Source]" if is_source else "[Audio/Sink]"
    default_channels = 1 if is_source else 2
    default_rate = 16000 if is_source else 48000

    devices: List[Dict] = []
    seen_ids: Set[str] = set()
    lines = stdout.splitlines()
    in_audio = False
    current_section: Optional[str] = None

    for line in lines:
        clean_line = line.strip()
        if clean_line == "Audio":
            in_audio = True
            continue
        if in_audio and clean_line == "Video":
            break
        if not in_audio:
            continue

        if "Sources:" in clean_line:
            current_section = "sources"
            continue
        if "Sinks:" in clean_line:
            current_section = "sinks"
            continue
        if "Filters:" in clean_line:
            current_section = "filters"
            continue
        if any(s in clean_line for s in ("Devices:", "Streams:")):
            current_section = None
            continue

        line_content = _clean_table_line(line)

        if current_section == target_section_name:
            m = re.match(r"^(\*?)\s*(\d+)\.\s+([^\[]+)", line_content)
            if m:
                is_default = bool(m.group(1))
                dev_id = m.group(2).strip()
                dev_name = m.group(3).strip()
                if is_source and _is_blocked_loopback_source(dev_name):
                    continue
                if dev_id not in seen_ids:
                    seen_ids.add(dev_id)
                    is_aec = _is_aec_source(dev_name) if is_source else False
                    name_label = f"[{dev_id}] {dev_name}" + (" (Default)" if is_default else "")
                    dev_dict = {
                        "id": dev_id,
                        "name": name_label,
                        "channels": default_channels,
                        "sample_rate": default_rate,
                        "is_default": is_default,
                        "is_aec": is_aec,
                    }
                    if is_aec:
                        devices.insert(0, dev_dict)
                    elif is_default and not (devices and devices[0].get("is_aec")):
                        devices.insert(0, dev_dict)
                    else:
                        devices.append(dev_dict)

        elif current_section == "filters" and filter_tag in line_content:
            m = re.match(r"^(\*?)\s*(\d+)\.\s+([^\[]+)", line_content)
            if m:
                is_default = bool(m.group(1))
                dev_id = m.group(2).strip()
                raw_name = m.group(3).strip()

                if is_source:
                    if _is_blocked_loopback_source(raw_name):
                        continue
                    if dev_id not in seen_ids:
                        seen_ids.add(dev_id)
                        dev_name = raw_name
                        raw_lower = raw_name.lower()
                        if not any(tok in raw_lower for tok in ("echo", "aec", "virtual_translator")):
                            try:
                                insp = subprocess.run(
                                    ["wpctl", "inspect", dev_id],
                                    capture_output=True,
                                    text=True,
                                    timeout=0.3
                                )
                                for l in insp.stdout.splitlines():
                                    if "node.description" in l:
                                        m_desc = re.search(r'node\.description\s*=\s*\"([^\"]+)\"', l)
                                        if m_desc:
                                            dev_name = m_desc.group(1)
                                            break
                            except Exception:
                                pass
                        if _is_blocked_loopback_source(dev_name):
                            continue
                        is_aec = _is_aec_source(dev_name) or _is_aec_source(raw_name)
                        name_label = f"[{dev_id}] {dev_name}" + (" (Default)" if is_default else "")
                        dev_dict = {
                            "id": dev_id,
                            "name": name_label,
                            "channels": 1,
                            "sample_rate": 16000,
                            "is_default": is_default,
                            "is_aec": is_aec,
                        }
                        if is_aec:
                            devices.insert(0, dev_dict)
                        elif is_default and not (devices and devices[0].get("is_aec")):
                            devices.insert(0, dev_dict)
                        else:
                            devices.append(dev_dict)
                else:
                    if dev_id not in seen_ids:
                        seen_ids.add(dev_id)
                        is_virtual = "Virtual_Translator" in raw_name
                        name_label = f"[{dev_id}] PipeWire Virtual Mic Sink" if is_virtual else f"[{dev_id}] {raw_name}"
                        dev_dict = {
                            "id": dev_id,
                            "name": name_label,
                            "channels": 2,
                            "sample_rate": 48000,
                            "is_default": is_virtual
                        }
                        if is_virtual:
                            devices.insert(0, dev_dict)
                        else:
                            devices.append(dev_dict)

    return devices


def query_pipewire_all_devices(
    retries: int = 3,
    delay: float = 0.15,
    force_refresh: bool = False,
) -> Tuple[List[Dict], List[Dict]]:
    """Quét đồng thời cả Micro (source) và Loa/Mic ảo (sink) chỉ bằng MỘT lệnh `wpctl status`."""
    sources: List[Dict] = []
    sinks: List[Dict] = []

    for attempt in range(retries):
        try:
            stdout = run_wpctl_status_cached(timeout=1.5, force_refresh=(force_refresh and attempt == 0))
            if stdout:
                sources = _parse_wpctl_devices(stdout, "source")
                sinks = _parse_wpctl_devices(stdout, "sink")
        except Exception as e:
            logger.debug(f"[DeviceUtils] Lỗi khi quét wpctl all: {e}")

        if sources or sinks:
            if not sources:
                sources = _query_alsa_sources(set())
            return sources, sinks

        if attempt < retries - 1:
            time.sleep(delay)

    return _query_alsa_sources(set()), []


def _query_alsa_sources(seen_ids: Set[str]) -> List[Dict]:
    """Quét fallback micro phần cứng qua `arecord -l` khi PipeWire không có source."""
    devices: List[Dict] = []
    try:
        res_alsa = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=1.5)
        if res_alsa.returncode == 0:
            for line in res_alsa.stdout.splitlines():
                m = re.search(r"card\s+(\d+):\s+([^,]+),\s+device\s+(\d+):\s+([^\s\[]+)", line)
                if m:
                    card_num = m.group(1)
                    dev_num = m.group(3)
                    dev_desc = m.group(4)
                    alsa_id = f"hw:{card_num},{dev_num}"
                    if alsa_id not in seen_ids:
                        seen_ids.add(alsa_id)
                        devices.append({
                            "id": alsa_id,
                            "name": f"ALSA: [{alsa_id}] {dev_desc}",
                            "channels": 1,
                            "sample_rate": 16000,
                            "is_default": (len(devices) == 0)
                        })
    except Exception as e:
        logger.debug(f"[DeviceUtils] Lỗi khi quét ALSA arecord: {e}")
    return devices


def query_pipewire_devices(
    device_type: str = "source",
    retries: int = 3,
    delay: float = 0.15
) -> List[Dict]:
    """
    Quét và liệt kê các thiết bị âm thanh hệ thống (Sources hoặc Sinks) qua WirePlumber (wpctl).
    """
    is_source = (device_type.lower() == "source")

    for attempt in range(retries):
        devices: List[Dict] = []
        seen_ids: Set[str] = set()

        try:
            stdout = run_wpctl_status_cached(timeout=1.5)
            if stdout:
                devices = _parse_wpctl_devices(stdout, device_type=device_type)
                seen_ids = {d["id"] for d in devices}
        except Exception as e:
            logger.debug(f"[DeviceUtils] Lỗi khi quét wpctl ({device_type}): {e}")

        if is_source and not devices:
            devices = _query_alsa_sources(seen_ids)

        if devices:
            return devices

        if attempt < retries - 1:
            time.sleep(delay)

    return []
