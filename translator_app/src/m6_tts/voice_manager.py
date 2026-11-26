"""
Module M6: Voice Manager & On-Demand Downloader
AI Audio Translator (SOICT / HUST)
"""

import json
import os
import logging
import urllib.request
from typing import Dict, List, Optional

logger = logging.getLogger("VoiceManager")

# Qt Binding Fallback (PyQt6 / PySide6 / Headless)
try:
    from PyQt6.QtCore import QObject, QThread, pyqtSignal as Signal
except ImportError:
    try:
        from PySide6.QtCore import QObject, QThread, Signal
    except ImportError:
        class QObject:
            pass
        class QThread:
            def __init__(self, *args, **kwargs):
                super().__init__()
            def start(self):
                self.run()
        class _Signal:
            def emit(self, *args, **kwargs): pass
            def connect(self, fn): pass
        def Signal(*types):
            return _Signal()


class VoiceDownloadSignals(QObject):
    progress = Signal(str, int)     # (voice_id, percent)
    completed = Signal(str)         # voice_id
    error = Signal(str, str)        # (voice_id, error_msg)


class VoiceDownloadWorker(QThread):
    """Worker tải tệp giọng đọc nền, không làm đóng băng giao diện người dùng."""

    def __init__(self, voice_info: dict, target_dir: str):
        super().__init__()
        self.voice_info = voice_info
        self.target_dir = str(target_dir)
        self.signals = VoiceDownloadSignals()
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        voice_id = self.voice_info["id"]
        urls: List[str] = self.voice_info.get("files", [])
        total_files = len(urls)

        if total_files == 0:
            self.signals.completed.emit(voice_id)
            return

        os.makedirs(self.target_dir, exist_ok=True)

        for idx, url in enumerate(urls):
            filename = url.split("/")[-1]
            dest_path = os.path.join(self.target_dir, filename)

            try:
                def reporthook(block_num, block_size, total_size):
                    if self._is_cancelled:
                        raise InterruptedError("Người dùng đã hủy quá trình tải.")
                    if total_size > 0:
                        downloaded = block_num * block_size
                        pct = int((downloaded / total_size) * 100)
                        overall_pct = int(((idx + (pct / 100.0)) / total_files) * 100)
                        self.signals.progress.emit(voice_id, min(overall_pct, 100))

                urllib.request.urlretrieve(url, dest_path, reporthook=reporthook)

            except Exception as e:
                # Dọn dẹp tệp tải dở nếu phát sinh lỗi
                if os.path.isfile(dest_path):
                    try:
                        os.remove(dest_path)
                    except OSError:
                        pass
                logger.error(f"Lỗi khi tải giọng {voice_id} từ {url}: {e}")
                self.signals.error.emit(voice_id, str(e))
                return

        self.signals.progress.emit(voice_id, 100)
        self.signals.completed.emit(voice_id)


class VoiceManager:
    """Bộ quản lý danh mục và điều phối việc kiểm tra/tải voice packs."""

    def __init__(self, catalog_path: str, models_root_dir: str, extra_dirs: Optional[List[str]] = None):
        self.catalog_path = str(catalog_path)
        self.models_root_dir = str(models_root_dir)
        self.search_dirs: List[str] = [self.models_root_dir]
        for d in (extra_dirs or []):
            sd = str(d)
            if sd not in self.search_dirs:
                self.search_dirs.append(sd)
        os.makedirs(self.models_root_dir, exist_ok=True)
        self.catalog: Dict[str, dict] = self._load_catalog()

    def _load_catalog(self) -> Dict[str, dict]:
        if not os.path.isfile(self.catalog_path):
            logger.warning(f"Không tìm thấy catalog file tại: {self.catalog_path}")
            return {}
        try:
            with open(self.catalog_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {item["id"]: item for item in data.get("voices", [])}
        except Exception as e:
            logger.error(f"Lỗi khi đọc tệp tts_catalog.json: {e}")
            return {}

    def get_voice_info(self, voice_id: str) -> Optional[dict]:
        return self.catalog.get(voice_id)

    def is_installed(self, voice_id: str) -> bool:
        info = self.get_voice_info(voice_id)
        if not info:
            return False
        if info.get("engine") == "edge_tts":
            return True

        files = info.get("files", [])
        if not files:
            return False

        for url in files:
            filename = url.split("/")[-1]
            if not any(os.path.isfile(os.path.join(d, filename)) for d in self.search_dirs):
                return False
        return True

    def list_available_voices(self, lang: Optional[str] = None) -> List[dict]:
        """Trả về danh sách giọng đọc kèm trạng thái đã cài đặt."""
        results = []
        for voice_id, info in self.catalog.items():
            if lang and info.get("lang") != lang:
                continue
            item = dict(info)
            item["installed"] = self.is_installed(voice_id)
            results.append(item)
        return results

    def create_download_worker(self, voice_id: str) -> Optional[VoiceDownloadWorker]:
        info = self.get_voice_info(voice_id)
        if not info:
            return None
        return VoiceDownloadWorker(info, self.models_root_dir)

