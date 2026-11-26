"""
Hậu xử lý văn bản sau ASR (M4.5): Phục hồi đồng thời dấu câu & viết hoa/thường
(Joint Punctuation Restoration & Truecasing) cho 88 ngôn ngữ bằng MỘT lớp duy nhất
dựa trên mô hình ONNX đa ngữ (Horizon-Labs/multilingual-punctuation-truecase-small/base).

Hoạt động hoàn toàn offline trên CPU thông qua `onnxruntime` và `tokenizers` (không PyTorch),
không sử dụng luật cứng thủ công theo từng ngôn ngữ.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.core.paths import get_punctuation_model_path

logger = logging.getLogger("ASRTextPostProcessor")

_SESSION_CACHE_LOCK = threading.Lock()
_SESSION_CACHE: Dict[Tuple[str, int], Tuple[Any, Any, List[str], int, int, Dict[int, str]]] = {}

# Bộ dấu câu Unicode đa chữ viết (đồng bộ với Horizon-Labs truecase.py)
_FULLWIDTH_MARKS: Dict[str, str] = {
    ".": "。",
    ",": "，",
    "?": "？",
    ":": "：",
    "-": "——",
}
_CJK_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_SCRIPT_MARK_MAP = [
    (re.compile(r"[\u0900-\u09ff]"), {".": "।"}),                   # Devanagari, Bengali
    (re.compile(r"[\u0600-\u06ff\u0750-\u077f]"), {",": "،", "?": "؟"}),  # Arabic script
    (re.compile(r"[\u0370-\u03ff\u1f00-\u1fff]"), {"?": ";"}),       # Greek
    (re.compile(r"[\u1200-\u137f]"), {".": "።", ",": "፣"}),          # Ethiopic
]
_MARKS_RE = re.compile(r"[.,;:!?。，、；：！？؟،¿¡…।॥۔።፣፧]")
_TERMINAL_MARKS = set(".?!。？！؟।;።፧")

_DEFAULT_ID2LABEL: Dict[int, str] = {
    0: "0|lower",
    1: "0|Cap",
    2: "0|UPPER",
    3: ".|lower",
    4: ".|Cap",
    5: ".|UPPER",
    6: ",|lower",
    7: ",|Cap",
    8: ",|UPPER",
    9: "?|lower",
    10: "?|Cap",
    11: "?|UPPER",
    12: "-|lower",
    13: "-|Cap",
    14: "-|UPPER",
    15: ":|lower",
    16: ":|Cap",
    17: ":|UPPER",
}


def _strip_marks_preserving_numbers(text: str) -> str:
    """Loại bỏ dấu câu cũ trước khi model gán lại nhãn, giữ nguyên số (3.14, 1,000, 10:30)."""
    def _repl(match: re.Match) -> str:
        ch = match.group()
        idx = match.start()
        if ch in ".,:" and 0 < idx < len(text) - 1:
            if text[idx - 1].isdigit() and text[idx + 1].isdigit():
                return ch
        return ""

    return _MARKS_RE.sub(_repl, text)


def _lower_keep_len(text: str) -> str:
    """Chuyển về chữ thường nhưng bảo toàn tuyệt đối độ dài ký tự để khớp offset subword."""
    return "".join(ch.lower() if len(ch.lower()) == 1 else ch for ch in text)


def _apply_case(word: str, case_label: str) -> str:
    """Áp dụng nhãn viết hoa/thường ('lower' | 'Cap' | 'UPPER') lên một từ."""
    if case_label == "UPPER":
        up = word.upper()
        return up if len(up) == len(word) else word
    if case_label == "Cap":
        for i, ch in enumerate(word):
            if ch.lower() != ch.upper():
                up = ch.upper()
                return word[:i] + up + word[i + 1:] if len(up) == 1 else word
    return word


def _mark_for_char(mark: str, prev_char: str) -> str:
    """Chọn ký tự dấu câu chuẩn theo dải Unicode của ký tự đứng liền trước."""
    if not mark or mark == "0":
        return ""
    if _CJK_CHAR_RE.match(prev_char):
        return _FULLWIDTH_MARKS.get(mark, mark)
    for rx, script_map in _SCRIPT_MARK_MAP:
        if rx.match(prev_char):
            if mark in script_map:
                return script_map[mark]
            return " -" if mark == "-" else mark
    return " -" if mark == "-" else mark


class ASRTextPostProcessor:
    """
    Lớp hậu xử lý văn bản sau ASR thống nhất cho đa ngôn ngữ (88 ngôn ngữ).
    Sử dụng Horizon-Labs/multilingual-punctuation-truecase-small (hoặc -base) qua ONNX Runtime.
    """

    PREFERRED_SUBPATHS = ("multilingual_truecase_base", "multilingual_truecase_small")

    def __init__(
        self,
        model_dir: Optional[str] = None,
        mode: str = "auto",
        restore_punctuation: bool = True,
        restore_casing: bool = True,
        chunk_tokens: int = 400,
        overlap_tokens: int = 50,
        num_threads: int = 2,
    ):
        self.explicit_model_dir = str(model_dir) if model_dir else None
        self.mode = self._normalize_mode(mode)
        self.restore_punctuation = bool(restore_punctuation)
        self.restore_casing = bool(restore_casing)
        self.chunk_tokens = max(32, int(chunk_tokens))
        self.overlap_tokens = max(0, min(self.chunk_tokens // 2, int(overlap_tokens)))
        self.num_threads = max(1, int(num_threads))

        self._lock = threading.Lock()
        self._tokenizer = None
        self._session = None
        self._input_names: List[str] = []
        self._cls_id: int = 2
        self._sep_id: int = 1
        self._id2label: Dict[int, str] = dict(_DEFAULT_ID2LABEL)
        self._active_model_dir: Optional[Path] = None
        self._load_attempted: bool = False

    @staticmethod
    def _normalize_mode(mode: str) -> str:
        m = (mode or "auto").strip().lower()
        return m if m in ("auto", "always", "off") else "auto"

    def configure(
        self,
        mode: Optional[str] = None,
        restore_punctuation: Optional[bool] = None,
        restore_casing: Optional[bool] = None,
    ) -> None:
        """Cập nhật cấu hình vận hành tức thì không cần khởi tạo lại session."""
        with self._lock:
            if mode is not None:
                self.mode = self._normalize_mode(mode)
            if restore_punctuation is not None:
                self.restore_punctuation = bool(restore_punctuation)
            if restore_casing is not None:
                self.restore_casing = bool(restore_casing)

    def _resolve_model_dir(self) -> Optional[Path]:
        if self.explicit_model_dir:
            p = Path(self.explicit_model_dir)
            if self._has_valid_model_files(p):
                return p
            return None

        for sub in self.PREFERRED_SUBPATHS:
            cand = Path(get_punctuation_model_path(sub))
            if self._has_valid_model_files(cand):
                return cand
        return None

    @staticmethod
    def _has_valid_model_files(model_dir: Path) -> bool:
        if not model_dir.is_dir():
            return False
        tok_ok = (model_dir / "tokenizer.json").is_file()
        onnx_ok = (
            (model_dir / "onnx" / "model_quantized.onnx").is_file()
            or (model_dir / "onnx" / "model.onnx").is_file()
            or (model_dir / "model_quantized.onnx").is_file()
            or (model_dir / "model.onnx").is_file()
        )
        return tok_ok and onnx_ok

    @staticmethod
    def _resolve_onnx_path(model_dir: Path) -> Optional[Path]:
        for rel in (
            Path("onnx/model_quantized.onnx"),
            Path("model_quantized.onnx"),
            Path("onnx/model.onnx"),
            Path("model.onnx"),
        ):
            cand = model_dir / rel
            if cand.is_file():
                return cand
        return None

    @property
    def is_available(self) -> bool:
        """Trả về True nếu mô hình ONNX đa ngữ và tokenizer hợp lệ sẵn sàng trên đĩa."""
        if self._session is not None and self._tokenizer is not None:
            return True
        return self._resolve_model_dir() is not None

    @property
    def active_model_name(self) -> str:
        if self._active_model_dir is not None:
            return self._active_model_dir.name
        resolved = self._resolve_model_dir()
        return resolved.name if resolved else "unavailable"

    def reload(self) -> None:
        """Giải phóng và cho phép nạp lại mô hình mới (gọi sau khi cài/gỡ gói trong Modal)."""
        with self._lock:
            old_dir = str(self._active_model_dir) if self._active_model_dir is not None else None
            self._tokenizer = None
            self._session = None
            self._input_names = []
            self._active_model_dir = None
            self._load_attempted = False
        with _SESSION_CACHE_LOCK:
            if old_dir:
                for k in [k for k in _SESSION_CACHE if k[0] == old_dir]:
                    _SESSION_CACHE.pop(k, None)
            else:
                _SESSION_CACHE.clear()

    def _ensure_loaded_locked(self) -> bool:
        if self._session is not None and self._tokenizer is not None:
            return True
        if self._load_attempted:
            return False
        self._load_attempted = True

        model_dir = self._resolve_model_dir()
        if model_dir is None:
            logger.info("[ASRPostProcessor] Chưa có gói model dấu câu & hoa/thường đa ngữ trên đĩa.")
            return False

        cache_key = (str(model_dir), self.num_threads)
        with _SESSION_CACHE_LOCK:
            cached = _SESSION_CACHE.get(cache_key)
        if cached is not None:
            tok, session, input_names, cls_id, sep_id, id2label = cached
            self._tokenizer = tok
            self._session = session
            self._input_names = list(input_names)
            self._cls_id = cls_id
            self._sep_id = sep_id
            self._id2label = dict(id2label)
            self._active_model_dir = model_dir
            return True

        onnx_path = self._resolve_onnx_path(model_dir)
        tok_path = model_dir / "tokenizer.json"
        if onnx_path is None or not tok_path.is_file():
            return False

        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            tok = Tokenizer.from_file(str(tok_path))

            # Đọc cấu hình special tokens & id2label từ config.json / tokenizer_config.json
            cls_token_name = "<bos>"
            sep_token_name = "<eos>"
            tok_cfg_path = model_dir / "tokenizer_config.json"
            if tok_cfg_path.is_file():
                try:
                    tcfg = json.loads(tok_cfg_path.read_text(encoding="utf-8"))
                    if isinstance(tcfg.get("cls_token"), str):
                        cls_token_name = tcfg["cls_token"]
                    elif isinstance(tcfg.get("bos_token"), str):
                        cls_token_name = tcfg["bos_token"]
                    if isinstance(tcfg.get("sep_token"), str):
                        sep_token_name = tcfg["sep_token"]
                    elif isinstance(tcfg.get("eos_token"), str):
                        sep_token_name = tcfg["eos_token"]
                except Exception:
                    pass

            cls_id = tok.token_to_id(cls_token_name)
            sep_id = tok.token_to_id(sep_token_name)

            cfg_path = model_dir / "config.json"
            id2label = dict(_DEFAULT_ID2LABEL)
            if cfg_path.is_file():
                try:
                    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                    raw_map = cfg.get("id2label")
                    if isinstance(raw_map, dict) and raw_map:
                        id2label = {int(k): str(v) for k, v in raw_map.items()}
                    if cls_id is None and isinstance(cfg.get("cls_token_id"), int):
                        cls_id = cfg["cls_token_id"]
                    if cls_id is None and isinstance(cfg.get("bos_token_id"), int):
                        cls_id = cfg["bos_token_id"]
                    if sep_id is None and isinstance(cfg.get("sep_token_id"), int):
                        sep_id = cfg["sep_token_id"]
                    if sep_id is None and isinstance(cfg.get("eos_token_id"), int):
                        sep_id = cfg["eos_token_id"]
                except Exception:
                    pass

            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = self.num_threads
            sess_opts.inter_op_num_threads = 1
            sess_opts.log_severity_level = 3

            session = ort.InferenceSession(
                str(onnx_path),
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )

            input_names = [inp.name for inp in session.get_inputs()]
            resolved_cls = int(cls_id) if cls_id is not None else 2
            resolved_sep = int(sep_id) if sep_id is not None else 1

            with _SESSION_CACHE_LOCK:
                _SESSION_CACHE[cache_key] = (tok, session, input_names, resolved_cls, resolved_sep, id2label)

            self._tokenizer = tok
            self._session = session
            self._input_names = list(input_names)
            self._cls_id = resolved_cls
            self._sep_id = resolved_sep
            self._id2label = dict(id2label)
            self._active_model_dir = model_dir

            logger.info(f"[ASRPostProcessor] Nạp thành công ONNX Truecaser+Punctuator từ {model_dir} ({onnx_path.name})")
            return True
        except Exception as e:
            logger.warning(f"[ASRPostProcessor] Không thể nạp mô hình ONNX từ {model_dir}: {e}")
            self._tokenizer = None
            self._session = None
            return False

    @staticmethod
    def _needs_restoration(text: str) -> bool:
        """
        Kiểm tra tổng quát dựa trên thuộc tính Unicode (không gắn quy tắc theo ngôn ngữ):
        - Trả về False nếu văn bản đã có dấu kết thúc câu và đã có chữ hoa/thường hợp lệ (vd SenseVoice ITN).
        - Trả về True nếu thiếu dấu kết thúc câu, hoặc IN HOA toàn bộ (Zipformer), hoặc viết thường toàn bộ.
        """
        clean = re.sub(r"\s+", " ", text).strip()
        if not clean:
            return False

        # Bắt buộc phục hồi nếu thiếu dấu kết thúc câu Unicode
        if clean[-1] not in _TERMINAL_MARKS:
            return True

        cased_chars = [ch for ch in clean if ch.isalpha() and ch.lower() != ch.upper()]
        if len(cased_chars) >= 2:
            if all(ch.isupper() for ch in cased_chars):
                return True
            if all(ch.islower() for ch in cased_chars):
                return True
            if cased_chars[0].islower():
                return True

        return False

    def _predict_labels_locked(self, norm_text: str) -> Dict[int, str]:
        """Chạy ONNX theo cửa sổ trượt và trả về {char_end_idx: '<mark>|<case>'}."""
        enc = self._tokenizer.encode(norm_text, add_special_tokens=False)
        ids: List[int] = list(enc.ids)
        offs: List[Tuple[int, int]] = list(enc.offsets)
        if not ids:
            return {}

        out: Dict[int, str] = {}
        start = 0
        total_ids = len(ids)

        while start < total_ids:
            end = min(total_ids, start + self.chunk_tokens)
            seq = [self._cls_id] + ids[start:end] + [self._sep_id]
            input_ids = np.array([seq], dtype=np.int64)

            feed = {}
            if "input_ids" in self._input_names:
                feed["input_ids"] = input_ids
            else:
                feed[self._input_names[0]] = input_ids

            if "attention_mask" in self._input_names:
                feed["attention_mask"] = np.ones_like(input_ids, dtype=np.int64)
            if "token_type_ids" in self._input_names:
                feed["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

            logits = self._session.run(None, feed)[0]
            preds = logits[0, 1:-1].argmax(-1).tolist()

            keep_to = end if end == total_ids else max(start + 1, end - self.overlap_tokens)
            for k in range(start, keep_to):
                s, e = offs[k]
                if e > s:
                    out[e] = self._id2label.get(int(preds[k - start]), "0|lower")

            if end == total_ids:
                break
            start = keep_to

        return out

    def process(self, text: str, lang: str = "", engine_name: str = "") -> str:
        """
        Khôi phục dấu câu và viết hoa/thường cho văn bản đầu ra của ASR.
        Hỗ trợ đồng nhất 88 ngôn ngữ qua Horizon-Labs multilingual-punctuation-truecase ONNX.
        """
        raw = re.sub(r"\s+", " ", (text or "")).strip()
        if not raw:
            return ""

        with self._lock:
            mode = self.mode
            do_punct = self.restore_punctuation
            do_case = self.restore_casing

            if mode == "off" or (not do_punct and not do_case):
                return raw

            if mode == "auto" and not self._needs_restoration(raw):
                return raw

            if not self._ensure_loaded_locked():
                return raw

            orig_no_marks = re.sub(r"\s+", " ", _strip_marks_preserving_numbers(raw)).strip()
            if not orig_no_marks:
                return raw

            norm_lower = _lower_keep_len(orig_no_marks)
            labs = self._predict_labels_locked(norm_lower)
            if not labs:
                return raw

            src_for_words = norm_lower if do_case else orig_no_marks
            res: List[str] = []
            prev = 0
            text_len = len(norm_lower)

            for e in sorted(labs):
                if e > text_len or e <= 0:
                    continue
                if not (e == text_len or norm_lower[e] == " " or _CJK_CHAR_RE.match(norm_lower[e - 1])):
                    continue

                raw_lab = labs[e]
                if "|" in raw_lab:
                    mark, case_tag = raw_lab.split("|", 1)
                else:
                    mark, case_tag = raw_lab, "lower"

                s = max(prev, norm_lower.rfind(" ", 0, e) + 1)
                word_slice = src_for_words[s:e]
                if do_case:
                    word_out = _apply_case(word_slice, case_tag)
                else:
                    word_out = word_slice

                mark_out = _mark_for_char(mark, norm_lower[e - 1]) if do_punct else ""
                res.append(src_for_words[prev:s] + word_out + mark_out)
                prev = e

            final_text = "".join(res) + src_for_words[prev:]
            return re.sub(r"\s+", " ", final_text).strip()

