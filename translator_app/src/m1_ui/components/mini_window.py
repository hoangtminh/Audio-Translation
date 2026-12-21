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
        QWidget, QVBoxLayout, QHBoxLayout, QLabel,
        QSizePolicy, QAbstractButton
    )
    from PyQt6.QtCore import Qt, pyqtSignal as Signal, QSize, QPoint, QEvent
    from PyQt6.QtGui import QFont, QGuiApplication
    from qfluentwidgets import (
        CardWidget, SimpleCardWidget, StrongBodyLabel, CaptionLabel,
        PrimaryToolButton, ToolButton, TransparentToolButton, FluentIcon as FIF
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QWidget, QVBoxLayout, QHBoxLayout, QLabel,
            QSizePolicy, QAbstractButton
        )
        from PySide6.QtCore import Qt, Signal, QSize, QPoint, QEvent
        from PySide6.QtGui import QFont, QGuiApplication
        from qfluentwidgets import (
            CardWidget, SimpleCardWidget, StrongBodyLabel, CaptionLabel,
            PrimaryToolButton, ToolButton, TransparentToolButton, FluentIcon as FIF
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import (
    get_theme_palette,
    get_language_badge_name,
    get_alert_badge_qss,
    get_tooltip_qss,
    apply_fluent_theme_overrides,
    install_fluent_tooltips,
)
from src.m1_ui.components.media_controls import (
    MediaControlsMixin,
    get_record_idle_icon,
    get_record_stop_icon,
    create_record_timer_badge,
    apply_translation_button_state,
    apply_audio_record_controls,
    attach_context_menu_policy,
)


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


    class FloatingMiniWindow(MediaControlsMixin, QWidget):
        """Cửa sổ thu gọn nổi kiểu video-call overlay khi người dùng thu nhỏ ứng dụng."""

        start_clicked = Signal()
        pause_clicked = Signal()
        resume_clicked = Signal()
        stop_clicked = Signal()
        record_start_clicked = Signal()
        record_pause_clicked = Signal()
        record_resume_clicked = Signal()
        record_stop_clicked = Signal()
        mute_clicked = Signal()
        save_record_clicked = Signal()
        clear_clicked = Signal()
        minimize_clicked = Signal()
        expand_clicked = Signal()
        quit_requested = Signal()
        copy_clicked = Signal()
        play_tts_clicked = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self._init_media_state()
            self._media_compact_timer = True
            self._status_dot_px = 12
            self._alert_max_len = 40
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

            # 1. Hàng đầu: Status + Nút Khép xuống thanh tác vụ / Mở rộng / Thoát
            top_row = QHBoxLayout()
            top_row.setContentsMargins(0, 0, 0, 0)
            top_row.setSpacing(6)

            self.lbl_status_dot = QLabel("●", self.container_card)
            self.lbl_status_dot.setStyleSheet("color: #f59e0b; font-size: 12px;")
            top_row.addWidget(self.lbl_status_dot)

            self.lbl_status_text = StrongBodyLabel("Sẵn sàng thu âm", self.container_card)
            self.lbl_status_text.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
            top_row.addWidget(self.lbl_status_text)

            self.lbl_record_timer = create_record_timer_badge(self.container_card, compact=True)
            top_row.addWidget(self.lbl_record_timer)

            top_row.addStretch(1)

            min_icon = getattr(FIF, "REMOVE", getattr(FIF, "MINIMIZE", None))
            self.btn_minimize = TransparentToolButton(min_icon, self.container_card)
            self.btn_minimize.setFixedSize(26, 26)
            self.btn_minimize.setIconSize(QSize(13, 13))
            self.btn_minimize.setToolTip("Khép cửa sổ thu gọn xuống thanh tác vụ")
            if Qt_PointingHand is not None:
                self.btn_minimize.setCursor(Qt_PointingHand)
            self.btn_minimize.clicked.connect(self.minimize_to_taskbar)
            top_row.addWidget(self.btn_minimize)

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
            self.trans_box = SimpleCardWidget(self.container_card)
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
            self.btn_start.setToolTip("Bắt đầu dịch (Start)")
            self.btn_start.clicked.connect(self._on_start_clicked)
            attach_context_menu_policy(self.btn_start, self._on_start_context_menu)

            self.btn_record = ToolButton(get_record_idle_icon(), self.container_card)
            self.btn_record.clicked.connect(self._on_record_clicked)
            attach_context_menu_policy(self.btn_record, self._on_record_context_menu)

            self.btn_record_stop = ToolButton(get_record_stop_icon(), self.container_card)
            self.btn_record_stop.setProperty("_dynamic_tooltip", True)
            self.btn_record_stop.setToolTip("Dừng hẳn & lưu đoạn ghi âm (.wav)")
            self.btn_record_stop.clicked.connect(self.record_stop_clicked.emit)
            self.btn_record_stop.hide()

            self.btn_stop = self.btn_record_stop

            self.btn_mute = ToolButton(FIF.MICROPHONE, self.container_card)
            self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")
            self.btn_mute.clicked.connect(self.mute_clicked.emit)

            self.btn_save = ToolButton(FIF.SAVE, self.container_card)
            self.btn_save.setToolTip("Lưu nhật ký văn bản & tóm tắt")
            self.btn_save.clicked.connect(self.save_record_clicked.emit)

            self.btn_clear = ToolButton(FIF.DELETE, self.container_card)
            self.btn_clear.setToolTip("Xóa toàn bộ hội thoại")
            self.btn_clear.clicked.connect(self.clear_clicked.emit)

            for btn in (self.btn_start, self.btn_record, self.btn_record_stop, self.btn_mute, self.btn_save, self.btn_clear):
                btn.setFixedSize(BTN_W, BTN_H)
                btn.setIconSize(ICON_SZ)
                action_row.addWidget(btn)

            action_row.addStretch(1)

            self.lbl_alert = QLabel("", self.container_card)
            self.lbl_alert.setObjectName("alertBadge")
            self.lbl_alert.setProperty("_dynamic_tooltip", True)
            self.lbl_alert.setAlignment(Qt_AlignCenter)
            self.lbl_alert.setFixedHeight(22)
            self.lbl_alert.setMaximumWidth(230)
            self.lbl_alert.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            self.lbl_alert.hide()
            action_row.addWidget(self.lbl_alert)

            card_layout.addLayout(action_row)
            outer.addWidget(self.container_card)
            self._install_drag_filters()
            install_fluent_tooltips(self, show_delay=250)
            self.set_audio_record_state("idle", 0.0)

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
                    if Qt_OpenHand is not None and w is self.container_card:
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

        def _reapply_stay_on_top_if_hidden(self):
            """Đảm bảo WM áp dụng lại cờ luôn nổi trên cùng sau chu kỳ thu gọn/ẩn cửa sổ."""
            if Qt_StayOnTop is None or self.isVisible():
                return
            self.setWindowFlag(Qt_StayOnTop, False)
            self.setWindowFlag(Qt_StayOnTop, True)

        def minimize_to_taskbar(self):
            """Khép cửa sổ nhỏ xuống thanh tác vụ cho đến khi người dùng mở lại."""
            self.minimize_clicked.emit()
            self.showMinimized()

        def changeEvent(self, event):
            win_state_evt = getattr(QEvent.Type, "WindowStateChange", getattr(QEvent, "WindowStateChange", None))
            if win_state_evt is not None and event.type() == win_state_evt:
                if not self.isMinimized() and self.isVisible():
                    self.raise_()
            super().changeEvent(event)

        def show_floating(self):
            """Đặt vị trí góc dưới-phải ở lần đầu và hiển thị nổi trên cùng."""
            minimized_flag = getattr(Qt.WindowState, "WindowMinimized", getattr(Qt, "WindowMinimized", None))
            if minimized_flag is not None and (self.windowState() & minimized_flag):
                self.setWindowState(self.windowState() & ~minimized_flag)
            self._reapply_stay_on_top_if_hidden()
            if self._custom_pos is not None:
                self.move(self._custom_pos)
            else:
                screen = QGuiApplication.primaryScreen()
                if screen is not None:
                    avail = screen.availableGeometry()
                    x = max(avail.left(), avail.right() - self.width() - 24)
                    y = max(avail.top(), avail.bottom() - self.height() - 24)
                    self.move(x, y)
            self.showNormal()
            self.raise_()
            self.activateWindow()

        # -----------------------------------------------------------------
        # API Đồng bộ Trạng thái, Ngôn ngữ, Theme & Văn bản dịch
        # -----------------------------------------------------------------
        def set_target_badge(self, lang_code: str):
            self.badge_tgt_lang.setText(get_language_badge_name(lang_code))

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
                    "asr_live": "🎙 Đang nói:",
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
            self.setStyleSheet(get_tooltip_qss(self.current_theme))
            apply_fluent_theme_overrides(self, self.current_theme, skip_widgets=(self.lbl_status_text,))
            self.container_card.setStyleSheet(
                f"CardWidget#miniContainerCard {{ "
                f"background-color: {pal['card_bg']}; "
                f"border: 1px solid {pal['border']}; "
                f"border-radius: 12px; }}"
            )
            self.trans_box.setStyleSheet(
                f"SimpleCardWidget#miniTransBox {{ "
                f"background-color: {pal['card_inner_bg']}; "
                f"border: 1px solid {pal['border']}; "
                f"border-radius: 8px; }}"
            )
            self.lbl_trans_title.setStyleSheet(
                f"color: {pal['text_secondary']}; font-size: 10px; font-weight: bold;"
            )
            self.badge_tgt_lang.setStyleSheet(
                f"background-color: {pal['badge_bg']}; color: {pal['accent']}; "
                f"border-radius: 7px; padding: 1px 7px; font-size: 9px; font-weight: bold;"
            )
            if self._alert_message:
                self.lbl_alert.setStyleSheet(get_alert_badge_qss(self._alert_level, self.current_theme))
            apply_translation_button_state(self.btn_start, self.recorder_state, self.current_theme)
            apply_audio_record_controls(
                self.btn_record,
                self.btn_record_stop,
                self.lbl_record_timer,
                self.audio_record_state,
                elapsed_sec=self._audio_record_elapsed,
                theme_name=self.current_theme,
                compact=True,
            )
            self.set_status(self._status_raw_text, self._last_state_type)
            self._render_translation_slots()
else:
    class FloatingMiniWindow:
        pass
