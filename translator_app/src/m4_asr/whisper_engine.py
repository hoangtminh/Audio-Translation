"""
Module M4: Faster-Whisper ASR Engine Adapter
Wrapper for faster-whisper (CTranslate2) conforming to BaseASREngine.
"""

import os
import time
import logging
import warnings
from typing import Optional
import numpy as np

from src.core.paths import get_asr_model_dir, get_user_cache_dir
from src.m4_asr.base_engine import BaseASREngine, ASRResult, ASRWordTiming


class FasterWhisperEngine(BaseASREngine):
    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        download_root: Optional[str] = None,
        hf_token: Optional[str] = None
    ):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.download_root = download_root or str(get_user_cache_dir())
        if hf_token:
            self.hf_token = hf_token
        else:
            try:
                from src.core.secret_manager import SecretManager
                self.hf_token = SecretManager.get_secret("hf_token") or None
            except Exception:
                self.hf_token = None
        self.model = None
        self._is_ready = False
        self._init_engine()

    @property
    def name(self) -> str:
        return f"Faster-Whisper ({self.model_size} int8)"

    @property
    def is_available(self) -> bool:
        return self._is_ready and self.model is not None

    def _init_engine(self):
        try:
            if not self.hf_token:
                warnings.filterwarnings("ignore", message=".*unauthenticated requests to the HF Hub.*")
                logging.getLogger("huggingface_hub").setLevel(logging.ERROR)

            from faster_whisper import WhisperModel

            local_model_dir = get_asr_model_dir(self.model_size)
            if os.path.isdir(local_model_dir) and os.path.isfile(os.path.join(local_model_dir, "model.bin")):
                logging.info(f"[FasterWhisper] Nạp mô hình từ thư mục cục bộ: {local_model_dir}")
                self.model = WhisperModel(
                    local_model_dir,
                    device=self.device,
                    compute_type=self.compute_type,
                    local_files_only=True
                )
            else:
                logging.info(f"[FasterWhisper] Nạp mô hình {self.model_size} từ cache/hub: {self.download_root}")
                self.model = WhisperModel(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    download_root=self.download_root
                )
            self._is_ready = True
        except Exception as e:
            logging.error(f"[FasterWhisper] Lỗi khi nạp mô hình: {e}")
            self.model = None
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
            return self._empty_result(language)

        samples, duration_sec = self._prepare_audio(audio_data, sample_rate)

        words_list = []
        try:
            segments, _ = self.model.transcribe(
                samples,
                language=language,
                beam_size=1,
                vad_filter=True,
                word_timestamps=bool(word_timestamps),
            )
            seg_texts = []
            for seg in segments:
                s_txt = (seg.text or "").strip()
                if s_txt:
                    seg_texts.append(s_txt)
                if word_timestamps and getattr(seg, "words", None):
                    for wd in seg.words:
                        w_txt = str(getattr(wd, "word", "") or "").strip()
                        if w_txt:
                            words_list.append(
                                ASRWordTiming(
                                    text=w_txt,
                                    start_sec=max(0.0, float(getattr(wd, "start", 0.0))),
                                    end_sec=max(0.0, float(getattr(wd, "end", 0.0))),
                                )
                            )
            text = " ".join(seg_texts).strip()
        except Exception as e:
            logging.error(f"[FasterWhisper] Lỗi transcribe: {e}")
            text = ""

        latency_ms = (time.perf_counter() - start_time) * 1000

        return ASRResult(
            text=text,
            language=language,
            duration_sec=duration_sec,
            latency_ms=latency_ms,
            engine_name=self.name,
            words=tuple(words_list),
        )
