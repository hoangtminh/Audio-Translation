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


def parse_pipewire_target_id(device_id: Optional[str]) -> Optional[str]:
    """Trích xuất ID node PipeWire hoặc tên thiết bị hợp lệ, bỏ qua 'default'/'auto'/'none'."""
    if not device_id:
        return None
    cleaned = str(device_id).strip()
    lower = cleaned.lower()
    if not cleaned or lower.startswith("default") or lower.startswith("auto") or lower == "none":
        return None
    m = re.match(r"^\[?(\d+)\]?", cleaned)
    return m.group(1) if m else cleaned


def _clean_table_line(line: str) -> str:
    """Loại bỏ các ký tự phân tách bảng dạng box-drawing từ wpctl status."""
    return line.replace("│", "").replace("├─", "").replace("└─", "").strip()


def _is_internal_router_node(name: str) -> bool:
    """Nhận diện Null Sink tạm dùng cho System Audio Router để ẩn khỏi các danh sách UI."""
    lower = (name or "").strip().lower()
    return any(
        tok in lower
        for tok in (
            "translator_speaker_input",
            "ai translator system audio",
        )
    )


def _is_blocked_loopback_source(name: str) -> bool:
    """Loại bỏ nguồn monitor/ảo của đầu ra để tránh tự thu vòng lặp."""
    lower = (name or "").strip().lower()
    if _is_internal_router_node(lower):
        return True
    blocked_tokens = (
        "virtual_translator",
        "monitor of",
        ".monitor",
        "echo cancellation sink",
        "echo-cancel-sink",
    )
    return any(tok in lower for tok in blocked_tokens)


def _is_virtual_translator_sink(name: str) -> bool:
    """Nhận diện sink nội bộ của chính app (Virtual Mic / Echo Cancel / Capture Sink) để loại khỏi danh sách Loa đầu vào."""
    lower = (name or "").strip().lower()
    if _is_internal_router_node(lower):
        return True
    return any(
        tok in lower
        for tok in (
            "virtual_translator",
            "virtual mic sink",
            "echo cancellation sink",
            "echo-cancel-sink",
        )
    )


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


_HEADSET_TOKENS = (
    "headset",
    "headphone",
    "headphones",
    "earphone",
    "earphones",
    "earbud",
    "earbuds",
    "airpods",
    "freebuds",
    "galaxy buds",
    "handsfree",
    "hands-free",
    "hfp",
    "hsp",
    "bluez",
    "bluetooth",
    "tai nghe",
    "jabra",
    "plantronics",
    "poly ",
    "hyperx",
    "steelseries",
    "razer",
    "corsair",
    "sony wh-",
    "sony wf-",
    "shokz",
    "bose qc",
    "quietcomfort",
    "logitech h",
    "logitech g",
    "arctis",
    "cloud ii",
    "cloud alpha",
)


def is_headset_device(name: str) -> bool:
    """Nhận diện thiết bị tai nghe (USB Headset / Bluetooth / Earbuds), loại trừ node ảo/nội bộ."""
    lower = (name or "").strip().lower()
    if not lower or _is_blocked_loopback_source(lower) or _is_aec_source(lower):
        return False
    return any(tok in lower for tok in _HEADSET_TOKENS)


def _strip_wpctl_entry_tags(line_content: str) -> str:
    """Loại bỏ tag `[vol: ...]` hoặc `[Audio/Source|Sink]` ở cuối dòng `wpctl status`."""
    cleaned = re.sub(r"\s*\[vol:[^\]]*\]\s*$", "", line_content or "")
    cleaned = re.sub(r"\s*\[Audio/(?:Source|Sink)\]\s*$", "", cleaned)
    return cleaned.strip()


def find_preferred_headset(
    devices: List[Dict],
    exclude_ids: Optional[Set[str]] = None,
) -> Optional[Dict]:
    """Trả về thiết bị tai nghe đầu tiên khớp trong danh sách (tùy chọn lọc theo `exclude_ids`)."""
    excluded = exclude_ids or set()
    for dev in devices or []:
        dev_id = str(dev.get("id", ""))
        if dev_id in excluded:
            continue
        raw = str(dev.get("raw_name") or dev.get("name") or "")
        if dev.get("is_headset") or is_headset_device(raw):
            return dev
    return None


