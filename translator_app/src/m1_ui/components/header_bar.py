"""
Component thanh trạng thái thời gian thực và cụm nút điều khiển ngay dưới khung Settings (HeaderBar).
Sử dụng PyQt6 và PyQt6-Fluent-Widgets (CardWidget, StrongBodyLabel, CaptionLabel).
"""

try:
    from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QSizePolicy
    from PyQt6.QtCore import Qt, pyqtSignal as Signal, QSize
    from qfluentwidgets import (
        CardWidget, StrongBodyLabel, CaptionLabel, VerticalSeparator,
        PrimaryToolButton, ToolButton, FluentIcon as FIF
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QSizePolicy
        from PySide6.QtCore import Qt, Signal, QSize
        from qfluentwidgets import (
            CardWidget, StrongBodyLabel, CaptionLabel, VerticalSeparator,
            PrimaryToolButton, ToolButton, FluentIcon as FIF
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from typing import Optional

from src.m1_ui.components.media_controls import (
    MediaControlsMixin,
    get_record_idle_icon,
    get_record_stop_icon,
    create_record_timer_badge,
    apply_translation_button_state,
    apply_audio_record_controls,
    attach_context_menu_policy,
)

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))

if PYQT6_AVAILABLE:
    class HeaderBar(MediaControlsMixin, QWidget):
        """Thanh trạng thái hoạt động, cảnh báo lỗi/chậm và cụm nút điều khiển trên cùng một dòng."""
        start_clicked = Signal()
        pause_clicked = Signal()
        resume_clicked = Signal()
        stop_clicked = Signal()
        record_start_clicked = Signal()
        record_pause_clicked = Signal()
        record_resume_clicked = Signal()
        record_stop_clicked = Signal()
        mute_clicked = Signal()
        save_record_clicked = Signal()
        clear_clicked = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self._init_media_state()
            self._media_compact_timer = False
            self._status_dot_px = 13
            self._alert_max_len = 64
            self._init_ui()

        def _init_ui(self):
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout = QHBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            # Khung chung nối liền Status + Cảnh báo lỗi/chậm + Các nút action thành 1 dòng
            self.bar_card = CardWidget(self)
            self.status_card = self.bar_card
            self.control_card = self.bar_card

            bar_layout = QHBoxLayout(self.bar_card)
            bar_layout.setContentsMargins(12, 5, 8, 5)
            bar_layout.setSpacing(8)

            self.lbl_status_prefix = CaptionLabel("TRẠNG THÁI:")
            self.lbl_status_prefix.setStyleSheet("font-weight: bold;")
            bar_layout.addWidget(self.lbl_status_prefix)

            self.lbl_status_dot = QLabel("●")
            self.lbl_status_dot.setStyleSheet("color: #f59e0b; font-size: 13px;")
            self.status_dot = self.lbl_status_dot
            bar_layout.addWidget(self.lbl_status_dot)

            self.lbl_status_text = StrongBodyLabel("Sẵn sàng thu âm")
            self.lbl_status_text.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
            self.lbl_status = self.lbl_status_text
            bar_layout.addWidget(self.lbl_status_text)

            # Nhãn cảnh báo xử lý chậm / lỗi đặt ngay cạnh trạng thái
            self.lbl_alert = QLabel("")
            self.lbl_alert.setObjectName("alertBadge")
            self.lbl_alert.setProperty("_dynamic_tooltip", True)
            self.lbl_alert.setAlignment(Qt_AlignCenter)
            self.lbl_alert.setFixedHeight(22)
            self.lbl_alert.setMaximumWidth(420)
            self.lbl_alert.hide()
            bar_layout.addWidget(self.lbl_alert)

            bar_layout.addStretch(1)

            # Stub ẩn giữ tương thích ngược thuộc tính cũ (đã bỏ P90 và PipeWire khỏi giao diện)
            self.lbl_p90_top = QLabel("")
            self.lbl_p90_top.hide()
            self.lbl_p90 = self.lbl_p90_top
            self.lbl_p95_top = self.lbl_p90_top
            self.lbl_p95 = self.lbl_p90_top

            self.badge_pipewire = QLabel("")
            self.badge_pipewire.hide()
            self.badge_engine = self.badge_pipewire

            # Đồng hồ hiển thị thời gian ghi âm đặt nổi bật ngay trước đường phân cách
            self.lbl_record_timer = create_record_timer_badge(self.bar_card, compact=False)
            bar_layout.addWidget(self.lbl_record_timer)

            # Đường phân cách chuẩn Fluent giữa phần trạng thái và cụm nút action
            self.divider = VerticalSeparator(self.bar_card)
            self.divider.setFixedHeight(20)
            bar_layout.addWidget(self.divider)

            # Cụm nút Điều Khiển nằm chung một dòng bên phải
            BTN_SIZE = 30
            ICON_SIZE = QSize(16, 16)

            self.btn_start = PrimaryToolButton(FIF.PLAY, self.bar_card)
            self.btn_start.setToolTip("Bắt đầu dịch (Start)")
            self.btn_start.clicked.connect(self._on_start_clicked)
            attach_context_menu_policy(self.btn_start, self._on_start_context_menu)

            self.btn_record = ToolButton(get_record_idle_icon(), self.bar_card)
            self.btn_record.clicked.connect(self._on_record_clicked)
            attach_context_menu_policy(self.btn_record, self._on_record_context_menu)

            self.btn_record_stop = ToolButton(get_record_stop_icon(), self.bar_card)
            self.btn_record_stop.setProperty("_dynamic_tooltip", True)
            self.btn_record_stop.setToolTip("Dừng hẳn & lưu đoạn ghi âm (.wav)")
            self.btn_record_stop.clicked.connect(self.record_stop_clicked.emit)
            self.btn_record_stop.hide()

            self.btn_stop = self.btn_record_stop

            self.btn_mute = ToolButton(FIF.MICROPHONE, self.bar_card)
            self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")
            self.btn_mute.clicked.connect(self.mute_clicked.emit)

            self.btn_save = ToolButton(FIF.SAVE, self.bar_card)
            self.btn_save.setToolTip("Lưu nhật ký văn bản & tóm tắt (Ctrl+S)")
            self.btn_save.clicked.connect(self.save_record_clicked.emit)

            self.btn_clear = ToolButton(FIF.DELETE, self.bar_card)
            self.btn_clear.setToolTip("Xóa toàn bộ lịch sử hội thoại")
            self.btn_clear.clicked.connect(self.clear_clicked.emit)

            for btn in (self.btn_start, self.btn_record, self.btn_record_stop, self.btn_mute, self.btn_save, self.btn_clear):
                btn.setFixedSize(BTN_SIZE + 4, BTN_SIZE)
                btn.setIconSize(ICON_SIZE)
                bar_layout.addWidget(btn)

            self.btn_toggle = self.btn_start
            layout.addWidget(self.bar_card)

            self.set_theme("dark")
            self.set_audio_record_state("idle", 0.0)

        def set_theme(self, theme_name: str):
            """Cập nhật style theo theme."""
            self.current_theme = theme_name.lower()
            apply_translation_button_state(self.btn_start, self.recorder_state, self.current_theme)
            apply_audio_record_controls(
                self.btn_record,
                self.btn_record_stop,
                self.lbl_record_timer,
                self.audio_record_state,
                elapsed_sec=self._audio_record_elapsed,
                theme_name=self.current_theme,
                compact=False,
            )
            saved_alert, saved_level = self._alert_message, self._alert_level
            self.set_status(self._status_raw_text, self._last_state_type)
            if saved_alert:
                self.set_alert(saved_alert, saved_level)
