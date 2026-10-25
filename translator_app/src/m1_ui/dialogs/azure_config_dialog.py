"""
Hộp thoại cấu hình Cloud Machine Translation APIs (Azure, DeepL, LibreTranslate).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

import os
try:
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QLabel, QWidget, QTabWidget
    )
    from PyQt6.QtCore import Qt, pyqtSignal as Signal
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        SubtitleLabel, CaptionLabel, BodyLabel,
        PasswordLineEdit, LineEdit, ComboBox, PrimaryPushButton, PushButton,
        FluentIcon as FIF, InfoBar, InfoBarPosition
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QLabel, QWidget, QTabWidget
        )
        from PySide6.QtCore import Qt, Signal
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            SubtitleLabel, CaptionLabel, BodyLabel,
            PasswordLineEdit, LineEdit, ComboBox, PrimaryPushButton, PushButton,
            FluentIcon as FIF, InfoBar, InfoBarPosition
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m5_mt.azure_engine import AzureTranslator
from src.m5_mt.deepl_engine import DeepLTranslator
from src.m5_mt.libre_engine import LibreTranslatorEngine
from src.core.config import AppConfig


if PYQT6_AVAILABLE:
    class CloudMTConfigDialog(QDialog):
        """Hộp thoại thiết lập thông tin xác thực các dịch vụ dịch đám mây: Azure, DeepL, LibreTranslate."""
        credentials_saved = Signal(str, str)  # (azure_key, azure_region) - giữ tương thích ngược
        all_credentials_saved = Signal(dict)

        def __init__(self, config: AppConfig, parent=None):
            super().__init__(parent)
            self.config = config
            self.setWindowTitle("⚙️ Cấu hình Dịch Thuật Đám Mây (Cloud & API MT)")
            self.setFixedWidth(520)
            self._init_ui()

        def _init_ui(self):
            main_layout = QVBoxLayout(self)
            main_layout.setContentsMargins(20, 18, 20, 18)
            main_layout.setSpacing(12)

            # Tiêu đề
            lbl_title = SubtitleLabel("Cấu hình Dịch Thuật Đám Mây & Server")
            lbl_title.setFont(QFont("Roboto", 12, getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))))
            main_layout.addWidget(lbl_title)

            lbl_sub = CaptionLabel(
                "Thiết lập khóa API và kết nối cho Microsoft Azure, DeepL Free và LibreTranslate.\n"
                "Các khóa được lưu an toàn cục bộ qua OS Keyring (Credential Manager) và tự động đồng bộ khi xuất thành app."
            )
            main_layout.addWidget(lbl_sub)
            main_layout.addSpacing(4)

            # Tab điều khiển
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

            # Tab 1: Microsoft Azure
            self.tab_azure = QWidget()
            self._build_azure_tab(self.tab_azure)
            self.tabs.addTab(self.tab_azure, "Azure Translator")

            # Tab 2: DeepL Free
            self.tab_deepl = QWidget()
            self._build_deepl_tab(self.tab_deepl)
            self.tabs.addTab(self.tab_deepl, "DeepL Free")

            # Tab 3: LibreTranslate
            self.tab_libre = QWidget()
            self._build_libre_tab(self.tab_libre)
            self.tabs.addTab(self.tab_libre, "LibreTranslate")

            main_layout.addWidget(self.tabs)
            main_layout.addSpacing(8)

            # Cụm nút Lưu & Hủy
            btn_row = QHBoxLayout()
            btn_row.addStretch()

            self.btn_cancel = PushButton("Hủy")
            self.btn_cancel.setFixedHeight(32)
            self.btn_cancel.clicked.connect(self.reject)
            btn_row.addWidget(self.btn_cancel)

            self.btn_save = PrimaryPushButton(FIF.SAVE, "Lưu toàn bộ cấu hình")
            self.btn_save.setFixedHeight(32)
            self.btn_save.clicked.connect(self._on_save_all)
            btn_row.addWidget(self.btn_save)

            main_layout.addLayout(btn_row)

        def _build_azure_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "Gói F0 miễn phí 2.000.000 ký tự / tháng.\n"
                "Đăng ký tại portal.azure.com ➔ Azure AI Translator ➔ Keys and Endpoint."
            )
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("Azure Translator Key (Key 1 / Key 2):"))
            self.txt_azure_key = PasswordLineEdit()
            self.txt_azure_key.setPlaceholderText("Dán 32 ký tự hex của Azure Key...")
            self.txt_azure_key.setText(self.config.mt.azure_key)
            self.txt_azure_key.setFixedHeight(34)
            layout.addWidget(self.txt_azure_key)

            layout.addWidget(BodyLabel("Khu vực dịch vụ (Location / Region):"))
            self.cb_azure_region = ComboBox()
            self.cb_azure_region.setFixedHeight(34)
            regions = [
                ("eastasia (Đông Á - Khuyên dùng cho Việt Nam)", "eastasia"),
                ("southeastasia (Đông Nam Á)", "southeastasia"),
                ("global (Toàn cầu)", "global"),
                ("japaneast (Nhật Bản)", "japaneast"),
                ("koreacentral (Hàn Quốc)", "koreacentral"),
                ("westeurope (Tây Âu)", "westeurope"),
                ("centralus (Trung Hoa Kỳ)", "centralus")
            ]
            for label, code in regions:
                self.cb_azure_region.addItem(label, userData=code)

            current_reg = self.config.mt.azure_region or "eastasia"
            for i in range(self.cb_azure_region.count()):
                if self.cb_azure_region.itemData(i) == current_reg:
                    self.cb_azure_region.setCurrentIndex(i)
                    break
            layout.addWidget(self.cb_azure_region)

            test_row = QHBoxLayout()
            self.btn_azure_test = PushButton(FIF.SEND, "Kiểm tra kết nối Azure")
            self.btn_azure_test.setFixedHeight(32)
            self.btn_azure_test.clicked.connect(self._on_test_azure)
            test_row.addWidget(self.btn_azure_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            self.lbl_azure_status = CaptionLabel("")
            self.lbl_azure_status.setWordWrap(True)
            layout.addWidget(self.lbl_azure_status)
            layout.addStretch()

        def _build_deepl_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "Gói DeepL API Free miễn phí 500.000 ký tự / tháng.\n"
                "Đăng ký tại deepl.com/pro-api. Lưu ý: DeepL hiện chưa hỗ trợ tiếng Việt (vi)."
            )
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("DeepL Authentication Key (Auth Key):"))
            self.txt_deepl_key = PasswordLineEdit()
            self.txt_deepl_key.setPlaceholderText("Dán khóa API đuôi :fx (ví dụ: xxxx-xxxx:fx)...")
            self.txt_deepl_key.setText(self.config.mt.deepl_key)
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

        def _build_libre_tab(self, widget: QWidget):
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)

            lbl_desc = CaptionLabel(
                "LibreTranslate: Engine dịch máy mã nguồn mở tự do.\n"
                "Hỗ trợ máy chủ cục bộ (http://localhost:5000) hoặc các mirror công cộng."
            )
            layout.addWidget(lbl_desc)

            layout.addWidget(BodyLabel("Địa chỉ máy chủ (Server URL):"))
            self.txt_libre_url = LineEdit()
            self.txt_libre_url.setPlaceholderText("http://localhost:5000 hoặc https://libretranslate.com")
            self.txt_libre_url.setText(self.config.mt.libre_url or "https://libretranslate.com")
            self.txt_libre_url.setFixedHeight(34)
            layout.addWidget(self.txt_libre_url)

            layout.addWidget(BodyLabel("API Key (Tùy chọn nếu server yêu cầu):"))
            self.txt_libre_key = PasswordLineEdit()
            self.txt_libre_key.setPlaceholderText("Bỏ trống nếu chạy local hoặc server miễn phí...")
            self.txt_libre_key.setText(self.config.mt.libre_key)
            self.txt_libre_key.setFixedHeight(34)
            layout.addWidget(self.txt_libre_key)

            test_row = QHBoxLayout()
            self.btn_libre_test = PushButton(FIF.SEND, "Kiểm tra kết nối LibreTranslate")
            self.btn_libre_test.setFixedHeight(32)
            self.btn_libre_test.clicked.connect(self._on_test_libre)
            test_row.addWidget(self.btn_libre_test)
            test_row.addStretch()
            layout.addLayout(test_row)

            self.lbl_libre_status = CaptionLabel("")
            self.lbl_libre_status.setWordWrap(True)
            layout.addWidget(self.lbl_libre_status)
            layout.addStretch()

        def _on_test_azure(self):
            key = self.txt_azure_key.text().strip()
            region = str(self.cb_azure_region.currentData() or "eastasia")

            if not key:
                self.lbl_azure_status.setText("⚠️ Vui lòng nhập Azure Key trước khi kiểm tra.")
                self.lbl_azure_status.setStyleSheet("color: #f59e0b;")
                return

            self.btn_azure_test.setEnabled(False)
            self.lbl_azure_status.setText("⏳ Đang gửi request kiểm tra tới Azure...")
            self.lbl_azure_status.setStyleSheet("color: #38bdf8;")

            tester = AzureTranslator(api_key=key, region=region)
            ok, msg = tester.test_connection()
            self.btn_azure_test.setEnabled(True)

            if ok:
                self.lbl_azure_status.setText(f"✅ {msg}")
                self.lbl_azure_status.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                self.lbl_azure_status.setText(f"❌ {msg}")
                self.lbl_azure_status.setStyleSheet("color: #ef4444;")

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

        def _on_test_libre(self):
            url = self.txt_libre_url.text().strip()
            key = self.txt_libre_key.text().strip()

            if not url:
                self.lbl_libre_status.setText("⚠️ Vui lòng nhập Server URL trước khi kiểm tra.")
                self.lbl_libre_status.setStyleSheet("color: #f59e0b;")
                return

            self.btn_libre_test.setEnabled(False)
            self.lbl_libre_status.setText("⏳ Đang gửi request kiểm tra tới LibreTranslate...")
            self.lbl_libre_status.setStyleSheet("color: #38bdf8;")

            tester = LibreTranslatorEngine(api_url=url, api_key=key)
            ok, msg = tester.test_connection()
            self.btn_libre_test.setEnabled(True)

            if ok:
                self.lbl_libre_status.setText(f"✅ {msg}")
                self.lbl_libre_status.setStyleSheet("color: #10b981; font-weight: bold;")
            else:
                self.lbl_libre_status.setText(f"❌ {msg}")
                self.lbl_libre_status.setStyleSheet("color: #ef4444;")

        def _on_save_all(self):
            azure_key = self.txt_azure_key.text().strip()
            azure_region = str(self.cb_azure_region.currentData() or "eastasia")
            deepl_key = self.txt_deepl_key.text().strip()
            libre_url = self.txt_libre_url.text().strip() or "https://libretranslate.com"
            libre_key = self.txt_libre_key.text().strip()

            # Lưu vào config
            self.config.mt.azure_key = azure_key
            self.config.mt.azure_region = azure_region
            self.config.mt.deepl_key = deepl_key
            self.config.mt.libre_url = libre_url
            self.config.mt.libre_key = libre_key
            self.config.save_user_settings()

            # Phát signals
            self.credentials_saved.emit(azure_key, azure_region)
            self.all_credentials_saved.emit({
                "azure_key": azure_key,
                "azure_region": azure_region,
                "deepl_key": deepl_key,
                "libre_url": libre_url,
                "libre_key": libre_key
            })
            self.accept()


    # Bí danh tương thích ngược
    AzureConfigDialog = CloudMTConfigDialog

else:
    class CloudMTConfigDialog: pass
    AzureConfigDialog = CloudMTConfigDialog
