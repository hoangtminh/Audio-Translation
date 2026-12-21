"""
Tiện ích dùng chung cho cụm nút điều khiển phiên dịch và ghi âm (HeaderBar, FloatingMiniWindow, SettingsPanel).
Sử dụng 100% biểu tượng và component có sẵn từ PyQt6-Fluent-Widgets
(ToolButton, PrimaryToolButton, InfoBadge, RoundMenu, Action, FluentIcon).
"""

from typing import Callable, Optional

from src.m1_ui.styles import get_alert_badge_qss, resolve_status_appearance

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QFont
    from qfluentwidgets import (
        Action,
        FluentIcon as FIF,
        InfoBadge,
        InfoLevel,
        RoundMenu,
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QFont
        from qfluentwidgets import (
            Action,
            FluentIcon as FIF,
            InfoBadge,
            InfoLevel,
            RoundMenu,
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False
        Qt = None
        QColor = None
        QFont = None
        FIF = None
        InfoBadge = None
        InfoLevel = None
        RoundMenu = None
        Action = None


_RECORD_LIGHT_RED = "#dc2626"
_RECORD_DARK_RED = "#f87171"
_RECORD_LIGHT_AMBER = "#d97706"
_RECORD_DARK_AMBER = "#fbbf24"

_TRANSLATION_ACTION_MAP = {
    "idle": "start_clicked",
    "recording": "stop_clicked",
    "paused": "resume_clicked",
}
_RECORD_ACTION_MAP = {
    "idle": "record_start_clicked",
    "recording": "record_pause_clicked",
    "paused": "record_resume_clicked",
}


def _colored_icon(icon, light_hex: str, dark_hex: str):
    if not PYQT6_AVAILABLE or icon is None:
        return None
    if hasattr(icon, "colored") and QColor is not None:
        return icon.colored(QColor(light_hex), QColor(dark_hex))
    return icon


def get_stop_icon(color: str = _RECORD_LIGHT_RED):
    """Trả về FluentIcon Stop chuẩn (POWER_BUTTON) từ PyQt6-Fluent-Widgets."""
    return _colored_icon(FIF.POWER_BUTTON, color, _RECORD_DARK_RED) if PYQT6_AVAILABLE else None


def get_record_idle_icon():
    """FluentIcon vòng tròn đồng tâm màu đỏ (FIF.ALBUM) cho nút Record."""
    return _colored_icon(FIF.ALBUM, _RECORD_LIGHT_RED, _RECORD_DARK_RED)


def get_record_pause_icon():
    """FluentIcon Pause đậm màu đỏ (FIF.PAUSE_BOLD) khi đang ghi âm."""
    return _colored_icon(FIF.PAUSE_BOLD, _RECORD_LIGHT_RED, _RECORD_DARK_RED)


def get_record_resume_icon():
    """FluentIcon Play đậm màu vàng cam (FIF.PLAY_SOLID) khi tạm dừng ghi âm."""
    return _colored_icon(FIF.PLAY_SOLID, _RECORD_LIGHT_AMBER, _RECORD_DARK_AMBER)


def get_record_stop_icon():
    """FluentIcon Dừng hẳn đoạn ghi âm (FIF.POWER_BUTTON màu đỏ)."""
    return _colored_icon(FIF.POWER_BUTTON, _RECORD_LIGHT_RED, _RECORD_DARK_RED)


def format_record_duration(seconds: float) -> str:
    """Định dạng thời lượng ghi âm dạng MM:SS hoặc HH:MM:SS."""
    total_sec = max(0, int(seconds or 0))
    hours, rem = divmod(total_sec, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def create_record_timer_badge(parent=None, compact: bool = False):
    """Tạo InfoBadge chuẩn PyQt6-Fluent-Widgets hiển thị trạng thái và thời lượng ghi âm."""
    if not PYQT6_AVAILABLE or InfoBadge is None:
        return None
    badge = InfoBadge.error("00:00", parent)
    badge.setObjectName("recordTimerBadge")
    badge.setProperty("_compact_timer", bool(compact))
    badge.setProperty("_pulse_on", True)
    badge.setProperty("_dynamic_tooltip", True)
    align_center = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))
    if align_center is not None:
        badge.setAlignment(align_center)
    font = QFont("monospace", 8)
    font.setPixelSize(11)
    weight_bold = getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))
    font.setWeight(weight_bold)
    badge.setFont(font)
    badge.setFixedHeight(22)
    badge.setMinimumWidth(70 if compact else 124)
    badge.hide()
    return badge


