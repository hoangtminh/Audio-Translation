"""
Bộ nhớ đệm cấu hình & trạng thái môi trường bền vững (Persistent Startup & Runtime Cache).
Giúp tăng tốc các lần khởi động ứng dụng tiếp theo bằng cách lưu cache không nhạy cảm
(danh sách thiết bị PipeWire gần nhất, chữ ký thư mục model, trạng thái LanguagePackRegistry,
kiểm tra thư viện Python đã cài) vào ~/.cache/ai_audio_translator/startup_cache.json.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

logger = logging.getLogger("RuntimeCache")

_CACHE_VERSION = 1
_LOCK = threading.RLock()
_MEMORY_CACHE: Optional[Dict[str, Any]] = None
_CACHE_DIRTY: bool = False


def get_runtime_cache_path() -> Path:
    """Trả về đường dẫn tệp JSON cache khởi động (nằm ngoài settings.json và không chứa secret)."""
    try:
        from src.core.paths import get_user_cache_dir
        base_cache_dir = get_user_cache_dir().parent
    except Exception:
        base_cache_dir = Path.home() / ".cache" / "ai_audio_translator"
    try:
        base_cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        base_cache_dir = Path("/tmp/ai_audio_translator")
        base_cache_dir.mkdir(parents=True, exist_ok=True)
    return base_cache_dir / "startup_cache.json"


def _load_locked() -> Dict[str, Any]:
    global _MEMORY_CACHE
    if _MEMORY_CACHE is not None:
        return _MEMORY_CACHE

    cache_path = get_runtime_cache_path()
    data: Dict[str, Any] = {"version": _CACHE_VERSION}
    if cache_path.is_file():
        try:
            loaded = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("version") == _CACHE_VERSION:
                data = loaded
        except Exception as e:
            logger.debug(f"[RuntimeCache] Bỏ qua tệp cache hỏng/cũ: {e}")

    _MEMORY_CACHE = data
    return _MEMORY_CACHE


def _save_locked(data: Dict[str, Any]) -> None:
    cache_path = get_runtime_cache_path()
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        fd, tmp_name = tempfile.mkstemp(prefix=".startup_cache_", suffix=".tmp", dir=str(cache_path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp_name, cache_path)
        except Exception:
            try:
                if os.path.exists(tmp_name):
                    os.remove(tmp_name)
            except OSError:
                pass
            raise
    except Exception as e:
        logger.debug(f"[RuntimeCache] Không thể ghi cache khởi động: {e}")


def get_cache_section(section: str, default: Any = None) -> Any:
    """Đọc một phân mục dữ liệu từ startup cache (trả về bản sao nông nếu là dict)."""
    with _LOCK:
        data = _load_locked()
        val = data.get(section, default)
        return dict(val) if isinstance(val, dict) else val


def set_cache_section(section: str, value: Any, persist: bool = True) -> None:
    """Cập nhật một phân mục dữ liệu trong startup cache và lưu an toàn (atomic replace)."""
    with _LOCK:
        data = _load_locked()
        if data.get(section) == value:
            return
        data[section] = value
        data["updated_at"] = round(time.time(), 3)
        if persist:
            _save_locked(data)


def invalidate_cache_section(section: str, persist: bool = True) -> None:
    """Xóa một phân mục trong startup cache."""
    with _LOCK:
        data = _load_locked()
        if section in data:
            data.pop(section, None)
            if persist:
                _save_locked(data)


def reset_memory_cache() -> None:
    """Xóa bản sao trên RAM để đọc lại từ đĩa (chủ yếu dùng trong kiểm thử)."""
    global _MEMORY_CACHE
    with _LOCK:
        _MEMORY_CACHE = None


def compute_dirs_signature(dirs: Iterable[Path]) -> str:
    """
    Tính chữ ký mtime (st_mtime_ns + số mục con cấp 1) cho danh sách thư mục model.
    Giúp phát hiện ngay khi có model mới cài hoặc vừa gỡ bỏ.
    """
    parts = []
    for raw_d in dirs:
        d = Path(raw_d)
        try:
            if d.is_dir():
                st = d.stat()
                child_parts = []
                for entry in sorted(d.iterdir(), key=lambda p: p.name):
                    try:
                        est = entry.stat()
                        child_parts.append(f"{entry.name}:{est.st_mtime_ns}:{est.st_size}")
                    except OSError:
                        child_parts.append(entry.name)
                parts.append(f"{d}={st.st_mtime_ns}|" + ";".join(child_parts))
            else:
                parts.append(f"{d}=missing")
        except OSError:
            parts.append(f"{d}=err")
    return "|".join(parts)

