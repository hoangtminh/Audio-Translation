"""
Module M4: Base ASR Engine Interface
Defines the standard interface and result structure for all speech recognition backends.
"""

from abc import ABC, abstractmethod
import re
from typing import NamedTuple, Optional, Pattern, Sequence, Tuple
import numpy as np


SENSEVOICE_TAG_RE = re.compile(r"<\|.*?\|>")
CJK_SPAN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]+")


class ASRWordTiming(NamedTuple):
    """Mốc thời gian mức từ/token (tính theo giây từ đầu segment PCM)."""
    text: str
    start_sec: float
    end_sec: float


class ASRResult(NamedTuple):
    text: str              # Văn bản nhận diện đã được làm sạch
    language: str          # Ngôn ngữ nhận diện / chỉ định
    duration_sec: float    # Thời lượng âm thanh đầu vào (giây)
    latency_ms: float      # Thời gian xử lý nhận diện (mili-giây)
    engine_name: str = ""  # Tên engine thực thi
    words: Tuple[ASRWordTiming, ...] = ()


def _is_cjk_char(ch: str) -> bool:
    code = ord(ch)
    return (
        0x3040 <= code <= 0x30FF
        or 0x3400 <= code <= 0x4DBF
        or 0x4E00 <= code <= 0x9FFF
        or 0xF900 <= code <= 0xFAFF
        or 0xAC00 <= code <= 0xD7AF
    )


def build_word_timings_from_tokens(
    tokens: Optional[Sequence[str]],
    timestamps: Optional[Sequence[float]],
    audio_duration_sec: float,
    tag_pattern: Optional[Pattern[str]] = None,
) -> Tuple[ASRWordTiming, ...]:
    """
    Gom các token/subword BPE và timestamps từ Sherpa-ONNX thành danh sách ASRWordTiming cấp từ.
    """
    if not tokens or not timestamps:
        return ()

    items: list[tuple[str, float]] = []
    last_ts = 0.0
    for idx, raw_tok in enumerate(tokens):
        tok = str(raw_tok or "")
        if tag_pattern is not None:
            tok = tag_pattern.sub("", tok)
        if not tok.strip():
            continue
        ts = float(timestamps[idx]) if idx < len(timestamps) else last_ts
        ts = max(0.0, ts)
        last_ts = ts
        items.append((tok, ts))

    if not items:
        return ()

    grouped: list[tuple[str, float, float]] = []
    cur_word = ""
    cur_start = items[0][1]
    cur_last_ts = items[0][1]

    for tok, ts in items:
        stripped = tok.lstrip(" \u2581")
        starts_new = (
            not cur_word
            or tok[0] in (" ", "\u2581")
            or (stripped and _is_cjk_char(stripped[0]))
        )
        if starts_new and cur_word:
            grouped.append((cur_word, cur_start, ts))
            cur_word = stripped
            cur_start = ts
            cur_last_ts = ts
        else:
            cur_word = (cur_word + stripped) if cur_word else stripped
            cur_last_ts = ts

    if cur_word:
        end_est = max(cur_last_ts, min(float(audio_duration_sec), cur_last_ts + 0.15))
        grouped.append((cur_word, cur_start, end_est))

    return tuple(
        ASRWordTiming(text=w, start_sec=s, end_sec=max(s, e))
        for w, s, e in grouped
        if w
    )


class BaseASREngine(ABC):
    """Lớp cơ sở trừu tượng cho mọi bộ nhận dạng giọng nói ASR trong hệ thống."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Tên định danh của Engine."""
        pass

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Kiểm tra xem mô hình/thư viện đã sẵn sàng hoạt động hay chưa."""
        pass

    @staticmethod
    def _prepare_audio(audio_data: np.ndarray, sample_rate: int) -> Tuple[np.ndarray, float]:
        """Chuyển mảng PCM sang float32 1D contiguous và tính thời lượng (giây)."""
        duration_sec = len(audio_data) / sample_rate
        samples = np.ascontiguousarray(audio_data, dtype=np.float32)
        if samples.ndim > 1:
            samples = samples[:, 0]
        return samples, duration_sec

    def _empty_result(self, language: str) -> ASRResult:
        return ASRResult(
            text="",
            language=language,
            duration_sec=0.0,
            latency_ms=0.0,
            engine_name=self.name,
        )

    @abstractmethod
    def transcribe(
        self,
        audio_data: np.ndarray,
        sample_rate: int = 16000,
        language: str = "vi",
        word_timestamps: bool = False,
    ) -> ASRResult:
        """
        Nhận vào mảng PCM float32 1D và trả về kết quả ASR chuẩn hoá.
        """
        pass