def update_record_timer_badge(
    badge,
    state: str,
    elapsed_sec: float = 0.0,
    compact: Optional[bool] = None,
    toggle_pulse: bool = False,
) -> None:
    """Cập nhật text, InfoLevel (ERROR/WARNING) và hiệu ứng nhịp cho InfoBadge thời lượng ghi âm."""
    if not PYQT6_AVAILABLE or badge is None:
        return
    if state not in ("recording", "paused"):
        badge.setProperty("_pulse_on", True)
        badge.hide()
        return

    is_compact = bool(badge.property("_compact_timer")) if compact is None else bool(compact)
    pulse_on = bool(badge.property("_pulse_on")) if badge.property("_pulse_on") is not None else True
    if toggle_pulse and state == "recording":
        pulse_on = not pulse_on
        badge.setProperty("_pulse_on", pulse_on)
    elif state != "recording":
        pulse_on = True
        badge.setProperty("_pulse_on", True)

    time_str = format_record_duration(elapsed_sec)
    if state == "recording":
        dot = "●" if pulse_on else "○"
        text = f"{dot} {time_str}" if is_compact else f"{dot} Đang ghi {time_str}"
        tooltip = f"Đang ghi âm thanh đầu vào: {time_str}"
        if InfoLevel is not None and hasattr(badge, "setLevel"):
            badge.setLevel(InfoLevel.ERROR)
    else:
        text = f"⏸ {time_str}" if is_compact else f"⏸ Tạm dừng {time_str}"
        tooltip = f"Đang tạm dừng ghi âm tại {time_str}"
        if InfoLevel is not None and hasattr(badge, "setLevel"):
            badge.setLevel(InfoLevel.WARNING)

    badge.setText(text)
    badge.setToolTip(tooltip)
    badge.adjustSize()
    if badge.height() != 22:
        badge.setFixedHeight(22)
    badge.show()


def apply_translation_button_state(btn_start, state: str, theme_name: str = "dark") -> None:
    """Đồng bộ FluentIcon và tooltip của nút Start/Stop phiên dịch."""
    if not PYQT6_AVAILABLE or btn_start is None:
        return
    if state == "recording":
        btn_start.setIcon(FIF.POWER_BUTTON)
        btn_start.setToolTip("Dừng phiên dịch (Stop) • Chuột phải: Tạm dừng")
    elif state == "paused":
        btn_start.setIcon(FIF.PLAY)
        btn_start.setToolTip("Tiếp tục phiên dịch (Resume) • Chuột phải: Dừng")
    else:
        btn_start.setIcon(FIF.PLAY)
        btn_start.setToolTip("Bắt đầu dịch (Start)")
    btn_start.setEnabled(True)


def apply_audio_record_controls(
    btn_record,
    btn_record_stop,
    lbl_timer,
    state: str,
    elapsed_sec: float = 0.0,
    theme_name: str = "dark",
    compact: bool = False,
    toggle_pulse: bool = False,
) -> None:
    """Đồng bộ cụm nút ghi âm đầu vào bằng FluentIcon & InfoBadge."""
    if not PYQT6_AVAILABLE or btn_record is None:
        return

    if state == "recording":
        btn_record.setIcon(get_record_pause_icon())
        btn_record.setToolTip("Tạm dừng ghi âm (Pause Record) • Chuột phải: Dừng & lưu")
        stop_active = True
    elif state == "paused":
        btn_record.setIcon(get_record_resume_icon())
        btn_record.setToolTip("Tiếp tục ghi âm (Resume Record) • Chuột phải: Dừng & lưu")
        stop_active = True
    else:
        btn_record.setIcon(get_record_idle_icon())
        btn_record.setToolTip("Bắt đầu ghi âm đầu vào từ lúc này (Record)")
        stop_active = False

    if btn_record_stop is not None:
        if stop_active:
            btn_record_stop.setIcon(get_record_stop_icon())
            btn_record_stop.setToolTip("Dừng hẳn & lưu đoạn ghi âm (.wav)")
        is_stub = bool(btn_record_stop.property("_hidden_stub"))
        btn_record_stop.setEnabled(stop_active)
        btn_record_stop.setVisible(stop_active and not is_stub)

    update_record_timer_badge(
        lbl_timer,
        state,
        elapsed_sec=elapsed_sec,
        compact=compact,
        toggle_pulse=toggle_pulse,
    )


