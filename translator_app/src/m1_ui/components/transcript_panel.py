"""
Component hai hộp hội thoại song song (KẾT QUẢ ASR & KẾT QUẢ DỊCH) với độ cao từng dòng đồng bộ
và cuộn dọc đồng bộ 2 chiều (TranscriptPanel).
"""

from datetime import datetime
from typing import Dict, List, Optional, Tuple

try:
    from PyQt6.QtWidgets import (
        QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
        QScrollArea, QSizePolicy, QApplication
    )
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QFont, QFontMetrics
    from qfluentwidgets import (
        CardWidget, StrongBodyLabel, TransparentToolButton,
        FluentIcon as FIF, InfoBar, InfoBarPosition
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
            QScrollArea, QSizePolicy, QApplication
        )
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QFont, QFontMetrics
        from qfluentwidgets import (
            CardWidget, StrongBodyLabel, TransparentToolButton,
            FluentIcon as FIF, InfoBar, InfoBarPosition
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import (
    format_duration_ms,
    get_language_badge_name,
    get_scrollbar_qss,
    get_theme_palette,
)

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None)) if PYQT6_AVAILABLE else None
Qt_TextSelectable = getattr(
    Qt.TextInteractionFlag, "TextSelectableByMouse",
    getattr(Qt, "TextSelectableByMouse", None)
) if PYQT6_AVAILABLE else None
Qt_ScrollOn = getattr(Qt.ScrollBarPolicy, "ScrollBarAlwaysOn", getattr(Qt, "ScrollBarAlwaysOn", None)) if PYQT6_AVAILABLE else None
Qt_ScrollOff = getattr(Qt.ScrollBarPolicy, "ScrollBarAlwaysOff", getattr(Qt, "ScrollBarAlwaysOff", None)) if PYQT6_AVAILABLE else None
Qt_TextWordWrap = getattr(Qt.TextFlag, "TextWordWrap", getattr(Qt, "TextWordWrap", None)) if PYQT6_AVAILABLE else None


def _format_duration_ms(seconds: Optional[float]) -> str:
    """Định dạng thời gian xử lý gọn gàng (ms hoặc s)."""
    if seconds is None:
        return "--"
    try:
        return format_duration_ms(float(seconds), fallback="--")
    except (TypeError, ValueError):
        return "--"


