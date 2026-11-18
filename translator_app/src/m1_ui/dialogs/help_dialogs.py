"""
Hộp thoại Hướng dẫn sử dụng (GuideDialog) trình bày trực quan theo từng bước thao tác.
Hỗ trợ đồng bộ theme Sáng/Tối và bố cục thực tế của ứng dụng AI Audio Translator.
"""

try:
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QScrollArea, QWidget
    )
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        SubtitleLabel, StrongBodyLabel, CaptionLabel, BodyLabel, PrimaryPushButton
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QScrollArea, QWidget
        )
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            SubtitleLabel, StrongBodyLabel, CaptionLabel, BodyLabel, PrimaryPushButton
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import get_theme_palette, get_scrollbar_qss, apply_fluent_theme_overrides


GUIDE_STEPS = [
    (
        "1",
        "Chọn thiết bị Âm thanh & Mô hình AI (Thanh Cài đặt phía trên)",
        "• Chọn Micro đầu vào (microphone thật của bạn) và Đầu ra / Mic ảo PipeWire. Bấm nút quét lại hoặc nhấn F5 nếu mới cắm thêm tai nghe/mic.\n"
        "• Chọn cặp Ngôn ngữ nguồn ➔ Ngôn ngữ đích (bấm ⇄ hoặc Ctrl+T để đảo chiều nhanh).\n"
        "• Chọn mô hình Nhận diện giọng nói (ASR), Dịch văn bản (Translator) và Mô hình TTS / Giọng đọc; bấm biểu tượng loa để nghe thử giọng.\n"
        "• Nếu dùng dịch/TTS đám mây (DeepL, Google Cloud, ElevenLabs), thiết lập API Key tại mục Cấu hình API Đám Mây ở thanh bên trái (lưu trong OS Keyring)."
    ),
    (
        "2",
        "Kết nối vào ứng dụng gọi video (Meet, Zoom, Discord, Teams...)",
        "• Mở phần Cài đặt âm thanh (Audio Settings) của ứng dụng hội thoại đang họp.\n"
        "• Chọn Microphone đầu vào là cổng Mic ảo PipeWire vừa thiết lập ở Bước 1 để đầu bên kia nghe trực tiếp giọng nói đã được dịch."
    ),
    (
        "3",
        "Bắt đầu dịch & Theo dõi hội thoại song song",
        "• Bấm nút ▶ (Bắt đầu) trên thanh trạng thái để bắt đầu thu và dịch thời gian thực; có thể Tạm dừng (⏸), Dừng (⏹), Tắt Mic (🎙), Lưu nhật ký (Ctrl+S) hoặc Xóa hội thoại (🗑).\n"
        "• Khung KẾT QUẢ ASR (NGUỒN) và KẾT QUẢ DỊCH (ĐÍCH) hiển thị từng câu khớp hàng, tự cuộn đồng bộ và đính kèm thời gian xử lý.\n"
        "• Quan sát mục TRẠNG THÁI: khi xử lý chậm hoặc xảy ra lỗi API/thiết bị, nhãn cảnh báo sẽ hiện ngay bên cạnh trạng thái."
    ),
    (
        "4",
        "Thu nhỏ sang Cửa sổ nổi (PiP) khi đang gọi video",
        "• Bấm nút Thu nhỏ (—) trên thanh tiêu đề để chuyển sang cửa sổ nổi gọn nhẹ luôn nằm trên cùng, hiển thị trạng thái, 1–2 câu dịch mới nhất (gồm cả câu đang dịch) và bộ nút điều khiển.\n"
        "• Giữ chuột vào vùng viền/khung chữ của cửa sổ nhỏ để kéo sang vị trí thuận tiện; bấm Mở rộng để quay lại giao diện đầy đủ.\n"
        "• Trong Cài đặt ứng dụng ở thanh bên trái, bạn có thể bật hoặc tắt hộp thoại cảnh báo khi bấm nút × trên cửa sổ nhỏ."
    ),
]

SHORTCUT_ITEMS = [
    ("Ctrl + T", "Đảo ngôn ngữ"),
    ("Ctrl + S", "Lưu nhật ký"),
    ("F5", "Quét lại thiết bị"),
    ("F1", "Mở hướng dẫn"),
    ("Ctrl + Q", "Thoát ứng dụng"),
]


