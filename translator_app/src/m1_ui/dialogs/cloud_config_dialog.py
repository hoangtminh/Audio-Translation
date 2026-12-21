"""
Hộp thoại cấu hình API Đám Mây (DeepL Free, Google Cloud Service Account, ElevenLabs TTS).
Toàn bộ khóa bí mật và Private Key JSON được lưu trực tiếp trong OS Keyring qua SecretManager,
không lưu trong biến môi trường hoặc tệp cấu hình nằm trong thư mục app/.
"""

import json
import os

try:
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QWidget, QTabWidget, QFileDialog
    )
    from PyQt6.QtCore import pyqtSignal as Signal
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        SubtitleLabel, CaptionLabel, BodyLabel,
        PasswordLineEdit, LineEdit, PrimaryPushButton, PushButton,
        FluentIcon as FIF
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QWidget, QTabWidget, QFileDialog
        )
        from PySide6.QtCore import Signal
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            SubtitleLabel, CaptionLabel, BodyLabel,
            PasswordLineEdit, LineEdit, PrimaryPushButton, PushButton,
            FluentIcon as FIF
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m5_mt.deepl_engine import DeepLTranslator
from src.m6_tts.google_tts_engine import GoogleCloudTTSEngine
from src.m6_tts.elevenlabs_engine import ElevenLabsTTSEngine
from src.m9_summary.gemini_summarizer import GeminiSummarizer
from src.core.secret_manager import SecretManager
from src.core.config import AppConfig
from src.m1_ui.styles import (
    get_theme_palette,
    get_tab_widget_qss,
    get_tooltip_qss,
    apply_fluent_theme_overrides,
    install_fluent_tooltips,
)


