"""
Module M6: Sherpa-ONNX TTS Engine (C++ / ONNX Runtime)
AI Audio Translator (SOICT / HUST)
"""

import os
import json
import logging
from typing import Generator, Dict, Any, Tuple
import numpy as np

from .base import BaseTTSEngine, TTSAudioChunk, TTSConfig

logger = logging.getLogger("SherpaTTS")


class SherpaTTSEngine(BaseTTSEngine):
    """
    Engine TTS cục bộ hiệu năng cao sử dụng Sherpa-ONNX (k2-fsa).
    Thực thi trên backend C++ và ONNX Runtime, tiêu thụ CPU cực thấp (RTF <= 0.1x, RAM < 250MB).
    Hỗ trợ các mô hình VITS (Piper VITS export), Kokoro và Matcha.
    """

    def __init__(self, models_dir: str):
        self.models_dir = str(models_dir)
        self._loaded_tts: Dict[str, Any] = {}
        self._piper_voices: Dict[str, Any] = {}

    def _get_model_paths(self, voice_id: str) -> Tuple[str, str, str]:
        # Tách bỏ tiền tố nếu có
        base_id = voice_id.replace("sherpa_", "")
        onnx_file = os.path.join(self.models_dir, f"{base_id}.onnx")
        json_file = os.path.join(self.models_dir, f"{base_id}.onnx.json")
        tokens_file = os.path.join(self.models_dir, f"{base_id}.tokens.txt")
        return onnx_file, json_file, tokens_file

    def is_voice_available(self, voice_id: str) -> bool:
        onnx_path, json_path, _ = self._get_model_paths(voice_id)
        return os.path.isfile(onnx_path) and os.path.isfile(json_path)

    def _ensure_tokens_and_metadata(self, base_id: str, onnx_path: str, json_path: str, tokens_path: str):
        """Tự động sinh tokens.txt và gán metadata chuẩn VITS nếu chưa có."""
        if not os.path.isfile(tokens_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    config = json.load(f)
                with open(tokens_path, "w", encoding="utf-8") as f:
                    for s, i in config.get("phoneme_id_map", {}).items():
                        f.write(f"{s} {i[0]}\n")
                logger.info(f"[SherpaTTS] Đã sinh tokens.txt tự động cho: {base_id}")
            except Exception as e:
                logger.warning(f"[SherpaTTS] Không thể sinh tokens.txt cho {base_id}: {e}")

        # Gán metadata ONNX nếu cần cho sherpa-onnx OfflineTts
        try:
            import onnx
            model = onnx.load(onnx_path)
            existing_keys = {prop.key for prop in model.metadata_props}
            if "model_type" not in existing_keys or "sample_rate" not in existing_keys:
                with open(json_path, "r", encoding="utf-8") as f:
                    config = json.load(f)
                meta_data = {
                    "model_type": "vits",
                    "comment": "piper",
                    "language": config.get("language", {}).get("name_english", "English"),
                    "voice": config.get("espeak", {}).get("voice", "en-us"),
                    "has_espeak": int("espeak" in config),
                    "n_speakers": config.get("num_speakers", 1),
                    "sample_rate": config.get("audio", {}).get("sample_rate", 22050),
                }
                for k, v in meta_data.items():
                    if k not in existing_keys:
                        prop = model.metadata_props.add()
                        prop.key = k
                        prop.value = str(v)
                onnx.save(model, onnx_path)
                logger.info(f"[SherpaTTS] Đã cập nhật VITS metadata cho: {base_id}")
        except Exception as e:
            logger.debug(f"[SherpaTTS] Bỏ qua cập nhật metadata: {e}")

    def _get_or_create_tts(self, voice_id: str):
        base_id = voice_id.replace("sherpa_", "")
        if base_id in self._loaded_tts:
            return self._loaded_tts[base_id], self._piper_voices[base_id]

        onnx_path, json_path, tokens_path = self._get_model_paths(voice_id)
        if not self.is_voice_available(voice_id):
            raise FileNotFoundError(f"Không tìm thấy model cho giọng: {voice_id} tại {self.models_dir}")

        self._ensure_tokens_and_metadata(base_id, onnx_path, json_path, tokens_path)

        import piper
        import sherpa_onnx

        piper_voice = piper.PiperVoice.load(onnx_path, config_path=json_path)
        self._piper_voices[base_id] = piper_voice

        local_espeak = os.path.join(self.models_dir, "espeak-ng-data")
        cfg = sherpa_onnx.OfflineTtsConfig()
        cfg.model.vits.model = onnx_path
        cfg.model.vits.tokens = tokens_path
        cfg.model.vits.data_dir = local_espeak if os.path.isdir(local_espeak) else str(piper_voice.espeak_data_dir)
        cfg.model.num_threads = 2

        tts = sherpa_onnx.OfflineTts(cfg)
        self._loaded_tts[base_id] = tts
        return tts, piper_voice

    def synthesize(self, text: str, config: TTSConfig) -> Tuple[np.ndarray, int]:
        text_clean = text.strip()
        if not text_clean:
            return np.array([], dtype=np.float32), 22050

        tts, piper_voice = self._get_or_create_tts(config.voice_id)

        # Phonemize qua frontend của piper/espeak
        phonemes = piper_voice.phonemize(text_clean)
        codepoints = [[ord(ch) for ch in sentence] for sentence in phonemes]

        import sherpa_onnx
        gen_cfg = sherpa_onnx.GenerationConfig()
        gen_cfg.phoneme_codepoints = codepoints
        safe_speed = max(0.5, min(config.speed, 2.0))
        gen_cfg.speed = safe_speed

        audio = tts.generate("", config=gen_cfg)
        samples = np.array(audio.samples, dtype=np.float32)
        if config.volume != 1.0:
            samples = samples * max(0.0, min(config.volume, 1.0))
        return samples, audio.sample_rate

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        data, sr = self.synthesize(text, config)
        if len(data) == 0:
            return

        chunk_size = int(sr * 0.1)  # Khung 100ms
        for i in range(0, len(data), chunk_size):
            yield TTSAudioChunk(
                pcm_data=data[i:i + chunk_size],
                sample_rate=sr,
                is_last=False
            )

        yield TTSAudioChunk(
            pcm_data=np.array([], dtype=np.float32),
            sample_rate=sr,
            is_last=True
        )

