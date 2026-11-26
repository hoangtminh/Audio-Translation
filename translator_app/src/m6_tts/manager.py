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
        kokoro_model = os.path.join(self.models_dir, "kokoro-v1.0.onnx")
        if not os.path.isfile(kokoro_model):
            for d in [self.models_dir] + extra_dirs:
                cand = os.path.join(d, "kokoro-v1.0.onnx")
                if os.path.isfile(cand):
                    kokoro_model = cand
                    break
            else:
                kokoro_model = os.path.join(self.models_dir, "kokoro-v0_19.onnx")
        self.kokoro_engine = KokoroONNXEngine(
            model_path=kokoro_model,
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

    def _resolve_engine(self, config: TTSConfig) -> tuple[BaseTTSEngine, TTSConfig]:
        """Quyết định engine thực thi dựa trên tính sẵn sàng của mô hình cục bộ hoặc yêu cầu chỉ định."""
        v_id = (config.voice_id or "").strip()
        v_lower = v_id.lower()

        # 1. Tra cứu engine của giọng từ catalog hoặc quy luật đặt tên
        voice_info = self.voice_mgr.get_voice_info(v_id)
        detected_engine = voice_info.get("engine") if voice_info else None

        if not detected_engine:
            if "eleven" in v_lower or v_id in self.elevenlabs_engine.VOICE_ID_MAP:
                detected_engine = "elevenlabs"
            elif any(ind.lower() in v_lower for ind in ["neural2", "wavenet", "chirp", "studio", "polyglot"]):
                detected_engine = "google_tts"
            elif "vais" in v_lower or "csa" in v_lower or "lessac" in v_lower or "25hours" in v_lower:
                detected_engine = "piper"
            elif "kokoro" in v_lower or v_lower.startswith(("af_", "am_", "bf_", "bm_", "jf_", "jm_", "zf_", "zm_", "ff_", "ef_", "em_")):
                detected_engine = "kokoro"
            elif "neural" in v_lower or ("-" in v_id and len(v_id) > 6):
                detected_engine = "edge_tts"

        req_engine = getattr(config, "engine", "auto") or "auto"

        # Quyết định engine mục tiêu:
        # Nếu req_engine là 'auto', sử dụng detected_engine của giọng được chọn
        target_engine_key = detected_engine if req_engine == "auto" else req_engine

        # Nếu req_engine được chỉ định nhưng không tương thích với voice_id (ví dụ req_engine='piper' nhưng voice là 'vi-VN-NamMinhNeural'),
        # thì ưu tiên detected_engine để tránh bị fallback về giọng mặc định sai.
        if detected_engine and req_engine not in ("auto", detected_engine):
            if req_engine == "piper" and not self.piper_engine.is_voice_available(v_id):
                target_engine_key = detected_engine
            elif req_engine in ("google_tts", "google") and not any(ind.lower() in v_lower for ind in ["neural2", "wavenet", "chirp", "studio", "polyglot"]):
                target_engine_key = detected_engine
            elif req_engine in ("elevenlabs", "eleven_labs") and not ("eleven" in v_lower or v_id in self.elevenlabs_engine.VOICE_ID_MAP):
                target_engine_key = detected_engine
            elif req_engine == "kokoro" and not self.kokoro_engine.is_voice_available(v_id):
                target_engine_key = detected_engine

        # Phân giải và kiểm tra tính sẵn sàng của engine đích
        # 1. ElevenLabs
        if target_engine_key in ("elevenlabs", "eleven_labs") or (detected_engine == "elevenlabs"):
            if self.elevenlabs_engine.is_voice_available(v_id):
                self.active_engine_name = "ElevenLabs"
                return self.elevenlabs_engine, config
            logger.warning(f"[M6 TTS] Chưa có ElevenLabs API Key cho '{v_id}'. Tự động fallback sang Edge-TTS.")

        # 2. Google Cloud TTS
        if target_engine_key in ("google_tts", "google") or (detected_engine == "google_tts"):
            if self.google_engine.is_voice_available(v_id):
                self.active_engine_name = "Google Cloud TTS"
                return self.google_engine, config
            logger.warning(f"[M6 TTS] Chưa có file xác thực Google Service Account cho '{v_id}'. Tự động fallback sang Edge-TTS.")

        # 3. Sherpa-ONNX
        if target_engine_key == "sherpa" or (detected_engine == "sherpa"):
            if self.sherpa_engine.is_voice_available(v_id):
                self.active_engine_name = "Sherpa-ONNX"
                return self.sherpa_engine, config
            logger.warning(f"[M6 TTS] Chưa có tệp model Sherpa cho '{v_id}'. Tự động fallback sang Edge-TTS.")

        # 4. Piper TTS
        if target_engine_key == "piper" or (detected_engine == "piper"):
            if self.piper_engine.is_voice_available(v_id):
                self.active_engine_name = "Piper TTS"
                return self.piper_engine, config
            logger.warning(f"[M6 TTS] Chưa có tệp model Piper cho '{v_id}'. Tự động fallback sang Edge-TTS.")

        # 5. Kokoro-82M
        if target_engine_key == "kokoro" or (detected_engine == "kokoro"):
            if self.kokoro_engine.is_voice_available(v_id):
                self.active_engine_name = "Kokoro-82M"
                return self.kokoro_engine, config
            logger.warning(f"[M6 TTS] Chưa có tệp model Kokoro cho '{v_id}'. Tự động fallback sang Edge-TTS.")

        # 6. Edge-TTS (Cloud Neural)
        if detected_engine == "edge_tts" or "Neural" in v_id or ("-" in v_id and len(v_id) > 6):
            self.active_engine_name = "Edge-TTS"
            return self.edge_engine, config

        # 7. Fallback cuối cùng sang Edge-TTS chuẩn theo ngôn ngữ đích
        fallback_voices = {
            "vi": "vi-VN-HoaiMyNeural",
            "en": "en-US-JennyNeural",
            "ja": "ja-JP-NanamiNeural",
            "zh": "zh-CN-XiaoxiaoNeural",
            "zt": "zh-TW-HsiaoChenNeural",
            "yue": "zh-HK-HiuMaanNeural",
            "ko": "ko-KR-SunHiNeural",
            "fr": "fr-FR-DeniseNeural",
            "de": "de-DE-KatjaNeural",
            "es": "es-ES-ElviraNeural",
            "ru": "ru-RU-SvetlanaNeural",
            "ar": "ar-SA-ZariyahNeural",
            "af": "af-ZA-AdriNeural",
            "am": "am-ET-MekdesNeural",
            "az": "az-AZ-BanuNeural",
            "bg": "bg-BG-KalinaNeural",
            "bn": "bn-BD-NabanitaNeural",
            "bs": "bs-BA-VesnaNeural",
            "ca": "ca-ES-JoanaNeural",
            "cs": "cs-CZ-VlastaNeural",
            "cy": "cy-GB-NiaNeural",
            "da": "da-DK-ChristelNeural",
            "el": "el-GR-AthinaNeural",
            "et": "et-EE-AnuNeural",
            "fa": "fa-IR-DilaraNeural",
            "fi": "fi-FI-NooraNeural",
            "ga": "ga-IE-OrlaNeural",
            "gl": "gl-ES-SabelaNeural",
            "gu": "gu-IN-DhwaniNeural",
            "he": "he-IL-HilaNeural",
            "hi": "hi-IN-SwaraNeural",
            "hr": "hr-HR-GabrijelaNeural",
            "hu": "hu-HU-NoemiNeural",
            "id": "id-ID-GadisNeural",
            "is": "is-IS-GudrunNeural",
            "it": "it-IT-ElsaNeural",
            "jv": "jv-ID-SitiNeural",
            "ka": "ka-GE-EkaNeural",
            "kk": "kk-KZ-AigulNeural",
            "km": "km-KH-SreymomNeural",
            "kn": "kn-IN-SapnaNeural",
            "lo": "lo-LA-KeomanyNeural",
            "lt": "lt-LT-OnaNeural",
            "lv": "lv-LV-EveritaNeural",
            "mk": "mk-MK-MarijaNeural",
            "ml": "ml-IN-SobhanaNeural",
            "mn": "mn-MN-YesuiNeural",
            "mr": "mr-IN-AarohiNeural",
            "ms": "ms-MY-YasminNeural",
            "mt": "mt-MT-GraceNeural",
            "my": "my-MM-NilarNeural",
            "nb": "nb-NO-PernilleNeural",
            "no": "nb-NO-PernilleNeural",
            "ne": "ne-NP-HemkalaNeural",
            "nl": "nl-NL-ColetteNeural",
            "pb": "pt-BR-FranciscaNeural",
            "pl": "pl-PL-ZofiaNeural",
            "ps": "ps-AF-LatifaNeural",
            "pt": "pt-PT-RaquelNeural",
            "ro": "ro-RO-AlinaNeural",
            "si": "si-LK-ThiliniNeural",
            "sk": "sk-SK-ViktoriaNeural",
            "sl": "sl-SI-PetraNeural",
            "so": "so-SO-UbaxNeural",
            "sq": "sq-AL-AnilaNeural",
            "sr": "sr-RS-SophieNeural",
            "su": "su-ID-TutiNeural",
            "sv": "sv-SE-SofieNeural",
            "sw": "sw-KE-ZuriNeural",
            "ta": "ta-IN-PallaviNeural",
            "te": "te-IN-ShrutiNeural",
            "th": "th-TH-PremwadeeNeural",
            "tl": "fil-PH-BlessicaNeural",
            "tr": "tr-TR-EmelNeural",
            "uk": "uk-UA-PolinaNeural",
            "ur": "ur-PK-UzmaNeural",
            "uz": "uz-UZ-MadinaNeural",
            "zu": "zu-ZA-ThandoNeural",
        }
        short_lang = (config.language or "en").lower().split("-")[0]
        fallback_voice = fallback_voices.get(short_lang, "en-US-JennyNeural")
        fallback_cfg = TTSConfig(
            voice_id=fallback_voice,
            language=config.language,
            engine="edge_tts",
            speed=config.speed,
            pitch=config.pitch,
            volume=config.volume
        )
        self.active_engine_name = "Edge-TTS Fallback"
        return self.edge_engine, fallback_cfg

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
                fallback_cfg = TTSConfig(
                    voice_id="vi-VN-HoaiMyNeural" if config.language == "vi" else "en-US-JennyNeural",
                    language=config.language,
                    speed=config.speed
                )
                yield from self.edge_engine.synthesize_stream(text, fallback_cfg)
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
                fallback_cfg = TTSConfig(
                    voice_id="vi-VN-HoaiMyNeural" if config.language == "vi" else "en-US-JennyNeural",
                    language=config.language,
                    speed=config.speed
                )
                try:
                    pcm_fb, sr_fb = self.edge_engine.synthesize(text, fallback_cfg)
                    if len(pcm_fb) > 0:
                        self.last_error = None
                    else:
                        self.last_error = f"{str(e)} (Edge-TTS fallback trả về rỗng)"
                    return pcm_fb, sr_fb
                except Exception as e_fb:
                    self.last_error = f"{str(e)} | Edge-TTS fallback: {e_fb}"
                    return np.array([], dtype=np.float32), 24000
            return np.array([], dtype=np.float32), 24000

