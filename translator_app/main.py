#!/usr/bin/env python3
"""
Điểm khởi chạy ứng dụng Desktop AI Audio Translator (PySide6 / PyQt6 + AI Edge-Cloud)
Khoa Kỹ thuật Máy tính - Trường CNTT & TT, ĐHBK Hà Nội (SOICT / HUST)

Tuân thủ kiến trúc đóng gói công nghiệp:
1. multiprocessing.freeze_support() chống fork bomb khi dùng CTranslate2/Whisper.
2. Quản lý High-DPI Scaling và tương thích Linux X11/Wayland.
3. Định tuyến đường dẫn an toàn qua src.core.paths (hỗ trợ sys._MEIPASS).
"""

import os
import sys
import argparse
import multiprocessing


def main():
    # 1. BẮT BUỘC khi đóng gói app có dùng CTranslate2 / Faster-Whisper / Multiprocessing
    multiprocessing.freeze_support()

    # 2. Xử lý tương thích hiển thị trên Linux (Wayland / X11) & Tự động chọn Qt binding
    try:
        import PyQt6
        os.environ.setdefault("QT_API", "pyqt6")
    except ImportError:
        os.environ.setdefault("QT_API", "pyside6")
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.wayland.textinput=false")
        if not os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    # 3. Phân tích tham số dòng lệnh (nếu có)
    parser = argparse.ArgumentParser(
        description="AI Audio Translator Desktop Application - SOICT / HUST (M1 - M8 Architecture)"
    )
    parser.add_argument("--src", default=None, help="Ngôn ngữ nguồn mặc định (vi, en, ja, zh)")
    parser.add_argument("--tgt", default=None, help="Ngôn ngữ đích mặc định (vi, en, ja, zh)")
    parser.add_argument("--hf-token", default=None, help="Hugging Face Access Token (HF_TOKEN)")
    args, unknown = parser.parse_known_args()

    # 4. Import Qt và các thành phần giao diện (Hỗ trợ cả PyQt6 và PySide6)
    try:
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtGui import QFont, QIcon
        from PyQt6.QtCore import Qt
        from qfluentwidgets import setTheme, Theme, setThemeColor
    except ImportError:
        try:
            from PySide6.QtWidgets import QApplication
            from PySide6.QtGui import QFont, QIcon
            from PySide6.QtCore import Qt
            from qfluentwidgets import setTheme, Theme, setThemeColor
        except ImportError as e:
            print(f"\n[!] LỖI: Chưa cài đặt thư viện giao diện PySide6/PyQt6 hoặc QFluentWidgets: {e}")
            print("[*] Vui lòng cài đặt các gói phụ thuộc bằng lệnh:")
            print("    pip install -r requirements.txt\n")
            sys.exit(1)

    # 5. Cấu hình High-DPI Scaling cho màn hình độ phân giải cao
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    # Khởi tạo QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("AI Audio Translator")
    app.setOrganizationName("SOICT-HUST")

    # 6. Nạp đường dẫn tài nguyên tĩnh an toàn
    from src.core.paths import get_asset_path
    from src.m1_ui.styles import init_app_fonts

    # Cài đặt font Roboto mặc định
    font_family = init_app_fonts()
    app.setFont(QFont(font_family, 9))

    # Cài đặt logo icon toàn cục (Taskbar, Dock, Alt-Tab)
    logo_path = get_asset_path("icons/app_logo.png")
    if os.path.exists(logo_path):
        app.setWindowIcon(QIcon(logo_path))

    # Cấu hình theme Fluent Design tối mặc định
    setTheme(Theme.DARK)
    setThemeColor("#22d3ee")

    # 7. Khởi tạo cấu hình và bộ điều phối Pipeline Coordinator (M1)
    from src.core.config import AppConfig
    from src.m1_ui.controller import PipelineCoordinator
    from src.m1_ui.main_window import QtAudioTranslatorApp

    config = AppConfig()
    config.load_user_settings()

    if args.src:
        config.src_lang = args.src
    if args.tgt:
        config.tgt_lang = args.tgt
    if args.hf_token:
        config.asr.hf_token = args.hf_token

    coordinator = PipelineCoordinator(config)

    # 8. Mở cửa sổ chính ngay lập tức và nạp trước model nặng ở luồng nền
    window = QtAudioTranslatorApp(coordinator)
    window.show()

    try:
        from PyQt6.QtCore import QTimer
    except ImportError:
        from PySide6.QtCore import QTimer
    QTimer.singleShot(250, coordinator.warmup_async)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

