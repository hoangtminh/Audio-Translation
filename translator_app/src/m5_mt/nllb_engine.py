"""
Tầng 3: Engine dịch máy ngoại tuyến NLLB-200 INT8 (Meta / RTranslator via CTranslate2).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Hỗ trợ dịch trực tiếp hơn 200 ngôn ngữ mà không cần ngôn ngữ trung gian.
Ưu tiên dùng SentencePiece thuần túy (sentencepiece.bpe.model) không phụ thuộc PyTorch/Transformers,
kèm fallback sang AutoTokenizer nếu model dùng tokenizer JSON.
"""

import os
import logging
import threading
from typing import Optional, Callable, Dict
from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_nllb_model_dir

logger = logging.getLogger("NLLBEngine")

# Ánh xạ mã ngôn ngữ ISO 639-1 sang chuẩn FLORES-200 của NLLB-200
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
    "nl": "nld_Latn",
}


class NLLB200Engine(BaseMTEngine):
    """
    Adapter cho NLLB-200 CTranslate2 INT8 (~623MB, 200+ ngôn ngữ trực tiếp).
    """

    def __init__(
        self,
        model_dir: Optional[str] = None,
        device: str = "cpu",
        inter_threads: int = 1,
        num_threads: int = 4,
        intra_threads: Optional[int] = None,
    ):
        super().__init__(engine_name="NLLB-200 (INT8)", is_offline=True)
        self.model_dir = str(model_dir) if model_dir else str(get_nllb_model_dir())
        self.device = device
        self.inter_threads = inter_threads
        self.num_threads = intra_threads if intra_threads is not None else num_threads
        self.translator = None
        self.sp = None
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

            logger.info(f"[NLLB-200] Đang nạp mô hình từ {self.model_dir}...")
            sp_path = None
            for sp_name in ("sentencepiece.bpe.model", "sentencepiece.model"):
                cand = os.path.join(self.model_dir, sp_name)
                if os.path.isfile(cand):
                    sp_path = cand
                    break

            if sp_path is not None:
                import sentencepiece as spm
                sp = spm.SentencePieceProcessor()
                sp.load(sp_path)
                self.sp = sp
            else:
                import transformers
                self.tokenizer = transformers.AutoTokenizer.from_pretrained(
                    "facebook/nllb-200-distilled-600M"
                )

            self.translator = ctranslate2.Translator(
                self.model_dir,
                device=self.device,
                compute_type="int8",
                inter_threads=self.inter_threads,
                intra_threads=self.num_threads,
            )
            logger.info("[NLLB-200] Nạp mô hình CTranslate2 INT8 thành công!")
        except Exception as e:
            logger.warning(f"[NLLB-200] Không thể nạp mô hình NLLB: {e}")
            self.translator = None
            self.sp = None
            self.tokenizer = None

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra mô hình đã nạp và cả 2 mã ngôn ngữ đều có trong từ điển NLLB."""
        if self.translator is None or (self.sp is None and self.tokenizer is None):
            return False

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        return (s in NLLB_LANG_MAP) and (t in NLLB_LANG_MAP)

    def ensure_model_downloaded(self, progress_callback: Optional[Callable[[str], None]] = None) -> bool:
        """Tải mô hình NLLB-200 CTranslate2 INT8 (~623MB) từ Hugging Face Hub nếu chưa có."""
        if os.path.isfile(os.path.join(self.model_dir, "model.bin")):
            if self.translator is None:
                self._load_if_exists()
            return self.translator is not None

        with self._lock:
            try:
                if progress_callback:
                    progress_callback("Đang kết nối Hugging Face Hub để tải NLLB-200 INT8 (~623MB)...")

                from huggingface_hub import snapshot_download
                os.makedirs(self.model_dir, exist_ok=True)
                snapshot_download(
                    repo_id="mijuanlo/nllb-200-distilled-600M-ct2-int8",
                    local_dir=self.model_dir,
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

    def translate(
        self,
        text: str,
        src_lang: str,
        tgt_lang: str,
        prev_context: Optional[str] = None,
    ) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError(f"NLLB-200 chưa nạp mô hình hoặc chưa hỗ trợ cặp {src_lang}->{tgt_lang}.")

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        src_nllb = NLLB_LANG_MAP[s]
        tgt_nllb = NLLB_LANG_MAP[t]

        query_text = clean_text

        with self._lock:
            if self.sp is not None:
                tokens = self.sp.encode(query_text, out_type=str)
                source_tokens = [src_nllb] + tokens + ["</s>"]
                results = self.translator.translate_batch(
                    [source_tokens],
                    target_prefix=[[tgt_nllb]],
                    beam_size=1,
                    max_decoding_length=256,
                )
                output_tokens = results[0].hypotheses[0]
                if output_tokens and output_tokens[0] == tgt_nllb:
                    output_tokens = output_tokens[1:]
                translated_text = self.sp.decode(output_tokens)
            else:
                self.tokenizer.src_lang = src_nllb
                source_tokens = self.tokenizer.convert_ids_to_tokens(self.tokenizer.encode(query_text))
                results = self.translator.translate_batch(
                    [source_tokens],
                    target_prefix=[[tgt_nllb]],
                    beam_size=1,
                    max_decoding_length=256,
                )
                output_tokens = results[0].hypotheses[0][1:]
                translated_text = self.tokenizer.decode(
                    self.tokenizer.convert_tokens_to_ids(output_tokens)
                )

        return translated_text.strip()


NLLBCTranslate2Engine = NLLB200Engine
