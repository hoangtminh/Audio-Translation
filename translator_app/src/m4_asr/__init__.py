"""
Module M4: Automatic Speech Recognition (ASR)
Supports Sherpa-ONNX (Zipformer RNN-T, SenseVoice), FunASR-ONNX, and Faster-Whisper.
"""

from src.m4_asr.base_engine import BaseASREngine, ASRResult
from src.m4_asr.engine_factory import ASREngineFactory
from src.m4_asr.sherpa_zipformer_engine import SherpaZipformerEngine
from src.m4_asr.sherpa_sensevoice_engine import SherpaSenseVoiceEngine
from src.m4_asr.funasr_onnx_engine import FunASRONNXEngine
from src.m4_asr.whisper_engine import FasterWhisperEngine
from src.m4_asr.whisper_asr import SpeechRecognizer

__all__ = [
    "BaseASREngine",
    "ASRResult",
    "ASREngineFactory",
    "SherpaZipformerEngine",
    "SherpaSenseVoiceEngine",
    "FunASRONNXEngine",
    "FasterWhisperEngine",
    "SpeechRecognizer",
]
