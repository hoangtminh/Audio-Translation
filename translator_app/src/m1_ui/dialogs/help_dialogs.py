"""
Hộp thoại thông tin, hướng dẫn và giới thiệu đề tài sử dụng QFluentWidgets MessageBox.
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from qfluentwidgets import MessageBox
    QFW_AVAILABLE = True
except ImportError:
    QFW_AVAILABLE = False

def show_guide_dialog(parent=None):
    """Hiển thị hướng dẫn sử dụng 3 bước."""
    title = "📖 Hướng dẫn sử dụng"
    content = (
        "Quy trình sử dụng công cụ dịch (3 bước đơn giản):\n\n"
        "1. Cấu hình:\n"
        "   Chọn Microphone thật (M2) và cổng Microphone ảo PipeWire (M8). Chọn ngôn ngữ nói & dịch.\n\n"
        "2. Thiết lập cuộc gọi:\n"
        "   Mở ứng dụng hội thoại (Discord, Google Meet, Teams, Zoom...), vào Audio Settings chọn Micro đầu vào là thiết bị ảo M8.\n\n"
        "3. Bắt đầu dịch:\n"
        "   Nhấn 'Bắt đầu thu & Dịch' (hoặc Ctrl+R). Giọng nói được dịch sẽ tự động truyền trực tiếp vào cuộc họp."
    )
    if QFW_AVAILABLE and parent is not None:
        dlg = MessageBox(title, content, parent)
        dlg.yesButton.setText("Đã hiểu")
        dlg.cancelButton.hide()
        dlg.exec()
    else:
        print(f"[{title}]\n{content}")

def show_about_dialog(parent=None):
    """Hiển thị thông tin đề tài."""
    title = "ℹ️ Giới thiệu đề tài"
    content = (
        "Đồ án: AI Audio Translator Desktop (Kiến trúc M1 - M8)\n"
        "Khoa Kỹ thuật Máy tính - Trường CNTT & TT, ĐHBK Hà Nội (SOICT / HUST).\n\n"
        "• Mục tiêu: Dịch giọng nói hai chiều thời gian thực với độ trễ thấp và chuyển tiếp qua PipeWire loopback.\n"
        "• Công nghệ: PyQt6-Fluent-Widgets (GUI), faster-whisper (ASR), deep-translator (MT), Edge-TTS Neural, PipeWire Virtual Source."
    )
    if QFW_AVAILABLE and parent is not None:
        dlg = MessageBox(title, content, parent)
        dlg.yesButton.setText("Đóng")
        dlg.cancelButton.hide()
        dlg.exec()
    else:
        print(f"[{title}]\n{content}")

def show_architecture_dialog(parent=None):
    """Hiển thị sơ đồ kiến trúc 8 module M1 - M8."""
    title = "🔬 Kiến trúc 8 Module (M1 - M8)"
    content = (
        "Kiến trúc 8 Module tuần tự (Pipeline Flow):\n\n"
        "• M1 (GUI & Coordinator): Giao diện Desktop & quản lý luồng điều phối\n"
        "• M2 (Capture): Thu âm PCM từ Microphone thật theo frame\n"
        "• M3 (VAD): Phát hiện tiếng nói & ngắt câu tự động\n"
        "• M4 (ASR): Nhận diện tiếng nói sang văn bản (faster-whisper)\n"
        "• M5 (Translate): Dịch văn bản nguồn sang đích\n"
        "• M6 (TTS): Tổng hợp giọng đọc nhân tạo Edge-TTS\n"
        "• M7 (Scheduler): Khớp mẫu & sắp xếp thứ tự phát âm thanh\n"
        "• M8 (Virtual Mic): Bơm âm thanh vào Microphone ảo PipeWire"
    )
    if QFW_AVAILABLE and parent is not None:
        dlg = MessageBox(title, content, parent)
        dlg.yesButton.setText("Đã rõ")
        dlg.cancelButton.hide()
        dlg.exec()
    else:
        print(f"[{title}]\n{content}")

# Backward compatibility class
class CustomInfoDialog:
    def __init__(self, title_text: str, content_html: str, parent=None, **kwargs):
        self.title = title_text
        self.content = content_html
        self.parent = parent
    def exec(self):
        if QFW_AVAILABLE and self.parent is not None:
            dlg = MessageBox(self.title, self.content, self.parent)
            dlg.yesButton.setText("Đã hiểu")
            dlg.cancelButton.hide()
            dlg.exec()
