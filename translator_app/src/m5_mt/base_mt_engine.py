"""
Base interface cho các Engine dịch máy (Machine Translation - Module M5).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

from abc import ABC, abstractmethod
from typing import Optional


class BaseMTEngine(ABC):
    """Lớp cơ sở trừu tượng cho tất cả các engine dịch thuật."""
    
    def __init__(self, engine_name: str, is_offline: bool = False):
        self.engine_name = engine_name
        self.is_offline = is_offline

    @abstractmethod
    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """
        Kiểm tra engine có hỗ trợ và model đã sẵn sàng cho cặp ngôn ngữ (src_lang -> tgt_lang) hay chưa.
        """
        pass

    @abstractmethod
    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """
        Thực hiện dịch đoạn văn bản text từ src_lang sang tgt_lang.
        Trả về chuỗi văn bản đã dịch.
        Ném ngoại lệ hoặc trả về rỗng nếu không thể dịch.
        """
        pass


# Bí danh tương thích theo tài liệu hướng dẫn
BaseTranslator = BaseMTEngine


