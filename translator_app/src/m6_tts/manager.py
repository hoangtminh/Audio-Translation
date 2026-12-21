"""
Module M6: Unified TTS Manager (Coordinator & Fallback Router)
AI Audio Translator (SOICT / HUST)
"""

import os
import logging
from pathlib import Path
from typing import Generator, Optional, List
import numpy as np

from .base import BaseTTSEngine, TTSAudioChunk, TTSConfig
from .piper_engine import PiperTTSEngine
from .sherpa_engine import SherpaTTSEngine
from .kokoro_engine import KokoroONNXEngine
from .edge_tts_engine import EdgeTTSEngine
from .google_tts_engine import GoogleCloudTTSEngine
from .elevenlabs_engine import ElevenLabsTTSEngine
from .voice_manager import VoiceManager

logger = logging.getLogger("UnifiedTTSManager")


class UnifiedTTSManager:
    """
    Bộ quản lý và điều phối các Engine TTS đa tầng cho ứng dụng Desktop:
    Ưu tiên 1 (Offline C++): Sherpa-ONNX OfflineTts
    Ưu tiên 1 (Offline CPU): Piper TTS (ONNX)
    Ưu tiên 2 (Offline Tự nhiên): Kokoro-82M (ONNX)
    Dự phòng (Online Fallback): Edge-TTS Neural (WebSocket)
    """

    FALLBACK_EDGE_VOICES = {
        "vi": "vi-VN-HoaiMyNeural", "en": "en-US-JennyNeural", "ja": "ja-JP-NanamiNeural",
        "zh": "zh-CN-XiaoxiaoNeural", "zt": "zh-TW-HsiaoChenNeural", "yue": "zh-HK-HiuMaanNeural",
        "ko": "ko-KR-SunHiNeural", "fr": "fr-FR-DeniseNeural", "de": "de-DE-KatjaNeural",
        "es": "es-ES-ElviraNeural", "ru": "ru-RU-SvetlanaNeural", "ar": "ar-SA-ZariyahNeural",
        "af": "af-ZA-AdriNeural", "am": "am-ET-MekdesNeural", "az": "az-AZ-BanuNeural",
        "bg": "bg-BG-KalinaNeural", "bn": "bn-BD-NabanitaNeural", "bs": "bs-BA-VesnaNeural",
        "ca": "ca-ES-JoanaNeural", "cs": "cs-CZ-VlastaNeural", "cy": "cy-GB-NiaNeural",
        "da": "da-DK-ChristelNeural", "el": "el-GR-AthinaNeural", "et": "et-EE-AnuNeural",
        "fa": "fa-IR-DilaraNeural", "fi": "fi-FI-NooraNeural", "ga": "ga-IE-OrlaNeural",
        "gl": "gl-ES-SabelaNeural", "gu": "gu-IN-DhwaniNeural", "he": "he-IL-HilaNeural",
        "hi": "hi-IN-SwaraNeural", "hr": "hr-HR-GabrijelaNeural", "hu": "hu-HU-NoemiNeural",
        "id": "id-ID-GadisNeural", "is": "is-IS-GudrunNeural", "it": "it-IT-ElsaNeural",
        "jv": "jv-ID-SitiNeural", "ka": "ka-GE-EkaNeural", "kk": "kk-KZ-AigulNeural",
        "km": "km-KH-SreymomNeural", "kn": "kn-IN-SapnaNeural", "lo": "lo-LA-KeomanyNeural",
        "lt": "lt-LT-OnaNeural", "lv": "lv-LV-EveritaNeural", "mk": "mk-MK-MarijaNeural",
        "ml": "ml-IN-SobhanaNeural", "mn": "mn-MN-YesuiNeural", "mr": "mr-IN-AarohiNeural",
        "ms": "ms-MY-YasminNeural", "mt": "mt-MT-GraceNeural", "my": "my-MM-NilarNeural",
        "nb": "nb-NO-PernilleNeural", "no": "nb-NO-PernilleNeural", "ne": "ne-NP-HemkalaNeural",
        "nl": "nl-NL-ColetteNeural", "pb": "pt-BR-FranciscaNeural", "pl": "pl-PL-ZofiaNeural",
        "ps": "ps-AF-LatifaNeural", "pt": "pt-PT-RaquelNeural", "ro": "ro-RO-AlinaNeural",
        "si": "si-LK-ThiliniNeural", "sk": "sk-SK-ViktoriaNeural", "sl": "sl-SI-PetraNeural",
        "so": "so-SO-UbaxNeural", "sq": "sq-AL-AnilaNeural", "sr": "sr-RS-SophieNeural",
        "su": "su-ID-TutiNeural", "sv": "sv-SE-SofieNeural", "sw": "sw-KE-ZuriNeural",
        "ta": "ta-IN-PallaviNeural", "te": "te-IN-ShrutiNeural", "th": "th-TH-PremwadeeNeural",
        "tl": "fil-PH-BlessicaNeural", "tr": "tr-TR-EmelNeural", "uk": "uk-UA-PolinaNeural",
        "ur": "ur-PK-UzmaNeural", "uz": "uz-UZ-MadinaNeural", "zu": "zu-ZA-ThandoNeural",
    }

    def __init__(self, models_dir: Optional[str] = None, catalog_path: Optional[str] = None):
        extra_dirs: List[str] = []
        if models_dir is None or catalog_path is None:
            try:
                from ..core.paths import get_tts_models_dir, get_tts_catalog_path, get_tts_models_dirs
                self.models_dir = str(models_dir or get_tts_models_dir())
                self.catalog_path = str(catalog_path or get_tts_catalog_path())
                extra_dirs = [str(d) for d in get_tts_models_dirs()]
            except Exception:
                try:
                    from src.core.paths import get_tts_models_dir, get_tts_catalog_path, get_tts_models_dirs
                    self.models_dir = str(models_dir or get_tts_models_dir())
                    self.catalog_path = str(catalog_path or get_tts_catalog_path())
                    extra_dirs = [str(d) for d in get_tts_models_dirs()]
                except Exception:
                    base_d = Path(__file__).resolve().parent.parent.parent
                    self.models_dir = str(models_dir or (base_d / "assets" / "models" / "tts"))
                    self.catalog_path = str(catalog_path or (base_d / "assets" / "tts_catalog.json"))
        else:
            self.models_dir = str(models_dir)
            self.catalog_path = str(catalog_path)

        self._extra_dirs = extra_dirs
        self.voice_mgr = VoiceManager(self.catalog_path, self.models_dir, extra_dirs=extra_dirs)

        # Khởi tạo các engine
        self.piper_engine = PiperTTSEngine(self.models_dir, extra_dirs=extra_dirs)
        self.sherpa_engine = SherpaTTSEngine(self.models_dir, extra_dirs=extra_dirs)
        self.kokoro_engine = KokoroONNXEngine(
            model_path=os.path.join(self.models_dir, "kokoro-v1.0.onnx"),
            voices_dir=self.models_dir,
            extra_dirs=extra_dirs,
        )
        self.edge_engine = EdgeTTSEngine()
        self.google_engine = GoogleCloudTTSEngine()
        self.elevenlabs_engine = ElevenLabsTTSEngine()
        self.active_engine_name = "Auto"
        self.last_error: Optional[str] = None

    def reload_models(self):
        """Nạp lại danh mục giọng và xóa cache engine offline sau khi cài/gỡ model."""
        try:
            from src.core.paths import get_tts_models_dirs
            self._extra_dirs = [str(d) for d in get_tts_models_dirs()]
        except Exception:
            pass
        self.voice_mgr = VoiceManager(self.catalog_path, self.models_dir, extra_dirs=self._extra_dirs)
        self.piper_engine.reload()
        self.sherpa_engine.reload()
        self.kokoro_engine.reload()

    def _make_edge_fallback_config(self, config: TTSConfig) -> TTSConfig:
        short_lang = (config.language or "en").lower().split("-")[0]
        return TTSConfig(
            voice_id=self.FALLBACK_EDGE_VOICES.get(short_lang, "en-US-JennyNeural"),
            language=config.language,
            engine="edge_tts",
            speed=config.speed,
            pitch=config.pitch,
            volume=config.volume,
        )

    def _is_google_voice(self, v_lower: str) -> bool:
        return any(ind in v_lower for ind in GoogleCloudTTSEngine.GOOGLE_VOICE_INDICATORS)

    def _is_elevenlabs_voice(self, v_id: str, v_lower: str) -> bool:
        return "eleven" in v_lower or v_id in self.elevenlabs_engine.VOICE_ID_MAP

    def _resolve_engine(self, config: TTSConfig) -> tuple[BaseTTSEngine, TTSConfig]:
        """Quyết định engine thực thi dựa trên tính sẵn sàng của mô hình cục bộ hoặc yêu cầu chỉ định."""
        v_id = (config.voice_id or "").strip()
        v_lower = v_id.lower()

        # 1. Tra cứu engine của giọng từ catalog hoặc quy luật đặt tên
        voice_info = self.voice_mgr.get_voice_info(v_id)
        detected_engine = voice_info.get("engine") if voice_info else None

        if not detected_engine:
            if self._is_elevenlabs_voice(v_id, v_lower):
                detected_engine = "elevenlabs"
            elif self._is_google_voice(v_lower):
                detected_engine = "google_tts"
            elif any(tok in v_lower for tok in ("vais", "csa", "lessac", "25hours")):
                detected_engine = "piper"
            elif "kokoro" in v_lower or v_lower.startswith(("af_", "am_", "bf_", "bm_", "jf_", "jm_", "zf_", "zm_", "ff_", "ef_", "em_")):
                detected_engine = "kokoro"
            elif "neural" in v_lower or ("-" in v_id and len(v_id) > 6):
                detected_engine = "edge_tts"

        req_engine = getattr(config, "engine", "auto") or "auto"
        target_engine_key = detected_engine if req_engine == "auto" else req_engine

        # Nếu req_engine được chỉ định nhưng không tương thích với voice_id thì ưu tiên detected_engine
        if detected_engine and req_engine not in ("auto", detected_engine):
            if (
                (req_engine == "piper" and not self.piper_engine.is_voice_available(v_id))
                or (req_engine in ("google_tts", "google") and not self._is_google_voice(v_lower))
                or (req_engine in ("elevenlabs", "eleven_labs") and not self._is_elevenlabs_voice(v_id, v_lower))
                or (req_engine == "kokoro" and not self.kokoro_engine.is_voice_available(v_id))
            ):
                target_engine_key = detected_engine

        # 2. Phân giải và kiểm tra tính sẵn sàng của engine đích
        dispatch_table = (
            (("elevenlabs", "eleven_labs"), "elevenlabs", self.elevenlabs_engine, "ElevenLabs", "Chưa có ElevenLabs API Key"),
            (("google_tts", "google"), "google_tts", self.google_engine, "Google Cloud TTS", "Chưa có file xác thực Google Service Account"),
            (("sherpa",), "sherpa", self.sherpa_engine, "Sherpa-ONNX", "Chưa có tệp model Sherpa"),
            (("piper",), "piper", self.piper_engine, "Piper TTS", "Chưa có tệp model Piper"),
            (("kokoro",), "kokoro", self.kokoro_engine, "Kokoro-82M", "Chưa có tệp model Kokoro"),
        )
        for aliases, det_key, engine, display_name, missing_msg in dispatch_table:
            if target_engine_key in aliases or detected_engine == det_key:
                if engine.is_voice_available(v_id):
                    self.active_engine_name = display_name
                    return engine, config
                logger.warning(f"[M6 TTS] {missing_msg} cho '{v_id}'. Tự động fallback sang Edge-TTS.")

        # 3. Edge-TTS (Cloud Neural)
        if detected_engine == "edge_tts" or "Neural" in v_id or ("-" in v_id and len(v_id) > 6):
            self.active_engine_name = "Edge-TTS"
            return self.edge_engine, config

        # 4. Fallback cuối cùng sang Edge-TTS chuẩn theo ngôn ngữ đích
        self.active_engine_name = "Edge-TTS Fallback"
        return self.edge_engine, self._make_edge_fallback_config(config)

    def synthesize_stream(
        self, text: str, config: TTSConfig
    ) -> Generator[TTSAudioChunk, None, None]:
        engine, actual_cfg = self._resolve_engine(config)
        try:
            yield from engine.synthesize_stream(text, actual_cfg)
        except Exception as e:
            logger.error(f"[M6 TTS] Lỗi engine {type(engine).__name__}: {e}. Fallback sang Edge-TTS...")
            if engine != self.edge_engine:
                self.active_engine_name = "Edge-TTS Fallback"
                yield from self.edge_engine.synthesize_stream(text, self._make_edge_fallback_config(config))
            else:
                raise e

    def synthesize(self, text: str, config: TTSConfig) -> tuple[np.ndarray, int]:
        self.last_error = None
        engine, actual_cfg = self._resolve_engine(config)
        try:
            pcm, sr = engine.synthesize(text, actual_cfg)
            if len(pcm) == 0:
                self.last_error = f"{self.active_engine_name} trả về âm thanh rỗng"
            return pcm, sr
        except Exception as e:
            self.last_error = str(e)
            logger.error(f"[M6 TTS] Lỗi engine {type(engine).__name__}: {e}. Fallback sang Edge-TTS...")
            if engine != self.edge_engine:
                self.active_engine_name = "Edge-TTS Fallback"
                try:
                    pcm_fb, sr_fb = self.edge_engine.synthesize(text, self._make_edge_fallback_config(config))
                    if len(pcm_fb) > 0:
                        self.last_error = None
                    else:
                        self.last_error = f"{str(e)} (Edge-TTS fallback trả về rỗng)"
                    return pcm_fb, sr_fb
                except Exception as e_fb:
                    self.last_error = f"{str(e)} | Edge-TTS fallback: {e_fb}"
                    return np.array([], dtype=np.float32), 24000
            return np.array([], dtype=np.float32), 24000

