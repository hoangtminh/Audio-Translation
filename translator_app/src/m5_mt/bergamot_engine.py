"""
Engine dịch máy Bergamot Translator (Marian NMT + Intgemm 8-bit).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

import os
import logging
from typing import Optional

from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("BergamotMTEngine")


class BergamotMTEngine(BaseMTEngine):
    """
    Adapter cho Bergamot Translator (được sử dụng trong Mozilla Firefox Translations):
    - Dựa trên Marian NMT kết hợp bộ nhân ma trận int8 (intgemm), dung lượng siêu nhẹ (~16MB - 35MB/cặp).
    - Chủ yếu hỗ trợ các cặp ngôn ngữ châu Âu (en-es, de-en, fr-en,...), hiện chưa có mô hình chính thức cho tiếng Việt.
    - Tự động kiểm tra file mô hình trên đĩa và runtime tương thích.
    - Nếu mô hình chưa sẵn sàng, trả về is_available() = False để router tự động fallback.
    """

    def __init__(self, models_dir: Optional[str] = None):
        super().__init__(engine_name="Bergamot Translator", is_offline=True)
        self._models_dir = models_dir or os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "assets", "models", "translation", "bergamot")
        )
        self._loaded_models = {}

    def _get_model_pair_path(self, src_lang: str, tgt_lang: str) -> Optional[str]:
        """Kiểm tra thư mục mô hình của cặp ngôn ngữ (ví dụ: es_en, en_de)."""
        pair_folder = f"{src_lang}_{tgt_lang}"
        candidate = os.path.join(self._models_dir, pair_folder)
        if os.path.isdir(candidate):
            # Kiểm tra tối thiểu có file model và vocab
            has_model = any(f.startswith("model") for f in os.listdir(candidate))
            has_vocab = any("vocab" in f or "spm" in f for f in os.listdir(candidate))
            if has_model and has_vocab:
                return candidate
        return None

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra xem mô hình Bergamot cho cặp ngôn ngữ có sẵn trên đĩa hay không."""
        # Bergamot hiện chưa hỗ trợ tiếng Việt chính thức
        if src_lang == "vi" or tgt_lang == "vi":
            return False
        return self._get_model_pair_path(src_lang, tgt_lang) is not None

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """
        Thực hiện dịch bằng mô hình Bergamot.
        Ném lỗi nếu chưa có model để router tự động fallback về Google API.
        """
        if not text.strip():
            return ""

        model_dir = self._get_model_pair_path(src_lang, tgt_lang)
        if not model_dir:
            raise RuntimeError(f"Bergamot chưa có mô hình cho cặp {src_lang} -> {tgt_lang}")

        # Thử gọi marian-nmt hoặc thư viện berg-runtime nếu có
        try:
            # Placeholder cho Marian NMT native binding khi người dùng nạp mô hình
            import marian
            return marian.translate(text, model_dir)
        except ImportError:
            raise RuntimeError(
                f"Thư viện runtime Bergamot/Marian chưa được biên dịch cho Python trên hệ thống này. "
                f"Fallback tự động sẽ được kích hoạt."
            )

