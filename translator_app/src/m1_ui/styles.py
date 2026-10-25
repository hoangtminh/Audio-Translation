"""
Styling, Themes, and Font Initialization for UI.
Supports dynamic asset resolution via src.core.paths (sys._MEIPASS aware).
"""

import os
from src.core.paths import get_asset_path

FONTS_DIR = get_asset_path("fonts")
STYLES_DIR = get_asset_path("styles")


def init_app_fonts() -> str:
    """Nạp font Roboto từ assets/fonts vào QFontDatabase và trả về tên family chính ('Roboto')."""
    if os.path.exists(FONTS_DIR):
        try:
            from PyQt6.QtGui import QFontDatabase
        except ImportError:
            try:
                from PySide6.QtGui import QFontDatabase
            except ImportError:
                QFontDatabase = None

        if QFontDatabase is not None:
            for f in sorted(os.listdir(FONTS_DIR)):
                if f.lower().endswith(".ttf"):
                    QFontDatabase.addApplicationFont(os.path.join(FONTS_DIR, f))
    return "Roboto"


def load_custom_qss(theme_name: str = "dark") -> str:
    """Nạp file QSS tương ứng từ assets/styles/ nếu có, hoặc trả về chuỗi dự phòng."""
    qss_filename = f"{theme_name.lower()}_custom.qss"
    qss_file = os.path.join(STYLES_DIR, qss_filename)
    if os.path.isfile(qss_file):
        try:
            with open(qss_file, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return DARK_QSS if theme_name.lower() == "dark" else LIGHT_QSS


THEME_PALETTE = {
    "dark": {
        "window_bg": "#0b0f17",
        "menubar_bg": "#111622",
        "menubar_fg": "#c9d1d9",
        "border": "#262c36",
        "card_bg": "#151b26",
        "card_inner_bg": "#0d1118",
        "text_primary": "#f0f6fc",
        "text_secondary": "#8b949e",
        "accent": "#22d3ee",
        "osc_bg": "#080b10",
        "osc_grid": "#161f2c",
        "osc_idle": "#485262",
        "osc_active": "#22d3ee",
        "badge_bg": "#212836",
        "badge_fg": "#c9d1d9",
    },
    "light": {
        "window_bg": "#f3f5f9",
        "menubar_bg": "#ffffff",
        "menubar_fg": "#334155",
        "border": "#dce2ec",
        "card_bg": "#ffffff",
        "card_inner_bg": "#f8fafc",
        "text_primary": "#0f172a",
        "text_secondary": "#64748b",
        "accent": "#0284c7",
        "osc_bg": "#f1f5f9",
        "osc_grid": "#e2e8f0",
        "osc_idle": "#94a3b8",
        "osc_active": "#0284c7",
        "badge_bg": "#e2e8f0",
        "badge_fg": "#334155",
    }
}

WAVE_THEME_COLORS = {
    "dark": {
        "bg": THEME_PALETTE["dark"]["osc_bg"],
        "border": THEME_PALETTE["dark"]["border"],
        "grid": THEME_PALETTE["dark"]["osc_grid"],
        "idle": THEME_PALETTE["dark"]["osc_idle"],
        "speaking": THEME_PALETTE["dark"]["osc_active"],
        "listening": "#58a6ff",
        "muted": "#ef4444"
    },
    "light": {
        "bg": THEME_PALETTE["light"]["osc_bg"],
        "border": THEME_PALETTE["light"]["border"],
        "grid": THEME_PALETTE["light"]["osc_grid"],
        "idle": THEME_PALETTE["light"]["osc_idle"],
        "speaking": THEME_PALETTE["light"]["osc_active"],
        "listening": "#0284c7",
        "muted": "#cf222e"
    }
}

DARK_QSS = """
QMainWindow {
    background-color: #0d1117;
    color: #f0f6fc;
}
QWidget {
    font-family: "Roboto", sans-serif;
    color: #f0f6fc;
}
QMenuBar {
    background-color: #161b22;
    color: #c9d1d9;
    border-bottom: 1px solid #30363d;
    font-size: 11px;
    padding: 2px 6px;
}
QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #21262d;
    color: #58a6ff;
}
QMenu {
    background-color: #161b22;
    color: #f0f6fc;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 5px 22px;
    border-radius: 4px;
    font-size: 11px;
}
QMenu::item:selected {
    background-color: #1f6feb;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background-color: #30363d;
    margin: 4px 6px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    border: none;
    background: #0d1117;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #30363d;
    min-height: 20px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #484f58;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QFrame.card-panel {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
}
QPushButton {
    background-color: #21262d;
    border: 1px solid #30363d;
    color: #f0f6fc;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #30363d;
    border-color: #484f58;
}
QPushButton:pressed {
    background-color: #161b22;
}
QPushButton#btn-primary {
    background-color: #238636;
    border-color: #2ea043;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-primary:hover {
    background-color: #2ea043;
}
QPushButton#btn-blue {
    background-color: #1f6feb;
    border-color: #388bfd;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-blue:hover {
    background-color: #388bfd;
}
QPushButton#btn-danger {
    background-color: #da3633;
    border-color: #f85149;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-danger:hover {
    background-color: #f85149;
}
QPushButton#btn-sm {
    padding: 2px 7px;
    font-size: 11px;
    background-color: #21262d;
    border: 1px solid #30363d;
}
QPushButton#btn-theme {
    background-color: #21262d;
    border: 1px solid #30363d;
    color: #f0f6fc;
    font-size: 11px;
    padding: 4px 8px;
    border-radius: 4px;
}
QComboBox {
    background-color: #090d13;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 5px 8px;
    color: #f0f6fc;
    font-size: 11.5px;
}
QComboBox:hover {
    border-color: #484f58;
}
QComboBox:focus {
    border-color: #1f6feb;
}
QComboBox QAbstractItemView {
    background-color: #161b22;
    color: #f0f6fc;
    selection-background-color: #1f6feb;
    border: 1px solid #30363d;
    padding: 4px;
}
QTextEdit {
    background-color: #090d13;
    border: 1px solid #30363d;
    border-radius: 6px;
    color: #f0f6fc;
    font-size: 12px;
    line-height: 1.4;
    padding: 6px 8px;
}
QTextEdit:focus {
    border-color: #1f6feb;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #30363d;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #1f6feb;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #58a6ff;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover {
    background: #79c0ff;
}
"""

LIGHT_QSS = """
QMainWindow {
    background-color: #f6f8fa;
    color: #1f2328;
}
QWidget {
    font-family: "Roboto", sans-serif;
    color: #1f2328;
}
QMenuBar {
    background-color: #ffffff;
    color: #1f2328;
    border-bottom: 1px solid #d0d7de;
    font-size: 11px;
    padding: 2px 6px;
}
QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #eaeef2;
    color: #0969da;
}
QMenu {
    background-color: #ffffff;
    color: #1f2328;
    border: 1px solid #d0d7de;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 5px 22px;
    border-radius: 4px;
    font-size: 11px;
}
QMenu::item:selected {
    background-color: #0969da;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background-color: #d0d7de;
    margin: 4px 6px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    border: none;
    background: #f6f8fa;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #d0d7de;
    min-height: 20px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #afb8c1;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QFrame.card-panel {
    background-color: #ffffff;
    border: 1px solid #d0d7de;
    border-radius: 8px;
}
QPushButton {
    background-color: #f6f8fa;
    border: 1px solid #d0d7de;
    color: #1f2328;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #eaeef2;
    border-color: #afb8c1;
}
QPushButton:pressed {
    background-color: #e1e4e8;
}
QPushButton#btn-primary {
    background-color: #1f883d;
    border-color: #1a7f37;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-primary:hover {
    background-color: #1a7f37;
}
QPushButton#btn-blue {
    background-color: #0969da;
    border-color: #0550ae;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-blue:hover {
    background-color: #0550ae;
}
QPushButton#btn-danger {
    background-color: #cf222e;
    border-color: #a40e26;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-danger:hover {
    background-color: #a40e26;
}
QPushButton#btn-sm {
    padding: 2px 7px;
    font-size: 11px;
    background-color: #f6f8fa;
    border: 1px solid #d0d7de;
}
QPushButton#btn-theme {
    background-color: #ffffff;
    border: 1px solid #d0d7de;
    color: #1f2328;
    font-size: 11px;
    padding: 4px 8px;
    border-radius: 4px;
}
QComboBox {
    background-color: #ffffff;
    border: 1px solid #d0d7de;
    border-radius: 6px;
    padding: 5px 8px;
    color: #1f2328;
    font-size: 11.5px;
}
QComboBox:hover {
    border-color: #afb8c1;
}
QComboBox:focus {
    border-color: #0969da;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #1f2328;
    selection-background-color: #0969da;
    border: 1px solid #d0d7de;
    padding: 4px;
}
QTextEdit {
    background-color: #ffffff;
    border: 1px solid #d0d7de;
    border-radius: 6px;
    color: #1f2328;
    font-size: 12px;
    line-height: 1.4;
    padding: 6px 8px;
}
QTextEdit:focus {
    border-color: #0969da;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #d0d7de;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #0969da;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #0969da;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover {
    background: #0550ae;
}
"""


def get_theme_palette(theme_name: str) -> dict:
    """Trả về bảng màu chuẩn THEME_PALETTE theo theme ('dark' hoặc 'light')."""
    return THEME_PALETTE.get(theme_name.lower(), THEME_PALETTE["dark"])


def get_main_window_qss(theme_name: str) -> str:
    """Trả về style tối giản cho QMainWindow & QMenuBar."""
    pal = get_theme_palette(theme_name)
    return f"""
        QMainWindow, QWidget {{
            font-family: "Roboto", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }}
        QMainWindow {{
            background-color: {pal['window_bg']};
        }}
        QMenuBar {{
            background-color: {pal['menubar_bg']};
            color: {pal['menubar_fg']};
            border-bottom: 1px solid {pal['border']};
            padding: 2px 8px;
            font-size: 11.5px;
        }}
        QMenuBar::item {{
            background: transparent;
            padding: 4px 10px;
            border-radius: 4px;
        }}
        QMenuBar::item:selected {{
            background-color: {pal['card_bg']};
            color: {pal['accent']};
        }}
    """

