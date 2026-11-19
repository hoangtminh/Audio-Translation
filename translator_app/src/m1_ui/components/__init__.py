"""
Package các components giao diện người dùng cho ứng dụng Desktop (PyQt6/PySide6).
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

from src.m1_ui.components.header_bar import HeaderBar
from src.m1_ui.components.waveform_widget import (
    WaveformCard,
    OscilloscopeWidget,
    QWaveformWidget
)
from src.m1_ui.components.transcript_panel import TranscriptPanel
from src.m1_ui.components.summary_panel import SummaryPanel
from src.m1_ui.components.settings_panel import SettingsPanel
from src.m1_ui.components.footer_bar import TelemetryFooter
from src.m1_ui.components.mini_window import FloatingMiniWindow

__all__ = [
    "HeaderBar",
    "WaveformCard",
    "OscilloscopeWidget",
    "QWaveformWidget",
    "TranscriptPanel",
    "SummaryPanel",
    "SettingsPanel",
    "TelemetryFooter",
    "FloatingMiniWindow",
]
