"""
Định nghĩa các Qt Signal đảm bảo thread-safe giữa luồng điều phối Pipeline và GUI.
Hỗ trợ cả PyQt6 và PySide6 đồng nhất với Qt binding được nạp.
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from PyQt6.QtCore import pyqtSignal as Signal, QObject
    QT_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtCore import Signal, QObject
        QT_AVAILABLE = True
    except ImportError:
        QT_AVAILABLE = False
        class QObject:
            pass
        def Signal(*args, **kwargs):
            return None


class PipelineSignals(QObject):
    """Signals chuyển tiếp sự kiện từ Coordinator tới UI an toàn luồng."""
    volume_signal = Signal(int, float)          # (volume_percentage, rms)
    vad_signal = Signal(str)                    # (vad_state_string)
    transcript_signal = Signal(str, str, dict)  # (asr_text, tts_text, metrics_dict)
    partial_transcript_signal = Signal(str, str)  # (stage, preview_text)
    live_asr_signal = Signal(str)               # (live_streaming_text)
    sentence_committed_signal = Signal(int, str, dict)  # (commit_id, src_text, asr_meta)
    status_signal = Signal(str, str)            # (status_text, state_class)
    error_signal = Signal(str)                  # (error_message)
    summary_signal = Signal(str, dict)          # (summary_text, metadata)
    summary_status_signal = Signal(str, str)    # (status_text, state_type)
    devices_changed_signal = Signal(list, list)  # (input_devices, output_devices)

