"""
Module M5: Dịch văn bản thời gian thực (Real-time Machine Translation Router & Manager)
Khoa Kỹ thuật Máy tính - SOICT / HUST

Chiến lược Đa Tầng Fallback (Multi-tier Fallback Architecture):
- Tầng 0 (Cache): LunaTranslator Cache siêu tốc (RAM LRU 0.01ms + SQLite DB 0.2ms).
- Tầng 1 (Offline CTranslate2): Argos Translate (Offline vi <-> en, on-demand pivot).
- Tầng 2 (Offline Meta): NLLB-200 INT8 CTranslate2 (200+ ngôn ngữ trực tiếp).
- Tầng 3 (Local Marian): Bergamot Translator (Firefox Translations Marian intgemm8).
- Tầng 4 (Cloud Pro):
  + Microsoft Azure Translator API v3.0 (F0 2.000.000 ký tự/tháng).
  + DeepL Free API v2 (500.000 ký tự/tháng).
  + LibreTranslate API (Local server localhost:5000 hoặc Cloud mirror).
- Tầng 5 (Cloud Fallback): Google Translate API / GTX endpoint (Dự phòng cuối cùng).

Tính năng an toàn ngôn ngữ (Language Compatibility Auto-Switch):
- Mỗi model / thư viện / API được kiểm tra khả năng hỗ trợ cặp ngôn ngữ (src -> tgt).
- Nếu model được người dùng chọn không hỗ trợ cặp ngôn ngữ này, hệ thống sẽ tự động
  chuyển sang model phù hợp nhất và thông báo cho người dùng, đảm bảo không bao giờ đứt đoạn phiên dịch.
"""

import time
import logging
from typing import Tuple, Dict, Optional, List, Callable, Any

from src.m5_mt.base_mt_engine import BaseMTEngine
from src.m5_mt.argos_engine import ArgosMTEngine
from src.m5_mt.azure_engine import AzureTranslator
from src.m5_mt.google_api_engine import GoogleAPIEngine
from src.m5_mt.bergamot_engine import BergamotMTEngine
from src.m5_mt.deepl_engine import DeepLTranslator
from src.m5_mt.libre_engine import LibreTranslatorEngine
from src.m5_mt.nllb_engine import NLLB200Engine
from src.m5_mt.cache import TranslationCache

logger = logging.getLogger("TextTranslator")


