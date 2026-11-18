"""
Cửa sổ thu gọn nổi (Floating Mini-Window / Picture-in-Picture) khi thu nhỏ cửa sổ chính.
Hiển thị:
1. Thanh trạng thái (chấm màu, text trạng thái, nhãn cảnh báo lỗi/chậm) + nút Mở rộng / Thoát
2. Ô văn bản dịch (1–2 câu gần nhất, bao gồm câu đang nhận diện/dịch trực tiếp)
3. Cụm nút điều khiển (Play/Pause/Resume, Stop, Mute, Save, Clear) đồng bộ 2 chiều với cửa sổ chính.
"""

from typing import Dict, List, Optional

try:
    from PyQt6.QtWidgets import (
        QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
        QSizePolicy, QAbstractButton
    )
    from PyQt6.QtCore import Qt, pyqtSignal as Signal, QSize, QPoint, QEvent
    from PyQt6.QtGui import QFont, QGuiApplication
    from qfluentwidgets import (
        CardWidget, StrongBodyLabel, CaptionLabel,
        PrimaryToolButton, ToolButton, TransparentToolButton, FluentIcon as FIF
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
            QSizePolicy, QAbstractButton
        )
        from PySide6.QtCore import Qt, Signal, QSize, QPoint, QEvent
        from PySide6.QtGui import QFont, QGuiApplication
        from qfluentwidgets import (
            CardWidget, StrongBodyLabel, CaptionLabel,
            PrimaryToolButton, ToolButton, TransparentToolButton, FluentIcon as FIF
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import (
    get_theme_palette,
    get_language_badge_name,
    resolve_status_appearance,
    get_alert_badge_qss,
    apply_fluent_theme_overrides,
)
from src.m1_ui.components.settings_panel import get_stop_icon


if PYQT6_AVAILABLE:
    Qt_Window = getattr(Qt.WindowType, "Window", getattr(Qt, "Window", None))
    Qt_Frameless = getattr(Qt.WindowType, "FramelessWindowHint", getattr(Qt, "FramelessWindowHint", None))
    Qt_StayOnTop = getattr(Qt.WindowType, "WindowStaysOnTopHint", getattr(Qt, "WindowStaysOnTopHint", None))
    Qt_Translucent = getattr(Qt.WidgetAttribute, "WA_TranslucentBackground", getattr(Qt, "WA_TranslucentBackground", None))
    Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None))
    Qt_LeftButton = getattr(Qt.MouseButton, "LeftButton", getattr(Qt, "LeftButton", None))
    Qt_PointingHand = getattr(Qt.CursorShape, "PointingHandCursor", getattr(Qt, "PointingHandCursor", None))
    Qt_OpenHand = getattr(Qt.CursorShape, "OpenHandCursor", getattr(Qt, "OpenHandCursor", None))

    def _truncate_line(text: str, max_chars: int = 180) -> str:
        clean = " ".join((text or "").split())
        if len(clean) <= max_chars:
            return clean
        return clean[:max_chars - 3].rstrip() + "..."


    class _MiniSentenceLabel(QLabel):
        """Một dòng bản dịch hoặc trạng thái đang dịch trong cửa sổ thu gọn."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWordWrap(True)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            f = QFont("Roboto", 9)
            f.setPixelSize(12)
            self.setFont(f)


    class FloatingMiniWindow(QWidget):
        """Cửa sổ thu gọn nổi kiểu video-call overlay khi người dùng thu nhỏ ứng dụng."""

        start_clicked = Signal()
        pause_clicked = Signal()
        resume_clicked = Signal()
        stop_clicked = Signal()
        mute_clicked = Signal()
        save_record_clicked = Signal()
        clear_clicked = Signal()
        expand_clicked = Signal()
        quit_requested = Signal()
        copy_clicked = Signal()
        play_tts_clicked = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self.recorder_state = "idle"
            self.is_muted = False
            self._last_state_type = "normal"
            self._status_raw_text = "Sẵn sàng thu âm"
            self._alert_message = ""
            self._alert_level = ""
            self._recent_completed: List[Dict] = []
            self._pending_stage = ""
            self._pending_text = ""
            self._drag_offset: Optional[QPoint] = None
            self._custom_pos: Optional[QPoint] = None

            self._init_window_flags()
            self._init_ui()
            self.set_theme("dark")
            self._render_translation_slots()

        def _init_window_flags(self):
            flags = Qt_Window | Qt_Frameless | Qt_StayOnTop
            self.setWindowFlags(flags)
            if Qt_Translucent is not None:
                self.setAttribute(Qt_Translucent, True)
            self.setWindowTitle("AI Audio Translator (Thu gọn)")
            self.setMinimumSize(380, 190)
            self.resize(440, 224)
            self.setMaximumWidth(560)

        def _init_ui(self):
            outer = QVBoxLayout(self)
            outer.setContentsMargins(4, 4, 4, 4)
            outer.setSpacing(0)

            self.container_card = CardWidget(self)
            self.container_card.setObjectName("miniContainerCard")
            card_layout = QVBoxLayout(self.container_card)
            card_layout.setContentsMargins(12, 8, 12, 8)
            card_layout.setSpacing(6)

            # 1. Hàng đầu: Status + Nhãn lỗi/chậm + Nút Mở rộng & Thoát
            top_row = QHBoxLayout()
            top_row.setContentsMargins(0, 0, 0, 0)
            top_row.setSpacing(6)

            self.lbl_status_dot = QLabel("●", self.container_card)
            self.lbl_status_dot.setStyleSheet("color: #f59e0b; font-size: 12px;")
            top_row.addWidget(self.lbl_status_dot)

            self.lbl_status_text = StrongBodyLabel("Sẵn sàng thu âm", self.container_card)
            self.lbl_status_text.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
            top_row.addWidget(self.lbl_status_text)

            self.lbl_alert = QLabel("", self.container_card)
            self.lbl_alert.setAlignment(Qt_AlignCenter)
            self.lbl_alert.setFixedHeight(20)
            self.lbl_alert.setMaximumWidth(200)
            self.lbl_alert.hide()
            top_row.addWidget(self.lbl_alert)

            top_row.addStretch(1)

            self.btn_expand = TransparentToolButton(FIF.BACK_TO_WINDOW, self.container_card)
            self.btn_expand.setFixedSize(26, 26)
            self.btn_expand.setIconSize(QSize(14, 14))
            self.btn_expand.setToolTip("Mở rộng về cửa sổ chính")
            if Qt_PointingHand is not None:
                self.btn_expand.setCursor(Qt_PointingHand)
            self.btn_expand.clicked.connect(self.expand_clicked.emit)
            top_row.addWidget(self.btn_expand)

            self.btn_close = TransparentToolButton(FIF.CLOSE, self.container_card)
            self.btn_close.setFixedSize(26, 26)
            self.btn_close.setIconSize(QSize(13, 13))
            self.btn_close.setToolTip("Thoát ứng dụng")
            if Qt_PointingHand is not None:
                self.btn_close.setCursor(Qt_PointingHand)
            self.btn_close.clicked.connect(self.quit_requested.emit)
            top_row.addWidget(self.btn_close)

            card_layout.addLayout(top_row)

            # 2. Ô văn bản dịch (1-2 câu gần nhất, bao gồm câu đang dịch)
            self.trans_box = QFrame(self.container_card)
            self.trans_box.setObjectName("miniTransBox")
            box_layout = QVBoxLayout(self.trans_box)
            box_layout.setContentsMargins(10, 6, 10, 8)
            box_layout.setSpacing(4)

            hdr_row = QHBoxLayout()
            hdr_row.setContentsMargins(0, 0, 0, 0)
            hdr_row.setSpacing(6)

            self.lbl_trans_title = CaptionLabel("BẢN DỊCH GẦN ĐÂY", self.trans_box)
            self.lbl_trans_title.setStyleSheet("font-size: 10px; font-weight: bold;")
            hdr_row.addWidget(self.lbl_trans_title)

            self.badge_tgt_lang = QLabel("TIẾNG ANH", self.trans_box)
            self.badge_tgt_lang.setAlignment(Qt_AlignCenter)
            self.badge_tgt_lang.setFixedHeight(17)
            hdr_row.addWidget(self.badge_tgt_lang)

            hdr_row.addStretch(1)

            self.btn_play_tts = TransparentToolButton(FIF.VOLUME, self.trans_box)
            self.btn_play_tts.setFixedSize(22, 22)
            self.btn_play_tts.setIconSize(QSize(13, 13))
            self.btn_play_tts.setToolTip("Nghe lại câu dịch mới nhất")
            self.btn_play_tts.clicked.connect(self.play_tts_clicked.emit)
            hdr_row.addWidget(self.btn_play_tts)

            self.btn_copy = TransparentToolButton(FIF.COPY, self.trans_box)
            self.btn_copy.setFixedSize(22, 22)
            self.btn_copy.setIconSize(QSize(13, 13))
            self.btn_copy.setToolTip("Sao chép bản dịch")
            self.btn_copy.clicked.connect(self.copy_clicked.emit)
            hdr_row.addWidget(self.btn_copy)

            box_layout.addLayout(hdr_row)

            self.lbl_slot_1 = _MiniSentenceLabel(self.trans_box)
            self.lbl_slot_2 = _MiniSentenceLabel(self.trans_box)
            box_layout.addWidget(self.lbl_slot_1)
            box_layout.addWidget(self.lbl_slot_2)
            box_layout.addStretch(1)

            card_layout.addWidget(self.trans_box, stretch=1)

            # 3. Cụm các nút Action (đồng bộ 1:1 với HeaderBar)
            action_row = QHBoxLayout()
            action_row.setContentsMargins(0, 0, 0, 0)
            action_row.setSpacing(6)

            BTN_W, BTN_H = 34, 28
            ICON_SZ = QSize(15, 15)

            self.btn_start = PrimaryToolButton(FIF.PLAY, self.container_card)
            self.btn_start.setToolTip("Bắt đầu thu âm (Start)")
            self.btn_start.clicked.connect(self._on_start_clicked)

            self.btn_stop = ToolButton(get_stop_icon(), self.container_card)
            self.btn_stop.setToolTip("Dừng hẳn bản ghi hiện tại")
            self.btn_stop.setEnabled(False)
            self.btn_stop.clicked.connect(self.stop_clicked.emit)

            self.btn_mute = ToolButton(FIF.MICROPHONE, self.container_card)
            self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")
            self.btn_mute.clicked.connect(self.mute_clicked.emit)

            self.btn_save = ToolButton(FIF.SAVE, self.container_card)
            self.btn_save.setToolTip("Lưu nhật ký phiên dịch")
            self.btn_save.clicked.connect(self.save_record_clicked.emit)

            self.btn_clear = ToolButton(FIF.DELETE, self.container_card)
            self.btn_clear.setToolTip("Xóa toàn bộ hội thoại")
            self.btn_clear.clicked.connect(self.clear_clicked.emit)

            for btn in (self.btn_start, self.btn_stop, self.btn_mute, self.btn_save, self.btn_clear):
                btn.setFixedSize(BTN_W, BTN_H)
                btn.setIconSize(ICON_SZ)
                action_row.addWidget(btn)

            action_row.addStretch(1)

            self.lbl_drag_hint = CaptionLabel("Kéo để di chuyển", self.container_card)
            self.lbl_drag_hint.setStyleSheet("font-size: 10px;")
            action_row.addWidget(self.lbl_drag_hint)

            card_layout.addLayout(action_row)
            outer.addWidget(self.container_card)
            self._install_drag_filters()

        def _on_start_clicked(self):
            if self.recorder_state == "idle":
                self.start_clicked.emit()
            elif self.recorder_state == "recording":
                self.pause_clicked.emit()
            elif self.recorder_state == "paused":
                self.resume_clicked.emit()

        # -----------------------------------------------------------------
        # Kéo thả cửa sổ tự do trên màn hình (Hỗ trợ cả Wayland & X11)
        # -----------------------------------------------------------------
        def _install_drag_filters(self):
            """Cài đặt eventFilter cho CardWidget và các nhãn con để kéo từ bất kỳ vùng trống nào."""
            targets = [self.container_card] + list(self.container_card.findChildren(QWidget))
            for w in targets:
                if self._is_button_descendant(w):
                    if Qt_PointingHand is not None:
                        w.setCursor(Qt_PointingHand)
                else:
                    w.installEventFilter(self)
                    if Qt_OpenHand is not None and w in (self.container_card, self.lbl_drag_hint):
                        w.setCursor(Qt_OpenHand)

        def _is_button_descendant(self, widget) -> bool:
            w = widget
            while w is not None and w is not self:
                if isinstance(w, QAbstractButton):
                    return True
                w = w.parentWidget()
            return False

        def _is_interactive_child(self, pos: QPoint) -> bool:
            return self._is_button_descendant(self.childAt(pos))

        def _begin_drag(self, event) -> bool:
            wh = self.windowHandle()
            if wh is not None and hasattr(wh, "startSystemMove") and wh.startSystemMove():
                self._drag_offset = None
                return True
            global_pos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
            self._drag_offset = global_pos - self.frameGeometry().topLeft()
            return True

        def _continue_drag(self, event) -> bool:
            if self._drag_offset is not None and (Qt_LeftButton is None or (event.buttons() & Qt_LeftButton)):
                global_pos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
                new_pos = global_pos - self._drag_offset
                self.move(new_pos)
                self._custom_pos = new_pos
                return True
            return False

        def _finish_drag(self) -> bool:
            if self._drag_offset is not None:
                self._drag_offset = None
                self._custom_pos = self.pos()
                return True
            return False

        def eventFilter(self, watched, event):
            etype = event.type()
            if etype == QEvent.Type.MouseButtonPress:
                if Qt_LeftButton is None or event.button() == Qt_LeftButton:
                    if not self._is_button_descendant(watched) and self._begin_drag(event):
                        event.accept()
                        return True
            elif etype == QEvent.Type.MouseMove and self._continue_drag(event):
                event.accept()
                return True
            elif etype == QEvent.Type.MouseButtonRelease and self._finish_drag():
                event.accept()
                return True
            return super().eventFilter(watched, event)

        def mousePressEvent(self, event):
            if Qt_LeftButton is None or event.button() == Qt_LeftButton:
                local_pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                if not self._is_interactive_child(local_pos) and self._begin_drag(event):
                    event.accept()
                    return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if self._continue_drag(event):
                event.accept()
                return
            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            if self._finish_drag():
                event.accept()
                return
            super().mouseReleaseEvent(event)

        def show_floating(self):
            """Đặt vị trí góc dưới-phải ở lần đầu và hiển thị nổi trên cùng."""
            if self._custom_pos is not None:
                self.move(self._custom_pos)
            else:
                screen = QGuiApplication.primaryScreen()
                if screen is not None:
                    avail = screen.availableGeometry()
                    x = max(avail.left(), avail.right() - self.width() - 24)
                    y = max(avail.top(), avail.bottom() - self.height() - 24)
                    self.move(x, y)
            self.show()
            self.raise_()
            self.activateWindow()

        # -----------------------------------------------------------------
        # API Đồng bộ Trạng thái, Ngôn ngữ, Theme & Văn bản dịch
        # -----------------------------------------------------------------
        def set_recorder_state(self, state: str):
            self.recorder_state = state
            if state == "recording":
                self.btn_start.setIcon(FIF.PAUSE)
                self.btn_start.setToolTip("Tạm dừng thu âm (Pause)")
                self.btn_stop.setEnabled(True)
            elif state == "paused":
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setToolTip("Tiếp tục thu âm (Resume)")
                self.btn_stop.setEnabled(True)
            else:
                self.recorder_state = "idle"
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setToolTip("Bắt đầu thu âm (Start)")
                self.btn_stop.setEnabled(False)

        def set_muted_state(self, is_muted: bool):
            self.is_muted = is_muted
            if is_muted:
                self.btn_mute.setIcon(FIF.MUTE)
                self.btn_mute.setToolTip("Bật Microphone (Micro đang tắt)")
            else:
                self.btn_mute.setIcon(FIF.MICROPHONE)
                self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")

        def set_target_badge(self, lang_code: str):
            self.badge_tgt_lang.setText(get_language_badge_name(lang_code))

        def set_status(self, text: str, state_type: str = "normal"):
            self._status_raw_text = text or ""
            self._last_state_type = state_type or "normal"
            info = resolve_status_appearance(self._status_raw_text, self._last_state_type, self.current_theme)
            if info["error_detail"]:
                self.set_alert(info["error_detail"], "error")
            self.lbl_status_text.setText(info["display_status"])
            self.lbl_status_dot.setStyleSheet(f"color: {info['dot_color']}; font-size: 12px;")
            self.lbl_status_text.setStyleSheet(f"color: {info['text_color']};")

        def set_alert(self, message: str, level: str = "warning"):
            msg = (message or "").strip()
            if not msg:
                self.clear_alert()
                return
            self._alert_message = msg
            self._alert_level = "error" if level == "error" else "warning"
            display_msg = msg if msg.startswith("⚠") else f"⚠ {msg}"
            if len(display_msg) > 34:
                display_msg = display_msg[:31].rstrip() + "..."
            self.lbl_alert.setText(display_msg)
            self.lbl_alert.setToolTip(msg)
            self.lbl_alert.setStyleSheet(get_alert_badge_qss(self._alert_level, self.current_theme))
            self.lbl_alert.show()

        def clear_alert(self):
            self._alert_message = ""
            self._alert_level = ""
            self.lbl_alert.setText("")
            self.lbl_alert.setToolTip("")
            self.lbl_alert.hide()

        def set_pending_translation(self, stage: str, text: str = ""):
            """Hiển thị trạng thái câu đang nhận diện/đang dịch trong ô bản dịch."""
            if stage in ("clear", ""):
                self._pending_stage = ""
                self._pending_text = ""
            else:
                self._pending_stage = stage
                self._pending_text = (text or "").strip()
            self._render_translation_slots()

        def append_translation(self, tgt_text: str, metrics: Optional[Dict] = None):
            """Thêm 1 câu đã dịch hoàn tất (xóa trạng thái đang dịch, giữ tối đa 2 câu gần nhất)."""
            m = metrics or {}
            clean_tgt = (tgt_text or "").strip()
            mt_err = m.get("mt_error")
            tts_err = m.get("tts_error")
            if not clean_tgt and not mt_err:
                return
            display_tgt = clean_tgt if clean_tgt else f"[Lỗi dịch: {mt_err}]"
            self._pending_stage = ""
            self._pending_text = ""
            self._recent_completed.append({
                "text": display_tgt,
                "is_error": bool(mt_err or tts_err or not clean_tgt),
            })
            self._recent_completed = self._recent_completed[-2:]
            self._render_translation_slots()

        def sync_translations(self, tgt_lines: List[str]):
            """Đồng bộ danh sách bản dịch gần nhất khi chuyển từ cửa sổ chính sang mini."""
            cleaned = [
                {"text": line.strip(), "is_error": False}
                for line in (tgt_lines or [])
                if line and line.strip()
            ]
            self._recent_completed = cleaned[-2:]
            self._render_translation_slots()

        def clear_translations(self):
            self._recent_completed.clear()
            self._pending_stage = ""
            self._pending_text = ""
            self._render_translation_slots()

        def _style_slot(self, lbl: _MiniSentenceLabel, text: str, role: str):
            """Định dạng 1 dòng bản dịch theo vai trò: empty | prev | latest | error | pending."""
            pal = get_theme_palette(self.current_theme)
            is_dark = self.current_theme == "dark"
            lbl.setText(text)
            if role == "pending":
                bg = "rgba(34, 211, 238, 0.10)" if is_dark else "rgba(2, 132, 199, 0.08)"
                fg = "#67e8f9" if is_dark else "#0369a1"
                border = "rgba(34, 211, 238, 0.35)" if is_dark else "rgba(2, 132, 199, 0.30)"
                lbl.setStyleSheet(
                    f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
                    f"border-radius: 6px; padding: 4px 8px; font-weight: 500;"
                )
            elif role == "error":
                bg = "rgba(239, 68, 68, 0.12)" if is_dark else "rgba(220, 38, 38, 0.08)"
                fg = "#fca5a5" if is_dark else "#b91c1c"
                border = "rgba(239, 68, 68, 0.35)" if is_dark else "rgba(220, 38, 38, 0.25)"
                lbl.setStyleSheet(
                    f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
                    f"border-radius: 6px; padding: 4px 8px;"
                )
            elif role == "latest":
                bg = pal["card_bg"]
                lbl.setStyleSheet(
                    f"background-color: {bg}; color: {pal['text_primary']}; "
                    f"border: 1px solid {pal['border']}; border-radius: 6px; padding: 4px 8px; font-weight: 500;"
                )
            elif role == "prev":
                lbl.setStyleSheet(
                    f"background: transparent; color: {pal['text_secondary']}; "
                    f"border: none; padding: 2px 4px;"
                )
            else:
                lbl.setStyleSheet(
                    f"background: transparent; color: {pal['text_secondary']}; "
                    f"border: none; padding: 4px 4px;"
                )

        def _render_translation_slots(self):
            has_pending = bool(self._pending_stage and self._pending_text)
            if has_pending:
                prefix_map = {
                    "asr": "⏳ Đang nhận diện:",
                    "translating": "⏳ Đang dịch:",
                    "translated": "🔊 Đang phát:",
                }
                pending_str = f"{prefix_map.get(self._pending_stage, '⏳ Đang xử lý:')} {_truncate_line(self._pending_text, 140)}"
                if self._recent_completed:
                    prev_item = self._recent_completed[-1]
                    self.lbl_slot_1.show()
                    self._style_slot(self.lbl_slot_1, _truncate_line(prev_item["text"], 140), "prev")
                    self.lbl_slot_2.show()
                    self._style_slot(self.lbl_slot_2, pending_str, "pending")
                else:
                    self.lbl_slot_1.show()
                    self._style_slot(self.lbl_slot_1, pending_str, "pending")
                    self.lbl_slot_2.hide()
                return

            if not self._recent_completed:
                self.lbl_slot_1.show()
                self._style_slot(
                    self.lbl_slot_1,
                    "Chưa có bản dịch. Bấm ▶ để bắt đầu thu âm và dịch...",
                    "empty"
                )
                self.lbl_slot_2.hide()
                return

            if len(self._recent_completed) == 1:
                item = self._recent_completed[0]
                role = "error" if item.get("is_error") else "latest"
                self.lbl_slot_1.show()
                self._style_slot(self.lbl_slot_1, _truncate_line(item["text"], 180), role)
                self.lbl_slot_2.hide()
            else:
                first, second = self._recent_completed[-2], self._recent_completed[-1]
                self.lbl_slot_1.show()
                self._style_slot(self.lbl_slot_1, _truncate_line(first["text"], 130), "prev")
                self.lbl_slot_2.show()
                role2 = "error" if second.get("is_error") else "latest"
                self._style_slot(self.lbl_slot_2, _truncate_line(second["text"], 160), role2)

        def set_theme(self, theme_name: str):
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)
            apply_fluent_theme_overrides(self, self.current_theme, skip_widgets=(self.lbl_status_text,))
            self.container_card.setStyleSheet(
                f"CardWidget#miniContainerCard {{ "
                f"background-color: {pal['card_bg']}; "
                f"border: 1px solid {pal['border']}; "
                f"border-radius: 12px; }}"
            )
            self.trans_box.setStyleSheet(
                f"QFrame#miniTransBox {{ "
                f"background-color: {pal['card_inner_bg']}; "
                f"border: 1px solid {pal['border']}; "
                f"border-radius: 8px; }}"
            )
            self.lbl_trans_title.setStyleSheet(
                f"color: {pal['text_secondary']}; font-size: 10px; font-weight: bold;"
            )
            self.lbl_drag_hint.setStyleSheet(f"color: {pal['text_secondary']}; font-size: 10px;")
            self.badge_tgt_lang.setStyleSheet(
                f"background-color: {pal['badge_bg']}; color: {pal['accent']}; "
                f"border-radius: 7px; padding: 1px 7px; font-size: 9px; font-weight: bold;"
            )
            if self._alert_message:
                self.lbl_alert.setStyleSheet(get_alert_badge_qss(self._alert_level, self.current_theme))
            self.set_status(self._status_raw_text, self._last_state_type)
            self._render_translation_slots()
else:
    class FloatingMiniWindow:
        pass
