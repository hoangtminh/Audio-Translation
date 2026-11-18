"""
Module M4: Sherpa-ONNX SenseVoice Engine
Mô hình đa ngôn ngữ (Zh, En, Ja, Ko, Yue) Non-Autoregressive cực nhanh trên CPU.
Tích hợp bộ lọc loại bỏ thẻ cảm xúc và sự kiện âm thanh (<|HAPPY|>, <|LAUGHTER|>, <|en|>...).
"""

import re
import time
import logging
from pathlib import Path
from typing import Optional, Union
import numpy as np

from src.m4_asr.base_engine import BaseASREngine, ASRResult


class SherpaSenseVoiceEngine(BaseASREngine):
    # Regex loại bỏ tất cả thẻ dạng <|TAG|> do SenseVoice sinh ra
    TAG_REGEX = re.compile(r"<\|.*?\|>")

    def __init__(
        self,
        model_dir: Union[str, Path],
        language: str = "auto",
        num_threads: int = 2
    ):
        self.model_dir = Path(model_dir)
        self.default_lang = language
        self.num_threads = num_threads
        self.recognizer = None
        self._is_ready = False
        self._init_engine()

    @property
    def name(self) -> str:
        return "Sherpa-SenseVoice (Đa ngôn ngữ int8)"

    @property
    def is_available(self) -> bool:
        return self._is_ready and self.recognizer is not None

    def _init_engine(self):
        try:
            import sherpa_onnx

            model_file = self.model_dir / "model.int8.onnx"
            if not model_file.is_file():
                candidates = list(self.model_dir.glob("model*.onnx"))
                if candidates:
                    model_file = candidates[0]

            tokens_file = self.model_dir / "tokens.txt"

            if not (model_file.is_file() and tokens_file.is_file()):
                logging.warning(f"[SherpaSenseVoice] Thiếu file mô hình tại {self.model_dir}")
                return

            self.recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(model_file),
                tokens=str(tokens_file),
                language=self.default_lang,
                use_itn=True,
                num_threads=self.num_threads,
                debug=False,
                provider="cpu",
            )
            self._is_ready = True
            logging.info(f"[SherpaSenseVoice] Khởi tạo thành công từ {self.model_dir}")
        except Exception as e:
            logging.error(f"[SherpaSenseVoice] Lỗi khởi tạo mô hình: {e}")
            self.recognizer = None
            self._is_ready = False

    def transcribe(
        self,
        audio_data: np.ndarray,
        sample_rate: int = 16000,
        language: Optional[str] = None
    ) -> ASRResult:
        start_time = time.perf_counter()
        target_lang = language or self.default_lang

        if len(audio_data) == 0 or not self.is_available:
            return ASRResult(
                text="",
                language=target_lang,
                duration_sec=0.0,
                latency_ms=0.0,
                engine_name=self.name
            )

        duration_sec = len(audio_data) / sample_rate

        samples = np.ascontiguousarray(audio_data, dtype=np.float32)
        if samples.ndim > 1:
            samples = samples[:, 0]

        try:
            stream = self.recognizer.create_stream()
            # Áp dụng chỉ định ngôn ngữ nếu có (en, zh, ja, ko, yue)
            if target_lang and target_lang.lower() not in ("auto", "vi"):
                try:
                    stream.set_option("language", target_lang.lower())
                except Exception:
                    pass

            stream.accept_waveform(sample_rate, samples)
            self.recognizer.decode_stream(stream)

            raw_text = stream.result.text
            # Loại bỏ các thẻ cảm xúc / nhãn âm thanh
            cleaned_text = self.TAG_REGEX.sub("", raw_text).strip()
        except Exception as e:
            logging.error(f"[SherpaSenseVoice] Lỗi khi giải mã âm thanh: {e}")
            cleaned_text = ""

        latency_ms = (time.perf_counter() - start_time) * 1000

        return ASRResult(
            text=cleaned_text,
            language=target_lang,
            duration_sec=duration_sec,
            latency_ms=latency_ms,
            engine_name=self.name
        )