def match_device_by_id_or_name(
    devices: List[Dict],
    target_id_or_name: Optional[str],
    fallback_name: Optional[str] = None,
) -> Optional[Dict]:
    """Tìm thiết bị theo ID chính xác, sau đó fallback sang so khớp `raw_name` khi PipeWire đổi số ID."""
    if not devices:
        return None
    if target_id_or_name is not None:
        target_str = str(target_id_or_name)
        target_parsed = parse_pipewire_target_id(target_str)
        for dev in devices:
            dev_id = str(dev.get("id", ""))
            if dev_id == target_str or (target_parsed and dev_id == target_parsed):
                return dev
    if fallback_name:
        norm_fallback = fallback_name.strip().lower()
        for dev in devices:
            raw = str(dev.get("raw_name") or "").strip().lower()
            name = str(dev.get("name") or "").strip().lower()
            if raw and raw == norm_fallback:
                return dev
            if norm_fallback and norm_fallback in name:
                return dev
    return None


def _insert_prioritized_device(devices: List[Dict], dev_dict: Dict) -> None:
    """Chèn thiết bị vào đầu nếu là AEC hoặc Default (sau AEC), ngược lại thêm cuối."""
    if dev_dict.get("is_aec"):
        devices.insert(0, dev_dict)
    elif dev_dict.get("is_default") and not (devices and devices[0].get("is_aec")):
        devices.insert(0, dev_dict)
    else:
        devices.append(dev_dict)


def _inspect_wpctl_node_description(dev_id: str, fallback_name: str) -> str:
    """Truy vấn `node.description` từ `wpctl inspect` nếu tên node thô chưa đủ rõ."""
    raw_lower = fallback_name.lower()
    if any(tok in raw_lower for tok in ("echo", "aec", "virtual_translator")):
        return fallback_name
    try:
        insp = subprocess.run(
            ["wpctl", "inspect", dev_id],
            capture_output=True,
            text=True,
            timeout=0.3,
        )
        for line in insp.stdout.splitlines():
            if "node.description" in line:
                m_desc = re.search(r'node\.description\s*=\s*"([^"]+)"', line)
                if m_desc:
                    return m_desc.group(1)
    except Exception:
        pass
    return fallback_name


