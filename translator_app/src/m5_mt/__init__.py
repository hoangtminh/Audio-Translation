"""
Module M5: Machine Translation (Dịch máy thời gian thực đa tầng)
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

from src.m5_mt.base_mt_engine import BaseMTEngine, BaseTranslator
from src.m5_mt.argos_engine import ArgosMTEngine, OfflineArgosTranslator
from src.m5_mt.azure_engine import AzureTranslator
from src.m5_mt.bergamot_engine import BergamotMTEngine
from src.m5_mt.google_api_engine import GoogleAPIEngine, GoogleTranslatorEngine
from src.m5_mt.deepl_engine import DeepLTranslator
from src.m5_mt.libre_engine import LibreTranslatorEngine
from src.m5_mt.nllb_engine import NLLB200Engine
from src.m5_mt.cache import TranslationCache
from src.m5_mt.translator import TextTranslator, TranslationManager

__all__ = [
    "BaseMTEngine",
    "BaseTranslator",
    "ArgosMTEngine",
    "OfflineArgosTranslator",
    "AzureTranslator",
    "BergamotMTEngine",
    "GoogleAPIEngine",
    "GoogleTranslatorEngine",
    "DeepLTranslator",
    "LibreTranslatorEngine",
    "NLLB200Engine",
    "TranslationCache",
    "TextTranslator",
    "TranslationManager"
]
