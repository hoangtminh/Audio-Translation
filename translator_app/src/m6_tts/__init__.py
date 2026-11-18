"""
Module M6: Tổng hợp giọng nói thời gian thực (Text-To-Speech - TTS)
AI Audio Translator (SOICT / HUST)

Cấu trúc đa tầng:
- PiperTTSEngine: Offline VITS ONNX siêu nhẹ (<200MB RAM)
- KokoroONNXEngine: Offline StyleTTS2 82M tự nhiên
- EdgeTTSEngine: Fallback Online Microsoft Edge Neural TTS
- VoiceManager: Quản lý danh mục và tải nền on-demand
- UnifiedTTSManager: Bộ điều phối trung tâm
- TextToSpeechEngine: Facade tương thích ngược
"""

from .base import BaseTTSEngine, TTSConfig, TTSAudioChunk
from .piper_engine import PiperTTSEngine
from .sherpa_engine import SherpaTTSEngine
from .kokoro_engine import KokoroONNXEngine
from .edge_tts_engine import EdgeTTSEngine
from .google_tts_engine import GoogleCloudTTSEngine
from .elevenlabs_engine import ElevenLabsTTSEngine
from .voice_manager import VoiceManager, VoiceDownloadWorker, VoiceDownloadSignals
from .manager import UnifiedTTSManager
from .audio_streamer import TTSPlaybackWorker
from .tts_engine import TextToSpeechEngine

__all__ = [
    "BaseTTSEngine",
    "TTSConfig",
    "TTSAudioChunk",
    "PiperTTSEngine",
    "SherpaTTSEngine",
    "KokoroONNXEngine",
    "EdgeTTSEngine",
    "GoogleCloudTTSEngine",
    "ElevenLabsTTSEngine",
    "VoiceManager",
    "VoiceDownloadWorker",
    "VoiceDownloadSignals",
    "UnifiedTTSManager",
    "TTSPlaybackWorker",
    "TextToSpeechEngine",
]