def _parse_wpctl_devices(stdout: str, device_type: str = "source") -> List[Dict]:
    """Phân tích đầu ra `wpctl status` thành danh sách device dict cho 'source' hoặc 'sink'."""
    is_source = (device_type.lower() == "source")
    target_section_name = "sources" if is_source else "sinks"
    filter_tag = "[Audio/Source]" if is_source else "[Audio/Sink]"
    default_channels = 1 if is_source else 2
    default_rate = 16000 if is_source else 48000

    devices: List[Dict] = []
    seen_ids: Set[str] = set()
    in_audio = False
    current_section: Optional[str] = None

    for line in stdout.splitlines():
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
        is_target_section = (current_section == target_section_name)
        is_filter_entry = (current_section == "filters" and filter_tag in line_content)
        if not (is_target_section or is_filter_entry):
            continue

        entry_no_tags = _strip_wpctl_entry_tags(line_content)
        m = re.match(r"^(\*?)\s*(\d+)\.\s+(.+)$", entry_no_tags)
        if not m:
            continue

        is_default = bool(m.group(1))
        dev_id = m.group(2).strip()
        raw_name = m.group(3).strip()
        if dev_id in seen_ids:
            continue

        if is_target_section:
            if is_source and _is_blocked_loopback_source(raw_name):
                continue
            if not is_source and _is_internal_router_node(raw_name):
                continue
            seen_ids.add(dev_id)
            is_aec = _is_aec_source(raw_name) if is_source else False
            dev_dict = {
                "id": dev_id,
                "name": f"[{dev_id}] {raw_name}" + (" (Default)" if is_default else ""),
                "raw_name": raw_name,
                "channels": default_channels,
                "sample_rate": default_rate,
                "is_default": is_default,
                "is_aec": is_aec,
                "is_headset": is_headset_device(raw_name),
            }
            _insert_prioritized_device(devices, dev_dict)
            continue

        # Filters section
        if is_source:
            if _is_blocked_loopback_source(raw_name):
                continue
            seen_ids.add(dev_id)
            dev_name = _inspect_wpctl_node_description(dev_id, raw_name)
            if _is_blocked_loopback_source(dev_name):
                continue
            is_aec = _is_aec_source(dev_name) or _is_aec_source(raw_name)
            dev_dict = {
                "id": dev_id,
                "name": f"[{dev_id}] {dev_name}" + (" (Default)" if is_default else ""),
                "raw_name": dev_name,
                "channels": 1,
                "sample_rate": 16000,
                "is_default": is_default,
                "is_aec": is_aec,
                "is_headset": (not is_aec) and is_headset_device(dev_name),
            }
            _insert_prioritized_device(devices, dev_dict)
        else:
            if _is_internal_router_node(raw_name):
                continue
            seen_ids.add(dev_id)
            is_virtual = "Virtual_Translator" in raw_name
            dev_dict = {
                "id": dev_id,
                "name": f"[{dev_id}] PipeWire Virtual Mic Sink" if is_virtual else f"[{dev_id}] {raw_name}",
                "raw_name": raw_name,
                "channels": 2,
                "sample_rate": 48000,
                "is_default": is_virtual,
                "is_headset": (not is_virtual) and is_headset_device(raw_name),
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
                sources = _query_alsa_sources()
            return sources, sinks

        if attempt < retries - 1:
            time.sleep(delay)

    return _query_alsa_sources(), []


def _query_alsa_sources() -> List[Dict]:
    """Quét fallback micro phần cứng qua `arecord -l` khi PipeWire không có source."""
    devices: List[Dict] = []
    seen_ids: Set[str] = set()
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

        try:
            stdout = run_wpctl_status_cached(timeout=1.5)
            if stdout:
                devices = _parse_wpctl_devices(stdout, device_type=device_type)
        except Exception as e:
            logger.debug(f"[DeviceUtils] Lỗi khi quét wpctl ({device_type}): {e}")

        if is_source and not devices:
            devices = _query_alsa_sources()

        if devices:
            return devices

        if attempt < retries - 1:
            time.sleep(delay)

    return []


def extract_speaker_input_devices(sinks: List[Dict]) -> List[Dict]:
    """
    Lọc danh sách Speaker Sink thật từ danh sách PipeWire Sinks để làm đầu vào M2
    (loại bỏ Virtual Mic Sink / Echo Cancellation Sink của chính ứng dụng).
    """
    speaker_devices: List[Dict] = []
    seen_ids: Set[str] = set()
    for dev in sinks or []:
        dev_name = str(dev.get("name", ""))
        if _is_virtual_translator_sink(dev_name):
            continue
        dev_id = str(dev.get("id", dev_name))
        if not dev_id or dev_id in seen_ids:
            continue
        seen_ids.add(dev_id)
        raw_name = str(dev.get("raw_name") or dev_name)
        item = {
            "id": dev_id,
            "name": f"[Loa] {dev_name}",
            "raw_name": raw_name,
            "channels": int(dev.get("channels", 2)),
            "sample_rate": int(dev.get("sample_rate", 48000)),
            "is_default": bool(dev.get("is_default", False)),
            "is_headset": bool(dev.get("is_headset", False)) or is_headset_device(raw_name),
            "is_speaker_monitor": True,
        }
        if item["is_default"]:
            speaker_devices.insert(0, item)
        else:
            speaker_devices.append(item)
    return speaker_devices


def query_pipewire_speaker_devices(retries: int = 3, delay: float = 0.15) -> List[Dict]:
    """Liệt kê các Loa / tai nghe hệ thống (Audio/Sink vật lý) khả dụng cho chế độ thu System Audio."""
    sinks = query_pipewire_devices(device_type="sink", retries=retries, delay=delay)
    return extract_speaker_input_devices(sinks)