if PYQT6_AVAILABLE:
    class CloudConfigDialog(QDialog):
        """Hộp thoại thiết lập thông tin xác thực các dịch vụ đám mây (DeepL, Google Cloud, ElevenLabs)."""
        all_credentials_saved = Signal(dict)

        def __init__(self, config: AppConfig, parent=None):
            super().__init__(parent)
            self.config = config
            self.current_theme = getattr(parent, "current_theme", "dark").lower()
            self.setWindowTitle("Cấu hình API Đám Mây (Keyring)")
            self.setFixedWidth(520)
            self._init_ui()
            self._apply_theme()

        def _apply_theme(self):
            pal = get_theme_palette(self.current_theme)
            self.setStyleSheet(f"QDialog {{ background-color: {pal['window_bg']}; }} {get_tooltip_qss(self.current_theme)}")
            self.tabs.setStyleSheet(get_tab_widget_qss(self.current_theme, pane_bg_key="card_bg", pad=10))
            apply_fluent_theme_overrides(self, self.current_theme)

        def _init_ui(self):
            main_layout = QVBoxLayout(self)
            main_layout.setContentsMargins(20, 18, 20, 18)
            main_layout.setSpacing(12)

            lbl_title = SubtitleLabel("Cấu hình API Đám Mây")
            lbl_title.setFont(QFont("Roboto", 12, getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))))
            main_layout.addWidget(lbl_title)

            lbl_sub = CaptionLabel(
                "Thiết lập khóa xác thực cho DeepL Free, Google Cloud và ElevenLabs.\n"
                "Toàn bộ khóa bí mật và Private Key được lưu trực tiếp trong OS Keyring."
            )
            main_layout.addWidget(lbl_sub)
            main_layout.addSpacing(4)

            self.tabs = QTabWidget()

            self.tab_deepl = QWidget()
            self.txt_deepl_key, self.btn_deepl_test, self.lbl_deepl_status = self._build_api_key_tab(
                self.tab_deepl,
                desc="Gói DeepL API Free miễn phí 500.000 ký tự / tháng.\nĐăng ký tại deepl.com/pro-api.",
                field_label="DeepL Authentication Key (Auth Key):",
                placeholder="Dán khóa API đuôi :fx (ví dụ: xxxx-xxxx:fx)...",
                initial_val=self.config.mt.deepl_key or SecretManager.get_secret("deepl_api_key"),
                test_btn_text="Kiểm tra kết nối DeepL",
                on_test=self._on_test_deepl,
            )
            self.tabs.addTab(self.tab_deepl, "DeepL Free")

            self.tab_google = QWidget()
            self._build_google_tab(self.tab_google)
            self.tabs.addTab(self.tab_google, "Google Cloud")

            self.tab_elevenlabs = QWidget()
            self.txt_elevenlabs_key, self.btn_eleven_test, self.lbl_eleven_status = self._build_api_key_tab(
                self.tab_elevenlabs,
                desc="ElevenLabs Multilingual v2 Cloud Text-to-Speech API.\nChất lượng giọng đọc tự nhiên với hơn 29+ ngôn ngữ (bao gồm tiếng Việt).",
                field_label="ElevenLabs API Key (xi-api-key):",
                placeholder="sk_xxxxxxxxxxxxxxxxxxxxxxxx...",
                initial_val=getattr(self.config, "elevenlabs_key", "") or SecretManager.get_secret("elevenlabs_api_key"),
                test_btn_text="Kiểm tra kết nối ElevenLabs",
                on_test=self._on_test_elevenlabs,
            )
            self.tabs.addTab(self.tab_elevenlabs, "ElevenLabs")

            self.tab_gemini = QWidget()
            self.txt_gemini_key, self.btn_gemini_test, self.lbl_gemini_status = self._build_api_key_tab(
                self.tab_gemini,
                desc="Google Gemini API dùng để tóm tắt các ý chính của cuộc hội thoại mỗi 30-45 giây.\nHệ thống tự động ngắt gọi API khi không có câu thoại mới.",
                field_label="Gemini API Key (Google AI Studio):",
                placeholder="AIzaSyxxxxxxxxxxxxxxxxxxxxxxxx...",
                initial_val=getattr(self.config, "gemini_api_key", "") or SecretManager.get_secret("gemini_api_key"),
                test_btn_text="Kiểm tra kết nối Gemini",
                on_test=self._on_test_gemini,
            )
            self.tabs.addTab(self.tab_gemini, "Gemini AI")

            main_layout.addWidget(self.tabs)
            main_layout.addSpacing(8)

            btn_row = QHBoxLayout()
            btn_row.addStretch()

            self.btn_cancel = PushButton("Hủy")
            self.btn_cancel.setFixedHeight(32)
            self.btn_cancel.clicked.connect(self.reject)
            btn_row.addWidget(self.btn_cancel)

            self.btn_save = PrimaryPushButton(FIF.SAVE, "Lưu toàn bộ vào Keyring")
            self.btn_save.setFixedHeight(32)
            self.btn_save.clicked.connect(self._on_save_all)
            btn_row.addWidget(self.btn_save)

            main_layout.addLayout(btn_row)
            install_fluent_tooltips(self, show_delay=250)

        def _build_api_key_tab(
            self,
            widget: QWidget,
            desc: str,
            field_label: str,
            placeholder: str,
            initial_val: str,
            test_btn_text: str,
            on_test,
        ):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(desc)
            lbl_desc.setWordWrap(True)
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel(field_label))
            txt_key = PasswordLineEdit()
            txt_key.setPlaceholderText(placeholder)
            txt_key.setText(initial_val or "")
            txt_key.setFixedHeight(34)
            layout.addWidget(txt_key)

            test_row = QHBoxLayout()
            btn_test = PushButton(FIF.SEND, test_btn_text)
            btn_test.setFixedHeight(32)
            btn_test.clicked.connect(on_test)
            test_row.addWidget(btn_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            lbl_status = CaptionLabel("")
            lbl_status.setWordWrap(True)
            layout.addWidget(lbl_status)
            layout.addStretch()
            return txt_key, btn_test, lbl_status

        @staticmethod
        def _run_connection_test(btn, lbl, tester_fn, pending_msg: str):
            btn.setEnabled(False)
            lbl.setText(pending_msg)
            lbl.setStyleSheet("color: #38bdf8;")
            ok, msg = tester_fn()
            btn.setEnabled(True)
            if ok:
                lbl.setText(f"✅ {msg}")
                lbl.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                lbl.setText(f"❌ {msg}")
                lbl.setStyleSheet("color: #ef4444;")

        def _test_key_field(self, txt_widget, btn_widget, lbl_widget, empty_msg: str, builder_fn, pending_msg: str):
            key = txt_widget.text().strip()
            if not key:
                lbl_widget.setText(empty_msg)
                lbl_widget.setStyleSheet("color: #f59e0b;")
                return
            self._run_connection_test(btn_widget, lbl_widget, lambda: builder_fn(key).test_connection(), pending_msg)

        def _on_test_deepl(self):
            self._test_key_field(
                self.txt_deepl_key,
                self.btn_deepl_test,
                self.lbl_deepl_status,
                "⚠️ Vui lòng nhập DeepL API Key trước khi kiểm tra.",
                lambda key: DeepLTranslator(api_key=key),
                "⏳ Đang gửi request kiểm tra tới DeepL...",
            )

        def _build_google_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "Google Cloud Text-to-Speech (Neural2 / WaveNet / Chirp3).\n"
                "Nạp tệp Service Account JSON để nhập Private Key an toàn vào OS Keyring."
            )
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("Chọn tệp Service Account JSON để nhập vào Keyring:"))
            file_row = QHBoxLayout()
            self.txt_google_cred = LineEdit()
            self.txt_google_cred.setPlaceholderText("Chọn tệp .json mới hoặc giữ nguyên khóa hiện có trong Keyring...")
            self.txt_google_cred.setFixedHeight(34)
            file_row.addWidget(self.txt_google_cred, 1)

            self.btn_browse_google = PushButton(FIF.FOLDER, "Duyệt...")
            self.btn_browse_google.setFixedHeight(34)
            self.btn_browse_google.clicked.connect(self._on_browse_google)
            file_row.addWidget(self.btn_browse_google)
            layout.addLayout(file_row)

            self.lbl_google_keyring = CaptionLabel("")
            self.lbl_google_keyring.setWordWrap(True)
            self._refresh_google_keyring_status()
            layout.addWidget(self.lbl_google_keyring)

            test_row = QHBoxLayout()
            self.btn_google_test = PushButton(FIF.SEND, "Kiểm tra kết nối Google Cloud")
            self.btn_google_test.setFixedHeight(32)
            self.btn_google_test.clicked.connect(self._on_test_google)
            test_row.addWidget(self.btn_google_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            self.lbl_google_status = CaptionLabel("")
            self.lbl_google_status.setWordWrap(True)
            layout.addWidget(self.lbl_google_status)
            layout.addStretch()

        def _refresh_google_keyring_status(self):
            raw = SecretManager.get_secret("google_credentials_json")
            if raw:
                try:
                    info = json.loads(raw)
                    proj = info.get("project_id", "unknown")
                    email = info.get("client_email", "")
                    self.lbl_google_keyring.setText(
                        f"🔐 Đã lưu Service Account trong OS Keyring: {proj} ({email})"
                    )
                    self.lbl_google_keyring.setStyleSheet("color: #10b981;")
                    return
                except Exception:
                    pass
            self.lbl_google_keyring.setText("⚠️ Chưa có Google Service Account JSON trong OS Keyring.")
            self.lbl_google_keyring.setStyleSheet("color: #f59e0b;")

        def _on_browse_google(self):
            path, _ = QFileDialog.getOpenFileName(
                self, "Chọn Google Service Account JSON", "", "JSON Files (*.json);;All Files (*)"
            )
            if path:
                self.txt_google_cred.setText(path)

        def _on_test_google(self):
            cred_path = self.txt_google_cred.text().strip() or None
            self._run_connection_test(
                self.btn_google_test,
                self.lbl_google_status,
                lambda: GoogleCloudTTSEngine(credentials_path=cred_path).test_connection(),
                "⏳ Đang kiểm tra kết nối Google Cloud TTS...",
            )

        def _on_test_elevenlabs(self):
            self._test_key_field(
                self.txt_elevenlabs_key,
                self.btn_eleven_test,
                self.lbl_eleven_status,
                "⚠️ Vui lòng nhập ElevenLabs API Key trước khi kiểm tra.",
                lambda key: ElevenLabsTTSEngine(api_key=key),
                "⏳ Đang gửi request kiểm tra tới ElevenLabs API...",
            )

        def _on_test_gemini(self):
            model_name = getattr(self.config, "gemini_model", "gemini-flash-lite-latest")
            self._test_key_field(
                self.txt_gemini_key,
                self.btn_gemini_test,
                self.lbl_gemini_status,
                "⚠️ Vui lòng nhập Gemini API Key trước khi kiểm tra.",
                lambda key: GeminiSummarizer(api_key=key, model=model_name),
                "⏳ Đang gửi request kiểm tra tới Gemini API...",
            )

        def _on_save_all(self):
            deepl_key = self.txt_deepl_key.text().strip()
            google_cred = self.txt_google_cred.text().strip()
            eleven_key = self.txt_elevenlabs_key.text().strip()
            gemini_key = self.txt_gemini_key.text().strip()

            self.config.mt.deepl_key = deepl_key
            self.config.elevenlabs_key = eleven_key
            self.config.gemini_api_key = gemini_key
            SecretManager.save_secret("deepl_api_key", deepl_key)
            SecretManager.save_secret("elevenlabs_api_key", eleven_key)
            SecretManager.save_secret("gemini_api_key", gemini_key)

            if google_cred and os.path.isfile(google_cred):
                try:
                    with open(google_cred, "r", encoding="utf-8") as f:
                        raw_json = f.read().strip()
                    parsed = json.loads(raw_json)
                    if parsed.get("private_key") and parsed.get("client_email"):
                        SecretManager.save_secret("google_credentials_json", raw_json)
                except Exception:
                    pass

            self.config.save_user_settings()
            self.all_credentials_saved.emit({
                "deepl_key": deepl_key,
                "elevenlabs_key": eleven_key,
                "gemini_api_key": gemini_key,
            })
            self.accept()


    CloudMTConfigDialog = CloudConfigDialog

else:
    class CloudConfigDialog: pass
    CloudMTConfigDialog = CloudConfigDialog

