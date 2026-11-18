"""
Module M4: Sherpa-ONNX Zipformer Engine
Chuyên sâu nhận diện tiếng Việt (Zipformer-30M int8 RNN-T), siêu nhẹ, kháng nhiễu,
triệt tiêu hoàn toàn lỗi lặp từ vô tận khi môi trường có tiếng ồn hoặc gõ phím.
"""

import time
import logging
from pathlib import Path
from typing import Optional, Union
import numpy as np

from src.m4_asr.base_engine import BaseASREngine, ASRResult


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

    def _init_engine(self):
        try:
            import sherpa_onnx

            encoder = self.model_dir / "encoder.int8.onnx"
            if not encoder.is_file():
                candidates = sorted(self.model_dir.glob("encoder*.int8.onnx")) or sorted(self.model_dir.glob("encoder*.onnx"))
                if candidates:
                    encoder = candidates[0]

            decoder = self.model_dir / "decoder.onnx"
            if not decoder.is_file():
                all_dec = sorted(self.model_dir.glob("decoder*.onnx"))
                non_int8 = [p for p in all_dec if ".int8." not in p.name]
                candidates = non_int8 or all_dec
                if candidates:
                    decoder = candidates[0]

            joiner = self.model_dir / "joiner.int8.onnx"
            if not joiner.is_file():
                candidates = sorted(self.model_dir.glob("joiner*.int8.onnx")) or sorted(self.model_dir.glob("joiner*.onnx"))
                if candidates:
                    joiner = candidates[0]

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
        language: str = "vi"
    ) -> ASRResult:
        start_time = time.perf_counter()
        if len(audio_data) == 0 or not self.is_available:
            return ASRResult(
                text="",
                language=language,
                duration_sec=0.0,
                latency_ms=0.0,
                engine_name=self.name
            )

        duration_sec = len(audio_data) / sample_rate

        # Đảm bảo mảng float32 contiguous 1D
        samples = np.ascontiguousarray(audio_data, dtype=np.float32)
        if samples.ndim > 1:
            samples = samples[:, 0]

        try:
            stream = self.recognizer.create_stream()
            stream.accept_waveform(sample_rate, samples)
            self.recognizer.decode_stream(stream)
            text = stream.result.text.strip()
        except Exception as e:
            logging.error(f"[SherpaZipformer] Lỗi khi giải mã âm thanh: {e}")
            text = ""

        latency_ms = (time.perf_counter() - start_time) * 1000

        return ASRResult(
            text=text,
            language=self.language,
            duration_sec=duration_sec,
            latency_ms=latency_ms,
            engine_name=self.name
        )
