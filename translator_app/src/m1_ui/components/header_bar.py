"""
Component thanh trạng thái thời gian thực và cụm nút điều khiển ngay dưới khung Settings (HeaderBar).
Sử dụng PyQt6 và PyQt6-Fluent-Widgets (CardWidget, StrongBodyLabel, CaptionLabel).
"""

try:
    from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QSizePolicy, QFrame
    from PyQt6.QtCore import Qt, pyqtSignal as Signal, QSize
    from qfluentwidgets import (
        CardWidget, StrongBodyLabel, CaptionLabel,
        PrimaryToolButton, ToolButton, FluentIcon as FIF
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QSizePolicy, QFrame
        from PySide6.QtCore import Qt, Signal, QSize
        from qfluentwidgets import (
            CardWidget, StrongBodyLabel, CaptionLabel,
            PrimaryToolButton, ToolButton, FluentIcon as FIF
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import (
    THEME_PALETTE,
    get_theme_palette,
    resolve_status_appearance,
    get_alert_badge_qss,
)
from src.m1_ui.components.settings_panel import get_stop_icon

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))
Qt_FrameVLine = getattr(QFrame.Shape, "VLine", getattr(QFrame, "VLine", None))

if PYQT6_AVAILABLE:
    class HeaderBar(QWidget):
        """Thanh trạng thái hoạt động, cảnh báo lỗi/chậm và cụm nút điều khiển trên cùng một dòng."""
        start_clicked = Signal()
        pause_clicked = Signal()
        resume_clicked = Signal()
        stop_clicked = Signal()
        mute_clicked = Signal()
        save_record_clicked = Signal()
        clear_clicked = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self._last_state_type = "normal"
            self.recorder_state = "idle"
            self.is_muted = False
            self._alert_message = ""
            self._alert_level = ""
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

            # Đường phân cách nhẹ giữa phần trạng thái và cụm nút action
            self.divider = QFrame(self.bar_card)
            if Qt_FrameVLine is not None:
                self.divider.setFrameShape(Qt_FrameVLine)
            self.divider.setFixedWidth(1)
            self.divider.setFixedHeight(20)
            bar_layout.addWidget(self.divider)

            # Cụm nút Điều Khiển nằm chung một dòng bên phải
            BTN_SIZE = 30
            ICON_SIZE = QSize(16, 16)

            self.btn_start = PrimaryToolButton(FIF.PLAY, self.bar_card)
            self.btn_start.setToolTip("Bắt đầu thu âm (Start)")
            self.btn_start.clicked.connect(self._on_start_clicked)

            self.btn_stop = ToolButton(get_stop_icon(), self.bar_card)
            self.btn_stop.setToolTip("Dừng hẳn bản ghi hiện tại và tạo bản ghi mới (Stop)")
            self.btn_stop.setEnabled(False)
            self.btn_stop.clicked.connect(self.stop_clicked.emit)

            self.btn_mute = ToolButton(FIF.MICROPHONE, self.bar_card)
            self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")
            self.btn_mute.clicked.connect(self.mute_clicked.emit)

            self.btn_save = ToolButton(FIF.SAVE, self.bar_card)
            self.btn_save.setToolTip("Lưu lại bản ghi nhật ký âm thanh & văn bản (Ctrl+S)")
            self.btn_save.clicked.connect(self.save_record_clicked.emit)

            self.btn_clear = ToolButton(FIF.DELETE, self.bar_card)
            self.btn_clear.setToolTip("Xóa toàn bộ lịch sử hội thoại")
            self.btn_clear.clicked.connect(self.clear_clicked.emit)

            for btn in (self.btn_start, self.btn_stop, self.btn_mute, self.btn_save, self.btn_clear):
                btn.setFixedSize(BTN_SIZE + 4, BTN_SIZE)
                btn.setIconSize(ICON_SIZE)
                bar_layout.addWidget(btn)

            self.btn_toggle = self.btn_start
            layout.addWidget(self.bar_card)

            self.set_theme("dark")

        def _on_start_clicked(self):
            if self.recorder_state == "idle":
                self.start_clicked.emit()
            elif self.recorder_state == "recording":
                self.pause_clicked.emit()
            elif self.recorder_state == "paused":
                self.resume_clicked.emit()

        def set_recorder_state(self, state: str):
            """Cập nhật trạng thái cụm nút Start/Pause/Stop."""
            self.recorder_state = state
            if state == "recording":
                self.btn_start.setIcon(FIF.PAUSE)
                self.btn_start.setToolTip("Tạm dừng thu âm (Pause)")
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(True)
            elif state == "paused":
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setToolTip("Tiếp tục thu âm (Resume)")
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(True)
            else:
                self.recorder_state = "idle"
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setToolTip("Bắt đầu thu âm (Start)")
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(False)

        def set_muted_state(self, is_muted: bool):
            """Cập nhật icon và tooltip nút Mute."""
            self.is_muted = is_muted
            if is_muted:
                self.btn_mute.setIcon(FIF.MUTE)
                self.btn_mute.setToolTip("Bật Microphone (Micro đang tắt)")
            else:
                self.btn_mute.setIcon(FIF.MICROPHONE)
                self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")

        def set_theme(self, theme_name: str):
            """Cập nhật style theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)
            self.divider.setStyleSheet(f"background-color: {pal['border']}; border: none;")
            saved_alert, saved_level = self._alert_message, self._alert_level
            self.set_status(self.lbl_status_text.text(), self._last_state_type)
            if saved_alert:
                self.set_alert(saved_alert, saved_level)

        def _apply_alert_style(self):
            self.lbl_alert.setStyleSheet(get_alert_badge_qss(self._alert_level, self.current_theme))

        def set_alert(self, message: str, level: str = "warning"):
            """Hiển thị cảnh báo xử lý chậm hoặc lỗi ngay cạnh phần trạng thái."""
            msg = (message or "").strip()
            if not msg:
                self.clear_alert()
                return
            self._alert_message = msg
            self._alert_level = "error" if level == "error" else "warning"
            display_msg = msg if msg.startswith("⚠") else f"⚠ {msg}"
            if len(display_msg) > 64:
                display_msg = display_msg[:61].rstrip() + "..."
            self.lbl_alert.setText(display_msg)
            self.lbl_alert.setToolTip(msg)
            self._apply_alert_style()
            self.lbl_alert.show()

        def clear_alert(self):
            """Ẩn nhãn cảnh báo khi hoạt động trở lại bình thường."""
            self._alert_message = ""
            self._alert_level = ""
            self.lbl_alert.setText("")
            self.lbl_alert.setToolTip("")
            self.lbl_alert.hide()

        def set_latency_p90(self, p90_val):
            """Hàm no-op giữ tương thích ngược (đã bỏ hiển thị P90 trên HeaderBar)."""
            pass

        def set_latency_p95(self, p95_val):
            """Hàm no-op giữ tương thích ngược."""
            pass

        def reset_latency(self):
            """Hàm no-op giữ tương thích ngược."""
            pass

        def set_status(self, text: str, state_type: str = "normal"):
            """Cập nhật văn bản, màu sắc trạng thái và đồng bộ lỗi sang nhãn cạnh trạng thái."""
            self._last_state_type = state_type or "normal"
            info = resolve_status_appearance(text, self._last_state_type, self.current_theme)
            if info["error_detail"]:
                self.set_alert(info["error_detail"], "error")
            self.lbl_status_text.setText(info["display_status"])
            self.lbl_status_dot.setStyleSheet(f"color: {info['dot_color']}; font-size: 13px;")
            self.lbl_status_text.setStyleSheet(f"color: {info['text_color']};")