if PYQT6_AVAILABLE:
    Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))
    Qt_AlignTop = getattr(Qt.AlignmentFlag, "AlignTop", getattr(Qt, "AlignTop", None))
    Qt_NoFrame = getattr(QFrame.Shape, "NoFrame", getattr(QFrame, "NoFrame", None))

    class GuideDialog(QDialog):
        """Hộp thoại hướng dẫn sử dụng chi tiết theo 4 bước thao tác."""

        def __init__(self, theme_name: str = "dark", parent=None):
            super().__init__(parent)
            self.current_theme = (theme_name or "dark").lower()
            self.setWindowTitle("Hướng dẫn sử dụng - AI Audio Translator")
            self.resize(620, 520)
            self.setMinimumSize(540, 440)
            self._init_ui()
            self._apply_theme()

        def _init_ui(self):
            pal = get_theme_palette(self.current_theme)
            root = QVBoxLayout(self)
            root.setContentsMargins(20, 18, 20, 16)
            root.setSpacing(12)

            lbl_title = SubtitleLabel("Hướng dẫn sử dụng nhanh", self)
            lbl_title.setFont(QFont("Roboto", 13, getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))))
            root.addWidget(lbl_title)

            self.lbl_intro = CaptionLabel(
                "Thực hiện theo 4 bước dưới đây để dịch giọng nói thời gian thực và phát trực tiếp vào cuộc họp.",
                self
            )
            self.lbl_intro.setWordWrap(True)
            root.addWidget(self.lbl_intro)

            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            if Qt_NoFrame is not None:
                scroll.setFrameShape(Qt_NoFrame)
            scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

            content_widget = QWidget(scroll)
            content_widget.setStyleSheet("background: transparent;")
            steps_layout = QVBoxLayout(content_widget)
            steps_layout.setContentsMargins(0, 2, 4, 2)
            steps_layout.setSpacing(10)

            self._step_cards = []
            self._step_badges = []
            self._step_descs = []

            for num, heading, body in GUIDE_STEPS:
                card = QFrame(content_widget)
                card.setObjectName("guideStepCard")
                c_layout = QHBoxLayout(card)
                c_layout.setContentsMargins(12, 10, 12, 10)
                c_layout.setSpacing(10)

                badge = QLabel(num, card)
                badge.setFixedSize(24, 24)
                if Qt_AlignCenter is not None:
                    badge.setAlignment(Qt_AlignCenter)

                badge_col = QVBoxLayout()
                badge_col.setContentsMargins(0, 1, 0, 0)
                badge_col.addWidget(badge)
                badge_col.addStretch(1)
                c_layout.addLayout(badge_col)

                text_col = QVBoxLayout()
                text_col.setContentsMargins(0, 0, 0, 0)
                text_col.setSpacing(4)
                lbl_head = StrongBodyLabel(heading, card)
                lbl_head.setWordWrap(True)
                lbl_body = BodyLabel(body, card)
                lbl_body.setWordWrap(True)
                lbl_body.setStyleSheet(f"color: {pal['text_secondary']}; font-size: 12px;")
                text_col.addWidget(lbl_head)
                text_col.addWidget(lbl_body)
                c_layout.addLayout(text_col, stretch=1)

                steps_layout.addWidget(card)
                self._step_cards.append(card)
                self._step_badges.append(badge)
                self._step_descs.append(lbl_body)

            steps_layout.addStretch(1)
            scroll.setWidget(content_widget)
            root.addWidget(scroll, stretch=1)

            # Thanh phím tắt gọn gàng ở chân hộp thoại
            self.shortcut_bar = QFrame(self)
            self.shortcut_bar.setObjectName("guideShortcutBar")
            sc_layout = QHBoxLayout(self.shortcut_bar)
            sc_layout.setContentsMargins(12, 8, 12, 8)
            sc_layout.setSpacing(8)

            self.lbl_sc_title = CaptionLabel("PHÍM TẮT:", self.shortcut_bar)
            self.lbl_sc_title.setStyleSheet("font-weight: bold;")
            sc_layout.addWidget(self.lbl_sc_title)

            self._sc_labels = []
            for key_str, desc_str in SHORTCUT_ITEMS:
                chip = QLabel(f"{key_str}  {desc_str}", self.shortcut_bar)
                sc_layout.addWidget(chip)
                self._sc_labels.append(chip)
            sc_layout.addStretch(1)
            root.addWidget(self.shortcut_bar)

            btn_row = QHBoxLayout()
            btn_row.addStretch(1)
            self.btn_ok = PrimaryPushButton("Đã hiểu", self)
            self.btn_ok.setMinimumWidth(110)
            self.btn_ok.clicked.connect(self.accept)
            btn_row.addWidget(self.btn_ok)
            root.addLayout(btn_row)

        def _apply_theme(self):
            pal = get_theme_palette(self.current_theme)
            self.setStyleSheet(f"QDialog {{ background-color: {pal['window_bg']}; }} {get_scrollbar_qss(self.current_theme)}")
            apply_fluent_theme_overrides(self, self.current_theme)
            self.lbl_intro.setStyleSheet(f"color: {pal['text_secondary']};")

            card_qss = (
                f"QFrame#guideStepCard {{ "
                f"background-color: {pal['card_bg']}; border: 1px solid {pal['border']}; border-radius: 8px; }}"
            )
            badge_qss = (
                f"background-color: {pal['badge_bg']}; color: {pal['accent']}; "
                f"border: 1px solid {pal['border']}; border-radius: 12px; "
                f"font-size: 11px; font-weight: bold;"
            )
            desc_qss = f"color: {pal['text_secondary']}; font-size: 12px;"
            for card, badge, desc in zip(self._step_cards, self._step_badges, self._step_descs):
                card.setStyleSheet(card_qss)
                badge.setStyleSheet(badge_qss)
                desc.setStyleSheet(desc_qss)

            self.shortcut_bar.setStyleSheet(
                f"QFrame#guideShortcutBar {{ "
                f"background-color: {pal['card_inner_bg']}; border: 1px solid {pal['border']}; border-radius: 8px; }}"
            )
            self.lbl_sc_title.setStyleSheet(f"color: {pal['text_secondary']}; font-weight: bold; font-size: 10px;")
            chip_qss = (
                f"background-color: {pal['badge_bg']}; color: {pal['badge_fg']}; "
                f"border-radius: 5px; padding: 2px 6px; font-size: 10px;"
            )
            for chip in self._sc_labels:
                chip.setStyleSheet(chip_qss)


def show_guide_dialog(parent=None):
    """Hiển thị hộp thoại Hướng dẫn sử dụng."""
    if PYQT6_AVAILABLE and parent is not None:
        theme = getattr(parent, "current_theme", "dark")
        dlg = GuideDialog(theme_name=theme, parent=parent)
        dlg.exec()
        return dlg
    lines = ["[Hướng dẫn sử dụng]"]
    for num, heading, body in GUIDE_STEPS:
        lines.append(f"{num}. {heading}\n{body}")
    print("\n\n".join(lines))
    return None
