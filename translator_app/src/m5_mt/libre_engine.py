"""
Tầng 4.3: Engine dịch máy qua LibreTranslate API (Server Tự Do / Cục Bộ).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Kết nối tới server LibreTranslate (cục bộ localhost:5000 hoặc các mirror công cộng).
"""

import logging
import requests
from typing import Optional, Tuple
from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("LibreEngine")


class LibreTranslatorEngine(BaseMTEngine):
    """
    Adapter gọi LibreTranslate API:
    - Hỗ trợ server cục bộ (http://localhost:5000/translate) không cần key.
    - Hỗ trợ các server mirror hoặc cloud có kèm API Key.
    """

    def __init__(
        self,
        api_url: str = "https://libretranslate.com",
        api_key: str = ""
    ):
        super().__init__(engine_name="LibreTranslate", is_offline=False)
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key.strip()
        self._session = requests.Session()

    def set_config(self, api_url: str, api_key: str = ""):
        self.api_url = api_url.rstrip("/") if api_url else "https://libretranslate.com"
        self.api_key = api_key.strip()

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """
        Kiểm tra LibreTranslate có thể kết nối được không.
        Khả dụng nếu có URL hợp lệ.
        """
        return bool(self.api_url)

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""

        url = f"{self.api_url}/translate"
        payload = {
            "q": clean_text,
            "source": src_lang.lower().split("-")[0],
            "target": tgt_lang.lower().split("-")[0],
            "format": "text"
        }
        if self.api_key:
            payload["api_key"] = self.api_key

        try:
            res = self._session.post(url, json=payload, timeout=4.0)
            if res.status_code == 200:
                data = res.json()
                return data.get("translatedText", "").strip()
            elif res.status_code == 400 and "API key" in res.text:
                raise RuntimeError("Server LibreTranslate yêu cầu API Key. Vui lòng cấu hình API Key.")
            else:
                raise RuntimeError(f"LibreTranslate Lỗi [{res.status_code}]: {res.text}")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Lỗi kết nối server LibreTranslate ({self.api_url}): {e}") from e

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra kết nối tới server LibreTranslate."""
        try:
            res = self.translate("Hello", "en", "vi")
            if res:
                return True, f"Kết nối LibreTranslate thành công! Thử: 'Hello' ➔ '{res}'"
            return False, "Không nhận được phản hồi từ server LibreTranslate."
        except Exception as e:
            return False, f"Thử nghiệm LibreTranslate thất bại: {e}"

