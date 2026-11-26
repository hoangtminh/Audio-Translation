"""
Adapter MarianMT (OPUS-MT) qua CTranslate2 INT8 + SentencePiece cho Module M5.
Tối ưu chạy CPU thuần túy (độ trễ 20 - 50 ms) không phụ thuộc PyTorch / Transformers.
"""

import os
import threading
import logging
from typing import Dict, Optional, Tuple, List

from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_base_dir, get_mt_models_dir

logger = logging.getLogger("MarianCT2Engine")


class MarianCTranslate2Engine(BaseMTEngine):
    """Adapter cho các cặp model OPUS-MT lượng tử hóa CTranslate2 INT8."""

    def __init__(
        self,
        models_root: Optional[str] = None,
        device: str = "cpu",
        intra_threads: int = 4,
    ):
        super().__init__(engine_name="MarianMT (CT2 INT8)", is_offline=True)
        self.models_root = str(models_root) if models_root else None
        self.device = device
        self.intra_threads = intra_threads
        self._loaded_pairs: Dict[Tuple[str, str], dict] = {}
        self._lock = threading.Lock()

    def reload(self):
        """Xóa cache các cặp model MarianMT để nạp lại từ đĩa."""
        with self._lock:
            self._loaded_pairs.clear()

    def _candidate_dirs(self, src_lang: str, tgt_lang: str) -> List[str]:
        from src.core.paths import get_user_models_root
        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]
        folder = f"opus-mt-{s}-{t}-ct2"
        roots = []
        if self.models_root:
            roots.append(self.models_root)
        roots.append(str(get_user_models_root() / "mt"))
        roots.append(str(get_base_dir() / "assets" / "models" / "mt"))
        roots.append(str(get_mt_models_dir()))
        seen = []
        for root in roots:
            candidate = os.path.join(root, folder)
            if candidate not in seen:
                seen.append(candidate)
        return seen

    def _resolve_pair_dir(self, src_lang: str, tgt_lang: str) -> Optional[str]:
        for pair_dir in self._candidate_dirs(src_lang, tgt_lang):
            if (
                os.path.isfile(os.path.join(pair_dir, "model.bin"))
                and os.path.isfile(os.path.join(pair_dir, "source.spm"))
                and os.path.isfile(os.path.join(pair_dir, "target.spm"))
            ):
                return pair_dir
        return None

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        try:
            import ctranslate2  # noqa: F401
            import sentencepiece  # noqa: F401
        except ImportError:
            return False
        return self._resolve_pair_dir(src_lang, tgt_lang) is not None

    def _ensure_loaded(self, src_lang: str, tgt_lang: str):
        key = (src_lang.lower().split("-")[0], tgt_lang.lower().split("-")[0])
        if key in self._loaded_pairs:
            return

        pair_dir = self._resolve_pair_dir(key[0], key[1])
        if not pair_dir:
            raise RuntimeError(f"Thiếu model MarianMT cho {key[0]} -> {key[1]}")

        import ctranslate2
        import sentencepiece as spm

        sp_src = spm.SentencePieceProcessor()
        sp_src.load(os.path.join(pair_dir, "source.spm"))

        sp_tgt = spm.SentencePieceProcessor()
        sp_tgt.load(os.path.join(pair_dir, "target.spm"))

        translator = ctranslate2.Translator(
            pair_dir,
            device=self.device,
            compute_type="int8",
            intra_threads=self.intra_threads,
        )
        self._loaded_pairs[key] = {
            "translator": translator,
            "sp_src": sp_src,
            "sp_tgt": sp_tgt,
        }
        logger.info(f"[MarianCT2] Đã nạp model {key[0]} -> {key[1]} từ {pair_dir}")

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        clean_text = text.strip()
        if not clean_text:
            return ""

        s = src_lang.lower().split("-")[0]
        t = tgt_lang.lower().split("-")[0]

        with self._lock:
            self._ensure_loaded(s, t)
            bundle = self._loaded_pairs[(s, t)]
            tokens = bundle["sp_src"].encode(clean_text, out_type=str) + ["</s>"]
            results = bundle["translator"].translate_batch([tokens], beam_size=1)
            out_tokens = results[0].hypotheses[0]
            return bundle["sp_tgt"].decode(out_tokens).strip()

