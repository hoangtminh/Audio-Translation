"""
Base interface cho các Engine dịch máy (Machine Translation - Module M5).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

from abc import ABC, abstractmethod
import importlib.util
import logging
import os
import threading
from typing import Callable, Dict, Optional, Sequence


class BaseMTEngine(ABC):
    """Lớp cơ sở trừu tượng cho tất cả các engine dịch thuật."""

    def __init__(self, engine_name: str, is_offline: bool = False):
        self.engine_name = engine_name
        self.is_offline = is_offline

    @staticmethod
    def normalize_lang(lang: str) -> str:
        return (lang or "").lower().split("-")[0].strip()

    @abstractmethod
    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """
        Kiểm tra engine có hỗ trợ và model đã sẵn sàng cho cặp ngôn ngữ (src_lang -> tgt_lang) hay chưa.
        """
        pass

    @abstractmethod
    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """
        Thực hiện dịch đoạn văn bản text từ src_lang sang tgt_lang.
        Trả về chuỗi văn bản đã dịch.
        Ném ngoại lệ hoặc trả về rỗng nếu không thể dịch.
        """
        pass


class _BaseCT2Seq2SeqEngine(BaseMTEngine):
    """Lớp nền chung cho các engine CTranslate2 + SentencePiece đa ngữ (M2M-100, NLLB-200)."""

    LANG_MAP: Dict[str, str] = {}
    SP_FILENAMES: Sequence[str] = ("sentencepiece.model",)
    LOG_TAG: str = "CT2Seq2Seq"

    def __init__(
        self,
        engine_name: str,
        default_dir_fn: Callable[[], object],
        model_dir: Optional[str] = None,
        device: str = "cpu",
        inter_threads: int = 1,
        num_threads: int = 4,
    ):
        super().__init__(engine_name=engine_name, is_offline=True)
        self._default_dir_fn = default_dir_fn
        self.model_dir = str(model_dir) if model_dir else str(default_dir_fn())
        self.device = device
        self.inter_threads = inter_threads
        self.num_threads = num_threads
        self.translator = None
        self.sp = None
        self._lock = threading.Lock()
        self._logger = logging.getLogger(self.LOG_TAG)

    def _find_sp_file(self) -> Optional[str]:
        for name in self.SP_FILENAMES:
            cand = os.path.join(self.model_dir, name)
            if os.path.isfile(cand):
                return cand
        return None

    def reload(self):
        with self._lock:
            self.model_dir = str(self._default_dir_fn())
            self.translator = None
            self.sp = None

    def _is_loaded(self) -> bool:
        return self.translator is not None and self.sp is not None

    def _has_model_files(self) -> bool:
        if not os.path.isfile(os.path.join(self.model_dir, "model.bin")):
            return False
        if self._find_sp_file() is None:
            return False
        return (
            importlib.util.find_spec("ctranslate2") is not None
            and importlib.util.find_spec("sentencepiece") is not None
        )

    def _load_if_exists(self):
        if self._is_loaded():
            return
        if not os.path.isfile(os.path.join(self.model_dir, "model.bin")):
            return
        sp_path = self._find_sp_file()
        if sp_path is None:
            return
        try:
            import ctranslate2
            import sentencepiece as spm

            self._logger.info(f"[{self.LOG_TAG}] Đang nạp mô hình từ {self.model_dir}...")
            sp = spm.SentencePieceProcessor()
            sp.load(sp_path)
            self.sp = sp
            self.translator = ctranslate2.Translator(
                self.model_dir,
                device=self.device,
                compute_type="int8",
                inter_threads=self.inter_threads,
                intra_threads=self.num_threads,
            )
            self._logger.info(f"[{self.LOG_TAG}] Nạp mô hình CTranslate2 thành công!")
        except Exception as e:
            self._logger.warning(f"[{self.LOG_TAG}] Không thể nạp mô hình: {e}")
            self.translator = None
            self.sp = None

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        if not (self._is_loaded() or self._has_model_files()):
            return False
        s = self.normalize_lang(src_lang)
        t = self.normalize_lang(tgt_lang)
        return (s in self.LANG_MAP) and (t in self.LANG_MAP)

    def _translate_sp(self, clean_text: str, src_tok: str, tgt_tok: str) -> str:
        tokens = self.sp.encode(clean_text, out_type=str)
        results = self.translator.translate_batch(
            [[src_tok] + tokens + ["</s>"]],
            target_prefix=[[tgt_tok]],
            beam_size=1,
            max_decoding_length=256,
        )
        output_tokens = results[0].hypotheses[0]
        if output_tokens and output_tokens[0] == tgt_tok:
            output_tokens = output_tokens[1:]
        return self.sp.decode(output_tokens).strip()

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""
        if not self.is_available(src_lang, tgt_lang):
            raise RuntimeError(f"{self.engine_name} chưa nạp mô hình hoặc chưa hỗ trợ cặp {src_lang}->{tgt_lang}.")

        src_tok = self.LANG_MAP[self.normalize_lang(src_lang)]
        tgt_tok = self.LANG_MAP[self.normalize_lang(tgt_lang)]

        with self._lock:
            self._load_if_exists()
            if not self._is_loaded():
                raise RuntimeError(f"{self.engine_name} không thể nạp mô hình từ {self.model_dir}.")
            return self._translate_sp(clean_text, src_tok, tgt_tok)


# Bí danh tương thích theo tài liệu hướng dẫn
BaseTranslator = BaseMTEngine


