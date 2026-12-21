"""
Module M9: Gemini Summarizer & ConversationSummaryManager.
- Tóm tắt nội dung chính từ các câu thoại người nói theo chu kỳ 30-45 giây.
- Tự động ngắt / bỏ qua lượt gọi API khi không có câu thoại mới trong khoảng thời gian hiện tại.
"""

import time
import logging
import threading
from typing import Callable, Dict, List, Optional, Tuple

import requests

from src.core.config import DefaultEndpoints
from src.core.secret_manager import SecretManager

logger = logging.getLogger("GeminiSummary")

_LANG_NAME_MAP: Dict[str, str] = {
    "vi": "Tiếng Việt",
    "en": "English",
    "ja": "Japanese",
    "zh": "Chinese",
    "ko": "Korean",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "ru": "Russian",
}


class GeminiSummarizer:
    """Client gọi Gemini REST API để tóm tắt nội dung hội thoại."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gemini-flash-lite-latest",
        timeout: float = 15.0,
    ):
        self._explicit_key = (api_key or "").strip()
        self.model = (model or "gemini-flash-lite-latest").strip()
        self.timeout = float(timeout)
        self._session: Optional[requests.Session] = None

    def _post(self, url: str, **kwargs):
        """Tái sử dụng HTTP keep-alive session khi chạy thật, giữ tương thích mock `requests.post`."""
        if getattr(requests.post, "__module__", "") != "requests.api":
            return requests.post(url, **kwargs)
        if self._session is None:
            self._session = requests.Session()
        return self._session.post(url, **kwargs)

    def get_api_key(self) -> str:
        """Lấy Gemini API Key từ tham số truyền vào hoặc OS Keyring."""
        if self._explicit_key:
            return self._explicit_key
        return (SecretManager.get_secret("gemini_api_key") or "").strip()

    def set_api_key(self, api_key: str) -> None:
        self._explicit_key = (api_key or "").strip()

    def _endpoint(self, model_name: Optional[str] = None) -> str:
        base = DefaultEndpoints.GEMINI_API_BASE.rstrip("/")
        target_model = (model_name or self.model or "gemini-flash-lite-latest").strip()
        return f"{base}/models/{target_model}:generateContent"

    def _call_generate_content(self, prompt: str, temperature: float = 0.2, max_tokens: int = 512) -> str:
        api_key = self.get_api_key()
        if not api_key:
            raise ValueError("Chưa cấu hình Gemini API Key.")

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        def _send(model_name: Optional[str] = None):
            return self._post(
                self._endpoint(model_name),
                params={"key": api_key},
                json=payload,
                timeout=self.timeout,
            )

        resp = _send()

        # Nếu model cũ bị Google gỡ/404, tự động fallback sang gemini-flash-lite-latest
        if resp.status_code == 404 and self.model != "gemini-flash-lite-latest":
            logger.warning(f"[GeminiSummary] Model {self.model} trả về 404, chuyển sang gemini-flash-lite-latest.")
            self.model = "gemini-flash-lite-latest"
            resp = _send(self.model)

        if resp.status_code == 400:
            raise RuntimeError(f"Yêu cầu không hợp lệ (HTTP 400): {resp.text[:200]}")
        if resp.status_code in (401, 403):
            raise PermissionError("Gemini API Key không hợp lệ hoặc không có quyền truy cập.")
        if resp.status_code == 429:
            raise RuntimeError("Đã vượt giới hạn tần suất (HTTP 429) của Gemini API.")
        if resp.status_code >= 400:
            raise RuntimeError(f"Lỗi Gemini API (HTTP {resp.status_code}): {resp.text[:200]}")

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini API không trả về nội dung tóm tắt.")

        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        if not text:
            raise RuntimeError("Gemini API trả về nội dung rỗng.")
        return text

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra kết nối và tính hợp lệ của Gemini API Key."""
        if not self.get_api_key():
            return False, "Chưa nhập Gemini API Key."
        try:
            reply = self._call_generate_content("Reply with exactly: OK", temperature=0.0, max_tokens=16)
            return True, f"Kết nối Gemini ({self.model}) thành công: {reply[:40]}"
        except Exception as exc:
            return False, str(exc)

    def summarize(
        self,
        utterances: List[Tuple[str, str, str]],
        target_lang: str = "vi",
        previous_summary: str = "",
    ) -> str:
        """
        Tóm tắt các ý chính từ danh sách câu thoại [(timestamp, src_text, tgt_text), ...].
        Nếu có previous_summary, Gemini sẽ cập nhật cộng dồn để tránh lặp ý.
        """
        if not utterances:
            return previous_summary

        lang_label = _LANG_NAME_MAP.get(target_lang, target_lang or "Tiếng Việt")
        lines: List[str] = []
        for ts, src_text, tgt_text in utterances:
            clean_src = (src_text or "").strip()
            clean_tgt = (tgt_text or "").strip()
            if clean_tgt and clean_tgt != clean_src:
                lines.append(f"[{ts}] Người nói: {clean_src} (Dịch: {clean_tgt})")
            elif clean_src:
                lines.append(f"[{ts}] Người nói: {clean_src}")

        if not lines:
            return previous_summary

        dialogue_block = "\n".join(lines)
        prev_block = previous_summary.strip()

        if prev_block:
            task_line = f"Hãy cập nhật bản tóm tắt các ý chính từ người nói bằng ngôn ngữ: {lang_label}."
            extra_rule = "- Gộp các ý trùng lặp, giữ thông tin quan trọng từ bản tóm tắt trước và bổ sung nội dung mới.\n"
            body = f"Bản tóm tắt trước đó:\n{prev_block}\n\nCác câu thoại mới:\n{dialogue_block}"
        else:
            task_line = f"Hãy tóm tắt các nội dung chính từ người nói bằng ngôn ngữ: {lang_label}."
            extra_rule = ""
            body = f"Đoạn hội thoại:\n{dialogue_block}"

        prompt = (
            f"Bạn là trợ lý tóm tắt hội thoại theo thời gian thực.\n"
            f"{task_line}\n"
            f"Yêu cầu:\n"
            f"- Trình bày ngắn gọn, súc tích bằng các gạch đầu dòng (- ).\n"
            f"{extra_rule}"
            f"- Chỉ dựa trên lời thoại được cung cấp, không suy diễn thêm.\n\n"
            f"{body}"
        )

        return self._call_generate_content(prompt, temperature=0.2, max_tokens=512)


