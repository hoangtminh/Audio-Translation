"""
Component hiển thị và vẽ dạng sóng âm thanh Oscilloscope (QPainter) kèm chỉ báo VAD chuẩn translator.py.
Sử dụng PyQt6/PySide6 và CardWidget, CaptionLabel từ qfluentwidgets.
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

import math
import random
try:
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy
    from PyQt6.QtCore import Qt, QTimer, QPointF
    from PyQt6.QtGui import QPainter, QColor, QPen, QPolygonF
    from qfluentwidgets import CardWidget, CaptionLabel, isDarkTheme
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy
        from PySide6.QtCore import Qt, QTimer, QPointF
        from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
        from qfluentwidgets import CardWidget, CaptionLabel, isDarkTheme
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette

Qt_DotLine = getattr(Qt.PenStyle, "DotLine", getattr(Qt, "DotLine", None))
Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))
Antialiasing = getattr(QPainter.RenderHint, "Antialiasing", getattr(QPainter, "Antialiasing", None))
Policy_Expanding = getattr(QSizePolicy.Policy, "Expanding", getattr(QSizePolicy, "Expanding", None))
Policy_Fixed = getattr(QSizePolicy.Policy, "Fixed", getattr(QSizePolicy, "Fixed", None))

if PYQT6_AVAILABLE:
    class OscilloscopeWidget(QWidget):
        """Widget vẽ sóng âm thời gian thực (Oscilloscope) 60 FPS chuẩn thiết kế translator.py."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setFixedHeight(58)
            self.setSizePolicy(Policy_Expanding, Policy_Fixed)

            self.phase = 0.0
            self.is_active = False
            self.amplitude = 2.0
            self.rms_value = 0.0
            self.vol_percent = 0
            self.is_speaking = False

            self.timer = QTimer(self)
            self.timer.timeout.connect(self._tick)
            self.timer.start(16)  # ~60 FPS

        def set_active(self, active: bool):
            self.is_active = active
            if not active:
                self.amplitude = 2.0
                self.rms_value = 0.0
                self.vol_percent = 0
                self.is_speaking = False
            self.update()

        def set_real_audio(self, volume: int, rms: float, is_speaking: bool, is_active: bool):
            """Cập nhật dữ liệu âm thanh thực từ pipeline coordinator."""
            self.is_active = is_active
            self.is_speaking = is_speaking
            self.vol_percent = volume
            self.rms_value = rms

            if is_active and is_speaking and volume > 0:
                # Nâng biên độ sóng mượt mà theo năng lượng thực tế
                target_amp = min(26.0, max(8.0, 6.0 + (volume * 0.22) + (rms * 12.0)))
                self.amplitude = (self.amplitude * 0.4) + (target_amp * 0.6)
            elif is_active:
                self.amplitude = 3.5
            else:
                self.amplitude = 1.8

        def _tick(self):
            if self.is_active:
                self.phase += 0.16
                if not self.is_speaking:
                    # Chế độ chờ hoạt động
                    self.amplitude = max(2.5, self.amplitude * 0.92)
            else:
                self.phase += 0.03
                self.amplitude = 1.8
            self.update()

        def paintEvent(self, event):
            pal = THEME_PALETTE["dark" if isDarkTheme() else "light"]
            painter = QPainter(self)
            if Antialiasing is not None:
                painter.setRenderHint(Antialiasing)

            w, h = self.width(), self.height()
            mid_y = h / 2.0

            # Nền và viền bo góc
            painter.setPen(QPen(QColor(pal["border"]), 1))
            painter.setBrush(QColor(pal["osc_bg"]))
            painter.drawRoundedRect(0, 0, w - 1, h - 1, 6, 6)

            # Lưới ngang và dọc mờ chuẩn Oscilloscope
            grid_pen = QPen(QColor(pal["osc_grid"]), 1, Qt_DotLine)
            painter.setPen(grid_pen)
            painter.drawLine(0, int(mid_y), w, int(mid_y))
            painter.drawLine(0, int(h * 0.25), w, int(h * 0.25))
            painter.drawLine(0, int(h * 0.75), w, int(h * 0.75))
            for gx in range(int(w / 6), w, int(w / 6)):
                painter.drawLine(gx, 0, gx, h)

            # Vẽ đường sóng âm mượt bằng QPolygonF
            wave_color = QColor(pal["osc_active"]) if self.is_active else QColor(pal["osc_idle"])
            pen = QPen(wave_color, 1.8 if self.is_active else 1.3)
            painter.setPen(pen)

            points = []
            for x in range(2, w - 2, 2):
                env = math.sin((x / w) * math.pi)
                y = mid_y + math.sin(x * 0.055 + self.phase) * self.amplitude * env * \
                    math.cos(x * 0.015 - self.phase * 0.4)
                points.append(QPointF(x, y))

            if points:
                painter.drawPolyline(QPolygonF(points))

    # Tương thích ngược tên cũ
    QWaveformWidget = OscilloscopeWidget

    class WaveformCard(CardWidget):
        """Khung Card Sóng âm Real-time (Oscilloscope) chuẩn translator.py."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self.is_muted = False
            self.is_running = False
            self._init_ui()

        def _init_ui(self):
            layout = QVBoxLayout(self)
            layout.setContentsMargins(12, 8, 12, 8)
            layout.setSpacing(4)

            # Tiêu đề & Huy hiệu VAD
            osc_hdr = QHBoxLayout()
            self.lbl_osc_title = CaptionLabel("SÓNG ÂM REAL-TIME (OSCILLOSCOPE)")
            self.lbl_title = self.lbl_osc_title

            self.badge_vad = QLabel("VAD: STANDBY")
            self.badge_vad.setAlignment(Qt_AlignCenter)
            self.badge_vad.setFixedHeight(19)
            self.lbl_vad = self.badge_vad

            osc_hdr.addWidget(self.lbl_osc_title)
            osc_hdr.addStretch()
            osc_hdr.addWidget(self.badge_vad)
            layout.addLayout(osc_hdr)

            # Widget vẽ sóng Oscilloscope
            self.oscilloscope = OscilloscopeWidget(self)
            self.wave_widget = self.oscilloscope
            layout.addWidget(self.oscilloscope)

            # Dòng thông số Cường độ âm thanh & RMS
            self.lbl_rms = CaptionLabel("Cường độ âm thanh: 0% | RMS: 0.000")
            self.lbl_energy = self.lbl_rms
            layout.addWidget(self.lbl_rms)

            self._update_vad_badge_style()

        def set_theme(self, theme_name: str):
            """Đồng bộ style khung và badge theo theme."""
            self.current_theme = theme_name.lower()
            self._update_vad_badge_style()
            self.oscilloscope.update()

        def update_volume(self, volume: int, rms: float, is_muted: bool, is_speaking: bool, is_running: bool):
            """Cập nhật dữ liệu âm lượng và RMS từ Coordinator."""
            self.is_muted = is_muted
            self.is_running = is_running
            active = is_running and (not is_muted)
            self.oscilloscope.set_real_audio(volume, rms, is_speaking, active)
            self.lbl_rms.setText(f"Cường độ âm thanh: {volume}% | RMS: {rms:.3f}")

        def update_vad(self, vad_state: str):
            """Cập nhật trạng thái VAD."""
            if vad_state == "MUTED":
                self.badge_vad.setText("VAD: MUTED")
            elif "SPEECH" in vad_state.upper() or vad_state == "SPEECH DETECTED":
                self.badge_vad.setText("VAD: SPEECH")
            else:
                self.badge_vad.setText("VAD: STANDBY")
            self._update_vad_badge_style()

        def set_active(self, is_active: bool):
            """Kích hoạt hoặc dừng oscilloscope."""
            self.is_running = is_active
            self.oscilloscope.set_active(is_active and not self.is_muted)
            if not is_active:
                self.update_vad("STANDBY")
            self._update_vad_badge_style()

        def _update_vad_badge_style(self):
            pal = THEME_PALETTE["dark" if isDarkTheme() else "light"]
            is_stopped_or_muted = (not self.is_running) or self.is_muted

            if is_stopped_or_muted:
                bg = "#ef4444" if self.is_muted else pal["accent"]
                fg = "#ffffff" if (self.is_muted or not isDarkTheme()) else "#04131a"
            else:
                bg = "#10b981"
                fg = "#041f14" if isDarkTheme() else "#ffffff"

            self.badge_vad.setStyleSheet(
                f"background-color: {bg}; color: {fg}; border-radius: 9px; "
                f"padding: 1px 9px; font-size: 10px; font-weight: bold;"
            )
else:
    class OscilloscopeWidget: pass
    QWaveformWidget = OscilloscopeWidget
    class WaveformCard: pass