class TextTranslator:
    """
    Bộ điều phối và định tuyến dịch thuật thời gian thực đa tầng (Module M5):
    - Chế độ "auto" / "offline_first":
        Kiểm tra Cache ➔ Argos (Offline) ➔ NLLB-200 ➔ Bergamot ➔ Azure ➔ DeepL ➔ Libre ➔ Google API.
    - Chế độ chọn đích danh ("argos", "nllb", "bergamot", "azure", "deepl", "libre", "google_api"):
        Kiểm tra cặp ngôn ngữ có được hỗ trợ hay không. Nếu KHÔNG hỗ trợ, tự động chuyển sang model
        tốt nhất có hỗ trợ kèm thông báo rõ ràng cho người dùng.
    """

    def __init__(
        self,
        mode: str = "auto",
        azure_key: Optional[str] = None,
        azure_region: str = "eastasia",
        offline_model_dir: Optional[str] = None,
        deepl_key: Optional[str] = None,
        libre_url: str = "https://libretranslate.com",
        libre_key: Optional[str] = None,
        nllb_model_dir: Optional[str] = None,
        enable_cache: bool = True
    ):
        self.mode = mode.lower().strip()
        self.enable_cache = enable_cache

        # Khởi tạo Tầng 0: Cache đa cấp (RAM + SQLite DB)
        self.cache = TranslationCache()

        # Khởi tạo các Engine dịch thuật
        self.argos = ArgosMTEngine(models_dir=offline_model_dir)
        self.nllb = NLLB200Engine(model_dir=nllb_model_dir)
        self.bergamot = BergamotMTEngine()
        self.azure = AzureTranslator(api_key=azure_key or "", region=azure_region)
        self.deepl = DeepLTranslator(api_key=deepl_key or "")
        self.libre = LibreTranslatorEngine(api_url=libre_url or "https://libretranslate.com", api_key=libre_key or "")
        self.google_api = GoogleAPIEngine()

        # Ánh xạ từ khóa sang Engine đối ứng
        self.engines: Dict[str, BaseMTEngine] = {
            "argos": self.argos,
            "nllb": self.nllb,
            "bergamot": self.bergamot,
            "azure": self.azure,
            "deepl": self.deepl,
            "libre": self.libre,
            "google_api": self.google_api,
        }

        # Bí danh tương thích ngược
        self.offline_engine = self.argos
        self.azure_engine = self.azure
        self.google_engine = self.google_api

        self.last_used_engine: str = "Khởi tạo"
        self.session_history: List[dict] = []

    def set_mode(self, mode: str):
        """Thay đổi chế độ hoặc engine dịch thuật được chỉ định."""
        valid_modes = (
            "auto", "offline_first", "azure_first",
            "argos", "nllb", "bergamot", "azure", "deepl", "libre", "google_api", "cloud_only"
        )
        mode_clean = mode.lower().strip()
        if mode_clean in valid_modes:
            self.mode = mode_clean
            logger.info(f"[M5 Translator] Đã chuyển chế độ dịch sang: {mode_clean}")

    def set_azure_credentials(self, api_key: str, region: str = "eastasia"):
        """Cập nhật khóa API và Region cho Azure Translator."""
        self.azure.set_credentials(api_key=api_key, region=region)
        logger.info(f"[M5 Translator] Đã cập nhật cấu hình Azure Translator (Region: {region})")

    def set_deepl_credentials(self, api_key: str):
        """Cập nhật API Key cho DeepL Free."""
        self.deepl.set_credentials(api_key=api_key)
        logger.info("[M5 Translator] Đã cập nhật API Key cho DeepL")

    def set_libre_credentials(self, api_url: str, api_key: str = ""):
        """Cập nhật Server URL và API Key cho LibreTranslate."""
        self.libre.set_config(api_url=api_url, api_key=api_key)
        logger.info(f"[M5 Translator] Đã cập nhật cấu hình LibreTranslate ({api_url})")

    def is_engine_available(self, engine_key: str, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra một engine cụ thể có hỗ trợ và sẵn sàng cho cặp ngôn ngữ src -> tgt hay không."""
        eng = self.engines.get(engine_key.lower().strip())
        if not eng:
            return False
        try:
            return bool(eng.is_available(src_lang, tgt_lang))
        except Exception:
            return False

    def get_compatible_engines(self, src_lang: str, tgt_lang: str) -> List[str]:
        """Trả về danh sách các engine key có khả năng xử lý cặp ngôn ngữ src -> tgt."""
        compatible = []
        for key, eng in self.engines.items():
            try:
                if eng.is_available(src_lang, tgt_lang):
                    compatible.append(key)
            except Exception:
                pass
        return compatible

    def get_best_engine_for(self, src_lang: str, tgt_lang: str) -> Tuple[str, BaseMTEngine]:
        """
        Lựa chọn mô hình tốt nhất đáp ứng được cặp ngôn ngữ src -> tgt theo độ ưu tiên:
        1. Argos (nếu đã có gói offline vi <-> en hoặc cặp tương ứng).
        2. NLLB-200 (nếu đã tải mô hình ngoại tuyến 200+ ngôn ngữ).
        3. Bergamot (nếu có mô hình châu Âu cục bộ).
        4. Azure Translator (nếu có API key hợp lệ).
        5. DeepL (nếu cặp ngôn ngữ được hỗ trợ và có key).
        6. LibreTranslate (nếu có server).
        7. Google Translate API (Fallback toàn năng luôn hỗ trợ).
        """
        priority_keys = ["argos", "nllb", "bergamot", "azure", "deepl", "libre", "google_api"]
        for key in priority_keys:
            eng = self.engines[key]
            try:
                if eng.is_available(src_lang, tgt_lang):
                    return key, eng
            except Exception:
                continue

        return "google_api", self.google_api

    def ensure_model_downloaded(
        self,
        src_lang: str,
        tgt_lang: str,
        progress_callback: Optional[Callable[[str], None]] = None
    ) -> bool:
        """Tải mô hình ngoại tuyến Argos theo nhu cầu."""
        return self.argos.ensure_model_downloaded(
            src_lang=src_lang,
            tgt_lang=tgt_lang,
            progress_callback=progress_callback
        )

    def clear_session(self):
        """Xóa lịch sử phiên dịch hiện tại."""
        self.session_history.clear()

    def clear_cache(self):
        """Xóa toàn bộ cache RAM và SQLite DB."""
        self.cache.clear()

    @property
    def active_engine_name(self) -> str:
        """Tên engine vừa thực hiện bản dịch gần nhất."""
        return self.last_used_engine

    def translate_detailed(
        self,
        text: str,
        src_lang: str,
        tgt_lang: str
    ) -> Tuple[str, str, float]:
        """
        Dịch văn bản trả về đầy đủ: (bản_dịch, tên_engine_đã_dùng, độ_trễ_ms).
        """
        t0 = time.perf_counter()
        clean_text = text.strip()
        if not clean_text:
            return "", "none", 0.0

        if src_lang.lower() == tgt_lang.lower():
            self.last_used_engine = "Giữ nguyên (Cùng ngôn ngữ)"
            return clean_text, "identity", (time.perf_counter() - t0) * 1000.0

        res, dur_sec = self.translate(clean_text, src_lang, tgt_lang)
        latency_ms = dur_sec * 1000.0
        return res, self.last_used_engine, latency_ms

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> Tuple[str, float]:
        """
        Dịch văn bản từ src_lang sang tgt_lang với cơ chế Cache ➔ Tương thích ngôn ngữ ➔ Đa tầng Fallback.
        Trả về: (translated_text, duration_seconds).
        """
        start_t = time.perf_counter()
        clean_text = text.strip()
        if not clean_text:
            return "", 0.0

        s_lang = src_lang.lower().strip()
        t_lang = tgt_lang.lower().strip()

        if s_lang == t_lang:
            self.last_used_engine = "Giữ nguyên (Cùng ngôn ngữ)"
            return clean_text, time.perf_counter() - start_t

        # ---------------------------------------------------------------------
        # 1. KIỂM TRA BỘ ĐỆM CACHE (Tầng 0: RAM LRU 0.01ms / SQLite DB 0.2ms)
        # ---------------------------------------------------------------------
        if self.enable_cache:
            cached_entry = self.cache.get(clean_text, s_lang, t_lang)
            if cached_entry:
                cached_text, cache_type = cached_entry
                self.last_used_engine = f"Cache ({cache_type})"
                dur = time.perf_counter() - start_t
                self.session_history.append({
                    "src": clean_text,
                    "tgt": cached_text,
                    "engine": self.last_used_engine,
                    "duration": dur,
                    "time": time.time()
                })
                return cached_text, dur

        # ---------------------------------------------------------------------
        # 2. XÂY DỰNG PIPELINE XỬ LÝ THEO CHẾ ĐỘ & KIỂM TRA TƯƠNG THÍCH NGÔN NGỮ
        # ---------------------------------------------------------------------
        mode = self.mode
        pipeline: List[Tuple[str, BaseMTEngine]] = []
        is_auto_switched = False
        switched_from = ""

        if mode in ("auto", "offline_first"):
            # Chế độ tự động đa tầng:
            # Ưu tiên các engine ngoại tuyến trước, sau đó tới Cloud API, cuối cùng là Google Web Fallback
            if self.bergamot.is_available(s_lang, t_lang):
                pipeline.append(("Bergamot (Cục bộ)", self.bergamot))
            if self.argos.is_available(s_lang, t_lang):
                pipeline.append(("Argos Translate (Offline)", self.argos))
            if self.nllb.is_available(s_lang, t_lang):
                pipeline.append(("NLLB-200 INT8 (Offline)", self.nllb))
            if self.azure.is_available(s_lang, t_lang):
                pipeline.append(("Azure Translator (Cloud F0)", self.azure))
            if self.deepl.is_available(s_lang, t_lang):
                pipeline.append(("DeepL Free API (Cloud)", self.deepl))
            if self.libre.is_available(s_lang, t_lang):
                pipeline.append(("LibreTranslate API", self.libre))
            pipeline.append(("Google Translate API (Online)", self.google_api))

        elif mode in ("azure_first", "cloud_only"):
            if self.azure.is_available(s_lang, t_lang):
                pipeline.append(("Azure Translator (Cloud F0)", self.azure))
            if self.deepl.is_available(s_lang, t_lang):
                pipeline.append(("DeepL Free API (Cloud)", self.deepl))
            if self.libre.is_available(s_lang, t_lang):
                pipeline.append(("LibreTranslate API", self.libre))
            pipeline.append(("Google Translate API (Online)", self.google_api))

        else:
            # Người dùng chọn đích danh một engine:
            selected_key = mode
            selected_eng = self.engines.get(selected_key)

            if selected_eng and selected_eng.is_available(s_lang, t_lang):
                # Engine được chọn hỗ trợ đầy đủ cặp ngôn ngữ này
                pipeline.append((selected_eng.engine_name, selected_eng))
                # Thêm Google API và các engine khác làm fallback nếu engine chính gặp sự cố mạng/lỗi
                if selected_key != "google_api":
                    pipeline.append(("Google API (Dự phòng)", self.google_api))
            else:
                # YÊU CẦU ĐẶC BIỆT: Model được chọn KHÔNG hỗ trợ cặp ngôn ngữ này!
                # Tự động chuyển đổi sang model tốt nhất đáp ứng được cặp ngôn ngữ này.
                is_auto_switched = True
                switched_from = selected_eng.engine_name if selected_eng else selected_key
                best_key, best_eng = self.get_best_engine_for(s_lang, t_lang)
                logger.warning(
                    f"[M5 Router] Engine '{switched_from}' không hỗ trợ {s_lang} ➔ {t_lang}. "
                    f"Tự động chuyển tiếp sang '{best_eng.engine_name}'."
                )
                pipeline.append((f"{best_eng.engine_name} (Tự động thay thế)", best_eng))
                if best_key != "google_api":
                    pipeline.append(("Google API (Dự phòng)", self.google_api))

        # ---------------------------------------------------------------------
        # 3. THỰC THI CHUỖI FALLBACK
        # ---------------------------------------------------------------------
        translated = ""
        used_engine = ""
        last_error = None

        for engine_label, engine in pipeline:
            try:
                if not engine.is_available(s_lang, t_lang):
                    continue

                candidate = engine.translate(clean_text, s_lang, t_lang)
                if candidate and candidate.strip():
                    translated = candidate.strip()
                    used_engine = engine_label
                    break
            except Exception as e:
                logger.warning(f"[M5 Router] Engine [{engine_label}] thất bại: {e}. Đang chuyển tiếp...")
                last_error = e
                continue

        # ---------------------------------------------------------------------
        # 4. GHI NHẬN KẾT QUẢ & CẬP NHẬT CACHE
        # ---------------------------------------------------------------------
        duration = time.perf_counter() - start_t

        if translated:
            if is_auto_switched:
                self.last_used_engine = f"{used_engine} [Tự động thay cho {switched_from}]"
            else:
                self.last_used_engine = used_engine or "Dịch M5"

            if self.enable_cache:
                self.cache.put(clean_text, s_lang, t_lang, translated)

            self.session_history.append({
                "src": clean_text,
                "tgt": translated,
                "engine": self.last_used_engine,
                "duration": duration,
                "time": time.time()
            })
        else:
            self.last_used_engine = f"Lỗi ({last_error})" if last_error else "Không có model khả dụng"
            logger.error(f"[M5 Router] Toàn bộ engine đều không thể dịch. Lỗi cuối: {last_error}")

        return translated, duration


# Bí danh tương thích theo tài liệu hướng dẫn
TranslationManager = TextTranslator