class ConversationSummaryManager:
    """
    Quản lý bộ đệm câu thoại và điều phối tóm tắt định kỳ mỗi 30-45s.
    Tự động ngắt lượt gọi API khi không có câu thoại mới trong cửa sổ hiện tại.
    """

    def __init__(
        self,
        summarizer: Optional[GeminiSummarizer] = None,
        interval_sec: int = 35,
        enabled: bool = True,
        target_lang: str = "vi",
    ):
        self.summarizer = summarizer or GeminiSummarizer()
        self.interval_sec = self.clamp_interval(interval_sec)
        self.enabled = bool(enabled)
        self.target_lang = target_lang or "vi"

        self._lock = threading.RLock()
        self._pending_utterances: List[Tuple[str, str, str]] = []
        self._current_summary: str = ""
        self._is_summarizing: bool = False
        self._total_utterances_summarized: int = 0

        self.on_summary_ready: Optional[Callable[[str, Dict], None]] = None
        self.on_summary_status: Optional[Callable[[str, str], None]] = None

    @staticmethod
    def clamp_interval(seconds: int) -> int:
        try:
            val = int(seconds)
        except (TypeError, ValueError):
            val = 35
        return max(30, min(45, val))

    def set_interval(self, seconds: int) -> int:
        self.interval_sec = self.clamp_interval(seconds)
        return self.interval_sec

    def set_target_lang(self, lang: str) -> None:
        if lang:
            self.target_lang = lang

    def set_api_key(self, api_key: str) -> None:
        self.summarizer.set_api_key(api_key)

    def has_pending_utterances(self) -> bool:
        with self._lock:
            return len(self._pending_utterances) > 0

    def get_current_summary(self) -> str:
        with self._lock:
            return self._current_summary

    def add_utterance(self, src_text: str, tgt_text: str = "") -> bool:
        """Thêm câu thoại đã nhận diện vào bộ đệm chờ tóm tắt."""
        clean_src = (src_text or "").strip()
        clean_tgt = (tgt_text or "").strip()
        if not clean_src or clean_src.startswith("[Lỗi"):
            return False
        if clean_tgt.startswith("[Lỗi"):
            clean_tgt = ""

        ts = time.strftime("%H:%M:%S")
        with self._lock:
            self._pending_utterances.append((ts, clean_src, clean_tgt))
        return True

    def reset(self) -> None:
        """Xóa bộ đệm và bản tóm tắt hiện tại (khi làm mới phiên hội thoại)."""
        with self._lock:
            self._pending_utterances.clear()
            self._current_summary = ""
            self._total_utterances_summarized = 0
        self._emit_status("Chờ câu thoại...", "idle")

    def _emit_status(self, text: str, state_type: str) -> None:
        if self.on_summary_status:
            try:
                self.on_summary_status(text, state_type)
            except Exception as exc:
                logger.debug(f"[Summary] Lỗi callback trạng thái: {exc}")

    def tick(self, force: bool = False, async_mode: bool = True) -> bool:
        """
        Thực thi một chu kỳ kiểm tra & tóm tắt.
        - Trả về False và ngắt lượt tóm tắt nếu không có câu thoại mới.
        - Trả về True nếu đã kích hoạt tác vụ gọi Gemini API.
        """
        if not force and not self.enabled:
            return False

        with self._lock:
            if self._is_summarizing:
                return False
            if not self._pending_utterances:
                self._emit_status("Tạm ngắt (không có câu thoại mới)", "skipped")
                return False
            if not self.summarizer.get_api_key():
                self._emit_status("Chưa có Gemini API Key", "error")
                return False

            batch = list(self._pending_utterances)
            self._pending_utterances.clear()
            prev_summary = self._current_summary
            target_lang = self.target_lang
            self._is_summarizing = True

        self._emit_status(f"Đang tóm tắt {len(batch)} câu thoại...", "running")

        if async_mode:
            t = threading.Thread(
                target=self._run_summary_worker,
                args=(batch, prev_summary, target_lang),
                daemon=True,
                name="GeminiSummaryWorker",
            )
            t.start()
        else:
            self._run_summary_worker(batch, prev_summary, target_lang)
        return True

    def _run_summary_worker(
        self,
        batch: List[Tuple[str, str, str]],
        prev_summary: str,
        target_lang: str,
    ) -> None:
        try:
            summary = self.summarizer.summarize(
                utterances=batch,
                target_lang=target_lang,
                previous_summary=prev_summary,
            )
            updated_at = time.strftime("%H:%M:%S")
            with self._lock:
                self._current_summary = summary
                self._total_utterances_summarized += len(batch)
                total_count = self._total_utterances_summarized
                self._is_summarizing = False

            meta = {
                "updated_at": updated_at,
                "batch_count": len(batch),
                "total_count": total_count,
                "target_lang": target_lang,
            }
            if self.on_summary_ready:
                self.on_summary_ready(summary, meta)
            self._emit_status(f"Cập nhật lúc {updated_at}", "idle")
        except Exception as exc:
            logger.warning(f"[Summary] Tóm tắt Gemini thất bại: {exc}")
            with self._lock:
                # Khôi phục các câu thoại chưa tóm tắt được để thử lại ở chu kỳ sau
                self._pending_utterances = batch + self._pending_utterances
                self._is_summarizing = False
            self._emit_status(f"Lỗi Gemini: {exc}", "error")

