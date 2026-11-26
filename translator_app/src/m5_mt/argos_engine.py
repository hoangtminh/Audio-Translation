"""
Engine dịch máy cục bộ Argos Translate (CTranslate2 + OpenNMT).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Hỗ trợ chạy hoàn toàn offline trên CPU với lượng tài nguyên thấp,
hỗ trợ tải on-demand và cơ chế bắc cầu (pivot) qua tiếng Anh ('en').
"""

import os
import glob
import shutil
import logging
import threading
from typing import List, Tuple, Optional, Callable

from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_translation_model_dir, get_translation_search_dirs

logger = logging.getLogger("ArgosMTEngine")

_ARGOS_CODE_ALIASES = {
    "no": "nb",
    "iw": "he",
    "zh-cn": "zh",
    "zh-tw": "zt",
    "pt-br": "pb",
}


class ArgosMTEngine(BaseMTEngine):
    """
    Adapter cho Argos Translate:
    - Chạy hoàn toàn offline trên CPU dựa trên CTranslate2 (~30 - 80ms).
    - Hỗ trợ các gói mô hình .argosmodel nhẹ (khoảng 60MB - 165MB/cặp).
    - Hỗ trợ tải trực tiếp hoặc tự động bắc cầu (pivot qua 'en') theo nhu cầu.
    """

    def __init__(self, models_dir: Optional[str] = None):
        super().__init__(engine_name="Argos Translate", is_offline=True)
        self._lock = threading.Lock()
        self._initialized = False
        self._argos_available = False
        self._index_updated = False

        if models_dir:
            self._models_dir = str(models_dir)
        else:
            self._models_dir = str(get_translation_model_dir())

        os.environ["ARGOS_PACKAGES_DIR"] = self._models_dir
        os.makedirs(self._models_dir, exist_ok=True)

        self._init_attempted = False

    def _ensure_initialized(self) -> bool:
        """Khởi tạo lười (lazy load) thư viện argostranslate khi thực sự dịch/truy vấn lần đầu."""
        if self._argos_available:
            return True
        if self._init_attempted:
            return False
        with self._lock:
            if self._argos_available:
                return True
            if self._init_attempted:
                return False
            self._init_attempted = True
            self._init_argos()
            return self._argos_available

    @staticmethod
    def _norm_code(lang: str) -> str:
        raw = (lang or "").lower().strip()
        if raw in _ARGOS_CODE_ALIASES:
            return _ARGOS_CODE_ALIASES[raw]
        base = raw.split("-")[0].split("_")[0]
        return _ARGOS_CODE_ALIASES.get(base, base)

    def reload(self):
        """Nạp lại danh sách gói Argos từ đĩa sau khi cài/gỡ."""
        with self._lock:
            os.environ["ARGOS_PACKAGES_DIR"] = self._models_dir
            self._init_attempted = False
            if not self._ensure_initialized():
                return
            self._auto_install_local_models()
            if hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                self._argos_translate.get_installed_languages.cache_clear()

    def _init_argos(self):
        try:
            import argostranslate.package
            import argostranslate.translate
            import argostranslate.settings

            # Cấu hình sử dụng MiniSBD (ONNX) cho phân đoạn câu để không phụ thuộc vào Stanza/PyTorch
            argostranslate.settings.chunk_type = argostranslate.settings.ChunkType.MINISBD
            # Cấu hình compute_type="default" để tránh lỗi tràn số lượng tử hóa int8 gây lặp vô tận (hallucination looping) trên một số model
            argostranslate.settings.compute_type = "default"
            self._argos_package = argostranslate.package
            self._argos_translate = argostranslate.translate
            self._argos_available = True

            # Tự động quét và nạp các file .argosmodel có sẵn trong assets / search dirs
            self._auto_install_local_models()
            self._initialized = True
            logger.info("[ArgosMTEngine] Argos Translate đã khởi tạo thành công.")
        except Exception as e:
            logger.warning(f"[ArgosMTEngine] Không thể khởi tạo Argos Translate: {e}")
            self._argos_available = False

    def _auto_install_local_models(self):
        """Quét thư mục models để cài đặt tự động các gói .argosmodel nếu chưa có trong hệ thống."""
        if not self._argos_available:
            return

        search_dirs = [self._models_dir] + [
            str(p) for p in get_translation_search_dirs() if str(p) != self._models_dir
        ]

        try:
            installed_pkgs = self._argos_package.get_installed_packages()
            installed_pairs = set((p.from_code, p.to_code) for p in installed_pkgs)
            installed_any = False

            for sdir in search_dirs:
                if not os.path.isdir(sdir):
                    continue
                model_files = glob.glob(os.path.join(sdir, "*.argosmodel"))
                for model_path in model_files:
                    base_name = os.path.basename(model_path)
                    # Tên file dạng: translate-vi_en-1_9.argosmodel -> from_code: vi, to_code: en
                    parts = base_name.replace("translate-", "").split("-")[0].split("_")
                    if len(parts) == 2:
                        from_c, to_c = parts[0], parts[1]
                        if (from_c, to_c) not in installed_pairs:
                            logger.info(f"[ArgosMTEngine] Tự động cài đặt gói model nội bộ: {base_name}...")
                            self._argos_package.install_from_path(model_path)
                            installed_pairs.add((from_c, to_c))
                            installed_any = True

                # Nếu bundle chứa sẵn thư mục package giải nén từ bản đóng gói read-only, đồng bộ sang ARGOS_PACKAGES_DIR
                if sdir != self._models_dir and os.path.isdir(sdir):
                    for entry in os.scandir(sdir):
                        if entry.is_dir() and os.path.isfile(os.path.join(entry.path, "metadata.json")):
                            dest = os.path.join(self._models_dir, entry.name)
                            if not os.path.exists(dest):
                                try:
                                    shutil.copytree(entry.path, dest)
                                    installed_any = True
                                except OSError:
                                    pass

            if installed_any and hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                self._argos_translate.get_installed_languages.cache_clear()
        except Exception as e:
            logger.warning(f"[ArgosMTEngine] Lỗi quét mô hình nội bộ: {e}")

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra xem cặp ngôn ngữ này đã được cài đặt model offline (trực tiếp hoặc bắc cầu qua 'en') hay chưa."""
        if not self._ensure_initialized():
            return False

        s = self._norm_code(src_lang)
        t = self._norm_code(tgt_lang)
        try:
            installed_langs = self._argos_translate.get_installed_languages()
            from_lang = next((l for l in installed_langs if l.code == s), None)
            to_lang = next((l for l in installed_langs if l.code == t), None)
            if not from_lang or not to_lang:
                return False

            translation = from_lang.get_translation(to_lang)
            return translation is not None
        except Exception:
            return False

    def get_installed_pairs(self) -> List[Tuple[str, str]]:
        """Trả về danh sách tất cả các cặp ngôn ngữ (src, tgt) đã sẵn sàng dịch offline."""
        if not self._ensure_initialized():
            return []
        try:
            installed_langs = self._argos_translate.get_installed_languages()
            pairs = []
            for from_l in installed_langs:
                for trans in getattr(from_l, "translations_from", []):
                    to_l = getattr(trans, "to_lang", None)
                    if to_l and to_l.code != from_l.code:
                        pairs.append((from_l.code, to_l.code))
            return pairs
        except Exception:
            return []

    def get_installed_direct_pairs(self) -> List[Tuple[str, str]]:
        """Trả về danh sách các gói cặp trực tiếp đang có trên đĩa."""
        if not self._ensure_initialized():
            return []
        try:
            return [(p.from_code, p.to_code) for p in self._argos_package.get_installed_packages()]
        except Exception:
            return []

    def ensure_model_downloaded(
        self,
        src_lang: str,
        tgt_lang: str,
        progress_callback: Optional[Callable[[str], None]] = None,
        bidirectional: bool = False,
        allow_pivot: bool = True,
    ) -> bool:
        """
        Kiểm tra và tải gói dịch về máy nếu chưa có.
        - Ưu tiên tìm gói trực tiếp src -> tgt (và tgt -> src nếu bidirectional=True).
        - Nếu không có gói trực tiếp và allow_pivot=True, tự động tải gói bắc cầu qua 'en' (src->en & en->tgt).
        """
        s = self._norm_code(src_lang)
        t = self._norm_code(tgt_lang)

        if s == t:
            return True

        need_forward = not self.is_available(s, t)
        need_reverse = bidirectional and not self.is_available(t, s)
        if not need_forward and not need_reverse:
            if progress_callback:
                progress_callback(f"Mô hình ngoại tuyến ({s} -> {t}) đã sẵn sàng.")
            return True

        if not self._ensure_initialized():
            if progress_callback:
                progress_callback("Lỗi: Thư viện Argos Translate chưa sẵn sàng.")
            return False

        if progress_callback:
            progress_callback(f"Đang cập nhật chỉ mục gói dịch ({s} ➔ {t})...")

        with self._lock:
            if not self._index_updated:
                try:
                    self._argos_package.update_package_index()
                    self._index_updated = True
                except Exception as e:
                    if progress_callback:
                        progress_callback(f"Lỗi cập nhật index: {e}")
                    logger.warning(f"[ArgosMTEngine] Lỗi cập nhật index: {e}")
                    return False

            try:
                available_packages = self._argos_package.get_available_packages()
            except Exception as e:
                if progress_callback:
                    progress_callback(f"Không thể đọc danh mục gói: {e}")
                return False

            def _collect_for_pair(a: str, b: str) -> List:
                if self.is_available(a, b):
                    return []
                direct = next((p for p in available_packages if p.from_code == a and p.to_code == b), None)
                if direct:
                    return [direct]
                if not allow_pivot or a == "en" or b == "en":
                    return []
                res = []
                p_a_en = next((p for p in available_packages if p.from_code == a and p.to_code == "en"), None)
                p_en_b = next((p for p in available_packages if p.from_code == "en" and p.to_code == b), None)
                if p_a_en and p_en_b:
                    if not self.is_available(a, "en"):
                        res.append(p_a_en)
                    if not self.is_available("en", b):
                        res.append(p_en_b)
                return res

            packages_to_install = []
            seen_codes = set()
            for pkg in _collect_for_pair(s, t) + (_collect_for_pair(t, s) if bidirectional else []):
                key = (pkg.from_code, pkg.to_code)
                if key not in seen_codes:
                    seen_codes.add(key)
                    packages_to_install.append(pkg)

            if not packages_to_install and not self.is_available(s, t):
                msg = f"Không tìm thấy gói dịch khả dụng cho cặp {s} -> {t}"
                if progress_callback:
                    progress_callback(msg)
                logger.warning(f"[ArgosMTEngine] {msg}")
                return False

            for pkg in packages_to_install:
                if progress_callback:
                    progress_callback(f"Đang tải gói {pkg.from_name} ➔ {pkg.to_name}...")
                try:
                    download_path = pkg.download()
                    if progress_callback:
                        progress_callback(f"Đang cài đặt gói {pkg.from_name} ➔ {pkg.to_name}...")
                    self._argos_package.install_from_path(download_path)
                    if os.path.exists(download_path):
                        try:
                            os.remove(download_path)
                        except OSError:
                            pass
                except Exception as e:
                    err_msg = f"Lỗi tải/cài đặt gói {pkg.from_code}->{pkg.to_code}: {e}"
                    if progress_callback:
                        progress_callback(err_msg)
                    logger.error(f"[ArgosMTEngine] {err_msg}")
                    return False

            if hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                self._argos_translate.get_installed_languages.cache_clear()

            is_ok = self.is_available(s, t)
            if is_ok:
                if progress_callback:
                    progress_callback("Cài đặt mô hình ngoại tuyến hoàn tất.")
                logger.info(f"[ArgosMTEngine] Đã cài đặt xong mô hình {s} -> {t}")
                return True
            if progress_callback:
                progress_callback(f"Đã tải gói nhưng chưa kích hoạt được cặp {s} -> {t}")
            return False

    def download_language_bridge(
        self,
        lang_code: str,
        progress_callback: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """Tải gói cầu nối 2 chiều en <-> lang_code để dịch bắc cầu tới mọi ngôn ngữ khác."""
        code = self._norm_code(lang_code)
        if code == "en":
            return True
        return self.ensure_model_downloaded(
            "en", code, progress_callback=progress_callback, bidirectional=True, allow_pivot=False
        )

    def uninstall_pair(self, src_lang: str, tgt_lang: str) -> bool:
        """Gỡ bỏ gói cặp trực tiếp src_lang -> tgt_lang khỏi đĩa."""
        if not self._ensure_initialized():
            return False
        s = self._norm_code(src_lang)
        t = self._norm_code(tgt_lang)
        removed = False
        with self._lock:
            try:
                installed_pkgs = self._argos_package.get_installed_packages()
                for pkg in installed_pkgs:
                    if pkg.from_code == s and pkg.to_code == t:
                        pkg_path = getattr(pkg, "package_path", None)
                        if pkg_path and os.path.exists(str(pkg_path)):
                            shutil.rmtree(str(pkg_path), ignore_errors=True)
                            removed = True
                # Xóa thêm file .argosmodel nếu tồn tại trong _models_dir
                for pattern in (f"translate-{s}_{t}*.argosmodel", f"{s}_{t}*.argosmodel"):
                    for fpath in glob.glob(os.path.join(self._models_dir, pattern)):
                        try:
                            os.remove(fpath)
                            removed = True
                        except OSError:
                            pass
                if hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                    self._argos_translate.get_installed_languages.cache_clear()
            except Exception as e:
                logger.warning(f"[ArgosMTEngine] Lỗi khi gỡ gói {s}->{t}: {e}")
        return removed

    def uninstall_language(self, lang_code: str) -> bool:
        """Gỡ bỏ toàn bộ gói trực tiếp liên quan tới lang_code (en <-> lang_code)."""
        code = self._norm_code(lang_code)
        if code == "en":
            return False
        ok1 = self.uninstall_pair("en", code)
        ok2 = self.uninstall_pair(code, "en")
        return ok1 or ok2

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """Thực hiện dịch offline bằng Argos Translate (hỗ trợ cả trực tiếp và bắc cầu)."""
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self._ensure_initialized():
            raise RuntimeError("Argos Translate chưa sẵn sàng.")

        s = self._norm_code(src_lang)
        t = self._norm_code(tgt_lang)

        with self._lock:
            installed_langs = self._argos_translate.get_installed_languages()
            from_lang = next((l for l in installed_langs if l.code == s), None)
            to_lang = next((l for l in installed_langs if l.code == t), None)

            if not from_lang or not to_lang:
                raise RuntimeError(f"Chưa cài đặt model Argos cho cặp {s} -> {t}")

            translation = from_lang.get_translation(to_lang)
            if not translation:
                raise RuntimeError(f"Không tìm thấy model dịch Argos {s} -> {t}")

            return translation.translate(clean_text)

    def install_from_path(self, package_path: str) -> bool:
        """Cài đặt một file .argosmodel từ đường dẫn file."""
        if not os.path.isfile(package_path) or not self._ensure_initialized():
            return False
        with self._lock:
            try:
                self._argos_package.install_from_path(package_path)
                if hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                    self._argos_translate.get_installed_languages.cache_clear()
                return True
            except Exception as e:
                logger.error(f"[ArgosMTEngine] Lỗi cài đặt gói {package_path}: {e}")
                return False


# Bí danh tương thích theo tài liệu hướng dẫn
OfflineArgosTranslator = ArgosMTEngine
