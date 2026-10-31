"""
Engine dịch máy qua Microsoft Azure Cognitive Services Translator API v3.0 (Module M5).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Hỗ trợ gói F0 miễn phí 2.000.000 ký tự / tháng với độ trễ thấp và độ ổn định cao.
"""

import uuid
import logging
from typing import Optional, Tuple
import requests

from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("AzureTranslator")


class AzureTranslator(BaseMTEngine):
    """
    Adapter cho Microsoft Azure Translator REST API v3.0:
    - Gói F0 miễn phí 2.000.000 ký tự/tháng.
    - Kết nối qua HTTP keep-alive session, độ trễ thấp (150 - 250ms).
    - Hỗ trợ đa ngôn ngữ phong phú và chuẩn văn phong đàm thoại.
    """

    def __init__(
        self,
        api_key: str = "",
        region: str = "eastasia",
        endpoint: str = "https://api.cognitive.microsofttranslator.com"
    ):
        super().__init__(engine_name="Azure Translator (F0)", is_offline=False)
        self.api_key = api_key.strip() if api_key else ""
        self.region = region.strip() if region else "eastasia"
        self.endpoint = endpoint.rstrip("/")
        self.path = "/translate"
        self._session = requests.Session()

    def set_credentials(self, api_key: str, region: str = "eastasia"):
        """Cập nhật thông tin xác thực Azure Translator."""
        self.api_key = api_key.strip() if api_key else ""
        self.region = region.strip() if region else "eastasia"

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra xem khóa API có hợp lệ (ít nhất 30 ký tự hex) và đã cấu hình chưa."""
        return bool(self.api_key and len(self.api_key) >= 30)

    def _normalize_lang(self, lang: str) -> str:
        """Chuẩn hóa mã ngôn ngữ theo chuẩn Azure Translator (ISO 639-1 / BCP 47)."""
        lang_lower = lang.lower().strip()
        mapping = {
            "zh": "zh-Hans",
            "zh-cn": "zh-Hans",
            "zh-tw": "zh-Hant",
            "vi": "vi",
            "en": "en",
            "ja": "ja",
            "ko": "ko",
            "fr": "fr",
            "de": "de",
            "es": "es"
        }
        return mapping.get(lang_lower, lang_lower)

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """
        Dịch chuỗi văn bản từ src_lang sang tgt_lang qua Azure Translator API v3.0.
        """
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError("Azure Translator chưa được cấu hình API Key hợp lệ.")

        norm_src = self._normalize_lang(src_lang)
        norm_tgt = self._normalize_lang(tgt_lang)

        if norm_src == norm_tgt:
            return clean_text

        url = f"{self.endpoint}{self.path}"
        params = {
            "api-version": "3.0",
            "from": norm_src,
            "to": [norm_tgt]
        }
        headers = {
            "Ocp-Apim-Subscription-Key": self.api_key,
            "Ocp-Apim-Subscription-Region": self.region,
            "Content-Type": "application/json",
            "X-ClientTraceId": str(uuid.uuid4())
        }
        body = [{"text": clean_text}]

        try:
            response = self._session.post(url, params=params, headers=headers, json=body, timeout=5.0)
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Lỗi kết nối Azure Translator: {e}") from e

        if response.status_code != 200:
            err_msg = f"Azure API Lỗi [{response.status_code}]: {response.text}"
            logger.warning(err_msg)
            raise RuntimeError(err_msg)

        try:
            data = response.json()
            return data[0]["translations"][0]["text"]
        except (KeyError, IndexError, ValueError) as err:
            raise RuntimeError(f"Không thể phân tích dữ liệu trả về từ Azure: {response.text}") from err

    def test_connection(self) -> Tuple[bool, str]:
        """
        Kiểm tra tính hợp lệ của API Key và Region bằng một request thử nghiệm ngắn.
        Trả về (thành_công, thông_báo).
        """
        if not self.is_available("en", "vi"):
            return False, "API Key trống hoặc độ dài chưa đủ (yêu cầu ít nhất 30 ký tự)."

        try:
            res = self.translate("Hello", "en", "vi")
            if res:
                return True, f"Kết nối thành công! Kết quả thử: 'Hello' ➔ '{res}'"
            return False, "Không nhận được phản hồi hợp lệ từ Azure."
        except Exception as e:
            return False, f"Thử nghiệm thất bại: {str(e)}"

