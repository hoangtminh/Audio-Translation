"""
QThread tải các mô hình dịch cục bộ M5 (NLLB-200 INT8, Bergamot, Argos) chạy nền không khóa UI.
"""

import os

try:
    from PyQt6.QtCore import QThread, pyqtSignal as Signal
except ImportError:
    try:
        from PySide6.QtCore import QThread, Signal
    except ImportError:
        QThread = object
        def Signal(*args): return None


class MTModelDownloadWorker(QThread):
    progress_msg = Signal(str)
    finished_ok = Signal(bool, str)

    def __init__(
        self,
        engine_type: str,
        models_base_dir: str,
        src_lang: str = "en",
        tgt_lang: str = "vi",
        parent=None,
    ):
        super().__init__(parent)
        self.engine_type = engine_type  # "nllb_ct2", "bergamot", "argos"
        self.models_base_dir = models_base_dir
        self.src_lang = src_lang
        self.tgt_lang = tgt_lang

    def run(self):
        try:
            if self.engine_type == "nllb_ct2":
                from huggingface_hub import snapshot_download

                target_dir = os.path.join(self.models_base_dir, "nllb-200-distilled-600M-ct2-int8")
                os.makedirs(target_dir, exist_ok=True)
                self.progress_msg.emit("Đang tải NLLB-200 INT8 (~623 MB) từ Hugging Face...")
                snapshot_download(
                    repo_id="mijuanlo/nllb-200-distilled-600M-ct2-int8",
                    local_dir=target_dir,
                )
                self.finished_ok.emit(True, "Đã tải xong mô hình NLLB-200 (200+ ngôn ngữ)!")

            elif self.engine_type == "bergamot":
                from bergamot import REPOSITORY

                code = f"{self.src_lang}{self.tgt_lang}"
                self.progress_msg.emit(f"Đang tải gói Bergamot '{code}' (~25 MB)...")
                REPOSITORY.download(code)
                self.finished_ok.emit(True, f"Đã cài đặt gói Bergamot ({code})!")

            elif self.engine_type == "argos":
                import argostranslate.package

                self.progress_msg.emit("Đang cập nhật chỉ mục gói Argos Translate...")
                argostranslate.package.update_package_index()
                available = argostranslate.package.get_available_packages()
                pkg = next(
                    (
                        p
                        for p in available
                        if p.from_code == self.src_lang and p.to_code == self.tgt_lang
                    ),
                    None,
                )
                if not pkg:
                    self.finished_ok.emit(
                        False, f"Không tìm thấy gói trực tiếp {self.src_lang} -> {self.tgt_lang}"
                    )
                    return

                self.progress_msg.emit(
                    f"Đang tải gói Argos {self.src_lang}->{self.tgt_lang} (~165 MB)..."
                )
                dl_path = pkg.download()
                argostranslate.package.install_from_path(dl_path)
                self.finished_ok.emit(True, "Cài đặt gói Argos Translate thành công!")

            else:
                self.finished_ok.emit(False, f"Engine không hợp lệ: {self.engine_type}")

        except Exception as e:
            self.finished_ok.emit(False, f"Lỗi tải mô hình: {str(e)}")

