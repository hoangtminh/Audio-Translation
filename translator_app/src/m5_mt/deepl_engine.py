"""
Tầng 4.2: Engine dịch máy qua DeepL Free API v2.
Khoa Kỹ thuật Máy tính - SOICT / HUST

Gói Free miễn phí 500.000 ký tự / tháng, văn phong tự nhiên chuẩn học thuật.
Lưu ý: DeepL hiện chưa hỗ trợ Tiếng Việt ('vi'). Hệ thống tự động báo không khả dụng
để chuyển tiếp sang mô hình khác có hỗ trợ.
"""

import logging
import requests
from typing import Optional, Tuple
from src.m5_mt.base_mt_engine import BaseMTEngine

logger = logging.getLogger("DeepLEngine")

# Danh sách ngôn ngữ DeepL hỗ trợ (ISO 639-1)
DEEPL_SUPPORTED_LANGS = {
    "bg", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr",
    "hu", "id", "it", "ja", "ko", "lt", "lv", "nb", "nl", "pl",
    "pt", "ro", "ru", "sk", "sl", "sv", "tr", "uk", "zh"
}


class DeepLTranslator(BaseMTEngine):
    """
    Adapter gọi DeepL Free API (v2):
    - Hạn mức: 500.000 ký tự/tháng miễn phí.
    - Không hỗ trợ tiếng Việt ('vi').
    """

    def __init__(self, api_key: str = "", endpoint: str = "https://api-free.deepl.com/v2/translate"):
        super().__init__(engine_name="DeepL Free API", is_offline=False)
        self.api_key = api_key.strip() if api_key else ""
        self.endpoint = endpoint.rstrip("/")
        self._session = requests.Session()

    def set_credentials(self, api_key: str):
        self.api_key = api_key.strip() if api_key else ""

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """
        Kiểm tra DeepL có xử lý được cặp ngôn ngữ này không:
        1. Phải có API Key.
        2. Cả ngôn ngữ nguồn và đích phải nằm trong danh sách DeepL hỗ trợ (không hỗ trợ 'vi').
        """
        if not self.api_key:
            return False

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]

        if s == "vi" or t == "vi":
            return False

        return s in DEEPL_SUPPORTED_LANGS and t in DEEPL_SUPPORTED_LANGS

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError(f"DeepL không hỗ trợ cặp ngôn ngữ {src_lang} -> {tgt_lang} hoặc chưa nhập API Key.")

        s = src_lang.upper().split("-")[0]
        t = tgt_lang.upper().split("-")[0]
        if t == "EN":
            t = "EN-US"

        headers = {
            "Authorization": f"DeepL-Auth-Key {self.api_key}",
            "User-Agent": "AIAudioTranslator/2.0"
        }
        data = {
            "text": [clean_text],
            "source_lang": s,
            "target_lang": t
        }

        try:
            res = self._session.post(self.endpoint, headers=headers, data=data, timeout=4.0)
            if res.status_code != 200:
                raise RuntimeError(f"DeepL API Lỗi [{res.status_code}]: {res.text}")
            data_json = res.json()
            return data_json["translations"][0]["text"].strip()
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Lỗi kết nối DeepL: {e}") from e

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra tính hợp lệ của DeepL API Key bằng cặp en -> ja."""
        if not self.api_key:
            return False, "DeepL API Key đang trống."
        try:
            res = self.translate("Hello", "en", "ja")
            if res:
                return True, f"Kết nối DeepL thành công! Thử nghiệm: 'Hello' ➔ '{res}'"
            return False, "Không nhận được phản hồi từ DeepL."
        except Exception as e:
            return False, f"Thử nghiệm DeepL thất bại: {e}"

