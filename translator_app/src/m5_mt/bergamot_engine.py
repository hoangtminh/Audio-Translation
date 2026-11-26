"""
Adapter Project Bergamot (Marian NMT tối ưu intgemm8) cho Module M5.
Tự động vô hiệu hóa an toàn nếu môi trường chưa cài thư viện `bergamot`.
"""

import importlib.util
import threading
import logging

from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("BergamotEngine")


class BergamotMTEngine(BaseMTEngine):
    """Adapter cho Project Bergamot (Firefox Translations C++ intgemm8), lazy load khi dùng."""

    def __init__(self):
        super().__init__(engine_name="Bergamot (intgemm8)", is_offline=True)
        self._lock = threading.Lock()
        self.service = None
        self._repository = None
        self._response_options_cls = None
        self._vector_string_cls = None
        self._installed_codes = set()
        self._init_attempted = False
        self._has_bergamot = None

    def _ensure_initialized(self) -> bool:
        if self.service is not None:
            return True
        if self._init_attempted:
            return False
        with self._lock:
            if self.service is not None:
                return True
            if self._init_attempted:
                return False
            self._init_attempted = True
            if importlib.util.find_spec("bergamot") is None:
                self._has_bergamot = False
                return False
            try:
                from bergamot import REPOSITORY, ResponseOptions, Service, VectorString
                self._repository = REPOSITORY
                self._response_options_cls = ResponseOptions
                self._vector_string_cls = VectorString
                self.service = Service()
                self._has_bergamot = True
                self._refresh_installed()
                return True
            except Exception as e:
                logger.warning(f"[Bergamot] Không thể khởi tạo Service: {e}")
                self.service = None
                self._has_bergamot = False
                return False

    def _refresh_installed(self):
        if self._repository is None:
            return
        try:
            self._installed_codes = set(self._repository.models(installed=True))
        except Exception:
            self._installed_codes = set()

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        if importlib.util.find_spec("bergamot") is None:
            return False
        if not self._ensure_initialized() or self.service is None:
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
            model_cfg = self._repository.modelConfig(code)
            options = self._response_options_cls(qualityScores=False, alignment=False, html=False)
            inputs = self._vector_string_cls([clean_text])
            responses = self.service.translate(model_cfg, inputs, options)
            return responses[0].target.text.strip()

