"""
Styling, Themes, and Font Initialization for UI.
Supports dynamic asset resolution via src.core.paths (sys._MEIPASS aware).
"""

import os
from src.core.paths import get_asset_path

FONTS_DIR = get_asset_path("fonts")
STYLES_DIR = get_asset_path("styles")
_FONTS_INITIALIZED = False


def init_app_fonts() -> str:
    """Nạp font Roboto từ assets/fonts vào QFontDatabase một lần, gắn font fallback đa hệ chữ và trả về 'Roboto'."""
    global _FONTS_INITIALIZED
    if _FONTS_INITIALIZED:
        return "Roboto"
    try:
        from PyQt6.QtGui import QFontDatabase, QFont
        from PyQt6.QtCore import QLoggingCategory
    except ImportError:
        try:
            from PySide6.QtGui import QFontDatabase, QFont
            from PySide6.QtCore import QLoggingCategory
        except ImportError:
            QFontDatabase = None
            QFont = None
            QLoggingCategory = None

    if QLoggingCategory is not None:
        # Font Roboto không chứa bảng OpenType cho Devanagari (script 11: Hindi/Nepali/...);
        # Qt sẽ fallback sang font hệ thống (Noto Sans Devanagari/FreeSans), tránh log thừa.
        QLoggingCategory.setFilterRules("qt.text.font.db.warning=false\nqt.text.font.db=false")

    if QFont is not None:
        try:
            QFont.insertSubstitutions(
                "Roboto",
                ["Noto Sans", "Noto Sans Devanagari", "Noto Looped Thai", "Noto Naskh Arabic", "FreeSans", "DejaVu Sans"],
            )
        except Exception:
            pass

    if os.path.exists(FONTS_DIR) and QFontDatabase is not None:
        for f in sorted(os.listdir(FONTS_DIR)):
            if f.lower().endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(FONTS_DIR, f))
    _FONTS_INITIALIZED = True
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
        "scrollbar_bg": "#0b0f17",
        "scrollbar_handle": "#2d3748",
        "scrollbar_hover": "#475569",
    },
    "light": {
        "window_bg": "#eef4fb",
        "menubar_bg": "#f8fbff",
        "menubar_fg": "#1e3a5f",
        "border": "#cbd9ea",
        "card_bg": "#ffffff",
        "card_inner_bg": "#f3f7fc",
        "text_primary": "#1e3a5f",
        "text_secondary": "#5b7493",
        "accent": "#0369a1",
        "osc_bg": "#f3f7fc",
        "osc_grid": "#dbe7f3",
        "osc_idle": "#94a8c0",
        "osc_active": "#0369a1",
        "badge_bg": "#dbeafe",
        "badge_fg": "#1e40af",
        "scrollbar_bg": "#eef3f9",
        "scrollbar_handle": "#c2d2e4",
        "scrollbar_hover": "#1e40af",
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
    background-color: #eef4fb;
    color: #1e3a5f;
}
QWidget {
    font-family: "Roboto", sans-serif;
    color: #1e3a5f;
}
QMenuBar {
    background-color: #f8fbff;
    color: #1e3a5f;
    border-bottom: 1px solid #cbd9ea;
    font-size: 11px;
    padding: 2px 6px;
}
QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #e6eff8;
    color: #0369a1;
}
QMenu {
    background-color: #ffffff;
    color: #1e3a5f;
    border: 1px solid #cbd9ea;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 5px 22px;
    border-radius: 4px;
    font-size: 11px;
}
QMenu::item:selected {
    background-color: #0369a1;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background-color: #cbd9ea;
    margin: 4px 6px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    border: none;
    background: #eef3f9;
    width: 8px;
    margin: 2px 1px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #c2d2e4;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #1e40af;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    background: none;
    border: none;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}
