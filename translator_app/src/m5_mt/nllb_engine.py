"""
Tầng 3: Engine dịch máy ngoại tuyến NLLB-200 INT8 (Meta / RTranslator via CTranslate2).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Hỗ trợ dịch trực tiếp hơn 200 ngôn ngữ mà không cần ngôn ngữ trung gian.
Tối ưu hóa chạy trên CPU bằng CTranslate2 INT8 (Độ trễ 70 - 140ms).
"""

import os
import logging
import threading
from typing import Optional, Callable, Dict, Tuple
from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_nllb_model_dir

logger = logging.getLogger("NLLBEngine")

# Ánh xạ mã ngôn ngữ ISO 639-1 sang chuẩn BCP-47 của NLLB-200
NLLB_LANG_MAP: Dict[str, str] = {
    "vi": "vie_Latn",
    "en": "eng_Latn",
    "zh": "zho_Hans",
    "ja": "jpn_Jpan",
    "ko": "kor_Hang",
    "fr": "fra_Latn",
    "de": "deu_Latn",
    "es": "spa_Latn",
    "ru": "rus_Cyrl",
    "th": "tha_Thai",
    "id": "ind_Latn",
    "it": "ita_Latn",
    "pt": "por_Latn",
    "ar": "arb_Arab",
    "hi": "hin_Deva",
    "nl": "nld_Latn"
}


class NLLB200Engine(BaseMTEngine):
    """
    Adapter cho NLLB-200 CTranslate2 INT8:
    - Kích thước mô hình: ~620MB.
    - Dịch trực tiếp giữa 200+ ngôn ngữ không cần bắc cầu.
    """

    def __init__(self, model_dir: Optional[str] = None, num_threads: int = 4):
        super().__init__(engine_name="NLLB-200 (INT8)", is_offline=True)
        self.model_dir = str(model_dir) if model_dir else str(get_nllb_model_dir())
        self.num_threads = num_threads
        self.translator = None
        self.tokenizer = None
        self._lock = threading.Lock()
        self._load_if_exists()

    def _load_if_exists(self):
        """Khởi tạo mô hình nếu thư mục đã chứa model.bin."""
        model_file = os.path.join(self.model_dir, "model.bin")
        if not os.path.isfile(model_file):
            return

        try:
            import ctranslate2
            import transformers

            logger.info(f"[NLLB-200] Đang nạp mô hình từ {self.model_dir}...")
            self.translator = ctranslate2.Translator(
                self.model_dir,
                device="cpu",
                compute_type="int8",
                inter_threads=1,
                intra_threads=self.num_threads
            )
            self.tokenizer = transformers.AutoTokenizer.from_pretrained(
                "facebook/nllb-200-distilled-600M"
            )
            logger.info("[NLLB-200] Nạp mô hình CTranslate2 INT8 thành công!")
        except Exception as e:
            logger.warning(f"[NLLB-200] Không thể nạp mô hình NLLB: {e}")
            self.translator = None
            self.tokenizer = None

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra mô hình đã nạp và cả 2 mã ngôn ngữ đều có trong từ điển NLLB."""
        if self.translator is None or self.tokenizer is None:
            return False

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        return (s in NLLB_LANG_MAP) and (t in NLLB_LANG_MAP)

    def ensure_model_downloaded(self, progress_callback: Optional[Callable[[str], None]] = None) -> bool:
        """Tải mô hình NLLB-200 CTranslate2 INT8 (~620MB) từ Hugging Face Hub nếu chưa có."""
        if os.path.isfile(os.path.join(self.model_dir, "model.bin")):
            if self.translator is None:
                self._load_if_exists()
            return True

        with self._lock:
            try:
                if progress_callback:
                    progress_callback("Đang kết nối Hugging Face Hub để tải NLLB-200 INT8 (~620MB)...")

                from huggingface_hub import snapshot_download
                os.makedirs(self.model_dir, exist_ok=True)
                snapshot_download(
                    repo_id="JustFrederik/nllb-200-distilled-600M-ct2-int8",
                    local_dir=self.model_dir,
                    local_dir_use_symlinks=False
                )
                if progress_callback:
                    progress_callback("Tải xong checkpoint NLLB-200. Đang nạp mô hình vào bộ nhớ...")

                self._load_if_exists()
                if self.translator is not None:
                    if progress_callback:
                        progress_callback("Mô hình NLLB-200 đã sẵn sàng hoạt động ngoại tuyến.")
                    return True
                return False
            except Exception as e:
                err = f"Lỗi tải NLLB-200: {e}"
                if progress_callback:
                    progress_callback(err)
                logger.error(err)
                return False

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError(f"NLLB-200 chưa nạp mô hình hoặc chưa hỗ trợ cặp {src_lang}->{tgt_lang}.")

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        src_nllb = NLLB_LANG_MAP[s]
        tgt_nllb = NLLB_LANG_MAP[t]

        with self._lock:
            self.tokenizer.src_lang = src_nllb
            source_tokens = self.tokenizer.convert_ids_to_tokens(self.tokenizer.encode(clean_text))

            target_prefix = [tgt_nllb]
            results = self.translator.translate_batch(
                [source_tokens],
                target_prefix=[target_prefix],
                beam_size=1,  # Greedy search tối ưu cho độ trễ thời gian thực
                max_decoding_length=128
            )

            output_tokens = results[0].hypotheses[0][1:]
            translated_text = self.tokenizer.decode(self.tokenizer.convert_tokens_to_ids(output_tokens))
            return translated_text.strip()

