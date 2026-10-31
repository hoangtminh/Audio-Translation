"""
Engine dịch máy cục bộ Argos Translate (CTranslate2 + OpenNMT).
Khoa Kỹ thuật Máy tính - SOICT / HUST

Hỗ trợ chạy hoàn toàn offline trên CPU với lượng tài nguyên thấp,
hỗ trợ tải on-demand và cơ chế bắc cầu (pivot) qua tiếng Anh ('en').
"""

import os
import glob
import logging
import threading
from typing import List, Tuple, Optional, Callable

from src.m5_mt.base_mt_engine import BaseMTEngine
from src.core.paths import get_translation_model_dir

logger = logging.getLogger("ArgosMTEngine")


class ArgosMTEngine(BaseMTEngine):
    """
    Adapter cho Argos Translate:
    - Chạy hoàn toàn offline trên CPU dựa trên CTranslate2 int8 (~30 - 80ms).
    - Hỗ trợ các gói mô hình .argosmodel nhẹ (khoảng 60MB - 120MB/cặp).
    - Hỗ trợ tải on-demand và tự động bắc cầu (pivot qua 'en') khi cần.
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

        self._init_argos()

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

            # Tự động quét và nạp các file .argosmodel có sẵn trong assets
            self._auto_install_local_models()
            self._initialized = True
            logger.info("[ArgosMTEngine] Argos Translate đã khởi tạo thành công.")
        except Exception as e:
            logger.warning(f"[ArgosMTEngine] Không thể khởi tạo Argos Translate: {e}")
            self._argos_available = False

    def _auto_install_local_models(self):
        """Quét thư mục models để cài đặt tự động các gói .argosmodel nếu chưa có trong hệ thống."""
        if not self._argos_available or not os.path.isdir(self._models_dir):
            return

        try:
            installed_pkgs = self._argos_package.get_installed_packages()
            installed_pairs = set((p.from_code, p.to_code) for p in installed_pkgs)

            model_files = glob.glob(os.path.join(self._models_dir, "*.argosmodel"))
            installed_any = False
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

            if installed_any and hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                self._argos_translate.get_installed_languages.cache_clear()
        except Exception as e:
            logger.warning(f"[ArgosMTEngine] Lỗi quét mô hình nội bộ: {e}")

    def is_available(self, src_lang: str, tgt_lang: str) -> bool:
        """Kiểm tra xem cặp ngôn ngữ này đã được cài đặt model offline hay chưa."""
        if not self._argos_available:
            return False

        try:
            installed_langs = self._argos_translate.get_installed_languages()
            from_lang = next((l for l in installed_langs if l.code == src_lang), None)
            to_lang = next((l for l in installed_langs if l.code == tgt_lang), None)
            if not from_lang or not to_lang:
                return False

            translation = from_lang.get_translation(to_lang)
            return translation is not None
        except Exception:
            return False

    def get_installed_pairs(self) -> List[Tuple[str, str]]:
        """Trả về danh sách tất cả các cặp ngôn ngữ (src, tgt) đã sẵn sàng dịch offline."""
        if not self._argos_available:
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

    def ensure_model_downloaded(
        self,
        src_lang: str,
        tgt_lang: str,
        progress_callback: Optional[Callable[[str], None]] = None
    ) -> bool:
        """
        Kiểm tra và tải gói dịch về máy nếu chưa có.
        Hỗ trợ tìm kiếm trực tiếp src -> tgt, hoặc tự động bắc cầu (pivot) qua 'en'.
        """
        if self.is_available(src_lang, tgt_lang):
            if progress_callback:
                progress_callback(f"Mô hình ngoại tuyến ({src_lang} -> {tgt_lang}) đã sẵn sàng.")
            return True

        if not self._argos_available:
            if progress_callback:
                progress_callback("Lỗi: Thư viện Argos Translate chưa sẵn sàng.")
            return False

        if progress_callback:
            progress_callback(f"Đang cập nhật chỉ mục gói dịch ({src_lang} ➔ {tgt_lang})...")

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

            # 1. Tìm gói trực tiếp src -> tgt
            package_to_install = next(
                (p for p in available_packages if p.from_code == src_lang and p.to_code == tgt_lang),
                None
            )

            # 2. Nếu không có gói trực tiếp, kiểm tra khả năng pivot qua tiếng Anh ('en')
            packages_to_install = []
            if package_to_install:
                packages_to_install.append(package_to_install)
            else:
                pkg_src_en = next(
                    (p for p in available_packages if p.from_code == src_lang and p.to_code == "en"),
                    None
                )
                pkg_en_tgt = next(
                    (p for p in available_packages if p.from_code == "en" and p.to_code == tgt_lang),
                    None
                )
                # Chỉ cài những gói chưa có
                if pkg_src_en and not self.is_available(src_lang, "en"):
                    packages_to_install.append(pkg_src_en)
                if pkg_en_tgt and not self.is_available("en", tgt_lang):
                    packages_to_install.append(pkg_en_tgt)

            if not packages_to_install and not self.is_available(src_lang, tgt_lang):
                msg = f"Không tìm thấy gói dịch khả dụng cho cặp {src_lang} -> {tgt_lang}"
                if progress_callback:
                    progress_callback(msg)
                logger.warning(f"[ArgosMTEngine] {msg}")
                return False

            # 3. Tải và cài đặt từng gói
            for pkg in packages_to_install:
                if progress_callback:
                    progress_callback(f"Đang tải gói {pkg.from_name} ➔ {pkg.to_name} (~165MB)...")
                try:
                    download_path = pkg.download()
                    if progress_callback:
                        progress_callback(f"Đang cài đặt gói {pkg.from_name} ➔ {pkg.to_name}...")
                    self._argos_package.install_from_path(download_path)

                    # Xóa file nén tạm sau khi cài đặt thành công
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

            # Xóa cache ngôn ngữ để nạp lại danh sách mới
            if hasattr(self._argos_translate.get_installed_languages, "cache_clear"):
                self._argos_translate.get_installed_languages.cache_clear()

            is_ok = self.is_available(src_lang, tgt_lang)
            if is_ok:
                if progress_callback:
                    progress_callback("Cài đặt mô hình ngoại tuyến hoàn tất.")
                logger.info(f"[ArgosMTEngine] Đã cài đặt xong mô hình {src_lang} -> {tgt_lang}")
                return True
            else:
                if progress_callback:
                    progress_callback(f"Đã tải gói nhưng chưa kích hoạt được cặp {src_lang} -> {tgt_lang}")
                return False

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """Thực hiện dịch offline bằng Argos Translate."""
        clean_text = text.strip()
        if not clean_text:
            return ""

        if not self._argos_available:
            raise RuntimeError("Argos Translate chưa sẵn sàng.")

        with self._lock:
            installed_langs = self._argos_translate.get_installed_languages()
            from_lang = next((l for l in installed_langs if l.code == src_lang), None)
            to_lang = next((l for l in installed_langs if l.code == tgt_lang), None)

            if not from_lang or not to_lang:
                raise RuntimeError(f"Chưa cài đặt model Argos cho cặp {src_lang} -> {tgt_lang}")

            translation = from_lang.get_translation(to_lang)
            if not translation:
                raise RuntimeError(f"Không tìm thấy model dịch Argos {src_lang} -> {tgt_lang}")

            return translation.translate(clean_text)

    def install_from_path(self, package_path: str) -> bool:
        """Cài đặt một file .argosmodel từ đường dẫn file."""
        if not self._argos_available or not os.path.isfile(package_path):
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
