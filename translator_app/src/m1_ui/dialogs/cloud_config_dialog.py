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
from src.m1_ui.styles import get_theme_palette, apply_fluent_theme_overrides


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
            is_dark = (self.current_theme == "dark")
            tab_sel_bg = "rgba(56, 189, 248, 0.15)" if is_dark else pal["badge_bg"]
            tab_sel_fg = "#38bdf8" if is_dark else pal["badge_fg"]
            tab_bg = "rgba(255, 255, 255, 0.04)" if is_dark else pal["card_inner_bg"]
            self.setStyleSheet(f"QDialog {{ background-color: {pal['window_bg']}; }}")
            self.tabs.setStyleSheet(f"""
                QTabWidget::pane {{
                    border: 1px solid {pal['border']};
                    border-radius: 8px;
                    padding: 10px;
                    background: {pal['card_bg']};
                }}
                QTabBar::tab {{
                    padding: 8px 16px;
                    margin-right: 4px;
                    border-top-left-radius: 6px;
                    border-top-right-radius: 6px;
                    background: {tab_bg};
                    color: {pal['text_secondary']};
                }}
                QTabBar::tab:selected {{
                    background: {tab_sel_bg};
                    color: {tab_sel_fg};
                    font-weight: bold;
                }}
            """)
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
            self.tabs.setStyleSheet("""
                QTabWidget::pane {
                    border: 1px solid rgba(255, 255, 255, 0.08);
                    border-radius: 8px;
                    padding: 10px;
                    background: transparent;
                }
                QTabBar::tab {
                    padding: 8px 16px;
                    margin-right: 4px;
                    border-top-left-radius: 6px;
                    border-top-right-radius: 6px;
                    background: rgba(255, 255, 255, 0.04);
                    color: #94a3b8;
                }
                QTabBar::tab:selected {
                    background: rgba(56, 189, 248, 0.15);
                    color: #38bdf8;
                    font-weight: bold;
                }
            """)

            self.tab_deepl = QWidget()
            self._build_deepl_tab(self.tab_deepl)
            self.tabs.addTab(self.tab_deepl, "DeepL Free")

            self.tab_google = QWidget()
            self._build_google_tab(self.tab_google)
            self.tabs.addTab(self.tab_google, "Google Cloud")

            self.tab_elevenlabs = QWidget()
            self._build_elevenlabs_tab(self.tab_elevenlabs)
            self.tabs.addTab(self.tab_elevenlabs, "ElevenLabs")

            self.tab_gemini = QWidget()
            self._build_gemini_tab(self.tab_gemini)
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

        def _build_deepl_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "Gói DeepL API Free miễn phí 500.000 ký tự / tháng.\n"
                "Đăng ký tại deepl.com/pro-api."
            )
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("DeepL Authentication Key (Auth Key):"))
            self.txt_deepl_key = PasswordLineEdit()
            self.txt_deepl_key.setPlaceholderText("Dán khóa API đuôi :fx (ví dụ: xxxx-xxxx:fx)...")
            current_deepl = self.config.mt.deepl_key or SecretManager.get_secret("deepl_api_key")
            self.txt_deepl_key.setText(current_deepl)
            self.txt_deepl_key.setFixedHeight(34)
            layout.addWidget(self.txt_deepl_key)

            test_row = QHBoxLayout()
            self.btn_deepl_test = PushButton(FIF.SEND, "Kiểm tra kết nối DeepL")
            self.btn_deepl_test.setFixedHeight(32)
            self.btn_deepl_test.clicked.connect(self._on_test_deepl)
            test_row.addWidget(self.btn_deepl_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            self.lbl_deepl_status = CaptionLabel("")
            self.lbl_deepl_status.setWordWrap(True)
            layout.addWidget(self.lbl_deepl_status)
            layout.addStretch()

        def _on_test_deepl(self):
            key = self.txt_deepl_key.text().strip()
            if not key:
                self.lbl_deepl_status.setText("⚠️ Vui lòng nhập DeepL API Key trước khi kiểm tra.")
                self.lbl_deepl_status.setStyleSheet("color: #f59e0b;")
                return

            self.btn_deepl_test.setEnabled(False)
            self.lbl_deepl_status.setText("⏳ Đang gửi request kiểm tra tới DeepL...")
            self.lbl_deepl_status.setStyleSheet("color: #38bdf8;")

            tester = DeepLTranslator(api_key=key)
            ok, msg = tester.test_connection()
            self.btn_deepl_test.setEnabled(True)

            if ok:
                self.lbl_deepl_status.setText(f"✅ {msg}")
                self.lbl_deepl_status.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                self.lbl_deepl_status.setText(f"❌ {msg}")
                self.lbl_deepl_status.setStyleSheet("color: #ef4444;")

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
            self.btn_google_test.setEnabled(False)
            self.lbl_google_status.setText("⏳ Đang kiểm tra kết nối Google Cloud TTS...")
            self.lbl_google_status.setStyleSheet("color: #38bdf8;")

            engine = GoogleCloudTTSEngine(credentials_path=cred_path)
            ok, msg = engine.test_connection()
            self.btn_google_test.setEnabled(True)

            if ok:
                self.lbl_google_status.setText(f"✅ {msg}")
                self.lbl_google_status.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                self.lbl_google_status.setText(f"❌ {msg}")
                self.lbl_google_status.setStyleSheet("color: #ef4444;")

        def _build_elevenlabs_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "ElevenLabs Multilingual v2 Cloud Text-to-Speech API.\n"
                "Chất lượng giọng đọc tự nhiên với hơn 29+ ngôn ngữ (bao gồm tiếng Việt)."
            )
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("ElevenLabs API Key (xi-api-key):"))
            self.txt_elevenlabs_key = PasswordLineEdit()
            self.txt_elevenlabs_key.setPlaceholderText("sk_xxxxxxxxxxxxxxxxxxxxxxxx...")

            current_eleven = getattr(self.config, "elevenlabs_key", "") or SecretManager.get_secret("elevenlabs_api_key")
            self.txt_elevenlabs_key.setText(current_eleven or "")
            self.txt_elevenlabs_key.setFixedHeight(34)
            layout.addWidget(self.txt_elevenlabs_key)

            test_row = QHBoxLayout()
            self.btn_eleven_test = PushButton(FIF.SEND, "Kiểm tra kết nối ElevenLabs")
            self.btn_eleven_test.setFixedHeight(32)
            self.btn_eleven_test.clicked.connect(self._on_test_elevenlabs)
            test_row.addWidget(self.btn_eleven_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            self.lbl_eleven_status = CaptionLabel("")
            self.lbl_eleven_status.setWordWrap(True)
            layout.addWidget(self.lbl_eleven_status)
            layout.addStretch()

        def _on_test_elevenlabs(self):
            key = self.txt_elevenlabs_key.text().strip()
            if not key:
                self.lbl_eleven_status.setText("⚠️ Vui lòng nhập ElevenLabs API Key trước khi kiểm tra.")
                self.lbl_eleven_status.setStyleSheet("color: #f59e0b;")
                return

            self.btn_eleven_test.setEnabled(False)
            self.lbl_eleven_status.setText("⏳ Đang gửi request kiểm tra tới ElevenLabs API...")
            self.lbl_eleven_status.setStyleSheet("color: #38bdf8;")

            engine = ElevenLabsTTSEngine(api_key=key)
            ok, msg = engine.test_connection()
            self.btn_eleven_test.setEnabled(True)

            if ok:
                self.lbl_eleven_status.setText(f"✅ {msg}")
                self.lbl_eleven_status.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                self.lbl_eleven_status.setText(f"❌ {msg}")
                self.lbl_eleven_status.setStyleSheet("color: #ef4444;")

        def _build_gemini_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "Google Gemini API dùng để tóm tắt các ý chính của cuộc hội thoại mỗi 30-45 giây.\n"
                "Hệ thống tự động ngắt gọi API khi không có câu thoại mới."
            )
            lbl_desc.setWordWrap(True)
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("Gemini API Key (Google AI Studio):"))
            self.txt_gemini_key = PasswordLineEdit()
            self.txt_gemini_key.setPlaceholderText("AIzaSyxxxxxxxxxxxxxxxxxxxxxxxx...")

            current_gemini = getattr(self.config, "gemini_api_key", "") or SecretManager.get_secret("gemini_api_key")
            self.txt_gemini_key.setText(current_gemini or "")
            self.txt_gemini_key.setFixedHeight(34)
            layout.addWidget(self.txt_gemini_key)

            test_row = QHBoxLayout()
            self.btn_gemini_test = PushButton(FIF.SEND, "Kiểm tra kết nối Gemini")
            self.btn_gemini_test.setFixedHeight(32)
            self.btn_gemini_test.clicked.connect(self._on_test_gemini)
            test_row.addWidget(self.btn_gemini_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            self.lbl_gemini_status = CaptionLabel("")
            self.lbl_gemini_status.setWordWrap(True)
            layout.addWidget(self.lbl_gemini_status)
            layout.addStretch()

        def _on_test_gemini(self):
            key = self.txt_gemini_key.text().strip()
            if not key:
                self.lbl_gemini_status.setText("⚠️ Vui lòng nhập Gemini API Key trước khi kiểm tra.")
                self.lbl_gemini_status.setStyleSheet("color: #f59e0b;")
                return

            self.btn_gemini_test.setEnabled(False)
            self.lbl_gemini_status.setText("⏳ Đang gửi request kiểm tra tới Gemini API...")
            self.lbl_gemini_status.setStyleSheet("color: #38bdf8;")

            summarizer = GeminiSummarizer(
                api_key=key,
                model=getattr(self.config, "gemini_model", "gemini-flash-lite-latest"),
            )
            ok, msg = summarizer.test_connection()
            self.btn_gemini_test.setEnabled(True)

            if ok:
                self.lbl_gemini_status.setText(f"✅ {msg}")
                self.lbl_gemini_status.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                self.lbl_gemini_status.setText(f"❌ {msg}")
                self.lbl_gemini_status.setStyleSheet("color: #ef4444;")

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