if PYQT6_AVAILABLE:
    class _MessageRowWidget(QFrame):
        """Một dòng hội thoại kèm thời điểm hoàn thành và thời gian xử lý."""

        def __init__(self, text: str, meta_text: str, is_error: bool = False, is_live: bool = False, parent=None):
            super().__init__(parent)
            self.setObjectName("transcriptRowCard")
            self.raw_text = text or ""
            self.meta_text = meta_text or ""
            self.is_error = is_error
            self.is_live = is_live

            layout = QVBoxLayout(self)
            layout.setContentsMargins(10, 8, 10, 8)
            layout.setSpacing(6)

            self.lbl_text = QLabel(self.raw_text, self)
            self.lbl_text.setWordWrap(True)
            if Qt_TextSelectable is not None:
                self.lbl_text.setTextInteractionFlags(Qt_TextSelectable)
            f_text = QFont("Roboto", 10)
            f_text.setPixelSize(13)
            self.lbl_text.setFont(f_text)
            layout.addWidget(self.lbl_text)

            layout.addStretch(1)

            self.lbl_meta = QLabel(self.meta_text, self)
            f_meta = QFont("Roboto", 8)
            f_meta.setPixelSize(11)
            self.lbl_meta.setFont(f_meta)
            layout.addWidget(self.lbl_meta)

            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        def set_content(
            self,
            text: str,
            meta_text: str,
            is_error: Optional[bool] = None,
            is_live: Optional[bool] = None,
        ):
            self.raw_text = text or ""
            self.meta_text = meta_text or ""
            if is_error is not None:
                self.is_error = bool(is_error)
            if is_live is not None:
                self.is_live = bool(is_live)
            self.lbl_text.setText(self.raw_text)
            self.lbl_meta.setText(self.meta_text)

        def height_for_width(self, card_width: int) -> int:
            """Tính chính xác chiều cao cần thiết theo chiều rộng hiện tại của hộp thoại."""
            inner_w = max(120, int(card_width) - 22)
            text_h = 0
            if self.lbl_text.hasHeightForWidth():
                text_h = self.lbl_text.heightForWidth(inner_w)
            fm = QFontMetrics(self.lbl_text.font())
            flags = Qt_TextWordWrap if Qt_TextWordWrap is not None else 0
            rect = fm.boundingRect(0, 0, inner_w, 10000, flags, self.raw_text or " ")
            text_h = max(text_h, rect.height(), fm.lineSpacing())
            meta_h = max(16, self.lbl_meta.sizeHint().height())
            return 8 + text_h + 6 + meta_h + 8 + 4

        def apply_theme(self, theme_name: str):
            pal = get_theme_palette(theme_name)
            is_dark = (theme_name == "dark")
            if self.is_live:
                border_color = "#22d3ee" if is_dark else "#0284c7"
                bg_color = "rgba(34, 211, 238, 0.08)" if is_dark else "rgba(2, 132, 199, 0.07)"
                text_color = "#cffafe" if is_dark else "#0c4a6e"
                meta_color = "#22d3ee" if is_dark else "#0369a1"
            else:
                border_color = "#ef4444" if self.is_error else pal["border"]
                bg_color = pal["card_inner_bg"]
                text_color = ("#f87171" if is_dark else "#dc2626") if self.is_error else pal["text_primary"]
                meta_color = pal["text_secondary"]

            self.setStyleSheet(
                f"QFrame#transcriptRowCard {{ "
                f"background-color: {bg_color}; "
                f"border: 1px {'dashed' if self.is_live else 'solid'} {border_color}; "
                f"border-radius: 6px; }}"
            )
            self.lbl_text.setStyleSheet(f"color: {text_color}; background: transparent; border: none;")
            self.lbl_meta.setStyleSheet(f"color: {meta_color}; background: transparent; border: none;")


    class TranscriptPanel(QWidget):
        """
        Cặp hộp thoại song song:
        - Trái: Kết quả ASR (văn bản gốc + thời điểm & độ trễ ASR)
        - Phải: Kết quả Dịch (văn bản dịch + thời điểm & độ trễ Dịch/TTS hoặc lỗi)
        Đảm bảo chiều cao từng cặp dòng luôn khớp nhau và cuộn dọc đồng bộ 2 bên.
        """

        def __init__(self, parent=None):
            super().__init__(parent)
            self.current_theme = "dark"
            self._syncing_scroll = False
            self._asr_lines: List[str] = []
            self._tgt_lines: List[str] = []
            self.row_pairs: List[Tuple[_MessageRowWidget, _MessageRowWidget]] = []
            self._live_row_pair: Optional[Tuple[_MessageRowWidget, _MessageRowWidget]] = None
            self._committed_rows: Dict[Tuple[Optional[str], int], Tuple[int, _MessageRowWidget, _MessageRowWidget]] = {}
            self._init_ui()

        def _create_transcript_card(self, title: str, default_badge: str, copy_tooltip: str, on_copy, extra_buttons=()):
            card = CardWidget(self)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            card_layout.setSpacing(6)

            hdr = QHBoxLayout()
            hdr.setContentsMargins(2, 0, 2, 0)
            hdr.setSpacing(6)

            lbl_title = StrongBodyLabel(title)
            lbl_title.setFixedHeight(26)
            badge = QLabel(default_badge)
            badge.setAlignment(Qt_AlignCenter)
            badge.setFixedHeight(20)

            btn_copy = TransparentToolButton(FIF.COPY)
            btn_copy.setFixedSize(26, 26)
            btn_copy.setToolTip(copy_tooltip)
            btn_copy.clicked.connect(on_copy)

            hdr.addWidget(lbl_title)
            hdr.addStretch()
            hdr.addWidget(badge)
            for btn in extra_buttons:
                hdr.addWidget(btn)
            hdr.addWidget(btn_copy)
            card_layout.addLayout(hdr)

            scroll, container, list_layout = self._create_scroll_column(card)
            card_layout.addWidget(scroll, 1)
            return card, lbl_title, badge, btn_copy, scroll, container, list_layout

        def _init_ui(self):
            root_layout = QHBoxLayout(self)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(12)

            (
                self.asr_card, self.lbl_asr_title, self.badge_src_lang, self.btn_copy_asr,
                self.scroll_asr, self.asr_container, self.asr_list_layout,
            ) = self._create_transcript_card(
                "KẾT QUẢ ASR (NGUỒN)", "TIẾNG ANH", "Sao chép toàn bộ văn bản gốc", self.copy_asr,
            )
            root_layout.addWidget(self.asr_card, 1)

            self.btn_play_tts = TransparentToolButton(FIF.VOLUME)
            self.btn_play_tts.setFixedSize(26, 26)
            self.btn_play_tts.setToolTip("Phát lại âm thanh TTS của câu mới nhất")

            (
                self.tts_card, self.lbl_tts_title, self.badge_tgt_lang, self.btn_copy_tts,
                self.scroll_tts, self.tts_container, self.tts_list_layout,
            ) = self._create_transcript_card(
                "KẾT QUẢ DỊCH (ĐÍCH)", "TIẾNG VIỆT", "Sao chép toàn bộ văn bản dịch", self.copy_tgt,
                extra_buttons=(self.btn_play_tts,),
            )
            root_layout.addWidget(self.tts_card, 1)

            self._stick_to_bottom = True
            self._programmatic_scroll = False
            self._deferred_scroll_timer = QTimer(self)
            self._deferred_scroll_timer.setSingleShot(True)
            self._deferred_scroll_timer.timeout.connect(self._apply_stick_to_bottom_if_needed)
            # Đồng bộ thanh cuộn dọc 2 bên và giữ auto-scroll xuống cuối khi layout cập nhật
            self.scroll_asr.verticalScrollBar().valueChanged.connect(self._on_left_scroll)
            self.scroll_tts.verticalScrollBar().valueChanged.connect(self._on_right_scroll)
            self.scroll_asr.verticalScrollBar().rangeChanged.connect(self._on_scroll_range_changed)
            self.scroll_tts.verticalScrollBar().rangeChanged.connect(self._on_scroll_range_changed)

            self.set_theme("dark")

        def _create_scroll_column(self, parent_card: QWidget) -> Tuple[QScrollArea, QWidget, QVBoxLayout]:
            scroll = QScrollArea(parent_card)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame if hasattr(QFrame, "Shape") else QFrame.NoFrame)
            if Qt_ScrollOn is not None:
                scroll.setVerticalScrollBarPolicy(Qt_ScrollOn)
            if Qt_ScrollOff is not None:
                scroll.setHorizontalScrollBarPolicy(Qt_ScrollOff)

            container = QWidget()
            container.setObjectName("transcriptColumnContainer")
            list_layout = QVBoxLayout(container)
            list_layout.setContentsMargins(6, 6, 6, 6)
            list_layout.setSpacing(8)
            list_layout.addStretch(1)

            scroll.setWidget(container)
            return scroll, container, list_layout

        def _update_stick_to_bottom(self, sb):
            if self._programmatic_scroll or self._syncing_scroll:
                return
            max_val = sb.maximum()
            if max_val <= 0 or sb.value() >= max_val - 24:
                self._stick_to_bottom = True
            elif sb.value() < max_val - 60:
                self._stick_to_bottom = False

        def _sync_scroll(self, source_sb, target_sb, value: int):
            self._update_stick_to_bottom(source_sb)
            if self._syncing_scroll:
                return
            self._syncing_scroll = True
            try:
                target_sb.setValue(value)
            finally:
                self._syncing_scroll = False

        def _on_left_scroll(self, value: int):
            self._sync_scroll(self.scroll_asr.verticalScrollBar(), self.scroll_tts.verticalScrollBar(), value)

        def _on_right_scroll(self, value: int):
            self._sync_scroll(self.scroll_tts.verticalScrollBar(), self.scroll_asr.verticalScrollBar(), value)

        def _sync_row_heights(self):
            """Đảm bảo mọi cặp dòng (trái, phải) luôn có cùng chiều cao pixel."""
            pairs = list(self.row_pairs)
            if self._live_row_pair is not None:
                pairs.append(self._live_row_pair)
            if not pairs:
                return
            w_left = self.scroll_asr.viewport().width() - 12
            w_right = self.scroll_tts.viewport().width() - 12
            col_w = max(140, min(w_left, w_right))
            for left_row, right_row in pairs:
                h_l = left_row.height_for_width(col_w)
                h_r = right_row.height_for_width(col_w)
                target_h = max(h_l, h_r, 56)
                left_row.setFixedHeight(target_h)
                right_row.setFixedHeight(target_h)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._sync_row_heights()
            QTimer.singleShot(0, self._scroll_to_bottom_synced if self._stick_to_bottom else self._sync_row_heights)

        def showEvent(self, event):
            super().showEvent(event)
            QTimer.singleShot(0, self._scroll_to_bottom_synced if self._stick_to_bottom else self._sync_row_heights)

        def set_theme(self, theme_name: str):
            """Cập nhật style theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            badge_style = (
                f"background-color: {pal['badge_bg']}; color: {pal['badge_fg']}; "
                f"border-radius: 9px; padding: 1px 8px; font-size: 10px; font-weight: bold;"
            )
            self.badge_src_lang.setStyleSheet(badge_style)
            self.badge_tgt_lang.setStyleSheet(badge_style)

            sb_qss = get_scrollbar_qss(self.current_theme)
            scroll_bg = (
                f"QScrollArea {{ background-color: {pal['window_bg']}; "
                f"border: 1px solid {pal['border']}; border-radius: 6px; }}"
                f"QWidget#transcriptColumnContainer {{ background-color: {pal['window_bg']}; }}"
                f"{sb_qss}"
            )
            self.scroll_asr.setStyleSheet(scroll_bg)
            self.scroll_tts.setStyleSheet(scroll_bg)

            for left_row, right_row in self.row_pairs:
                left_row.apply_theme(self.current_theme)
                right_row.apply_theme(self.current_theme)
            if self._live_row_pair is not None:
                self._live_row_pair[0].apply_theme(self.current_theme)
                self._live_row_pair[1].apply_theme(self.current_theme)
            self._sync_row_heights()

        def set_source_badge(self, lang_code: str):
            self.badge_src_lang.setText(get_language_badge_name(lang_code))

        def set_target_badge(self, lang_code: str):
            self.badge_tgt_lang.setText(get_language_badge_name(lang_code))

        def _remove_live_row_pair(self):
            if self._live_row_pair is None:
                return
            left_live, right_live = self._live_row_pair
            self._live_row_pair = None
            self.asr_list_layout.removeWidget(left_live)
            self.tts_list_layout.removeWidget(right_live)
            left_live.deleteLater()
            right_live.deleteLater()

        def _commit_insert_index(self) -> int:
            # Chèn dòng tiếp theo ngay sau tất cả câu đã chốt (và phía trên dòng Live Draft + stretch đáy)
            return len(self.row_pairs)

        @staticmethod
        def _commit_lookup_key(seg_id: Optional[int], metrics: Optional[Dict]) -> Optional[Tuple[Optional[str], int]]:
            if seg_id is None:
                return None
            sess_id = (metrics or {}).get("session_id")
            return (str(sess_id) if sess_id else None, int(seg_id))

        def _find_updatable_row(self, row_key: Optional[Tuple[Optional[str], int]]):
            if row_key is None:
                return None
            existing = self._committed_rows.get(row_key)
            if existing is None:
                return None
            # Không ghi đè câu cũ đã hoàn tất nếu nguồn gọi không gắn session_id tái sử dụng segment_id
            if row_key[0] is None and self._tgt_lines[existing[0]] != "":
                return None
            return existing

        def update_live_draft(self, src_text: str, tgt_text: str = ""):
            """Cập nhật dòng 'Đang nói (Live)' trực tiếp ở cuối cột hội thoại mà không lưu vào lịch sử chốt."""
            clean_src = (src_text or "").strip()
            if not clean_src:
                self._remove_live_row_pair()
                self._sync_row_heights()
                if self._stick_to_bottom:
                    QTimer.singleShot(0, self._scroll_to_bottom_synced)
                return

            right_preview = (tgt_text or "").strip() or "⏳ Đang nghe & nhận diện trực tiếp..."
            if self._live_row_pair is None:
                left_row = _MessageRowWidget(
                    clean_src,
                    "🎙 Đang nói (Live)...",
                    is_error=False,
                    is_live=True,
                    parent=self.asr_container,
                )
                right_row = _MessageRowWidget(
                    right_preview,
                    "⏳ Chờ hết câu để dịch & phát M8",
                    is_error=False,
                    is_live=True,
                    parent=self.tts_container,
                )
                left_row.apply_theme(self.current_theme)
                right_row.apply_theme(self.current_theme)
                insert_idx = len(self.row_pairs)
                self.asr_list_layout.insertWidget(insert_idx, left_row)
                self.tts_list_layout.insertWidget(insert_idx, right_row)
                self._live_row_pair = (left_row, right_row)
            else:
                left_row, right_row = self._live_row_pair
                left_row.set_content(clean_src, "🎙 Đang nói (Live)...", is_error=False, is_live=True)
                right_row.set_content(right_preview, "⏳ Chờ hết câu để dịch & phát M8", is_error=False, is_live=True)

            self._sync_row_heights()
            QTimer.singleShot(0, self._scroll_to_bottom_synced)

        def _insert_row_pair(
            self,
            src_line: str,
            tgt_line: str,
            left_text: str,
            left_meta: str,
            right_text: str,
            right_meta: str,
            right_is_error: bool,
            row_key: Optional[Tuple[Optional[str], int]],
        ):
            line_idx = len(self._asr_lines)
            self._asr_lines.append(src_line)
            self._tgt_lines.append(tgt_line)

            left_row = _MessageRowWidget(left_text, left_meta, is_error=False, parent=self.asr_container)
            right_row = _MessageRowWidget(right_text, right_meta, is_error=right_is_error, parent=self.tts_container)
            left_row.apply_theme(self.current_theme)
            right_row.apply_theme(self.current_theme)

            insert_idx = self._commit_insert_index()
            self.asr_list_layout.insertWidget(insert_idx, left_row)
            self.tts_list_layout.insertWidget(insert_idx, right_row)

            self.row_pairs.append((left_row, right_row))
            if row_key is not None:
                self._committed_rows[row_key] = (line_idx, left_row, right_row)

        def commit_live_sentence(self, commit_id: int, src: str, metrics: Optional[Dict] = None):
            """Chốt cố định câu ASR nguồn theo (session_id, commit_id), chờ M5/M6 cập nhật bản dịch."""
            clean_src = (src or "").strip()
            if not clean_src:
                return
            m = metrics or {}
            completed_at = m.get("completed_at") or datetime.now().strftime("%H:%M:%S")
            left_meta = f"🕒 {completed_at}  •  ASR: {_format_duration_ms(m.get('asr_duration'))}"

            row_key = self._commit_lookup_key(commit_id, m)
            existing = self._find_updatable_row(row_key)
            if existing is not None:
                idx, left_row, _ = existing
                self._asr_lines[idx] = clean_src
                left_row.set_content(clean_src, left_meta, is_error=False, is_live=False)
                left_row.apply_theme(self.current_theme)
            else:
                self._insert_row_pair(
                    src_line=clean_src,
                    tgt_line="",
                    left_text=clean_src,
                    left_meta=left_meta,
                    right_text="⏳ Đang dịch...",
                    right_meta=f"🕒 {completed_at}  •  Đang xử lý M5...",
                    right_is_error=False,
                    row_key=row_key,
                )

            self._stick_to_bottom = True
            self._sync_row_heights()
            QTimer.singleShot(0, self._scroll_to_bottom_synced)

        def append_transcript(self, src: str, tgt: str = "", metrics: Optional[Dict] = None):
            """Thêm 1 cặp dòng (kết quả ASR bên trái, kết quả dịch bên phải) hoặc hoàn tất dòng đã commit theo segment_id."""
            m = metrics or {}
            completed_at = m.get("completed_at") or datetime.now().strftime("%H:%M:%S")

            src_text = (src or "").strip()
            tgt_text = (tgt or "").strip()
            if not src_text and not tgt_text:
                return

            asr_dur = m.get("asr_duration")
            mt_dur = m.get("trans_duration")
            tts_dur = m.get("tts_duration")
            mt_err = m.get("mt_error")
            tts_err = m.get("tts_error")

            left_meta = f"🕒 {completed_at}  •  ASR: {_format_duration_ms(asr_dur)}"
            right_parts = [f"🕒 {completed_at}", f"Dịch: {_format_duration_ms(mt_dur)}"]
            if mt_err:
                right_parts.append(f"⚠ MT lỗi: {mt_err}")
            if tts_err:
                right_parts.append(f"⚠ TTS lỗi: {tts_err}")
            elif tts_dur is not None and float(tts_dur) > 0:
                right_parts.append(f"TTS: {_format_duration_ms(tts_dur)}")
            right_meta = "  •  ".join(right_parts)

            has_right_error = bool(mt_err or tts_err or not tgt_text)
            display_tgt = tgt_text if tgt_text else (f"[Lỗi dịch: {mt_err}]" if mt_err else "(Chưa có bản dịch)")

            row_key = self._commit_lookup_key(m.get("segment_id"), m)
            existing = self._find_updatable_row(row_key)
            if existing is not None:
                idx, left_row, right_row = existing
                self._asr_lines[idx] = src_text or self._asr_lines[idx]
                self._tgt_lines[idx] = tgt_text
                left_row.set_content(self._asr_lines[idx] or "(Trống)", left_meta, is_error=False, is_live=False)
                right_row.set_content(display_tgt, right_meta, is_error=has_right_error, is_live=False)
                left_row.apply_theme(self.current_theme)
                right_row.apply_theme(self.current_theme)
            else:
                self._insert_row_pair(
                    src_line=src_text,
                    tgt_line=tgt_text,
                    left_text=src_text or "(Trống)",
                    left_meta=left_meta,
                    right_text=display_tgt,
                    right_meta=right_meta,
                    right_is_error=has_right_error,
                    row_key=row_key,
                )

            self._stick_to_bottom = True
            self._sync_row_heights()
            QTimer.singleShot(0, self._scroll_to_bottom_synced)

        def _apply_scroll_to_bottom(self):
            sb_l = self.scroll_asr.verticalScrollBar()
            sb_r = self.scroll_tts.verticalScrollBar()
            self._syncing_scroll = True
            self._programmatic_scroll = True
            try:
                sb_l.setValue(sb_l.maximum())
                sb_r.setValue(sb_r.maximum())
            finally:
                self._programmatic_scroll = False
                self._syncing_scroll = False

        def _relayout_columns(self, update_scroll_geometry: bool = False):
            self._sync_row_heights()
            for sa in (self.scroll_asr, self.scroll_tts):
                w = sa.widget()
                if w is not None:
                    lay = w.layout()
                    if lay is not None:
                        lay.activate()
                    w.adjustSize()
                if update_scroll_geometry:
                    sa.updateGeometry()

        def _apply_stick_to_bottom_if_needed(self):
            if self._stick_to_bottom:
                self._relayout_columns(update_scroll_geometry=False)
                self._apply_scroll_to_bottom()

        def _on_scroll_range_changed(self, _min_val: int, max_val: int):
            if max_val <= 0:
                self._stick_to_bottom = True
                return
            if self._stick_to_bottom:
                self._apply_scroll_to_bottom()
                self._deferred_scroll_timer.start(0)

        def _scroll_to_bottom_synced(self):
            self._relayout_columns(update_scroll_geometry=True)
            if self._stick_to_bottom:
                self._apply_scroll_to_bottom()
                self._deferred_scroll_timer.start(25)

        def clear(self):
            """Xóa toàn bộ lịch sử các dòng hội thoại."""
            self._stick_to_bottom = True
            self._remove_live_row_pair()
            for left_row, right_row in self.row_pairs:
                self.asr_list_layout.removeWidget(left_row)
                self.tts_list_layout.removeWidget(right_row)
                left_row.deleteLater()
                right_row.deleteLater()
            self.row_pairs.clear()
            self._committed_rows.clear()
            self._asr_lines.clear()
            self._tgt_lines.clear()

        def _copy_text(self, text: str, content_msg: str):
            if text and QApplication.clipboard():
                QApplication.clipboard().setText(text)
                InfoBar.success(
                    title="Đã sao chép",
                    content=content_msg,
                    orient=Qt.Orientation.Horizontal if hasattr(Qt, "Orientation") else Qt.Horizontal,
                    isClosable=True, position=InfoBarPosition.TOP_RIGHT, duration=1500,
                    parent=self.window(),
                )

        def copy_asr(self):
            self._copy_text(self.get_asr_text(), "Nội dung ASR (Văn bản gốc) đã được lưu vào clipboard.")

        def copy_tgt(self):
            self._copy_text(self.get_tts_text(), "Nội dung Kết quả dịch đã được lưu vào clipboard.")

        def get_asr_text(self) -> str:
            return "\n".join(line for line in self._asr_lines if line).strip()

        def get_tts_text(self) -> str:
            return "\n".join(line for line in self._tgt_lines if line).strip()
