"""
[DEPRECATED ALIAS] Alias package for src.m5_mt (Module M5).
Maintained solely for backward compatibility with older documentation and scripts.
New code should directly import from `src.m5_mt`.
"""

from src.m5_mt import (
    BaseTranslator,
    OfflineArgosTranslator,
    AzureTranslator,
    GoogleTranslatorEngine,
    TranslationManager
)

__all__ = [
    "BaseTranslator",
    "OfflineArgosTranslator",
    "AzureTranslator",
    "GoogleTranslatorEngine",
    "TranslationManager"
]