def apply_mute_button_state(btn_mute, is_muted: bool) -> None:
    """Đồng bộ FluentIcon và tooltip của nút Mute Microphone."""
    if not PYQT6_AVAILABLE or btn_mute is None:
        return
    if is_muted:
        btn_mute.setIcon(FIF.MUTE)
        btn_mute.setToolTip("Bật Microphone (Micro đang tắt)")
    else:
        btn_mute.setIcon(FIF.MICROPHONE)
        btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")


def attach_context_menu_policy(widget, handler: Callable) -> None:
    """Kích hoạt CustomContextMenu cho nút hành động."""
    if not PYQT6_AVAILABLE or widget is None:
        return
    ctx_policy = getattr(Qt.ContextMenuPolicy, "CustomContextMenu", getattr(Qt, "CustomContextMenu", None))
    if ctx_policy is not None:
        widget.setContextMenuPolicy(ctx_policy)
        widget.customContextMenuRequested.connect(handler)


def _exec_menu(menu, global_pos) -> None:
    if hasattr(menu, "exec"):
        menu.exec(global_pos)
    elif hasattr(menu, "exec_"):
        menu.exec_(global_pos)


def show_translation_context_menu(
    parent,
    anchor_btn,
    pos,
    recorder_state: str,
    on_start: Callable,
    on_pause: Callable,
    on_resume: Callable,
    on_stop: Callable,
) -> None:
    """Hiển thị RoundMenu Fluent cho nút phiên dịch."""
    if not PYQT6_AVAILABLE or RoundMenu is None or Action is None:
        return
    menu = RoundMenu(parent=parent)
    if recorder_state == "idle":
        menu.addAction(Action(FIF.PLAY, "Bắt đầu dịch", triggered=on_start))
    elif recorder_state == "recording":
        menu.addAction(Action(FIF.PAUSE, "Tạm dừng phiên dịch", triggered=on_pause))
        menu.addAction(Action(FIF.POWER_BUTTON, "Dừng phiên dịch", triggered=on_stop))
    elif recorder_state == "paused":
        menu.addAction(Action(FIF.PLAY, "Tiếp tục phiên dịch", triggered=on_resume))
        menu.addAction(Action(FIF.POWER_BUTTON, "Dừng phiên dịch", triggered=on_stop))
    _exec_menu(menu, anchor_btn.mapToGlobal(pos))


def show_record_context_menu(
    parent,
    anchor_btn,
    pos,
    record_state: str,
    on_start: Callable,
    on_pause: Callable,
    on_resume: Callable,
    on_stop: Callable,
) -> None:
    """Hiển thị RoundMenu Fluent cho nút Record."""
    if not PYQT6_AVAILABLE or RoundMenu is None or Action is None:
        return
    menu = RoundMenu(parent=parent)
    if record_state == "idle":
        menu.addAction(Action(get_record_idle_icon(), "Bắt đầu ghi âm", triggered=on_start))
    elif record_state == "recording":
        menu.addAction(Action(FIF.PAUSE, "Tạm dừng ghi âm", triggered=on_pause))
        menu.addAction(Action(get_record_stop_icon(), "Dừng & lưu đoạn ghi âm...", triggered=on_stop))
    elif record_state == "paused":
        menu.addAction(Action(FIF.PLAY, "Tiếp tục ghi âm", triggered=on_resume))
        menu.addAction(Action(get_record_stop_icon(), "Dừng & lưu đoạn ghi âm...", triggered=on_stop))
    _exec_menu(menu, anchor_btn.mapToGlobal(pos))


