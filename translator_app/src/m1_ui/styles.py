"""
Styling, Themes, and Font Initialization for UI.
Supports dynamic asset resolution via src.core.paths (sys._MEIPASS aware).
"""

import os
from typing import Optional
from src.core.paths import get_asset_path

FONTS_DIR = get_asset_path("fonts")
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

def get_theme_palette(theme_name: str) -> dict:
    """Trả về bảng màu chuẩn THEME_PALETTE theo theme ('dark' hoặc 'light')."""
    return THEME_PALETTE.get(theme_name.lower(), THEME_PALETTE["dark"])


def get_tab_widget_qss(theme_name: str, pane_bg_key: str = "card_bg", pad: int = 10) -> str:
    """Style chuẩn đồng nhất cho QTabWidget trong các hộp thoại (CloudConfig, LanguageManager)."""
    pal = get_theme_palette(theme_name)
    is_dark = theme_name.lower() == "dark"
    tab_sel_bg = "rgba(56, 189, 248, 0.15)" if is_dark else pal["badge_bg"]
    tab_sel_fg = "#38bdf8" if is_dark else pal["badge_fg"]
    tab_bg = "rgba(255, 255, 255, 0.04)" if is_dark else pal["card_inner_bg"]
    pane_bg = "transparent" if pane_bg_key == "transparent" else pal.get(pane_bg_key, pal["card_bg"])
    return f"""
        QTabWidget::pane {{
            border: 1px solid {pal['border']};
            border-radius: 8px;
            padding: {pad}px;
            background: {pane_bg};
        }}
        QTabBar::tab {{
            padding: 8px 16px;
            margin-right: 4px;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            background: {tab_bg};
            color: {pal['text_secondary']};
        }}
        QTabBar::tab:selected {{
            background: {tab_sel_bg};
            color: {tab_sel_fg};
            font-weight: bold;
        }}
    """


def format_duration_ms(val, fallback: str = "-- ms") -> str:
    """Định dạng thời lượng: < 1s hiển thị ms, >= 1s hiển thị s."""
    if not isinstance(val, (int, float)):
        return fallback if val == "--" else str(val)
    if val < 1.0:
        return f"{val * 1000:.0f} ms"
    return f"{val:.2f} s"


def format_slow_warning(metrics: dict) -> Optional[str]:
    """Tạo chuỗi cảnh báo xử lý chậm thống nhất từ metrics độ trễ."""
    asr_d = float(metrics.get("asr_duration") or 0.0)
    mt_d = float(metrics.get("trans_duration") or 0.0)
    tts_d = float(metrics.get("tts_duration") or 0.0)
    e2e_d = float(metrics.get("latency_e2e") or 0.0)
    slow_parts = []
    if asr_d >= 1.5:
        slow_parts.append(f"ASR {asr_d:.2f}s")
    if mt_d >= 1.5:
        slow_parts.append(f"Dịch {mt_d:.2f}s")
    if tts_d >= 2.5:
        slow_parts.append(f"TTS {tts_d:.2f}s")
    if slow_parts:
        return f"Xử lý chậm ({', '.join(slow_parts)})"
    if e2e_d >= 3.0:
        return f"Xử lý chậm ({e2e_d:.2f}s)"
    return None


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


def get_tooltip_qss(theme_name: str) -> str:
    """Trả về QSS chuẩn cho QToolTip đồng bộ với theme Sáng/Tối."""
    pal = get_theme_palette(theme_name)
    return f"""
        QToolTip {{
            background-color: {pal['card_bg']};
            color: {pal['text_primary']};
            border: 1px solid {pal['border']};
            border-radius: 6px;
            padding: 5px 8px;
            font-size: 12px;
        }}
    """


def install_fluent_tooltips(root, show_delay: int = 250):
    """
    Gắn ToolTipFilter chuẩn PyQt6-Fluent-Widgets và WA_AlwaysShowToolTips cho toàn bộ nút/điều khiển
    để tooltip luôn hiển thị nhanh, rõ khi hover (kể cả khi cửa sổ không focus hoặc ở mini mode).
    """
    if root is None:
        return
    try:
        from PyQt6.QtWidgets import QWidget, QAbstractButton, QLabel
        from PyQt6.QtCore import Qt
        from qfluentwidgets import (
            ToolTipFilter, ToolTipPosition,
            ComboBox, SwitchButton, CheckBox, InfoBadge,
        )
        from qfluentwidgets.components.navigation import NavigationWidget
    except ImportError:
        try:
            from PySide6.QtWidgets import QWidget, QAbstractButton, QLabel
            from PySide6.QtCore import Qt
            from qfluentwidgets import (
                ToolTipFilter, ToolTipPosition,
                ComboBox, SwitchButton, CheckBox, InfoBadge,
            )
            from qfluentwidgets.components.navigation import NavigationWidget
        except ImportError:
            return

    wa_always = getattr(Qt.WidgetAttribute, "WA_AlwaysShowToolTips", getattr(Qt, "WA_AlwaysShowToolTips", None))
    if wa_always is not None:
        root.setAttribute(wa_always, True)

    def _bind_filter(widget, pos):
        if bool(widget.property("_hidden_stub")):
            return
        if wa_always is not None:
            widget.setAttribute(wa_always, True)
        existing = [f for f in widget.findChildren(ToolTipFilter) if f.parent() is widget]
        if existing:
            for flt in existing:
                flt.setToolTipDelay(show_delay)
                flt.position = pos
            return
        if not widget.property("_fluent_tooltip_bound"):
            widget.setProperty("_fluent_tooltip_bound", True)
            widget.installEventFilter(ToolTipFilter(widget, showDelay=show_delay, position=pos))

    title_bar = getattr(root, "titleBar", None)
    title_buttons = set()
    if title_bar is not None:
        for attr in ("minBtn", "maxBtn", "closeBtn"):
            btn = getattr(title_bar, attr, None)
            if btn is not None:
                title_buttons.add(btn)

    top_settings = getattr(root, "settings_panel", None)
    interactive_types = (QAbstractButton, ComboBox, SwitchButton, CheckBox, InfoBadge)

    for w in [root] + list(root.findChildren(QWidget)):
        if bool(w.property("_hidden_stub")):
            continue
        if wa_always is not None and w.toolTip():
            w.setAttribute(wa_always, True)

        if isinstance(w, NavigationWidget):
            _bind_filter(w, ToolTipPosition.RIGHT)
            continue

        is_dynamic = bool(w.property("_dynamic_tooltip")) or type(w).__name__ == "TelemetryFooter"
        has_own_tip = bool(w.toolTip())
        is_leaf_tip_label = isinstance(w, QLabel) and (is_dynamic or (has_own_tip and not w.findChildren(QAbstractButton)))
        is_interactive = isinstance(w, interactive_types) and (has_own_tip or is_dynamic)

        if not (is_interactive or is_leaf_tip_label):
            continue

        if w in title_buttons or (top_settings is not None and top_settings.isAncestorOf(w)):
            pos = ToolTipPosition.BOTTOM
        else:
            pos = ToolTipPosition.TOP
        _bind_filter(w, pos)


