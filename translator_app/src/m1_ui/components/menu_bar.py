"""
Component thanh Menu Bar (Tệp, Cấu hình, Giao diện, Trợ giúp) chuẩn translator.py.
Khoa Kỹ thuật Máy tính - SOICT / HUST
"""

try:
    from PyQt6.QtWidgets import QMenuBar, QWidget
    from PyQt6.QtGui import QAction, QKeySequence
    from PyQt6.QtCore import pyqtSignal as Signal
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QMenuBar, QWidget
        from PySide6.QtGui import QAction, QKeySequence
        from PySide6.QtCore import Signal
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette


if PYQT6_AVAILABLE:
    class AppMenuBar(QMenuBar):
        """Thanh Menu Bar tích hợp đầy đủ các nhóm chức năng của ứng dụng."""
        export_requested = Signal()
        exit_requested = Signal()
        reload_devices_requested = Signal()
        swap_languages_requested = Signal()
        theme_changed = Signal(str)
        guide_requested = Signal()
        about_requested = Signal()
        architecture_requested = Signal()
        azure_config_requested = Signal()

        def __init__(self, parent: QWidget = None):
            super().__init__(parent)
            self.setNativeMenuBar(False)
            self.current_theme = "dark"
            self._init_menus()

        def _init_menus(self):
            # 1. Menu Tệp (File)
            self.menu_file = self.addMenu("📁 Tệp")
            self.act_export = QAction("Xuất nhật ký phiên dịch (.txt)", self)
            self.act_export.setShortcut(QKeySequence("Ctrl+S"))
            self.act_export.triggered.connect(self.export_requested.emit)
            self.menu_file.addAction(self.act_export)

            self.menu_file.addSeparator()

            self.act_exit = QAction("Thoát ứng dụng", self)
            self.act_exit.setShortcut(QKeySequence("Ctrl+Q"))
            self.act_exit.triggered.connect(self.exit_requested.emit)
            self.menu_file.addAction(self.act_exit)

            # 2. Menu Cấu hình (Config)
            self.menu_cfg = self.addMenu("⚙️ Cấu hình")
            self.act_reload = QAction("Làm mới thiết bị PipeWire (M2/M8)", self)
            self.act_reload.setShortcut(QKeySequence("F5"))
            self.act_reload.triggered.connect(self.reload_devices_requested.emit)
            self.menu_cfg.addAction(self.act_reload)

            self.act_swap = QAction("Đảo chiều ngôn ngữ (Nguồn ⇄ Đích)", self)
            self.act_swap.setShortcut(QKeySequence("Ctrl+T"))
            self.act_swap.triggered.connect(self.swap_languages_requested.emit)
            self.menu_cfg.addAction(self.act_swap)

            self.act_azure = QAction("🔑 Cấu hình Dịch Thuật Đám Mây (Cloud APIs)...", self)
            self.act_azure.triggered.connect(self.azure_config_requested.emit)
            self.menu_cfg.addAction(self.act_azure)

            # 3. Menu Giao diện (Theme)
            self.menu_theme = self.addMenu("🎨 Giao diện")
            self.act_dark = QAction("Chế độ Tối (Dark Mode)", self)
            self.act_dark.triggered.connect(lambda: self.theme_changed.emit("dark"))
            self.act_light = QAction("Chế độ Sáng (Light Mode)", self)
            self.act_light.triggered.connect(lambda: self.theme_changed.emit("light"))
            self.menu_theme.addAction(self.act_dark)
            self.menu_theme.addAction(self.act_light)

            # 4. Menu Trợ giúp (Help)
            self.menu_help = self.addMenu("ℹ️ Trợ giúp")
            self.act_guide = QAction("Hướng dẫn kết nối Mic ảo", self)
            self.act_guide.setShortcut(QKeySequence("F1"))
            self.act_guide.triggered.connect(self.guide_requested.emit)
            self.menu_help.addAction(self.act_guide)

            self.act_about = QAction("Giới thiệu đề tài (About)", self)
            self.act_about.triggered.connect(self.about_requested.emit)
            self.menu_help.addAction(self.act_about)

            self.act_arch = QAction("Kiến trúc 8 Module (M1 - M8)", self)
            self.act_arch.triggered.connect(self.architecture_requested.emit)
            self.menu_help.addAction(self.act_arch)

        def set_theme(self, theme_name: str):
            """Cập nhật style QSS của thanh menu bar theo bảng màu chuẩn THEME_PALETTE."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            self.setStyleSheet(f"""
                QMenuBar {{
                    background-color: {pal['menubar_bg']};
                    color: {pal['menubar_fg']};
                    border-bottom: 1px solid {pal['border']};
                    font-size: 11px;
                    padding: 2px 6px;
                }}
                QMenuBar::item:selected {{
                    background-color: {pal['badge_bg']};
                    border-radius: 4px;
                }}
            """)
else:
    class AppMenuBar: pass