class MediaControlsMixin:
    """Mixin dùng chung cho các panel/cửa sổ chứa cụm nút phiên dịch, ghi âm và trạng thái."""

    _media_compact_timer: bool = False
    _status_dot_px: int = 13
    _alert_max_len: int = 64

    def _init_media_state(self):
        self.current_theme = "dark"
        self.recorder_state = "idle"
        self.audio_record_state = "idle"
        self._audio_record_elapsed = 0.0
        self.is_muted = False
        self._last_state_type = "normal"
        self._status_raw_text = "Sẵn sàng thu âm"
        self._alert_message = ""
        self._alert_level = ""

    def _on_start_clicked(self):
        sig_name = _TRANSLATION_ACTION_MAP.get(self.recorder_state)
        if sig_name and hasattr(self, sig_name):
            getattr(self, sig_name).emit()

    def _on_start_context_menu(self, pos):
        show_translation_context_menu(
            self,
            self.btn_start,
            pos,
            self.recorder_state,
            self.start_clicked.emit,
            self.pause_clicked.emit,
            self.resume_clicked.emit,
            self.stop_clicked.emit,
        )

    def _on_record_clicked(self):
        sig_name = _RECORD_ACTION_MAP.get(self.audio_record_state)
        if sig_name and hasattr(self, sig_name):
            getattr(self, sig_name).emit()

    def _on_record_context_menu(self, pos):
        show_record_context_menu(
            self,
            self.btn_record,
            pos,
            self.audio_record_state,
            self.record_start_clicked.emit,
            self.record_pause_clicked.emit,
            self.record_resume_clicked.emit,
            self.record_stop_clicked.emit,
        )

    def set_recorder_state(self, state: str):
        """Cập nhật trạng thái nút điều khiển phiên dịch (Bắt đầu / Dừng / Tiếp tục)."""
        self.recorder_state = state if state in ("recording", "paused") else "idle"
        apply_translation_button_state(self.btn_start, self.recorder_state, self.current_theme)

    def set_audio_record_state(self, state: str, elapsed_sec: Optional[float] = None):
        """Cập nhật trạng thái cụm nút ghi âm WAV (Record / Tạm dừng / Dừng hẳn)."""
        self.audio_record_state = state if state in ("recording", "paused") else "idle"
        if elapsed_sec is not None:
            self._audio_record_elapsed = float(elapsed_sec)
        elif self.audio_record_state == "idle":
            self._audio_record_elapsed = 0.0
        apply_audio_record_controls(
            self.btn_record,
            self.btn_record_stop,
            getattr(self, "lbl_record_timer", None),
            self.audio_record_state,
            elapsed_sec=self._audio_record_elapsed,
            theme_name=self.current_theme,
            compact=self._media_compact_timer,
        )

    def set_audio_record_elapsed(self, elapsed_sec: float):
        """Cập nhật đồng hồ thời lượng ghi âm."""
        self._audio_record_elapsed = float(elapsed_sec)
        if self.audio_record_state != "idle":
            apply_audio_record_controls(
                self.btn_record,
                self.btn_record_stop,
                getattr(self, "lbl_record_timer", None),
                self.audio_record_state,
                elapsed_sec=self._audio_record_elapsed,
                theme_name=self.current_theme,
                compact=self._media_compact_timer,
                toggle_pulse=True,
            )

    def set_muted_state(self, is_muted: bool):
        """Cập nhật icon và tooltip nút Mute."""
        self.is_muted = is_muted
        apply_mute_button_state(self.btn_mute, is_muted)

    def set_alert(self, message: str, level: str = "warning"):
        """Hiển thị cảnh báo xử lý chậm hoặc lỗi ngay cạnh trạng thái."""
        msg = (message or "").strip()
        if not msg:
            self.clear_alert()
            return
        self._alert_message = msg
        self._alert_level = "error" if level == "error" else "warning"
        display_msg = msg if msg.startswith("⚠") else f"⚠ {msg}"
        if len(display_msg) > self._alert_max_len:
            display_msg = display_msg[: self._alert_max_len - 3].rstrip() + "..."
        self.lbl_alert.setText(display_msg)
        self.lbl_alert.setToolTip(msg)
        self.lbl_alert.setStyleSheet(get_alert_badge_qss(self._alert_level, self.current_theme))
        self.lbl_alert.show()

    def clear_alert(self):
        """Ẩn nhãn cảnh báo khi hoạt động trở lại bình thường."""
        self._alert_message = ""
        self._alert_level = ""
        self.lbl_alert.setText("")
        self.lbl_alert.setToolTip("")
        self.lbl_alert.hide()

    def set_status(self, text: str, state_type: str = "normal"):
        """Cập nhật văn bản, màu sắc trạng thái và đồng bộ lỗi sang nhãn cảnh báo."""
        self._status_raw_text = text or ""
        self._last_state_type = state_type or "normal"
        info = resolve_status_appearance(self._status_raw_text, self._last_state_type, self.current_theme)
        if info["error_detail"]:
            self.set_alert(info["error_detail"], "error")
        self.lbl_status_text.setText(info["display_status"])
        self.lbl_status_dot.setStyleSheet(f"color: {info['dot_color']}; font-size: {self._status_dot_px}px;")
        self.lbl_status_text.setStyleSheet(f"color: {info['text_color']};")
