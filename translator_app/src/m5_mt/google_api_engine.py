"""
Engine dịch máy qua Google Translate API & Fallback Online (Module M5).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

import time
import logging

from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("GoogleAPIEngine")


class GoogleAPIEngine(BaseMTEngine):
    """
    Engine dịch trực tuyến tốc độ cao:
    - Phương thức chính: Google Translate GTX endpoint với HTTP keep-alive session (~150ms - 300ms).
    - Phương thức dự phòng 1: MyMemoryTranslator khi Google API bị chặn mạng.
    - Phương thức dự phòng 2: DeepTranslator GoogleTranslator.
    - Hỗ trợ toàn bộ các ngôn ngữ phổ biến trên thế giới.
    """

    def __init__(self):
        super().__init__(engine_name="Google Translate API", is_offline=False)
        self._session_obj = None
        self._last_request_time = 0.0
        self._min_interval = 0.1  # 100ms giữa các request

    @property
    def _session(self):
        if self._session_obj is None:
            import requests
            sess = requests.Session()
            sess.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            })
            self._session_obj = sess
        return self._session_obj

    @_session.setter
    def _session(self, val):
        self._session_obj = val

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Google API luôn hỗ trợ tất cả các ngôn ngữ thông dụng."""
        return True

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """Thực hiện dịch trực tuyến qua Google Translate API đa tầng."""
        text_clean = text.strip()
        if not text_clean:
            return ""

        if src_lang == tgt_lang:
            return text_clean

        # Rate limiting nhẹ tránh spam request
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)

        translated = ""

        # 1. Phương thức chính: Google Translate GTX endpoint
        try:
            mapped_src = "zh-CN" if src_lang == "zh" else src_lang
            mapped_tgt = "zh-CN" if tgt_lang == "zh" else tgt_lang
            params = {
                "client": "gtx",
                "sl": mapped_src,
                "tl": mapped_tgt,
                "dt": "t",
                "q": text_clean
            }
            r = self._session.get(
                "https://translate.googleapis.com/translate_a/single",
                params=params,
                timeout=4.0
            )
            self._last_request_time = time.time()

            if r.status_code == 200:
                data = r.json()
                if data and isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                    translated = "".join([part[0] for part in data[0] if part and len(part) > 0 and part[0]]).strip()
        except Exception as e:
            logger.warning(f"[GoogleAPIEngine] GTX request warning: {e}")

        # 2. Phương thức dự phòng 1: MyMemoryTranslator
        if not translated:
            try:
                from deep_translator import MyMemoryTranslator
                lang_locale = {
                    "vi": "vi-VN", "en": "en-GB", "ja": "ja-JP", "zh": "zh-CN",
                    "fr": "fr-FR", "de": "de-DE", "es": "es-ES", "ko": "ko-KR"
                }
                mm_src = lang_locale.get(src_lang, src_lang)
                mm_tgt = lang_locale.get(tgt_lang, tgt_lang)
                res = MyMemoryTranslator(source=mm_src, target=mm_tgt).translate(text_clean)
                if res:
                    translated = str(res).strip()
                self._last_request_time = time.time()
            except Exception as e:
                logger.warning(f"[GoogleAPIEngine] MyMemory warning: {e}")

        # 3. Phương thức dự phòng 2: DeepTranslator GoogleTranslator
        if not translated:
            try:
                from deep_translator import GoogleTranslator
                mapped_src = "zh-CN" if src_lang == "zh" else src_lang
                mapped_tgt = "zh-CN" if tgt_lang == "zh" else tgt_lang
                res = GoogleTranslator(source=mapped_src, target=mapped_tgt).translate(text_clean)
                if res:
                    translated = str(res).strip()
                self._last_request_time = time.time()
            except Exception as e:
                logger.warning(f"[GoogleAPIEngine] DeepTranslator Google warning: {e}")

        if not translated:
            raise RuntimeError(f"Không thể kết nối đến các dịch vụ dịch trực tuyến (Lỗi mạng hoặc ngoại tuyến).")

        return translated


# Bí danh tương thích theo tài liệu hướng dẫn
GoogleTranslatorEngine = GoogleAPIEngine


