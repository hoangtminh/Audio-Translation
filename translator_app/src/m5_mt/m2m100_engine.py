"""
Engine dịch máy ngoại tuyến M2M-100 418M (Meta AI via CTranslate2).
Hỗ trợ dịch trực tiếp 100+ ngôn ngữ (vi, en, ja, zh, ko, fr, de, es, ru...)
không cần bắc cầu qua tiếng Anh, dùng SentencePiece thuần túy trên CPU.
"""

import importlib.util
import os
import logging
import threading
from typing import Optional, Dict

from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_m2m100_model_dir

logger = logging.getLogger("M2M100Engine")

M2M100_LANG_MAP: Dict[str, str] = {
    code: f"__{code}__"
    for code in (
        "af", "am", "ar", "ast", "az", "ba", "be", "bg", "bn", "br", "bs", "ca", "ceb",
        "cs", "cy", "da", "de", "el", "en", "es", "et", "fa", "ff", "fi", "fr", "fy",
        "ga", "gd", "gl", "gu", "ha", "he", "hi", "hr", "ht", "hu", "hy", "id", "ig",
        "ilo", "is", "it", "ja", "jv", "ka", "kk", "km", "kn", "ko", "lb", "lg", "ln",
        "lo", "lt", "lv", "mg", "mk", "ml", "mn", "mr", "ms", "my", "ne", "nl", "no",
        "ns", "oc", "or", "pa", "pl", "ps", "pt", "ro", "ru", "sd", "si", "sk", "sl",
        "so", "sq", "sr", "ss", "su", "sv", "sw", "ta", "th", "tl", "tn", "tr", "uk",
        "ur", "uz", "vi", "wo", "xh", "yi", "yo", "zh", "zu",
    )
}
M2M100_LANG_MAP["jw"] = "__jv__"
M2M100_LANG_MAP["nb"] = "__no__"
M2M100_LANG_MAP["pb"] = "__pt__"
M2M100_LANG_MAP["zt"] = "__zh__"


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

    def reload(self):
        """Giải phóng mô hình M2M-100 để nạp lại khi cần."""
        with self._lock:
            self.model_dir = str(get_m2m100_model_dir())
            self.translator = None
            self.sp = None

    def _has_model_files(self) -> bool:
        model_file = os.path.join(self.model_dir, "model.bin")
        sp_file = os.path.join(self.model_dir, "sentencepiece.model")
        if not os.path.isfile(model_file) or not os.path.isfile(sp_file):
            return False
        return importlib.util.find_spec("ctranslate2") is not None and importlib.util.find_spec("sentencepiece") is not None

    def _load_if_exists(self):
        if self.translator is not None and self.sp is not None:
            return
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
        ready = (self.translator is not None and self.sp is not None) or self._has_model_files()
        if not ready:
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
            self._load_if_exists()
            if self.translator is None or self.sp is None:
                raise RuntimeError(f"M2M-100 không thể nạp mô hình từ {self.model_dir}.")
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

