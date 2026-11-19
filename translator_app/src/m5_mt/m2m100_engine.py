"""
Engine dịch máy ngoại tuyến M2M-100 418M (Meta AI via CTranslate2).
Hỗ trợ dịch trực tiếp 100+ ngôn ngữ (vi, en, ja, zh, ko, fr, de, es, ru...)
không cần bắc cầu qua tiếng Anh, dùng SentencePiece thuần túy trên CPU.
"""

import os
import logging
import threading
from typing import Optional, Dict

from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_m2m100_model_dir

logger = logging.getLogger("M2M100Engine")

M2M100_LANG_MAP: Dict[str, str] = {
    "vi": "__vi__",
    "en": "__en__",
    "zh": "__zh__",
    "ja": "__ja__",
    "ko": "__ko__",
    "fr": "__fr__",
    "de": "__de__",
    "es": "__es__",
    "ru": "__ru__",
    "th": "__th__",
    "id": "__id__",
    "it": "__it__",
    "pt": "__pt__",
    "ar": "__ar__",
    "hi": "__hi__",
    "nl": "__nl__",
}


class M2M100Engine(BaseMTEngine):
    """Adapter cho M2M-100 418M CTranslate2 + SentencePiece."""

    def __init__(
        self,
        model_dir: Optional[str] = None,
        device: str = "cpu",
        inter_threads: int = 1,
        num_threads: int = 4,
    ):
        super().__init__(engine_name="M2M-100 (418M)", is_offline=True)
        self.model_dir = str(model_dir) if model_dir else str(get_m2m100_model_dir())
        self.device = device
        self.inter_threads = inter_threads
        self.num_threads = num_threads
        self.translator = None
        self.sp = None
        self._lock = threading.Lock()
        self._load_if_exists()

    def _load_if_exists(self):
        model_file = os.path.join(self.model_dir, "model.bin")
        sp_file = os.path.join(self.model_dir, "sentencepiece.model")
        if not os.path.isfile(model_file) or not os.path.isfile(sp_file):
            return

        try:
            import ctranslate2
            import sentencepiece as spm

            logger.info(f"[M2M-100] Đang nạp mô hình từ {self.model_dir}...")
            sp = spm.SentencePieceProcessor()
            sp.load(sp_file)
            self.sp = sp

            self.translator = ctranslate2.Translator(
                self.model_dir,
                device=self.device,
                compute_type="int8",
                inter_threads=self.inter_threads,
                intra_threads=self.num_threads,
            )
            logger.info("[M2M-100] Nạp mô hình CTranslate2 thành công!")
        except Exception as e:
            logger.warning(f"[M2M-100] Không thể nạp mô hình M2M-100: {e}")
            self.translator = None
            self.sp = None

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        if self.translator is None or self.sp is None:
            return False
        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        return (s in M2M100_LANG_MAP) and (t in M2M100_LANG_MAP)

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError(f"M2M-100 chưa nạp mô hình hoặc chưa hỗ trợ cặp {src_lang}->{tgt_lang}.")

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        src_tok = M2M100_LANG_MAP[s]
        tgt_tok = M2M100_LANG_MAP[t]

        with self._lock:
            tokens = self.sp.encode(clean_text, out_type=str)
            source_tokens = [src_tok] + tokens + ["</s>"]
            results = self.translator.translate_batch(
                [source_tokens],
                target_prefix=[[tgt_tok]],
                beam_size=1,
                max_decoding_length=256,
            )
            output_tokens = results[0].hypotheses[0]
            if output_tokens and output_tokens[0] == tgt_tok:
                output_tokens = output_tokens[1:]
            return self.sp.decode(output_tokens).strip()

