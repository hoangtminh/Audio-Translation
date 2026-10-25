"""
Component thanh Footer hiển thị thông số Telemetry độ trễ qua từng module (ASR ➔ Dịch API ➔ P90).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from PyQt6.QtCore import Qt
    from qfluentwidgets import CaptionLabel
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtCore import Qt
        from qfluentwidgets import CaptionLabel
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))


def _format_duration(val) -> str:
    """Định dạng thời lượng: nếu < 1s hiển thị ms, nếu >= 1s hiển thị s."""
    if not isinstance(val, (int, float)):
        return "-- ms" if val == "--" else str(val)
    if val < 1.0:
        return f"{val * 1000:.0f} ms"
    else:
        return f"{val:.2f} s"


if PYQT6_AVAILABLE:
    class TelemetryFooter(CaptionLabel):
        """Thanh Telemetry hiển thị độ trễ qua từng module thời gian thực dưới chân giao diện."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAlignment(Qt_AlignCenter)
            self.current_theme = "dark"
            self.clear()

        def update_metrics(self, metrics: dict):
            """
            Cập nhật độ trễ qua từng module:
            - ASR (Module 4): thời gian nhận diện giọng nói
            - Dịch API (Module 5): thời gian gọi API dịch
            - P90: độ trễ phân vị thứ 90 cho toàn bộ câu nói
            """
            asr_t = metrics.get('asr_duration', '--')
            trans_t = metrics.get('trans_duration', '--')
            mt_engine = metrics.get('mt_engine', 'Dịch (M5)')
            p90 = metrics.get('p90_latency', metrics.get('p95_latency', '--'))

            asr_str = _format_duration(asr_t)
            trans_str = _format_duration(trans_t)
            p90_str = _format_duration(p90)

            self.setText(f"⏱ ASR (M4): {asr_str}  ➔  {mt_engine}: {trans_str}  |  P90: {p90_str}")

            # Tooltip hiển thị thêm thông tin chi tiết (E2E & Chờ phân đoạn)
            e2e = metrics.get('latency_e2e', '--')
            wait_t = metrics.get('wait_time', '--')
            e2e_str = _format_duration(e2e)
            wait_str = _format_duration(wait_t)
            self.setToolTip(f"Chi tiết: Độ trễ đầu cuối: {e2e_str} | Chờ phân đoạn VAD: {wait_str}")

        def clear(self):
            """Đặt lại giá trị mặc định khi chưa có dữ liệu hoặc reset sau mỗi câu."""
            self.setText("⏱ ASR (M4): -- ms  ➔  Dịch API (M5): -- ms  |  P90: -- ms")
            self.setToolTip("")

        def set_theme(self, theme_name: str):
            """Cập nhật màu chữ theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)
            self.setStyleSheet(f"color: {pal['text_secondary']};")
else:
    class TelemetryFooter: pass
