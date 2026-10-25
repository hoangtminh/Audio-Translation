"""
Component thanh nút bấm điều khiển phiên dịch (Bắt đầu / Dừng, Tắt Mic, Xóa).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton
    from PySide6.QtCore import Signal
    PYSIDE_AVAILABLE = True
except ImportError:
    PYSIDE_AVAILABLE = False

if PYSIDE_AVAILABLE:
    class ControlBar(QWidget):
        """Thanh nút điều khiển hành động chính của ứng dụng."""
        toggle_clicked = Signal()
        mute_clicked = Signal()
        clear_clicked = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self._init_ui()

        def _init_ui(self):
            layout = QHBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(10)

            # Nút chính Bắt đầu / Dừng dịch
            self.btn_toggle = QPushButton("▶ Bắt đầu thu & Dịch")
            self.btn_toggle.setObjectName("btn-primary")
            self.btn_toggle.setFixedHeight(42)
            self.btn_toggle.setToolTip("Phím tắt: Ctrl+R")
            self.btn_toggle.clicked.connect(self.toggle_clicked.emit)
            layout.addWidget(self.btn_toggle, stretch=6)

            # Nút Tắt / Bật Mic
            self.btn_mute = QPushButton("🔇 Tắt Mic")
            self.btn_mute.setFixedHeight(42)
            self.btn_mute.setToolTip("Phím tắt: Ctrl+M")
            self.btn_mute.clicked.connect(self.mute_clicked.emit)
            layout.addWidget(self.btn_mute, stretch=3)

            # Nút Xóa văn bản
            self.btn_clear = QPushButton("🗑 Xóa")
            self.btn_clear.setFixedHeight(42)
            self.btn_clear.setToolTip("Xóa bản dịch và transcript (Ctrl+L)")
            self.btn_clear.clicked.connect(self.clear_clicked.emit)
            layout.addWidget(self.btn_clear, stretch=2)

        def set_running_state(self, is_running: bool):
            """Cập nhật giao diện nút khi chuyển đổi trạng thái chạy."""
            if is_running:
                self.btn_toggle.setText("⏹ Dừng dịch")
                self.btn_toggle.setObjectName("btn-danger")
                self.btn_toggle.setStyleSheet("background-color: #da3633; border-color: #f85149;")
            else:
                self.btn_toggle.setText("▶ Bắt đầu thu & Dịch")
                self.btn_toggle.setObjectName("btn-primary")
                self.btn_toggle.setStyleSheet("background-color: #238636; border-color: #2ea043;")

        def set_muted_state(self, is_muted: bool):
            """Cập nhật giao diện nút khi bật/tắt microphone."""
            if is_muted:
                self.btn_mute.setText("🔊 Bật lại Mic")
                self.btn_mute.setStyleSheet("background-color: #6e7681; border-color: #8b949e;")
            else:
                self.btn_mute.setText("🔇 Tắt Mic")
                self.btn_mute.setStyleSheet("")
else:
    class ControlBar: pass
