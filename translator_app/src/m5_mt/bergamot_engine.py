"""
Adapter Project Bergamot (Marian NMT tối ưu intgemm8) cho Module M5.
Tự động vô hiệu hóa an toàn nếu môi trường chưa cài thư viện `bergamot`.
"""

import threading
import logging

from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("BergamotEngine")

try:
    from bergamot import REPOSITORY, ResponseOptions, Service, VectorString
    HAS_BERGAMOT = True
except ImportError:
    REPOSITORY = None
    ResponseOptions = None
    Service = None
    VectorString = None
    HAS_BERGAMOT = False


class BergamotMTEngine(BaseMTEngine):
    """Adapter cho Project Bergamot (Firefox Translations C++ intgemm8)."""

    def __init__(self):
        super().__init__(engine_name="Bergamot (intgemm8)", is_offline=True)
        self._lock = threading.Lock()
        self.service = None
        self._installed_codes = set()
        if HAS_BERGAMOT:
            try:
                self.service = Service()
                self._refresh_installed()
            except Exception as e:
                logger.warning(f"[Bergamot] Không thể khởi tạo Service: {e}")
                self.service = None

    def _refresh_installed(self):
        if not HAS_BERGAMOT or REPOSITORY is None:
            return
        try:
            self._installed_codes = set(REPOSITORY.models(installed=True))
        except Exception:
            self._installed_codes = set()

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        if not HAS_BERGAMOT or self.service is None:
            return False
        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        code = f"{s}{t}"
        if code not in self._installed_codes:
            self._refresh_installed()
        return code in self._installed_codes

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""
        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError(f"Bergamot chưa cài gói {src_lang}->{tgt_lang}")

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        code = f"{s}{t}"

        with self._lock:
            model_cfg = REPOSITORY.modelConfig(code)
            options = ResponseOptions(qualityScores=False, alignment=False, html=False)
            inputs = VectorString([clean_text])
            responses = self.service.translate(model_cfg, inputs, options)
            return responses[0].target.text.strip()

