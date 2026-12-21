"""
Engine dịch máy ngoại tuyến M2M-100 418M (Meta AI via CTranslate2).
Hỗ trợ dịch trực tiếp 100+ ngôn ngữ (vi, en, ja, zh, ko, fr, de, es, ru...)
không cần bắc cầu qua tiếng Anh, dùng SentencePiece thuần túy trên CPU.
"""

from typing import Optional, Dict

from src.m5_mt.base_mt_engine import _BaseCT2Seq2SeqEngine
from src.core.paths import get_m2m100_model_dir

M2M100_LANG_MAP: Dict[str, str] = {
    code: f"__{code}__"
    for code in (
        "af", "am", "ar", "ast", "az", "ba", "be", "bg", "bn", "br", "bs", "ca", "ceb",
        "cs", "cy", "da", "de", "el", "en", "es", "et", "fa", "ff", "fi", "fr", "fy",
        "ga", "gd", "gl", "gu", "ha", "he", "hi", "hr", "ht", "hu", "hy", "id", "ig",
        "ilo", "is", "it", "ja", "jv", "ka", "kk", "km", "kn", "ko", "lb", "lg", "ln",
        "lo", "lt", "lv", "mg", "mk", "ml", "mn", "mr", "ms", "my", "ne", "nl", "no",
        "ns", "oc", "or", "pa", "pl", "ps", "pt", "ro", "ru", "sd", "si", "sk", "sl",
        "so", "sq", "sr", "ss", "su", "sv", "sw", "ta", "th", "tl", "tn", "tr", "uk",
        "ur", "uz", "vi", "wo", "xh", "yi", "yo", "zh", "zu",
    )
}
M2M100_LANG_MAP["jw"] = "__jv__"
M2M100_LANG_MAP["nb"] = "__no__"
M2M100_LANG_MAP["pb"] = "__pt__"
M2M100_LANG_MAP["zt"] = "__zh__"


class M2M100Engine(_BaseCT2Seq2SeqEngine):
    """Adapter cho M2M-100 418M CTranslate2 + SentencePiece."""

    LANG_MAP = M2M100_LANG_MAP
    SP_FILENAMES = ("sentencepiece.model",)
    LOG_TAG = "M2M100Engine"

    def __init__(
        self,
        model_dir: Optional[str] = None,
        device: str = "cpu",
        inter_threads: int = 1,
        num_threads: int = 4,
    ):
        super().__init__(
            engine_name="M2M-100 (418M)",
            default_dir_fn=get_m2m100_model_dir,
            model_dir=model_dir,
            device=device,
            inter_threads=inter_threads,
            num_threads=num_threads,
        )

