"""
Module M4: Sherpa-ONNX Zipformer Engine
Chuyên sâu nhận diện tiếng Việt (Zipformer-30M int8 RNN-T), siêu nhẹ, kháng nhiễu,
triệt tiêu hoàn toàn lỗi lặp từ vô tận khi môi trường có tiếng ồn hoặc gõ phím.
"""

import time
import logging
from pathlib import Path
from typing import Union
import numpy as np

from src.m4_asr.base_engine import (
    BaseASREngine,
    ASRResult,
    build_word_timings_from_tokens,
)


class SherpaZipformerEngine(BaseASREngine):
    def __init__(self, model_dir: Union[str, Path], num_threads: int = 2, language: str = "vi"):
        self.model_dir = Path(model_dir)
        self.num_threads = num_threads
        self.language = (language or "vi").lower()
        self.recognizer = None
        self._is_ready = False
        self._init_engine()

    @property
    def name(self) -> str:
        if self.language == "en":
            return "Sherpa-Zipformer (English int8)"
        return "Sherpa-Zipformer (Tiếng Việt int8)"

    @property
    def is_available(self) -> bool:
        return self._is_ready and self.recognizer is not None

    def _find_onnx(self, prefix: str, prefer_int8: bool = True) -> Path:
        preferred = self.model_dir / f"{prefix}{'.int8' if prefer_int8 else ''}.onnx"
        if preferred.is_file():
            return preferred
        all_files = sorted(self.model_dir.glob(f"{prefix}*.onnx"))
        if prefer_int8:
            candidates = [p for p in all_files if ".int8." in p.name] or all_files
        else:
            candidates = [p for p in all_files if ".int8." not in p.name] or all_files
        return candidates[0] if candidates else preferred

    def _init_engine(self):
        try:
            import sherpa_onnx

            encoder = self._find_onnx("encoder", prefer_int8=True)
            decoder = self._find_onnx("decoder", prefer_int8=False)
            joiner = self._find_onnx("joiner", prefer_int8=True)
            tokens = self.model_dir / "tokens.txt"

            if not (encoder.is_file() and decoder.is_file() and joiner.is_file() and tokens.is_file()):
                logging.warning(f"[SherpaZipformer] Thiếu file mô hình tại {self.model_dir}")
                return

            self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=str(encoder),
                decoder=str(decoder),
                joiner=str(joiner),
                tokens=str(tokens),
                num_threads=self.num_threads,
                decoding_method="greedy_search",
                debug=False,
                provider="cpu",
            )
            self._is_ready = True
            logging.info(f"[SherpaZipformer] Khởi tạo thành công từ {self.model_dir}")
        except Exception as e:
            logging.error(f"[SherpaZipformer] Lỗi khởi tạo mô hình: {e}")
            self.recognizer = None
            self._is_ready = False

    def transcribe(
        self,
        audio_data: np.ndarray,
        sample_rate: int = 16000,
        language: str = "vi",
        word_timestamps: bool = False,
    ) -> ASRResult:
        start_time = time.perf_counter()
        if len(audio_data) == 0 or not self.is_available:
            return self._empty_result(self.language)

        samples, duration_sec = self._prepare_audio(audio_data, sample_rate)

        words = ()
        try:
            stream = self.recognizer.create_stream()
            stream.accept_waveform(sample_rate, samples)
            self.recognizer.decode_stream(stream)
            text = stream.result.text.strip()
            words = build_word_timings_from_tokens(
                getattr(stream.result, "tokens", None),
                getattr(stream.result, "timestamps", None),
                duration_sec,
            )
        except Exception as e:
            logging.error(f"[SherpaZipformer] Lỗi khi giải mã âm thanh: {e}")
            text = ""

        latency_ms = (time.perf_counter() - start_time) * 1000

        return ASRResult(
            text=text,
            language=self.language,
            duration_sec=duration_sec,
            latency_ms=latency_ms,
            engine_name=self.name,
            words=words,
        )
