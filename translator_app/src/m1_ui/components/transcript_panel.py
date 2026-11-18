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

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette, get_scrollbar_qss

Qt_AlignCenter = getattr(Qt.AlignmentFlag, "AlignCenter", getattr(Qt, "AlignCenter", None)) if PYQT6_AVAILABLE else None
Qt_AlignTop = getattr(Qt.AlignmentFlag, "AlignTop", getattr(Qt, "AlignTop", None)) if PYQT6_AVAILABLE else None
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
        val = float(seconds)
    except (TypeError, ValueError):
        return "--"
    if val < 1.0:
        return f"{val * 1000:.0f} ms"
    return f"{val:.2f} s"


if PYQT6_AVAILABLE:
    class _MessageRowWidget(QFrame):
        """Một dòng hội thoại kèm thời điểm hoàn thành và thời gian xử lý."""

        def __init__(self, text: str, meta_text: str, is_error: bool = False, parent=None):
            super().__init__(parent)
            self.setObjectName("transcriptRowCard")
            self.raw_text = text or ""
            self.meta_text = meta_text or ""
            self.is_error = is_error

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
            border_color = "#ef4444" if self.is_error else pal["border"]
            text_color = ("#f87171" if theme_name == "dark" else "#dc2626") if self.is_error else pal["text_primary"]
            meta_color = pal["text_secondary"]

            self.setStyleSheet(
                f"QFrame#transcriptRowCard {{ "
                f"background-color: {pal['card_inner_bg']}; "
                f"border: 1px solid {border_color}; "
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
            self._init_ui()

        def _init_ui(self):
            root_layout = QHBoxLayout(self)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(12)

            # ======================== HỘP TRÁI: KẾT QUẢ ASR ========================
            self.asr_card = CardWidget(self)
            asr_layout = QVBoxLayout(self.asr_card)
            asr_layout.setContentsMargins(10, 8, 10, 8)
            asr_layout.setSpacing(6)

            asr_hdr = QHBoxLayout()
            asr_hdr.setContentsMargins(2, 0, 2, 0)
            asr_hdr.setSpacing(6)

            self.lbl_asr_title = StrongBodyLabel("KẾT QUẢ ASR (NGUỒN)")
            self.lbl_asr_title.setFixedHeight(26)
            self.badge_src_lang = QLabel("TIẾNG ANH")
            self.badge_src_lang.setAlignment(Qt_AlignCenter)
            self.badge_src_lang.setFixedHeight(20)
            self.btn_copy_asr = TransparentToolButton(FIF.COPY)
            self.btn_copy_asr.setFixedSize(26, 26)
            self.btn_copy_asr.setToolTip("Sao chép toàn bộ văn bản gốc")
            self.btn_copy_asr.clicked.connect(self.copy_asr)

            asr_hdr.addWidget(self.lbl_asr_title)
            asr_hdr.addStretch()
            asr_hdr.addWidget(self.badge_src_lang)
            asr_hdr.addWidget(self.btn_copy_asr)
            asr_layout.addLayout(asr_hdr)

            self.scroll_asr, self.asr_container, self.asr_list_layout = self._create_scroll_column(self.asr_card)
            asr_layout.addWidget(self.scroll_asr, 1)
            root_layout.addWidget(self.asr_card, 1)

            # ======================== HỘP PHẢI: KẾT QUẢ DỊCH ========================
            self.tts_card = CardWidget(self)
            tts_layout = QVBoxLayout(self.tts_card)
            tts_layout.setContentsMargins(10, 8, 10, 8)
            tts_layout.setSpacing(6)

            tts_hdr = QHBoxLayout()
            tts_hdr.setContentsMargins(2, 0, 2, 0)
            tts_hdr.setSpacing(6)

            self.lbl_tts_title = StrongBodyLabel("KẾT QUẢ DỊCH (ĐÍCH)")
            self.lbl_tts_title.setFixedHeight(26)
            self.badge_tgt_lang = QLabel("TIẾNG VIỆT")
            self.badge_tgt_lang.setAlignment(Qt_AlignCenter)
            self.badge_tgt_lang.setFixedHeight(20)

            self.btn_play_tts = TransparentToolButton(FIF.VOLUME)
            self.btn_play_tts.setFixedSize(26, 26)
            self.btn_play_tts.setToolTip("Phát lại âm thanh TTS của câu mới nhất")

            self.btn_copy_tts = TransparentToolButton(FIF.COPY)
            self.btn_copy_tts.setFixedSize(26, 26)
            self.btn_copy_tts.setToolTip("Sao chép toàn bộ văn bản dịch")
            self.btn_copy_tts.clicked.connect(self.copy_tgt)

            tts_hdr.addWidget(self.lbl_tts_title)
            tts_hdr.addStretch()
            tts_hdr.addWidget(self.badge_tgt_lang)
            tts_hdr.addWidget(self.btn_play_tts)
            tts_hdr.addWidget(self.btn_copy_tts)
            tts_layout.addLayout(tts_hdr)

            self.scroll_tts, self.tts_container, self.tts_list_layout = self._create_scroll_column(self.tts_card)
            tts_layout.addWidget(self.scroll_tts, 1)
            root_layout.addWidget(self.tts_card, 1)

            # Đồng bộ thanh cuộn dọc 2 bên
            self.scroll_asr.verticalScrollBar().valueChanged.connect(self._on_left_scroll)
            self.scroll_tts.verticalScrollBar().valueChanged.connect(self._on_right_scroll)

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

        def _on_left_scroll(self, value: int):
            if self._syncing_scroll:
                return
            self._syncing_scroll = True
            try:
                self.scroll_tts.verticalScrollBar().setValue(value)
            finally:
                self._syncing_scroll = False

        def _on_right_scroll(self, value: int):
            if self._syncing_scroll:
                return
            self._syncing_scroll = True
            try:
                self.scroll_asr.verticalScrollBar().setValue(value)
            finally:
                self._syncing_scroll = False

        def _sync_row_heights(self):
            """Đảm bảo mọi cặp dòng (trái, phải) luôn có cùng chiều cao pixel."""
            if not self.row_pairs:
                return
            w_left = self.scroll_asr.viewport().width() - 12
            w_right = self.scroll_tts.viewport().width() - 12
            col_w = max(140, min(w_left, w_right))
            for left_row, right_row in self.row_pairs:
                h_l = left_row.height_for_width(col_w)
                h_r = right_row.height_for_width(col_w)
                target_h = max(h_l, h_r, 56)
                left_row.setFixedHeight(target_h)
                right_row.setFixedHeight(target_h)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._sync_row_heights()
            QTimer.singleShot(0, self._sync_row_heights)

        def showEvent(self, event):
            super().showEvent(event)
            QTimer.singleShot(0, self._sync_row_heights)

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
            self.scroll_asr.verticalScrollBar().setStyleSheet(sb_qss)
            self.scroll_tts.verticalScrollBar().setStyleSheet(sb_qss)

            for left_row, right_row in self.row_pairs:
                left_row.apply_theme(self.current_theme)
                right_row.apply_theme(self.current_theme)
            self._sync_row_heights()

        def set_source_badge(self, lang_code: str):
            name_map = {
                "vi": "TIẾNG VIỆT", "en": "TIẾNG ANH", "zh": "TIẾNG TRUNG",
                "ja": "TIẾNG NHẬT", "ko": "TIẾNG HÀN", "fr": "TIẾNG PHÁP",
                "de": "TIẾNG ĐỨC", "es": "TIẾNG TÂY BAN NHA",
                "th": "TIẾNG THÁI", "id": "TIẾNG INDO", "ru": "TIẾNG NGA"
            }
            text = name_map.get(lang_code.lower(), lang_code.upper())
            self.badge_src_lang.setText(text)

        def set_target_badge(self, lang_code: str):
            name_map = {
                "vi": "TIẾNG VIỆT", "en": "TIẾNG ANH", "zh": "TIẾNG TRUNG",
                "ja": "TIẾNG NHẬT", "ko": "TIẾNG HÀN", "fr": "TIẾNG PHÁP",
                "de": "TIẾNG ĐỨC", "es": "TIẾNG TÂY BAN NHA",
                "th": "TIẾNG THÁI", "id": "TIẾNG INDO", "ru": "TIẾNG NGA"
            }
            text = name_map.get(lang_code.lower(), lang_code.upper())
            self.badge_tgt_lang.setText(text)

        def append_transcript(self, src: str, tgt: str = "", metrics: Optional[Dict] = None):
            """Thêm 1 cặp dòng (kết quả ASR bên trái, kết quả dịch bên phải) kèm thời gian xử lý."""
            m = metrics or {}
            completed_at = m.get("completed_at") or datetime.now().strftime("%H:%M:%S")

            src_text = (src or "").strip()
            tgt_text = (tgt or "").strip()
            if not src_text and not tgt_text:
                return

            self._asr_lines.append(src_text)
            self._tgt_lines.append(tgt_text)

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

            left_row = _MessageRowWidget(src_text or "(Trống)", left_meta, is_error=False, parent=self.asr_container)
            right_row = _MessageRowWidget(display_tgt, right_meta, is_error=has_right_error, parent=self.tts_container)

            left_row.apply_theme(self.current_theme)
            right_row.apply_theme(self.current_theme)

            # Chèn ngay trước stretch item cuối cùng
            insert_idx_l = max(0, self.asr_list_layout.count() - 1)
            insert_idx_r = max(0, self.tts_list_layout.count() - 1)
            self.asr_list_layout.insertWidget(insert_idx_l, left_row)
            self.tts_list_layout.insertWidget(insert_idx_r, right_row)

            self.row_pairs.append((left_row, right_row))
            self._sync_row_heights()
            QTimer.singleShot(0, self._scroll_to_bottom_synced)

        def _scroll_to_bottom_synced(self):
            self._sync_row_heights()
            sb_l = self.scroll_asr.verticalScrollBar()
            sb_r = self.scroll_tts.verticalScrollBar()
            sb_l.setValue(sb_l.maximum())
            sb_r.setValue(sb_r.maximum())

        def set_transcripts(self, src: str, tgt: str = ""):
            self.clear()
            if src or tgt:
                self.append_transcript(src, tgt)

        def clear(self):
            """Xóa toàn bộ lịch sử các dòng hội thoại."""
            for left_row, right_row in self.row_pairs:
                self.asr_list_layout.removeWidget(left_row)
                self.tts_list_layout.removeWidget(right_row)
                left_row.deleteLater()
                right_row.deleteLater()
            self.row_pairs.clear()
            self._asr_lines.clear()
            self._tgt_lines.clear()

        def copy_asr(self):
            text = self.get_asr_text()
            if text and QApplication.clipboard():
                QApplication.clipboard().setText(text)
                InfoBar.success(
                    title="Đã sao chép",
                    content="Nội dung ASR (Văn bản gốc) đã được lưu vào clipboard.",
                    orient=Qt.Orientation.Horizontal if hasattr(Qt, "Orientation") else Qt.Horizontal,
                    isClosable=True, position=InfoBarPosition.TOP_RIGHT, duration=1500,
                    parent=self.window()
                )

        def copy_tgt(self):
            text = self.get_tts_text()
            if text and QApplication.clipboard():
                QApplication.clipboard().setText(text)
                InfoBar.success(
                    title="Đã sao chép",
                    content="Nội dung Kết quả dịch đã được lưu vào clipboard.",
                    orient=Qt.Orientation.Horizontal if hasattr(Qt, "Orientation") else Qt.Horizontal,
                    isClosable=True, position=InfoBarPosition.TOP_RIGHT, duration=1500,
                    parent=self.window()
                )

        def get_asr_text(self) -> str:
            return "\n".join(line for line in self._asr_lines if line).strip()

        def get_tts_text(self) -> str:
            return "\n".join(line for line in self._tgt_lines if line).strip()
