"""
Component hiển thị bản tóm tắt hội thoại định kỳ (Gemini AI) có thể thu gọn/mở rộng.
"""

try:
    from PyQt6.QtWidgets import (
        QVBoxLayout, QHBoxLayout, QLabel, QApplication
    )
    from PyQt6.QtCore import Qt, pyqtSignal as Signal
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        CardWidget, StrongBodyLabel, TransparentToolButton, SwitchButton, TextEdit,
        FluentIcon as FIF, InfoBar, InfoBarPosition
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QVBoxLayout, QHBoxLayout, QLabel, QApplication
        )
        from PySide6.QtCore import Qt, Signal
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            CardWidget, StrongBodyLabel, TransparentToolButton, SwitchButton, TextEdit,
            FluentIcon as FIF, InfoBar, InfoBarPosition
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import get_theme_palette, get_scrollbar_qss


if PYQT6_AVAILABLE:
    class SummaryPanel(CardWidget):
        """Thẻ hiển thị tóm tắt nội dung chính hội thoại theo chu kỳ 30-45s."""

        summarize_now_clicked = Signal()
        auto_summary_toggled = Signal(bool)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self._collapsed = True
            self._summary_text = ""
            self._last_state_type = "idle"
            self._init_ui()
            self.set_collapsed(True)
            self.set_theme("dark")

        def _init_ui(self):
            root = QVBoxLayout(self)
            root.setContentsMargins(12, 8, 12, 8)
            root.setSpacing(6)

            hdr = QHBoxLayout()
            hdr.setContentsMargins(0, 0, 0, 0)
            hdr.setSpacing(8)

            self.lbl_title = StrongBodyLabel("TÓM TẮT HỘI THOẠI (GEMINI)", self)
            self.lbl_title.setFixedHeight(24)
            hdr.addWidget(self.lbl_title)

            self.lbl_status = QLabel("Chờ câu thoại...", self)
            f_status = QFont("Roboto", 8)
            f_status.setPixelSize(11)
            self.lbl_status.setFont(f_status)
            self.lbl_status.setFixedHeight(20)
            hdr.addWidget(self.lbl_status)

            hdr.addStretch(1)

            self.switch_auto_summary = SwitchButton(self)
            self.switch_auto_summary.setOnText("Tự động")
            self.switch_auto_summary.setOffText("Tắt")
            self.switch_auto_summary.setChecked(True)
            self.switch_auto_summary.setToolTip("Bật / tắt chế độ tự động tóm tắt hội thoại định kỳ")
            self.switch_auto_summary.checkedChanged.connect(self._on_auto_summary_toggled)
            hdr.addWidget(self.switch_auto_summary)

            self.btn_summarize_now = TransparentToolButton(FIF.QUICK_NOTE, self)
            self.btn_summarize_now.setFixedSize(26, 26)
            self.btn_summarize_now.setToolTip("Tóm tắt ngay các câu thoại hiện có")
            self.btn_summarize_now.clicked.connect(self.summarize_now_clicked.emit)
            hdr.addWidget(self.btn_summarize_now)

            self.btn_copy = TransparentToolButton(FIF.COPY, self)
            self.btn_copy.setFixedSize(26, 26)
            self.btn_copy.setToolTip("Sao chép bản tóm tắt")
            self.btn_copy.clicked.connect(self.copy_summary)
            hdr.addWidget(self.btn_copy)

            self.btn_toggle = TransparentToolButton(FIF.CHEVRON_RIGHT, self)
            self.btn_toggle.setFixedSize(26, 26)
            self.btn_toggle.setToolTip("Mở rộng khung tóm tắt")
            self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_toggle.clicked.connect(self._toggle_collapse)
            hdr.addWidget(self.btn_toggle)

            root.addLayout(hdr)

            self.txt_summary = TextEdit(self)
            self.txt_summary.setReadOnly(True)
            self.txt_summary.setMinimumHeight(68)
            self.txt_summary.setMaximumHeight(115)
            self.txt_summary.setPlaceholderText(
                "Nội dung tóm tắt các ý chính từ người nói sẽ tự động cập nhật mỗi 30-45 giây (tự ngắt khi im lặng)..."
            )
            f_body = QFont("Roboto", 9)
            f_body.setPixelSize(12)
            self.txt_summary.setFont(f_body)
            root.addWidget(self.txt_summary)

        def _on_auto_summary_toggled(self, checked: bool):
            self.set_status("Chờ câu thoại..." if checked else "Đã tắt tự động tóm tắt", "idle" if checked else "skipped")
            self.auto_summary_toggled.emit(bool(checked))

        def set_auto_summary_enabled(self, enabled: bool):
            self.switch_auto_summary.blockSignals(True)
            self.switch_auto_summary.setChecked(bool(enabled))
            self.switch_auto_summary.blockSignals(False)
            if not enabled:
                self.set_status("Đã tắt tự động tóm tắt", "skipped")
            elif self.lbl_status.text() == "Đã tắt tự động tóm tắt":
                self.set_status("Chờ câu thoại...", "idle")

        def set_collapsed(self, collapsed: bool):
            """Thu gọn hoặc mở rộng phần nội dung tóm tắt Gemini trên giao diện."""
            self._collapsed = bool(collapsed)
            self.txt_summary.setVisible(not self._collapsed)
            self.btn_toggle.setIcon(FIF.CHEVRON_RIGHT if self._collapsed else FIF.CHEVRON_DOWN_MED)
            self.btn_toggle.setToolTip("Mở rộng khung tóm tắt" if self._collapsed else "Thu gọn khung tóm tắt")
            self.updateGeometry()

        def _toggle_collapse(self):
            self.set_collapsed(not self._collapsed)

        def set_summary(self, text: str, meta: dict = None):
            self._summary_text = (text or "").strip()
            self.txt_summary.setPlainText(self._summary_text)
            if meta and meta.get("updated_at"):
                cnt = meta.get("total_count", meta.get("batch_count", 0))
                self.set_status(f"Cập nhật lúc {meta['updated_at']} ({cnt} câu)", "idle")

        def get_summary_text(self) -> str:
            return self._summary_text

        def set_status(self, text: str, state_type: str = "idle"):
            self._last_state_type = state_type
            self.lbl_status.setText(text)
            pal = get_theme_palette(self.current_theme)
            color_map = {
                "running": "#38bdf8" if self.current_theme == "dark" else "#0284c7",
                "skipped": "#f59e0b" if self.current_theme == "dark" else "#d97706",
                "error": "#f87171" if self.current_theme == "dark" else "#dc2626",
                "idle": pal["text_secondary"],
            }
            fg = color_map.get(state_type, pal["text_secondary"])
            self.lbl_status.setStyleSheet(
                f"color: {fg}; background: {pal['card_inner_bg']}; "
                f"border: 1px solid {pal['border']}; border-radius: 6px; padding: 1px 8px;"
            )

        def clear(self):
            self._summary_text = ""
            self.txt_summary.clear()
            self.set_status("Chờ câu thoại...", "idle")

        def copy_summary(self):
            if not self._summary_text:
                return
            cb = QApplication.clipboard()
            if cb:
                cb.setText(self._summary_text)
                InfoBar.success(
                    title="Đã sao chép",
                    content="Đã sao chép bản tóm tắt hội thoại vào clipboard.",
                    isClosable=True,
                    position=InfoBarPosition.TOP_RIGHT,
                    duration=2000,
                    parent=self.window(),
                )

        def set_theme(self, theme_name: str):
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)
            sb_qss = get_scrollbar_qss(self.current_theme)
            self.lbl_title.setStyleSheet(f"color: {pal['text_primary']}; background: transparent;")
            self.txt_summary.setStyleSheet(
                f"TextEdit {{ background-color: {pal['card_inner_bg']}; color: {pal['text_primary']}; "
                f"border: 1px solid {pal['border']}; border-radius: 6px; padding: 6px 8px; }}"
                + sb_qss
            )
            self.set_status(self.lbl_status.text() or "Chờ câu thoại...", self._last_state_type)
else:
    class SummaryPanel:
        pass