QFrame.card-panel {
    background-color: #ffffff;
    border: 1px solid #cbd9ea;
    border-radius: 8px;
}
QPushButton {
    background-color: #f8fbff;
    border: 1px solid #cbd9ea;
    color: #1e3a5f;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #e6eff8;
    border-color: #9db6d3;
}
QPushButton:pressed {
    background-color: #dbe7f3;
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
    background-color: #0369a1;
    border-color: #075985;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#btn-blue:hover {
    background-color: #075985;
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
    background-color: #f8fbff;
    border: 1px solid #cbd9ea;
}
QPushButton#btn-theme {
    background-color: #ffffff;
    border: 1px solid #cbd9ea;
    color: #1e3a5f;
    font-size: 11px;
    padding: 4px 8px;
    border-radius: 4px;
}
QComboBox {
    background-color: #f8fbff;
    border: 1px solid #cbd9ea;
    border-radius: 6px;
    padding: 5px 8px;
    color: #1e3a5f;
    font-size: 11.5px;
}
QComboBox:hover {
    border-color: #9db6d3;
}
QComboBox:focus {
    border-color: #0369a1;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #1e3a5f;
    selection-background-color: #0369a1;
    border: 1px solid #cbd9ea;
    padding: 4px;
}
QTextEdit {
    background-color: #ffffff;
    border: 1px solid #cbd9ea;
    border-radius: 6px;
    color: #1e3a5f;
    font-size: 12px;
    line-height: 1.4;
    padding: 6px 8px;
}
QTextEdit:focus {
    border-color: #0369a1;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #cbd9ea;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #0369a1;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #0369a1;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover {
    background: #1e40af;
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


LANGUAGE_BADGE_MAP = {
    "vi": "TIẾNG VIỆT",
    "en": "TIẾNG ANH",
    "zh": "TIẾNG TRUNG",
    "ja": "TIẾNG NHẬT",
    "ko": "TIẾNG HÀN",
    "fr": "TIẾNG PHÁP",
    "de": "TIẾNG ĐỨC",
    "es": "TIẾNG TÂY BAN NHA",
    "th": "TIẾNG THÁI",
    "id": "TIẾNG INDO",
    "ru": "TIẾNG NGA",
}


def get_language_badge_name(lang_code: str) -> str:
    """Chuyển đổi mã ngôn ngữ sang nhãn hiển thị viết hoa ngắn gọn."""
    code = (lang_code or "").strip().lower()
    return LANGUAGE_BADGE_MAP.get(code, code.upper() or "--")


def resolve_status_appearance(text: str, state_type: str, theme_name: str) -> dict:
    """Chuẩn hóa text trạng thái, chi tiết lỗi (nếu có) và màu sắc theo theme."""
    raw_text = text or ""
    lower = raw_text.lower()
    is_dark = theme_name.lower() == "dark"
    pal = get_theme_palette(theme_name)

    is_muted = (state_type == "muted")
    is_err = state_type == "error" or (not is_muted and ("lỗi" in lower or "thất bại" in lower))
    is_proc = (not is_err) and (state_type == "processing" or any(
        k in lower for k in ("nhận diện", "đang dịch", "tổng hợp", "xử lý")
    ))
    is_stream = (not is_err) and (state_type == "streaming" or any(
        k in lower for k in ("đang nói", "phát", "lắng nghe")
    ))

    display_status = raw_text
    error_detail = ""
    if is_err:
        if ":" in raw_text:
            head, detail = raw_text.split(":", 1)
            display_status = head.strip() or raw_text
            error_detail = detail.strip() or raw_text
        else:
            error_detail = raw_text

    if is_err:
        dot_color = "#ef4444"
        text_color = "#f87171" if is_dark else "#dc2626"
    elif is_muted:
        dot_color = "#f59e0b"
        text_color = "#fbbf24" if is_dark else "#d97706"
    elif is_proc:
        dot_color = "#22d3ee"
        text_color = "#38bdf8" if is_dark else "#0284c7"
    elif is_stream:
        dot_color = "#10b981"
        text_color = pal["text_primary"]
    else:
        dot_color = "#f59e0b"
        text_color = pal["text_primary"]

    return {
        "display_status": display_status,
        "error_detail": error_detail,
        "dot_color": dot_color,
        "text_color": text_color,
        "is_error": is_err,
    }


def get_alert_badge_qss(level: str, theme_name: str) -> str:
    """Trả về QSS cho nhãn cảnh báo xử lý chậm / lỗi."""
    is_dark = theme_name.lower() == "dark"
    if level == "error":
        bg = "rgba(239, 68, 68, 0.16)" if is_dark else "rgba(220, 38, 38, 0.10)"
        fg = "#fca5a5" if is_dark else "#b91c1c"
        border = "rgba(239, 68, 68, 0.45)" if is_dark else "rgba(220, 38, 38, 0.35)"
    else:
        bg = "rgba(245, 158, 11, 0.16)" if is_dark else "rgba(217, 119, 6, 0.10)"
        fg = "#fcd34d" if is_dark else "#b45309"
        border = "rgba(245, 158, 11, 0.45)" if is_dark else "rgba(217, 119, 6, 0.35)"
    return (
        f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
        f"border-radius: 6px; padding: 1px 8px; font-size: 11px; font-weight: bold;"
    )


def get_scrollbar_qss(theme_name: str) -> str:
    """Trả về QSS thanh cuộn (trong Light mode dùng xám nhạt / xanh đậm, bỏ hoàn toàn nền đen)."""
    pal = get_theme_palette(theme_name)
    return f"""
        QScrollBar:vertical {{
            border: none;
            background: {pal['scrollbar_bg']};
            width: 8px;
            margin: 2px 1px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: {pal['scrollbar_handle']};
            min-height: 24px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {pal['scrollbar_hover']};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
            background: none;
            border: none;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: none;
        }}
        QScrollBar:horizontal {{
            border: none;
            background: {pal['scrollbar_bg']};
            height: 8px;
            margin: 1px 2px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {pal['scrollbar_handle']};
            min-width: 24px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {pal['scrollbar_hover']};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            width: 0px;
            background: none;
            border: none;
        }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            background: none;
        }}
    """


def apply_app_palette(app, theme_name: str):
    """Đồng bộ QPalette toàn ứng dụng (gỡ bỏ màu chữ #000000 đen mặc định ở giao diện sáng)."""
    if app is None:
        return
    try:
        from PyQt6.QtGui import QPalette, QColor
    except ImportError:
        try:
            from PySide6.QtGui import QPalette, QColor
        except ImportError:
            return

    pal_dict = get_theme_palette(theme_name)
    qpal = app.palette()
    is_dark = theme_name.lower() == "dark"

    primary_fg = QColor(pal_dict["text_primary"])
    secondary_fg = QColor(pal_dict["text_secondary"])
    win_bg = QColor(pal_dict["window_bg"])
    card_bg = QColor(pal_dict["card_bg"])
    accent_c = QColor(pal_dict["accent"])
    border_c = QColor(pal_dict["border"])

    for role, col in (
        (QPalette.ColorRole.Window, win_bg),
        (QPalette.ColorRole.WindowText, primary_fg),
        (QPalette.ColorRole.Base, card_bg),
        (QPalette.ColorRole.AlternateBase, QColor(pal_dict["card_inner_bg"])),
        (QPalette.ColorRole.ToolTipBase, card_bg),
        (QPalette.ColorRole.ToolTipText, primary_fg),
        (QPalette.ColorRole.Text, primary_fg),
        (QPalette.ColorRole.Button, card_bg),
        (QPalette.ColorRole.ButtonText, primary_fg),
        (QPalette.ColorRole.PlaceholderText, secondary_fg),
        (QPalette.ColorRole.Highlight, accent_c),
        (QPalette.ColorRole.HighlightedText, QColor("#0b0f17" if is_dark else "#ffffff")),
        (QPalette.ColorRole.Mid, QColor(pal_dict["scrollbar_handle"])),
        (QPalette.ColorRole.Dark, border_c),
    ):
        qpal.setColor(role, col)
    app.setPalette(qpal)


def apply_fluent_theme_overrides(root, theme_name: str, skip_widgets: tuple = ()):
    """
    Ghi đè các rule màu đen mặc định của QFluentWidgets trong Light mode thành
    màu xanh đậm (#1e3a5f) / xám xanh nhạt (#5b7493), giữ tương thích ngược khi chuyển Dark/Light.
    """
    if root is None:
        return
    try:
        from PyQt6.QtWidgets import QWidget
        from PyQt6.QtGui import QColor
        from qfluentwidgets import (
            FluentLabelBase, CaptionLabel, ComboBox, PushButton, PrimaryPushButton,
            CheckBox, SwitchButton, LineEdit, PasswordLineEdit, setCustomStyleSheet
        )
        from qfluentwidgets.components.navigation import NavigationWidget, NavigationPanel
    except ImportError:
        try:
            from PySide6.QtWidgets import QWidget
            from PySide6.QtGui import QColor
            from qfluentwidgets import (
                FluentLabelBase, CaptionLabel, ComboBox, PushButton, PrimaryPushButton,
                CheckBox, SwitchButton, LineEdit, PasswordLineEdit, setCustomStyleSheet
            )
            from qfluentwidgets.components.navigation import NavigationWidget, NavigationPanel
        except ImportError:
            return

    pal_light = THEME_PALETTE["light"]
    pal_dark = THEME_PALETTE["dark"]
    skip_set = set(skip_widgets)
    is_light = (theme_name or "").strip().lower() == "light"

    # Trợ giúp chỉ bind custom stylesheet một lần (và chỉ bind khi thực sự bật Light mode để Dark mode không gánh repolish thừa)
    def _bind_once(widget, light_qss: str, dark_qss: str = ""):
        if not is_light or widget.property("_theme_override_bound"):
            return
        widget.setProperty("_theme_override_bound", True)
        setCustomStyleSheet(widget, light_qss, dark_qss)

    light_cb_qss = (
        f"ComboBox, ModelComboBox {{ "
        f"color: {pal_light['text_primary']}; background-color: {pal_light['menubar_bg']}; "
        f"border: 1px solid {pal_light['border']}; border-bottom: 1px solid #9db6d3; border-radius: 6px; }} "
        f"ComboBox:hover, ModelComboBox:hover {{ background-color: {pal_light['window_bg']}; border-color: #93b4d8; }}"
    )
    light_btn_qss = (
        f"PushButton {{ color: {pal_light['text_primary']}; background-color: {pal_light['menubar_bg']}; "
        f"border: 1px solid {pal_light['border']}; border-bottom: 1px solid #9db6d3; }} "
        f"PushButton:hover {{ background-color: {pal_light['window_bg']}; }}"
    )
    light_toggle_qss = (
        f"CheckBox {{ color: {pal_light['text_primary']}; }} "
        f"SwitchButton {{ color: {pal_light['text_primary']}; }}"
    )
    light_edit_qss = (
        f"LineEdit, PasswordLineEdit {{ color: {pal_light['text_primary']}; "
        f"background-color: {pal_light['card_bg']}; border: 1px solid {pal_light['border']}; "
        f"border-bottom: 1px solid #9db6d3; }}"
    )
    light_nav_qss = (
        f"NavigationPanel {{ background-color: {pal_light['menubar_bg']}; "
        f"border-right: 1px solid {pal_light['border']}; }}"
    )

    widgets = [root] + list(root.findChildren(QWidget))
    for w in widgets:
        if w in skip_set:
            continue
        if isinstance(w, FluentLabelBase):
            if w.property("_theme_color_bound"):
                continue
            w.setProperty("_theme_color_bound", True)
            if isinstance(w, CaptionLabel):
                w.setTextColor(QColor(pal_light["text_secondary"]), QColor(pal_dark["text_secondary"]))
            else:
                w.setTextColor(QColor(pal_light["text_primary"]), QColor(pal_dark["text_primary"]))
        elif isinstance(w, ComboBox):
            _bind_once(w, light_cb_qss, "")
        elif isinstance(w, PushButton) and not isinstance(w, PrimaryPushButton):
            _bind_once(w, light_btn_qss, "")
        elif isinstance(w, (CheckBox, SwitchButton)):
            _bind_once(w, light_toggle_qss, "")
        elif isinstance(w, (LineEdit, PasswordLineEdit)):
            _bind_once(w, light_edit_qss, "")
        elif isinstance(w, NavigationWidget):
            if w.property("_theme_color_bound"):
                continue
            w.setProperty("_theme_color_bound", True)
            w.setTextColor(QColor(pal_light["text_primary"]), QColor(pal_dark["text_primary"]))
            w.setIndicatorColor(QColor(pal_light["accent"]), QColor(pal_dark["accent"]))
        elif isinstance(w, NavigationPanel):
            _bind_once(w, light_nav_qss, "")


