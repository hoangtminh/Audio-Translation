"""
Hộp thoại Cài đặt Ứng dụng & Cảnh báo xác nhận khi thoát từ Cửa sổ Thu gọn.
"""

try:
    from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout
    from PyQt6.QtCore import pyqtSignal as Signal
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        CardWidget, SubtitleLabel, StrongBodyLabel, CaptionLabel, BodyLabel,
        SwitchButton, CheckBox, ComboBox, PrimaryPushButton, PushButton
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout
        from PySide6.QtCore import Signal
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            CardWidget, SubtitleLabel, StrongBodyLabel, CaptionLabel, BodyLabel,
            SwitchButton, CheckBox, ComboBox, PrimaryPushButton, PushButton
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.core.config import AppConfig
from src.m1_ui.styles import (
    get_theme_palette,
    get_tooltip_qss,
    apply_fluent_theme_overrides,
    install_fluent_tooltips,
)


if PYQT6_AVAILABLE:
    class AppSettingsDialog(QDialog):
        """Hộp thoại cài đặt chung của ứng dụng (bật/tắt cảnh báo khi thoát từ cửa sổ thu gọn)."""

        SUMMARY_INTERVALS = (30, 35, 40, 45)
        settings_saved = Signal(dict)

        def __init__(self, config: AppConfig, theme_name: str = "dark", parent=None):
            super().__init__(parent)
            self.config = config
            self.current_theme = theme_name.lower()
            self.setWindowTitle("Cài đặt ứng dụng")
            self.setFixedWidth(540)
            self._init_ui()
            self._apply_theme()

        def _make_setting_card(self, title: str, description: str, checked: bool):
            card = CardWidget(self)
            card.setObjectName("appSettingCard")
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(14, 12, 14, 12)
            card_layout.setSpacing(12)

            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(4)

            lbl_opt = StrongBodyLabel(title, card)
            lbl_opt.setWordWrap(True)
            lbl_desc = CaptionLabel(description, card)
            lbl_desc.setWordWrap(True)
            text_col.addWidget(lbl_opt)
            text_col.addWidget(lbl_desc)
            card_layout.addLayout(text_col, stretch=1)

            switch = SwitchButton(card)
            switch.setChecked(checked)
            card_layout.addWidget(switch, stretch=0)
            return card, text_col, lbl_desc, switch

        def _init_ui(self):
            root = QVBoxLayout(self)
            root.setContentsMargins(20, 18, 20, 18)
            root.setSpacing(12)

            self.card, _, self.lbl_desc, self.switch_confirm_exit = self._make_setting_card(
                "Cảnh báo xác nhận khi thoát trên cửa sổ thu gọn",
                "Bấm nút × trên cửa sổ nhỏ sẽ hỏi xác nhận trước khi thoát.",
                bool(getattr(self.config, "confirm_before_exit", True)),
            )
            root.addWidget(self.card)

            self.card_aec, _, self.lbl_aec_desc, self.switch_echo_cancel = self._make_setting_card(
                "Khử tiếng vọng & Chống tự thu âm thanh đầu ra (Full-Duplex AEC)",
                "Loại bỏ tiếng loa ngoài vọng vào micro nhưng vẫn giữ micro mở để bạn nói nối tiếp liên tục khi TTS đang phát.",
                bool(getattr(self.config, "enable_echo_cancellation", True)),
            )
            root.addWidget(self.card_aec)

            self.card_summary, summary_text_col, self.lbl_summary_desc, self.switch_auto_summary = self._make_setting_card(
                "Tự động tóm tắt hội thoại (Gemini AI)",
                "Tóm tắt các nội dung chính từ người nói theo chu kỳ 30-45s và tự ngắt khi không có câu thoại mới.",
                bool(getattr(self.config, "enable_auto_summary", True)),
            )
            interval_row = QHBoxLayout()
            interval_row.setContentsMargins(0, 4, 0, 0)
            lbl_interval = BodyLabel("Chu kỳ tóm tắt:", self.card_summary)
            self.cb_summary_interval = ComboBox(self.card_summary)
            for sec in self.SUMMARY_INTERVALS:
                self.cb_summary_interval.addItem(f"{sec} giây", userData=sec)
            cur_sec = max(30, min(45, int(getattr(self.config, "summary_interval_sec", 35))))
            best_idx = min(range(len(self.SUMMARY_INTERVALS)), key=lambda i: abs(self.SUMMARY_INTERVALS[i] - cur_sec))
            self.cb_summary_interval.setCurrentIndex(best_idx)
            interval_row.addWidget(lbl_interval)
            interval_row.addWidget(self.cb_summary_interval)
            interval_row.addStretch(1)
            summary_text_col.addLayout(interval_row)
            root.addWidget(self.card_summary)

            btn_row = QHBoxLayout()
            btn_row.addStretch(1)
            self.btn_cancel = PushButton("Hủy", self)
            self.btn_cancel.clicked.connect(self.reject)
            self.btn_save = PrimaryPushButton("Lưu cài đặt", self)
            self.btn_save.clicked.connect(self._on_save)
            btn_row.addWidget(self.btn_cancel)
            btn_row.addWidget(self.btn_save)
            root.addLayout(btn_row)
            install_fluent_tooltips(self, show_delay=250)

        def _apply_theme(self):
            pal = get_theme_palette(self.current_theme)
            self.setStyleSheet(f"QDialog {{ background-color: {pal['window_bg']}; }} {get_tooltip_qss(self.current_theme)}")
            apply_fluent_theme_overrides(self, self.current_theme)
            card_qss = (
                f"CardWidget#appSettingCard {{ "
                f"background-color: {pal['card_bg']}; border: 1px solid {pal['border']}; border-radius: 8px; }}"
            )
            desc_qss = f"color: {pal['text_secondary']};"
            for card_w, desc_lbl in (
                (self.card, self.lbl_desc),
                (self.card_aec, self.lbl_aec_desc),
                (self.card_summary, self.lbl_summary_desc),
            ):
                card_w.setStyleSheet(card_qss)
                desc_lbl.setStyleSheet(desc_qss)

        def _on_save(self):
            val_confirm = bool(self.switch_confirm_exit.isChecked())
            val_aec = bool(self.switch_echo_cancel.isChecked())
            val_summary = bool(self.switch_auto_summary.isChecked())
            val_interval = int(self.cb_summary_interval.currentData() or 35)
            self.config.confirm_before_exit = val_confirm
            self.config.enable_echo_cancellation = val_aec
            self.config.enable_auto_summary = val_summary
            self.config.summary_interval_sec = val_interval
            self.config.save_user_settings()
            self.settings_saved.emit({
                "confirm_before_exit": val_confirm,
                "enable_echo_cancellation": val_aec,
                "enable_auto_summary": val_summary,
                "summary_interval_sec": val_interval,
            })
            self.accept()


    class ExitConfirmDialog(QDialog):
        """Hộp thoại cảnh báo độc lập (không bị cắt khung bởi cửa sổ mini nhỏ) khi bấm thoát."""

        def __init__(self, theme_name: str = "dark", parent=None):
            super().__init__(parent)
            self.current_theme = theme_name.lower()
            self.setWindowTitle("Xác nhận thoát ứng dụng")
            self.setFixedWidth(390)
            self._init_ui()
            self._apply_theme()

        def _init_ui(self):
            root = QVBoxLayout(self)
            root.setContentsMargins(20, 18, 20, 16)
            root.setSpacing(10)

            self.lbl_title = SubtitleLabel("Bạn muốn thoát hẳn ứng dụng?", self)
            self.lbl_title.setFont(QFont("Roboto", 11, getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))))
            root.addWidget(self.lbl_title)
        
            self.chk_dont_ask = CheckBox("Không hỏi lại lần sau (đóng luôn)", self)
            root.addWidget(self.chk_dont_ask)

            btn_row = QHBoxLayout()
            btn_row.setContentsMargins(0, 6, 0, 0)
            btn_row.addStretch(1)
            self.btn_cancel = PushButton("Hủy", self)
            self.btn_cancel.clicked.connect(self.reject)
            self.btn_confirm = PrimaryPushButton("Thoát hẳn", self)
            self.btn_confirm.clicked.connect(self.accept)
            btn_row.addWidget(self.btn_cancel)
            btn_row.addWidget(self.btn_confirm)
            root.addLayout(btn_row)
            install_fluent_tooltips(self, show_delay=250)

        def _apply_theme(self):
            pal = get_theme_palette(self.current_theme)
            self.setStyleSheet(f"QDialog {{ background-color: {pal['card_bg']}; }} {get_tooltip_qss(self.current_theme)}")
            apply_fluent_theme_overrides(self, self.current_theme)

        @property
        def dont_ask_again(self) -> bool:
            return bool(self.chk_dont_ask.isChecked())
else:
    class AppSettingsDialog:
        pass

    class ExitConfirmDialog:
        pass

