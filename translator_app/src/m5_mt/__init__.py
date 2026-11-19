"""
Module M5: Machine Translation (Dịch máy thời gian thực đa tầng)
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

from src.m5_mt.base_mt_engine import BaseMTEngine, BaseTranslator
from src.m5_mt.marian_ct2_engine import MarianCTranslate2Engine
from src.m5_mt.bergamot_engine import BergamotMTEngine
from src.m5_mt.argos_engine import ArgosMTEngine, OfflineArgosTranslator
from src.m5_mt.google_api_engine import GoogleAPIEngine, GoogleTranslatorEngine
from src.m5_mt.deepl_engine import DeepLTranslator
from src.m5_mt.nllb_engine import NLLB200Engine, NLLBCTranslate2Engine
from src.m5_mt.m2m100_engine import M2M100Engine
from src.m5_mt.cache import TranslationCache
from src.m5_mt.downloader_worker import MTModelDownloadWorker
from src.m5_mt.translator import TextTranslator, TranslationManager

__all__ = [
    "BaseMTEngine",
    "BaseTranslator",
    "MarianCTranslate2Engine",
    "BergamotMTEngine",
    "ArgosMTEngine",
    "OfflineArgosTranslator",
    "GoogleAPIEngine",
    "GoogleTranslatorEngine",
    "DeepLTranslator",
    "NLLB200Engine",
    "NLLBCTranslate2Engine",
    "M2M100Engine",
    "TranslationCache",
    "MTModelDownloadWorker",
    "TextTranslator",
    "TranslationManager",
]
