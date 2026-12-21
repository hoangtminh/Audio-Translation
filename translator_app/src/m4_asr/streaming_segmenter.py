"""
Module M4.5 / Streaming Segmentation Utilities
Tách câu hậu ASR (sau khi khôi phục dấu câu đa ngữ) và căn chỉnh điểm cắt audio
tương ứng để giữ lại phần từ & âm thanh dư làm câu tiếp theo (Semantic Carry-Over).
"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple
import numpy as np

from src.m4_asr.base_engine import ASRWordTiming
from src.m4_asr.text_postprocessor import _TERMINAL_MARKS

_CLAUSE_MARKS = set(",，;:—–،、；：")
_CLOSING_CHARS = set("\"'”’»)]}」』）】》〉")
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc",
    "inc", "ltd", "co", "no", "fig", "vol", "tp", "ts", "ths", "pgs",
    "gs", "bs", "ks", "th", "v.v", "vd",
}
_CJK_SPAN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")


def _norm_alnum(text: str) -> str:
    return "".join(ch.lower() for ch in (text or "") if ch.isalnum())


def _is_fullwidth_terminal(ch: str) -> bool:
    return ch in "。？！؟।۔።፧"


def _count_text_units(text: str) -> int:
    """Ước lượng số đơn vị từ/ký tự CJK có nghĩa trong một đoạn văn bản."""
    clean = (text or "").strip()
    if not clean:
        return 0
    cjk_chars = len(_CJK_SPAN_RE.findall(clean))
    non_cjk_words = len([w for w in _CJK_SPAN_RE.sub(" ", clean).split() if _norm_alnum(w)])
    return non_cjk_words + ((cjk_chars + 1) // 2)


def _find_terminal_boundaries(text: str) -> List[int]:
    """Tìm các vị trí index ngay sau dấu kết câu hợp lệ (bỏ qua số thập phân 3.14, viết tắt...)."""
    n = len(text)
    boundaries: List[int] = []
    i = 0
    while i < n:
        ch = text[i]
        if ch in _TERMINAL_MARKS:
            if ch == ".":
                # Bỏ qua số thập phân / version (3.14, 2.0)
                if 0 < i < n - 1 and text[i - 1].isdigit() and text[i + 1].isdigit():
                    i += 1
                    continue
                # Bỏ qua dấu chấm giữa chuỗi ellipsis (...) cho tới dấu cuối
                if i + 1 < n and text[i + 1] == ".":
                    i += 1
                    continue
                # Bỏ qua từ viết tắt phổ biến (Mr. Smith, v.v., Dr. Lee)
                word_start = i - 1
                while word_start >= 0 and (text[word_start].isalpha() or text[word_start] == "."):
                    word_start -= 1
                prev_tok = text[word_start + 1:i].lower().strip(".")
                if prev_tok in _ABBREVIATIONS and i + 1 < n:
                    i += 1
                    continue

            end_pos = i + 1
            while end_pos < n and text[end_pos] in _CLOSING_CHARS:
                end_pos += 1

            is_valid_boundary = (
                end_pos == n
                or text[end_pos].isspace()
                or _is_fullwidth_terminal(ch)
                or (i > 0 and bool(_CJK_SPAN_RE.match(text[i - 1])))
            )
            if is_valid_boundary:
                boundaries.append(end_pos)
                i = end_pos
                continue
        i += 1
    return boundaries


def split_completed_sentences(
    text: str,
    allow_terminal_at_end: bool = False,
    min_trailing_units: int = 1,
) -> Tuple[List[str], str]:
    """
    Tách chuỗi văn bản đã được hậu xử lý dấu câu thành `(completed_sentences, remainder)`.

    - Khi `allow_terminal_at_end=False` (chế độ đang nói streaming):
      Chỉ tách những câu đứng TRƯỚC phần từ còn lại đang nói dở (đảm bảo phần dư có ít nhất
      `min_trailing_units` từ/ký tự CJK), tránh chốt nhầm ở dấu chấm tạm ở cuối chuỗi nháp.
    - Khi `allow_terminal_at_end=True` (khi VAD chốt hết hơi / dừng):
      Tách toàn bộ các câu hoàn chỉnh (và giữ phần đuôi chưa chấm nếu có như câu cuối).
    """
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return [], ""

    boundaries = _find_terminal_boundaries(clean)
    if not boundaries:
        return ([clean], "") if allow_terminal_at_end else ([], clean)

    sentences: List[str] = []
    prev = 0
    for b in boundaries:
        seg = clean[prev:b].strip()
        tail = clean[b:].strip()
        if not allow_terminal_at_end:
            # Chỉ tách nếu phía sau ranh giới hiện tại vẫn còn từ đang nói tiếp
            if _count_text_units(tail) < min_trailing_units:
                break
        if seg:
            sentences.append(seg)
        prev = b

    remainder = clean[prev:].strip()
    if allow_terminal_at_end and remainder:
        sentences.append(remainder)
        remainder = ""
    return sentences, remainder


def split_on_clause_boundary(
    text: str,
    min_prefix_units: int = 3,
    min_trailing_units: int = 1,
) -> Tuple[List[str], str]:
    """
    Tách dự phòng theo ranh giới mệnh đề (dấu phẩy, chấm phẩy, hai chấm, gạch ngang)
    khi một câu đơn quá dài chạm ngưỡng an toàn mà chưa có dấu kết câu.
    """
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return [], ""

    n = len(clean)
    for idx in range(n - 1, -1, -1):
        ch = clean[idx]
        if ch not in _CLAUSE_MARKS:
            continue
        if ch == "," and 0 < idx < n - 1 and clean[idx - 1].isdigit() and clean[idx + 1].isdigit():
            continue
        end_pos = idx + 1
        prefix = clean[:end_pos].strip()
        remainder = clean[end_pos:].strip()
        if _count_text_units(prefix) >= min_prefix_units and _count_text_units(remainder) >= min_trailing_units:
            return [prefix], remainder
    return [], clean


class StreamingSentenceTracker:
    """
    Bộ theo dõi chống rung ranh giới khi đang streaming trực tiếp:
    - Nếu sau dấu kết câu đã có >= 2 đơn vị từ/CJK dư (ngữ cảnh rõ ràng): chốt ngay lập tức.
    - Nếu mới chỉ có 1 từ ngắn phía sau: chờ thêm 1 nhịp (~400ms) xác nhận dấu kết câu giữ nguyên
      mới chốt, tránh tách nhầm khi model dấu câu đổi dự đoán ở rìa câu.
    """

    def __init__(self, confident_trailing_units: int = 2, confirm_hops: int = 2):
        self.confident_trailing_units = max(1, int(confident_trailing_units))
        self.confirm_hops = max(1, int(confirm_hops))
        self._last_pending_key: Optional[str] = None
        self._pending_hits: int = 0

    def reset(self):
        self._last_pending_key = None
        self._pending_hits = 0

    def evaluate(
        self,
        punctuated_text: str,
        speech_duration_sec: float = 0.0,
        clause_fallback_after_sec: float = 13.5,
    ) -> Tuple[List[str], str]:
        clean = re.sub(r"\s+", " ", (punctuated_text or "")).strip()
        sentences, remainder = split_completed_sentences(
            clean,
            allow_terminal_at_end=False,
            min_trailing_units=1,
        )
        if sentences:
            rem_units = _count_text_units(remainder)
            if len(sentences) > 1 or rem_units >= self.confident_trailing_units:
                self.reset()
                return sentences, remainder

            key = _norm_alnum(sentences[0])
            if key == self._last_pending_key:
                self._pending_hits += 1
            else:
                self._last_pending_key = key
                self._pending_hits = 1

            if self._pending_hits >= self.confirm_hops:
                self.reset()
                return sentences, remainder
            return [], clean

        self.reset()
        if speech_duration_sec >= clause_fallback_after_sec:
            c_sents, c_rem = split_on_clause_boundary(clean, min_prefix_units=3, min_trailing_units=1)
            if c_sents:
                return c_sents, c_rem
        return [], clean


def _find_min_rms_sample(
    audio_pcm: np.ndarray,
    sample_rate: int,
    search_lo: int,
    search_hi: int,
    fallback_pos: int,
) -> int:
    """Tìm vị trí khe hở RMS cực tiểu trong [search_lo, search_hi]; trả fallback nếu tín hiệu phẳng."""
    total_samples = len(audio_pcm)
    fallback_pos = max(0, min(max(0, total_samples - 1), int(fallback_pos)))
    if total_samples <= 0 or sample_rate <= 0 or search_lo >= search_hi:
        return fallback_pos

    step = max(80, int(0.01 * sample_rate))
    frame_w = max(160, int(0.02 * sample_rate))
    half = frame_w // 2

    best_idx = 0
    min_rms = float("inf")
    max_rms = 0.0
    samples_scanned = []
    for pos in range(search_lo, search_hi + 1, step):
        sl = audio_pcm[max(0, pos - half):min(total_samples, pos + half)]
        if len(sl) == 0:
            continue
        rms = float(np.sqrt(np.mean(np.square(sl, dtype=np.float32))))
        samples_scanned.append((pos, rms))
        if rms < min_rms:
            min_rms = rms
            best_idx = len(samples_scanned) - 1
        if rms > max_rms:
            max_rms = rms

    if not samples_scanned or (max_rms - min_rms) <= 1e-6:
        return fallback_pos

    # Khi có khoảng lặng giữa hai câu/từ, chọn điểm giữa dải lặng quanh min_rms
    # để vừa giữ trọn âm đuôi từ trước, vừa không xén âm đầu của từ tiếp theo.
    quiet_thresh = max(min_rms * 1.5, min_rms + 1e-4)
    left = best_idx
    while left > 0 and samples_scanned[left - 1][1] <= quiet_thresh:
        left -= 1
    right = best_idx
    while right + 1 < len(samples_scanned) and samples_scanned[right + 1][1] <= quiet_thresh:
        right += 1
    mid_idx = (left + right) // 2
    return samples_scanned[mid_idx][0]


def _fallback_rms_valley_cut_sample(
    audio_pcm: np.ndarray,
    sample_rate: int,
    ratio: float,
    min_head_samples: int,
    max_cut_samples: int,
) -> int:
    total_samples = len(audio_pcm)
    approx = int(round(ratio * total_samples))
    approx = max(min_head_samples, min(max_cut_samples, approx))

    win_half = int(0.25 * sample_rate)
    search_lo = max(min_head_samples, approx - win_half)
    search_hi = min(max_cut_samples, approx + win_half)
    return _find_min_rms_sample(audio_pcm, sample_rate, search_lo, search_hi, approx)


def compute_audio_cut_sample(
    completed_text: str,
    full_text: str,
    words: Sequence[ASRWordTiming],
    audio_pcm: np.ndarray,
    sample_rate: int,
    min_tail_ms: int = 80,
) -> int:
    """
    Tính chỉ số sample cắt phần âm thanh của `completed_text` khỏi `audio_pcm`,
    giữ nguyên phần âm thanh của các từ còn lại không bị xén mất âm đầu.
    """
    total_samples = len(audio_pcm)
    if total_samples <= 0 or sample_rate <= 0:
        return 0

    min_head = min(total_samples - 1, max(1, int(0.06 * sample_rate)))
    min_tail = min(total_samples - 1, max(1, int((min_tail_ms / 1000.0) * sample_rate)))
    max_cut = max(min_head, total_samples - min_tail)
    if max_cut <= min_head:
        return min_head

    target_norm = _norm_alnum(completed_text)
    full_norm = _norm_alnum(full_text)
    if not target_norm:
        return min_head

    # Ưu tiên 1: Căn chỉnh qua timestamps mức từ/token + tinh chỉnh khe hở RMS để bù trễ phát token RNN-T
    if words:
        acc_len = 0
        matched_idx = -1
        for idx, wd in enumerate(words):
            w_norm = _norm_alnum(wd.text)
            if not w_norm:
                continue
            acc_len += len(w_norm)
            matched_idx = idx
            if acc_len >= len(target_norm):
                break

        if 0 <= matched_idx < len(words) - 1:
            t_prev_start = float(words[matched_idx].start_sec)
            t_end = float(words[matched_idx].end_sec)
            t_next = float(words[matched_idx + 1].start_sec)
            if t_next > t_end:
                nominal_sec = min(0.5 * (t_end + t_next), max(0.0, t_next - 0.03))
                win_lo_sec = max(t_prev_start + 0.06, t_end - 0.14)
            else:
                nominal_sec = max(0.0, t_next - 0.03)
                win_lo_sec = max(t_prev_start + 0.06, min(t_end, t_next) - 0.24)
            win_hi_sec = min(total_samples / float(sample_rate), t_next - 0.015)

            fallback_sample = max(min_head, min(max_cut, int(round(nominal_sec * sample_rate))))
            search_lo = max(min_head, int(round(win_lo_sec * sample_rate)))
            search_hi = min(max_cut, int(round(win_hi_sec * sample_rate)))
            return _find_min_rms_sample(audio_pcm, sample_rate, search_lo, search_hi, fallback_sample)

    # Ưu tiên 2: Fallback tỷ lệ ký tự + dò khe hở RMS cực tiểu ±250ms
    ratio = len(target_norm) / max(1, len(full_norm))
    ratio = max(0.05, min(0.95, ratio))
    return _fallback_rms_valley_cut_sample(audio_pcm, sample_rate, ratio, min_head, max_cut)

