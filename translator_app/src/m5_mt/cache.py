"""
Tầng 0: Bộ đệm dịch thuật siêu tốc đa cấp (Multi-tier Translation Cache: RAM LRU + SQLite DB).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Kết hợp:
- Lớp 1 (RAM LRU): Tra cứu siêu tốc (0.005 - 0.02 ms) cho phiên làm việc hiện tại.
- Lớp 2 (SQLite DB): Lưu trữ bền vững trên ổ đĩa (0.1 - 0.3 ms) cho các câu giao tiếp phổ biến.
"""

import os
import time
import sqlite3
import hashlib
import logging
from typing import Optional, Tuple
from collections import OrderedDict
from src.core.paths import get_translation_cache_db

logger = logging.getLogger("TranslationCache")


class TranslationCache:
    """
    Bộ đệm kết quả dịch thuật đa tầng:
    - RAM Cache: OrderedDict với dung lượng tối đa max_memory_entries (mặc định 1000 câu).
    - Disk Cache: SQLite Database lưu trữ không giới hạn theo hash key MD5.
    """

    def __init__(self, db_path: Optional[str] = None, max_memory_entries: int = 1000):
        self.db_path = str(db_path) if db_path else str(get_translation_cache_db())
        self.max_memory_entries = max_memory_entries
        self.memory_cache: OrderedDict[str, str] = OrderedDict()
        self._init_db()

    def _get_key(self, text: str, src: str, tgt: str) -> str:
        """Tạo khóa hash MD5 duy nhất cho cặp (ngôn_ngữ_nguồn, ngôn_ngữ_đích, văn_bản)."""
        clean = f"{src.lower()}_{tgt.lower()}_{text.strip().lower()}"
        return hashlib.md5(clean.encode("utf-8")).hexdigest()

    def _init_db(self):
        """Khởi tạo bảng cơ sở dữ liệu SQLite nếu chưa tồn tại."""
        try:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS translation_records (
                        hash_key TEXT PRIMARY KEY,
                        src_lang TEXT,
                        tgt_lang TEXT,
                        source_text TEXT,
                        target_text TEXT,
                        hit_count INTEGER DEFAULT 1,
                        last_used REAL
                    )
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_hash ON translation_records(hash_key)")
        except Exception as e:
            logger.warning(f"[Cache] Lỗi khởi tạo SQLite cache: {e}")

    def get(self, text: str, src_lang: str, tgt_lang: str) -> Optional[Tuple[str, str]]:
        """
        Tra cứu bản dịch từ Cache:
        - Bước 1: Tra trên RAM Cache (0.01 ms).
        - Bước 2: Tra trên SQLite DB (0.2 ms).
        Trả về: (bản_dịch, nguồn_cache) hoặc None nếu không có.
        """
        clean_text = text.strip()
        if not clean_text:
            return None

        key = self._get_key(clean_text, src_lang, tgt_lang)

        # 1. Tra cứu nhanh trên RAM Cache
        if key in self.memory_cache:
            self.memory_cache.move_to_end(key)
            return self.memory_cache[key], "cache_ram"

        # 2. Tra cứu trên SQLite DB
        try:
            with sqlite3.connect(self.db_path, timeout=2.0) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT target_text, hit_count FROM translation_records WHERE hash_key = ?",
                    (key,)
                )
                row = cur.fetchone()
                if row:
                    target_text, count = row
                    conn.execute(
                        "UPDATE translation_records SET hit_count = ?, last_used = ? WHERE hash_key = ?",
                        (count + 1, time.time(), key)
                    )
                    # Nạp lại vào RAM Cache
                    self._put_memory(key, target_text)
                    return target_text, "cache_db"
        except Exception as e:
            logger.debug(f"[Cache] Lỗi đọc SQLite: {e}")

        return None

    def put(self, text: str, src_lang: str, tgt_lang: str, target_text: str):
        """Lưu bản dịch vào cả RAM Cache và SQLite DB."""
        clean_src = text.strip()
        clean_tgt = target_text.strip()
        if not clean_src or not clean_tgt:
            return

        key = self._get_key(clean_src, src_lang, tgt_lang)
        self._put_memory(key, clean_tgt)

        try:
            with sqlite3.connect(self.db_path, timeout=2.0) as conn:
                conn.execute("""
                    INSERT INTO translation_records (hash_key, src_lang, tgt_lang, source_text, target_text, hit_count, last_used)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    ON CONFLICT(hash_key) DO UPDATE SET
                        target_text = excluded.target_text,
                        hit_count = hit_count + 1,
                        last_used = excluded.last_used
                """, (key, src_lang, tgt_lang, clean_src, clean_tgt, time.time()))
        except Exception as e:
            logger.debug(f"[Cache] Lỗi ghi SQLite: {e}")

    def _put_memory(self, key: str, val: str):
        """Lưu vào bộ đệm RAM theo giải thuật LRU."""
        if key in self.memory_cache:
            self.memory_cache.move_to_end(key)
        self.memory_cache[key] = val
        if len(self.memory_cache) > self.max_memory_entries:
            self.memory_cache.popitem(last=False)

    def clear(self):
        """Xóa toàn bộ cache trong RAM và DB."""
        self.memory_cache.clear()
        try:
            with sqlite3.connect(self.db_path, timeout=2.0) as conn:
                conn.execute("DELETE FROM translation_records")
        except Exception:
            pass

