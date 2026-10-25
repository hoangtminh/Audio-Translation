"""
Component thanh trạng thái kết nối và chỉ số độ trễ trên cùng của Cột Phải (HeaderBar).
Sử dụng PyQt6 và PyQt6-Fluent-Widgets (StrongBodyLabel, CaptionLabel, InfoBadge).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel
    from PyQt6.QtCore import Qt
    from qfluentwidgets import StrongBodyLabel, CaptionLabel
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel
        from PySide6.QtCore import Qt
        from qfluentwidgets import StrongBodyLabel, CaptionLabel
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))

if PYQT6_AVAILABLE:
    class HeaderBar(QWidget):
        """Thanh thông tin trạng thái hoạt động và chỉ số P95 trên đỉnh Cột Phải chuẩn translator.py."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self._init_ui()

        def _init_ui(self):
            layout = QHBoxLayout(self)
            layout.setContentsMargins(4, 0, 4, 0)
            layout.setSpacing(6)

            # Chấm tròn trạng thái
            self.lbl_status_dot = QLabel("●")
            self.lbl_status_dot.setStyleSheet("color: #f59e0b; font-size: 13px;")
            self.status_dot = self.lbl_status_dot
            layout.addWidget(self.lbl_status_dot)

            # Nhãn văn bản trạng thái
            self.lbl_status_text = StrongBodyLabel("Sẵn sàng thu")
            self.lbl_status = self.lbl_status_text
            layout.addWidget(self.lbl_status_text)

            layout.addStretch()

            # Chỉ số P90 Latency (reset sau mỗi câu nói)
            self.lbl_p90_top = CaptionLabel("P90 Latency: -- ms")
            self.lbl_p90 = self.lbl_p90_top
            self.lbl_p95_top = self.lbl_p90_top
            self.lbl_p95 = self.lbl_p90_top
            layout.addWidget(self.lbl_p90_top)

            layout.addSpacing(6)

            # Huy hiệu công nghệ PipeWire M1-M8
            self.badge_pipewire = QLabel("PipeWire M1~M8")
            self.badge_pipewire.setAlignment(Qt_AlignCenter)
            self.badge_pipewire.setFixedHeight(20)
            self.badge_engine = self.badge_pipewire
            layout.addWidget(self.badge_pipewire)

            self.set_theme("dark")

        def set_theme(self, theme_name: str):
            """Cập nhật style theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            pill_style = (
                f"background-color: {pal['badge_bg']}; color: {pal['badge_fg']}; "
                f"border-radius: 9px; padding: 1px 8px; font-size: 10px; font-weight: bold;"
            )
            self.badge_pipewire.setStyleSheet(pill_style)
            self.set_status(self.lbl_status_text.text())

        def set_latency_p90(self, p90_val):
            """Cập nhật chỉ số P90 Latency sau mỗi câu nói."""
            if isinstance(p90_val, (int, float)):
                if p90_val < 1.0:
                    self.lbl_p90_top.setText(f"P90 Latency: {p90_val*1000:.0f} ms")
                elif p90_val < 10.0:
                    self.lbl_p90_top.setText(f"P90 Latency: {p90_val:.2f} s")
                elif p90_val < 10000.0:
                    self.lbl_p90_top.setText(f"P90 Latency: {p90_val:.0f} ms")
                else:
                    self.lbl_p90_top.setText(f"P90 Latency: {p90_val/1000:.2f} s")
            else:
                self.lbl_p90_top.setText(f"P90 Latency: {p90_val}")

        def set_latency_p95(self, p95_val):
            """Hàm tương thích ngược: chuyển hướng gọi set_latency_p90."""
            self.set_latency_p90(p95_val)

        def reset_latency(self):
            """Reset hiển thị độ trễ sau mỗi câu nói hoặc khi bắt đầu câu mới."""
            self.lbl_p90_top.setText("P90 Latency: -- ms")

        def set_status(self, text: str, state_type: str = "normal"):
            """Cập nhật văn bản và màu trạng thái."""
            self.lbl_status_text.setText(text)

            if state_type == "streaming" or "phát" in text.lower():
                color = "#10b981"
            elif state_type == "muted" or "tắt" in text.lower():
                color = "#ef4444"
            else:
                color = "#f59e0b"

            self.lbl_status_dot.setStyleSheet(f"color: {color}; font-size: 13px;")
else:
    class HeaderBar: pass
