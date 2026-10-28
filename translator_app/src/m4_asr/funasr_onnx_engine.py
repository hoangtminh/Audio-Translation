"""
Module M4: FunASR-ONNX SenseVoice Engine
Mô hình SenseVoice-Small ONNX từ Alibaba DAMO Academy qua thư viện funasr-onnx.
"""

import re
import time
import logging
from pathlib import Path
from typing import Optional, Union
import numpy as np

from src.m4_asr.base_engine import BaseASREngine, ASRResult


class FunASRONNXEngine(BaseASREngine):
    TAG_REGEX = re.compile(r"<\|.*?\|>")

    def __init__(self, model_dir: Union[str, Path], quantize: bool = True):
        self.model_dir = Path(model_dir)
        self.quantize = quantize
        self.model = None
        self._is_ready = False
        self._init_engine()

    @property
    def name(self) -> str:
        return "FunASR-ONNX (SenseVoice)"

    @property
    def is_available(self) -> bool:
        return self._is_ready and self.model is not None

    def _init_engine(self):
        try:
            from funasr_onnx import SenseVoiceSmall

            if not self.model_dir.exists():
                logging.warning(f"[FunASR-ONNX] Không tìm thấy thư mục mô hình tại {self.model_dir}")
                return

            self.model = SenseVoiceSmall(
                str(self.model_dir),
                batch_size=1,
                quantize=self.quantize
            )
            self._is_ready = True
            logging.info(f"[FunASR-ONNX] Khởi tạo thành công từ {self.model_dir}")
        except Exception as e:
            logging.warning(f"[FunASR-ONNX] Chưa thể khởi tạo mô hình FunASR: {e}")
            self.model = None
            self._is_ready = False

    def transcribe(
        self,
        audio_data: np.ndarray,
        sample_rate: int = 16000,
        language: str = "auto"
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
        samples = np.ascontiguousarray(audio_data, dtype=np.float32)
        if samples.ndim > 1:
            samples = samples[:, 0]

        try:
            result = self.model(samples, fs=sample_rate)
            if result and len(result) > 0:
                item = result[0]
                raw_text = item.get("text", "") if isinstance(item, dict) else str(item)
            else:
                raw_text = ""
            cleaned_text = self.TAG_REGEX.sub("", raw_text).strip()
        except Exception as e:
            logging.error(f"[FunASR-ONNX] Lỗi khi nhận diện: {e}")
            cleaned_text = ""

        latency_ms = (time.perf_counter() - start_time) * 1000

        return ASRResult(
            text=cleaned_text,
            language=language,
            duration_sec=duration_sec,
            latency_ms=latency_ms,
            engine_name=self.name
        )
