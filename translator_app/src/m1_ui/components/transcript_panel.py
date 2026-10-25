"""
Component hiển thị văn bản nhận diện (ASR) và bản dịch (TTS) chuẩn translator.py.
Sử dụng PyQt6/PySide6, CardWidget, PlainTextEdit, StrongBodyLabel, TransparentToolButton.
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QApplication
    from PyQt6.QtCore import Qt
    from qfluentwidgets import (
        CardWidget, PlainTextEdit, StrongBodyLabel,
        TransparentToolButton, FluentIcon as FIF,
        InfoBar, InfoBarPosition, isDarkTheme
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QApplication
        from PySide6.QtCore import Qt
        from qfluentwidgets import (
            CardWidget, PlainTextEdit, StrongBodyLabel,
            TransparentToolButton, FluentIcon as FIF,
            InfoBar, InfoBarPosition, isDarkTheme
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))
Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))

if PYQT6_AVAILABLE:
    class TranscriptPanel(QWidget):
        """Khung Cột Phải hiển thị song song Card ASR và Card TTS chuẩn translator.py."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self._init_ui()

        def _init_ui(self):
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(7)

            # 3. Card Văn bản gốc (ASR - faster-whisper)
            self.asr_card = CardWidget()
            self.card_asr = self.asr_card
            asr_layout = QVBoxLayout(self.asr_card)
            asr_layout.setContentsMargins(12, 8, 12, 8)
            asr_layout.setSpacing(4)

            asr_hdr = QHBoxLayout()
            self.lbl_asr_title = StrongBodyLabel("VĂN BẢN GỐC (ASR)")
            self.badge_src_lang = QLabel("VI")
            self.badge_src_lang.setAlignment(Qt_AlignCenter)
            self.badge_src_lang.setFixedSize(28, 18)
            self.badge_src = self.badge_src_lang

            self.btn_copy_asr = TransparentToolButton(FIF.COPY)
            self.btn_copy_asr.setFixedSize(24, 24)
            self.btn_copy_asr.setToolTip("Sao chép văn bản gốc")
            self.btn_copy_asr.clicked.connect(self.copy_asr)

            asr_hdr.addWidget(self.lbl_asr_title)
            asr_hdr.addStretch()
            asr_hdr.addWidget(self.badge_src_lang)
            asr_hdr.addWidget(self.btn_copy_asr)
            asr_layout.addLayout(asr_hdr)

            self.txt_asr = PlainTextEdit()
            self.txt_asr.setReadOnly(True)
            self.txt_asr.setPlaceholderText("Văn bản nhận diện giọng nói (ASR M4) sẽ xuất hiện tại đây...")
            self.txt_asr.setMinimumHeight(68)
            asr_layout.addWidget(self.txt_asr)
            layout.addWidget(self.asr_card, 1)

            # 4. Card Bản dịch văn bản (M5 - Translation)
            self.tts_card = CardWidget()
            self.card_tgt = self.tts_card
            tts_layout = QVBoxLayout(self.tts_card)
            tts_layout.setContentsMargins(12, 8, 12, 8)
            tts_layout.setSpacing(4)

            tts_hdr = QHBoxLayout()
            self.lbl_tts_title = StrongBodyLabel("BẢN DỊCH VĂN BẢN (M5 - Translation)")
            self.badge_tgt_lang = QLabel("EN")
            self.badge_tgt_lang.setAlignment(Qt_AlignCenter)
            self.badge_tgt_lang.setFixedSize(28, 18)
            self.badge_tgt = self.badge_tgt_lang

            self.btn_copy_tts = TransparentToolButton(FIF.COPY)
            self.btn_copy_tts.setFixedSize(24, 24)
            self.btn_copy_tts.setToolTip("Sao chép bản dịch")
            self.btn_copy_tts.clicked.connect(self.copy_tgt)

            tts_hdr.addWidget(self.lbl_tts_title)
            tts_hdr.addStretch()
            tts_hdr.addWidget(self.badge_tgt_lang)
            tts_hdr.addWidget(self.btn_copy_tts)
            tts_layout.addLayout(tts_hdr)

            self.txt_tts = PlainTextEdit()
            self.txt_tts.setReadOnly(True)
            self.txt_tts.setPlaceholderText("Bản dịch từ Module 5 sẽ xuất hiện tại đây...")
            self.txt_tts.setMinimumHeight(68)
            tts_layout.addWidget(self.txt_tts)
            layout.addWidget(self.tts_card, 1)

            self.set_theme("dark")

        def set_theme(self, theme_name: str):
            """Đồng bộ style huy hiệu ngôn ngữ theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            pill_style = (
                f"background-color: {pal['badge_bg']}; color: {pal['badge_fg']}; "
                f"border-radius: 9px; padding: 1px 8px; font-size: 10px; font-weight: bold;"
            )
            self.badge_src_lang.setStyleSheet(pill_style)
            self.badge_tgt_lang.setStyleSheet(pill_style)

        def append_transcript(self, src: str, tgt: str = ""):
            """
            Cập nhật liên tục văn bản nhận diện được.
            Không ghi đè dữ liệu cũ, tự động xuống dòng (\n) giữa những đoạn câu nói ngắt quãng.
            Chỉ reset khi người dùng chủ động nhấn nút Xóa (clear).
            """
            if src and src.strip():
                clean_src = src.strip()
                cur_asr = self.txt_asr.toPlainText().strip()
                if cur_asr:
                    new_asr = f"{cur_asr}\n{clean_src}"
                else:
                    new_asr = clean_src
                self.txt_asr.setPlainText(new_asr)
                sb = self.txt_asr.verticalScrollBar()
                if sb:
                    sb.setValue(sb.maximum())

            if tgt and tgt.strip():
                clean_tgt = tgt.strip()
                cur_tts = self.txt_tts.toPlainText().strip()
                if cur_tts:
                    new_tts = f"{cur_tts}\n{clean_tgt}"
                else:
                    new_tts = clean_tgt
                self.txt_tts.setPlainText(new_tts)
                sb = self.txt_tts.verticalScrollBar()
                if sb:
                    sb.setValue(sb.maximum())

        def set_transcripts(self, src: str, tgt: str = ""):
            """Chuyển tiếp sang append_transcript để đảm bảo update liên tục và xuống dòng giữa các đoạn."""
            self.append_transcript(src, tgt)

        def set_source_badge(self, lang_code: str):
            """Cập nhật huy hiệu ngôn ngữ nguồn."""
            self.badge_src_lang.setText(lang_code.upper())

        def set_target_badge(self, lang_code: str):
            """Cập nhật huy hiệu ngôn ngữ đích."""
            self.badge_tgt_lang.setText(lang_code.upper())

        def copy_asr(self):
            """Sao chép văn bản gốc vào clipboard."""
            text = self.txt_asr.toPlainText().strip()
            if text:
                QApplication.clipboard().setText(text)
                self._notify("Đã sao chép vào bộ nhớ tạm (Clipboard).")

        def copy_tgt(self):
            """Sao chép bản dịch vào clipboard."""
            text = self.txt_tts.toPlainText().strip()
            if text:
                QApplication.clipboard().setText(text)
                self._notify("Đã sao chép vào bộ nhớ tạm (Clipboard).")

        def _notify(self, message: str):
            win = self.window()
            InfoBar.success(
                title="Thông báo",
                content=message,
                orient=Qt_Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=2000,
                parent=win if win else self
            )

        def clear(self):
            """Xóa trắng nội dung văn bản."""
            self.txt_asr.clear()
            self.txt_tts.clear()

        def get_asr_text(self) -> str:
            """Lấy văn bản gốc nhận dạng ASR."""
            return self.txt_asr.toPlainText().strip()

        def get_tts_text(self) -> str:
            """Lấy bản dịch phát TTS."""
            return self.txt_tts.toPlainText().strip()
else:
    class TranscriptPanel: pass
