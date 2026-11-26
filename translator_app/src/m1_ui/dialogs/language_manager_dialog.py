"""
Hộp thoại Quản lý Gói Ngôn ngữ, Model AI & Thư viện Python theo từng Module (Modal Dialog).
Chia thành 4 tab rõ ràng: Module ASR, Module MT, Module TTS và Đã cài đặt.
Mỗi tab module hiển thị dạng lưới 2 cột (Grid Cards), mỗi card đại diện cho 1 thư viện / API / model
kèm chú thích/tag chip ngôn ngữ hỗ trợ và thao tác cài đặt / gỡ bỏ / cấu hình trực tiếp.
"""

from __future__ import annotations

import html
import importlib.util
import threading
from typing import Dict, List, Optional, Set, Tuple

try:
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QWidget, QTabWidget,
        QScrollArea, QFrame, QLabel, QSizePolicy
    )
    from PyQt6.QtCore import Qt, QThread, pyqtSignal as Signal, QTimer
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        SubtitleLabel, StrongBodyLabel, CaptionLabel, BodyLabel,
        LineEdit, ComboBox, PrimaryPushButton, PushButton,
        ProgressBar, FluentIcon as FIF
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QWidget, QTabWidget,
            QScrollArea, QFrame, QLabel, QSizePolicy
        )
        from PySide6.QtCore import Qt, QThread, Signal, QTimer
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            SubtitleLabel, StrongBodyLabel, CaptionLabel, BodyLabel,
            LineEdit, ComboBox, PrimaryPushButton, PushButton,
            ProgressBar, FluentIcon as FIF
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.core.config import AppConfig, ARGOS_SUPPORTED_LANGUAGES
from src.core.language_installer import LanguagePackInstaller
from src.core.language_registry import (
    ALL_LANGUAGE_NAMES,
    CORE_LANGUAGE_ORDER,
    MODEL_PACK_SPECS,
    MODULE_CAPABILITY_MATRIX,
    LanguagePackRegistry,
)
from src.core.paths import is_frozen_app
from src.core.secret_manager import SecretManager
from src.m1_ui.styles import (
    apply_fluent_theme_overrides,
    get_scrollbar_qss,
    get_theme_palette,
)


if PYQT6_AVAILABLE:
    Qt_NoFrame = getattr(QFrame.Shape, "NoFrame", getattr(QFrame, "NoFrame", None))
    Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))
    Qt_RichText = getattr(Qt.TextFormat, "RichText", getattr(Qt, "RichText", None))
    Font_Bold = getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))

    class LanguageInstallWorker(QThread):
        """Worker chạy nền thực thi cài đặt/gỡ bỏ gói ngôn ngữ, model và thư viện pip."""

        progress_updated = Signal(int, str)
        finished_ok = Signal(bool, str)

        def __init__(self, installer: LanguagePackInstaller, tasks: List[dict], parent=None):
            super().__init__(parent)
            self.installer = installer
            self.tasks = tasks
            self._cancel_event = threading.Event()

        def cancel(self):
            self._cancel_event.set()

        def _is_cancelled(self) -> bool:
            return self._cancel_event.is_set()

        def run(self):
            total = max(1, len(self.tasks))
            last_msg = "Hoàn tất."
            try:
                for idx, task in enumerate(self.tasks):
                    if self._is_cancelled():
                        self.finished_ok.emit(False, "Đã hủy tác vụ theo yêu cầu.")
                        return

                    base_pct = int((idx / total) * 100)
                    span_pct = max(1, int(100 / total))

                    def _cb(pct: int, msg: str):
                        overall = min(99, base_pct + int((pct / 100.0) * span_pct))
                        self.progress_updated.emit(overall, msg)

                    action = task.get("action")
                    if action == "install_language":
                        ok, msg = self.installer.install_language(
                            lang_code=task["lang_code"],
                            pack_ids=task.get("pack_ids"),
                            install_libs=task.get("install_libs", True),
                            progress_cb=_cb,
                            cancel_check=self._is_cancelled,
                        )
                    elif action == "install_pack":
                        ok, msg = self.installer.install_pack(
                            pack_id=task["pack_id"],
                            install_libs=task.get("install_libs", True),
                            progress_cb=_cb,
                            cancel_check=self._is_cancelled,
                        )
                    elif action == "install_argos_pair":
                        ok, msg = self.installer.install_argos_pair(
                            src_lang=task["src_lang"],
                            tgt_lang=task["tgt_lang"],
                            bidirectional=task.get("bidirectional", False),
                            allow_pivot=task.get("allow_pivot", True),
                            install_libs=task.get("install_libs", True),
                            progress_cb=_cb,
                            cancel_check=self._is_cancelled,
                        )
                    elif action == "install_libs":
                        ok, msg = self.installer.install_libraries(
                            lib_keys=task["lib_keys"],
                            progress_cb=_cb,
                            cancel_check=self._is_cancelled,
                        )
                    elif action == "uninstall_language":
                        _cb(40, f"Đang gỡ bỏ gói ngôn ngữ {task['lang_code'].upper()}...")
                        ok, msg = self.installer.uninstall_language(task["lang_code"])
                    elif action == "uninstall_pack":
                        _cb(40, f"Đang gỡ bỏ {task['pack_id']}...")
                        ok, msg = self.installer.uninstall_pack(task["pack_id"])
                    else:
                        ok, msg = False, f"Tác vụ không hợp lệ: {action}"

                    last_msg = msg
                    if not ok:
                        self.finished_ok.emit(False, msg)
                        return

                self.progress_updated.emit(100, last_msg)
                self.finished_ok.emit(True, last_msg)
            except Exception as exc:
                self.finished_ok.emit(False, f"Lỗi thực thi: {exc}")

    class LanguageManagerDialog(QDialog):
        """Modal quản lý mô hình AI, thư viện & API theo từng Module (ASR / MT / TTS / Đã cài đặt)."""

        models_updated = Signal()

        def __init__(
            self,
            config: AppConfig,
            theme_name: str = "dark",
            highlight_langs: Optional[Tuple[str, str]] = None,
            parent=None,
        ):
            super().__init__(parent)
            self.config = config
            self.current_theme = (theme_name or "dark").lower()
            self.highlight_langs = highlight_langs
            self.registry = LanguagePackRegistry(getattr(config, "voices", None))
            self.installer = LanguagePackInstaller(self.registry)
            self._worker: Optional[LanguageInstallWorker] = None
            self._highlight_set: Set[str] = {
                lc.lower().split("-")[0]
                for lc in (highlight_langs or ())
                if lc
            }
            self._module_views: Dict[str, dict] = {}
            self._installed_view: dict = {}

            self.setWindowTitle("Quản lý Gói Ngôn ngữ & Mô hình AI")
            self.resize(900, 680)
            self.setMinimumSize(780, 560)

            self._init_ui()
            self._refresh_all_views(force_rescan=False)
            self._apply_theme()

        def _init_ui(self):
            root = QVBoxLayout(self)
            root.setContentsMargins(18, 16, 18, 16)
            root.setSpacing(10)

            # 1. Tiêu đề & Tổng quan
            hdr_row = QHBoxLayout()
            title_col = QVBoxLayout()
            title_col.setContentsMargins(0, 0, 0, 0)
            title_col.setSpacing(3)

            self.lbl_title = SubtitleLabel("Quản lý Gói Ngôn ngữ & Mô hình AI", self)
            self.lbl_title.setFont(QFont("Roboto", 13, Font_Bold))
            title_col.addWidget(self.lbl_title)

            env_note = (
                "Bản đóng gói độc lập (chỉ tải/gỡ Model AI vào thư mục người dùng)."
                if is_frozen_app()
                else "Môi trường Python/venv (tự động cài thư viện pip còn thiếu & tải/gỡ Model AI theo nhu cầu)."
            )
            self.lbl_subtitle = CaptionLabel(
                f"Mỗi card hiển thị 1 thư viện / API / model kèm ngôn ngữ hỗ trợ. {env_note}",
                self,
            )
            self.lbl_subtitle.setWordWrap(True)
            title_col.addWidget(self.lbl_subtitle)
            hdr_row.addLayout(title_col, stretch=1)

            right_col = QVBoxLayout()
            right_col.setSpacing(6)
            self.lbl_disk_usage = CaptionLabel("Dung lượng model trên đĩa: -- MB", self)
            self.btn_install_default = PushButton(FIF.DOWNLOAD, "Kiểm tra / Cài Việt + Anh", self)
            self.btn_install_default.setFixedHeight(30)
            self.btn_install_default.clicked.connect(self._on_install_default_vi_en)
            right_col.addWidget(self.lbl_disk_usage, 0, Qt.AlignmentFlag.AlignRight)
            right_col.addWidget(self.btn_install_default, 0, Qt.AlignmentFlag.AlignRight)
            hdr_row.addLayout(right_col, stretch=0)
            root.addLayout(hdr_row)

            # 2. Thanh cài nhanh cặp dịch Argos (Trực tiếp / Bắc cầu qua English)
            self.pair_card = QFrame(self)
            self.pair_card.setObjectName("langPairQuickCard")
            pair_layout = QHBoxLayout(self.pair_card)
            pair_layout.setContentsMargins(12, 8, 12, 8)
            pair_layout.setSpacing(8)

            self.lbl_pair_title = StrongBodyLabel("Argos MT (Mặc định):", self.pair_card)
            pair_layout.addWidget(self.lbl_pair_title)

            self.cb_pair_src = ComboBox(self.pair_card)
            self.cb_pair_tgt = ComboBox(self.pair_card)
            self.cb_pair_src.setFixedHeight(32)
            self.cb_pair_tgt.setFixedHeight(32)
            self.cb_pair_src.setMinimumWidth(145)
            self.cb_pair_tgt.setMinimumWidth(145)
            for code in ARGOS_SUPPORTED_LANGUAGES:
                lbl = self.registry.lang_config.LANGUAGE_LABELS.get(code, code)
                self.cb_pair_src.addItem(lbl, userData=code)
                self.cb_pair_tgt.addItem(lbl, userData=code)

            init_src = (self.highlight_langs[0] if self.highlight_langs else self.config.src_lang) or "vi"
            init_tgt = (self.highlight_langs[1] if self.highlight_langs else self.config.tgt_lang) or "en"
            self._select_combo_data(self.cb_pair_src, init_src)
            self._select_combo_data(self.cb_pair_tgt, init_tgt)
            self.cb_pair_src.currentIndexChanged.connect(self._update_pair_status_badge)
            self.cb_pair_tgt.currentIndexChanged.connect(self._update_pair_status_badge)

            pair_layout.addWidget(self.cb_pair_src, stretch=1)
            pair_layout.addWidget(BodyLabel("➔", self.pair_card))
            pair_layout.addWidget(self.cb_pair_tgt, stretch=1)

            self.lbl_pair_status = QLabel("", self.pair_card)
            self.lbl_pair_status.setFixedHeight(26)
            pair_layout.addWidget(self.lbl_pair_status)

            self.btn_install_pair = PrimaryPushButton("Cài cặp Argos", self.pair_card)
            self.btn_install_pair.setFixedHeight(32)
            self.btn_install_pair.setMinimumWidth(148)
            self.btn_install_pair.clicked.connect(self._on_install_argos_pair)
            pair_layout.addWidget(self.btn_install_pair)
            root.addWidget(self.pair_card)

            # 3. Thanh tìm kiếm & lọc chung cho tất cả 4 tab
            filter_row = QHBoxLayout()
            filter_row.setSpacing(8)
            self.txt_search = LineEdit(self)
            self.txt_search.setPlaceholderText(
                "Tìm model, thư viện, API hoặc ngôn ngữ hỗ trợ (vd: whisper, argos, thai, ja, vi...)"
            )
            self.txt_search.setFixedHeight(32)
            self.txt_search.textChanged.connect(self._on_filter_changed)
            filter_row.addWidget(self.txt_search, stretch=1)

            self.cb_filter = ComboBox(self)
            self.cb_filter.setFixedHeight(32)
            self.cb_filter.setMinimumWidth(165)
            self.cb_filter.addItem("Tất cả", userData="all")
            self.cb_filter.addItem("Offline", userData="offline")
            self.cb_filter.addItem("Cloud API", userData="cloud")
            self.cb_filter.addItem("Đã cài đặt", userData="installed")
            self.cb_filter.addItem("Chưa cài", userData="not_installed")
            self.cb_filter.currentIndexChanged.connect(self._on_filter_changed)
            filter_row.addWidget(self.cb_filter, stretch=0)
            root.addLayout(filter_row)

            # 4. Đúng 4 Tabs chính: Module ASR | Module MT | Module TTS | Đã cài đặt
            self.tabs = QTabWidget(self)

            self.tab_asr = QWidget()
            self._module_views["M4_ASR"] = self._build_grid_scroll_tab(self.tab_asr)
            self.tabs.addTab(self.tab_asr, "Module ASR")

            self.tab_mt = QWidget()
            self._module_views["M5_MT"] = self._build_grid_scroll_tab(self.tab_mt)
            self.tabs.addTab(self.tab_mt, "Module MT")

            self.tab_tts = QWidget()
            self._module_views["M6_TTS"] = self._build_grid_scroll_tab(self.tab_tts)
            self.tabs.addTab(self.tab_tts, "Module TTS")

            self.tab_installed = QWidget()
            self._installed_view = self._build_grid_scroll_tab(self.tab_installed)
            self.tabs.addTab(self.tab_installed, "Đã cài đặt")

            root.addWidget(self.tabs, stretch=1)

            # 5. Thanh tiến trình & Nút chân trang
            self.progress_bar = ProgressBar(self)
            self.progress_bar.setFixedHeight(5)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setVisible(False)
            root.addWidget(self.progress_bar)

            footer_row = QHBoxLayout()
            self.lbl_progress = CaptionLabel("", self)
            self.lbl_progress.setWordWrap(True)
            footer_row.addWidget(self.lbl_progress, stretch=1)

            self.btn_cancel_task = PushButton("Hủy tác vụ", self)
            self.btn_cancel_task.setFixedHeight(32)
            self.btn_cancel_task.setVisible(False)
            self.btn_cancel_task.clicked.connect(self._on_cancel_task)
            footer_row.addWidget(self.btn_cancel_task)

            self.btn_close = PrimaryPushButton("Đóng", self)
            self.btn_close.setFixedHeight(32)
            self.btn_close.setMinimumWidth(96)
            self.btn_close.clicked.connect(self.accept)
            footer_row.addWidget(self.btn_close)
            root.addLayout(footer_row)

        def _build_grid_scroll_tab(self, container: QWidget) -> dict:
            """Khởi tạo ScrollArea chứa tiêu đề phụ + lưới 2 cột (QGridLayout) cho từng tab."""
            vbox = QVBoxLayout(container)
            vbox.setContentsMargins(4, 6, 4, 4)
            vbox.setSpacing(6)

            scroll = QScrollArea(container)
            scroll.setWidgetResizable(True)
            if Qt_NoFrame is not None:
                scroll.setFrameShape(Qt_NoFrame)
            scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

            content = QWidget(scroll)
            content.setStyleSheet("background: transparent;")
            outer_layout = QVBoxLayout(content)
            outer_layout.setContentsMargins(2, 2, 6, 4)
            outer_layout.setSpacing(10)

            scroll.setWidget(content)
            vbox.addWidget(scroll, stretch=1)

            return {
                "scroll": scroll,
                "content": content,
                "outer": outer_layout,
                "grid": None,
            }

        @staticmethod
        def _select_combo_data(combo: ComboBox, target_code: str):
            norm = (target_code or "").lower().split("-")[0].strip()
            for i in range(combo.count()):
                if combo.itemData(i) == norm:
                    combo.setCurrentIndex(i)
                    return

        @staticmethod
        def _clear_layout(layout):
            if layout is None:
                return
            while layout.count():
                item = layout.takeAt(0)
                w = item.widget()
                sub = item.layout()
                if w is not None:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
                elif sub is not None:
                    LanguageManagerDialog._clear_layout(sub)
                    sub.deleteLater()

        def _get_cloud_status_map(self) -> Dict[str, bool]:
            deepl_key = (getattr(getattr(self.config, "mt", None), "deepl_key", "") or "").strip()
            if not deepl_key:
                deepl_key = (SecretManager.get_secret("deepl_api_key") or "").strip()

            eleven_key = (getattr(self.config, "elevenlabs_key", "") or "").strip()
            if not eleven_key:
                eleven_key = (SecretManager.get_secret("elevenlabs_api_key") or "").strip()

            google_sa = (SecretManager.get_secret("google_credentials_json") or "").strip()
            return {
                "deepl": bool(deepl_key),
                "elevenlabs": bool(eleven_key),
                "google_tts": bool(google_sa) or (importlib.util.find_spec("gtts") is not None),
                "edge_tts": True,
                "google_free": True,
            }

        def _refresh_all_views(self, force_rescan: bool = True):
            if force_rescan:
                self.registry.invalidate_cache()
            total_mb = self.registry.get_total_installed_models_mb()
            self.lbl_disk_usage.setText(f"Dung lượng model trên đĩa: {total_mb:.1f} MB")
            self._update_pair_status_badge()
            self._rebuild_all_tabs()

        def _on_filter_changed(self, *_args):
            self._rebuild_all_tabs()

        def _rebuild_all_tabs(self):
            cloud_map = self._get_cloud_status_map()
            for mod_key in ("M4_ASR", "M5_MT", "M6_TTS"):
                self._rebuild_module_tab(mod_key, cloud_map)
            self._rebuild_installed_tab()
            self.registry._persist_snapshot()

        def _update_pair_status_badge(self):
            src = self.cb_pair_src.currentData() or "vi"
            tgt = self.cb_pair_tgt.currentData() or "en"
            ready, mode = self.registry.is_argos_pair_ready(src, tgt)
            pal = get_theme_palette(self.current_theme)
            if mode == "same":
                self.lbl_pair_status.setText("Cùng ngôn ngữ")
                self.lbl_pair_status.setStyleSheet(f"color: {pal['text_secondary']}; padding: 0 6px; font-size: 11px;")
                self.btn_install_pair.setEnabled(False)
                self.btn_install_pair.setText("Cài cặp Argos")
            elif ready and mode == "direct":
                self.lbl_pair_status.setText("✓ Sẵn sàng (Trực tiếp)")
                self.lbl_pair_status.setStyleSheet("color: #10b981; font-weight: bold; padding: 0 6px; font-size: 11px;")
                self.btn_install_pair.setEnabled(False)
                self.btn_install_pair.setText("Đã cài trực tiếp")
            elif ready and mode == "pivot":
                self.lbl_pair_status.setText("✓ Sẵn sàng (Bắc cầu EN)")
                self.lbl_pair_status.setStyleSheet("color: #22d3ee; font-weight: bold; padding: 0 6px; font-size: 11px;")
                self.btn_install_pair.setEnabled(not self._is_busy())
                self.btn_install_pair.setText("Tải gói trực tiếp")
            else:
                self.lbl_pair_status.setText("✗ Chưa cài offline")
                self.lbl_pair_status.setStyleSheet("color: #f59e0b; font-weight: bold; padding: 0 6px; font-size: 11px;")
                self.btn_install_pair.setEnabled(not self._is_busy())
                self.btn_install_pair.setText("Cài cặp Argos")

        def _lang_display_name(self, code: str) -> str:
            c = code.lower().split("-")[0].strip()
            lbl = self.registry.lang_config.LANGUAGE_LABELS.get(c)
            if lbl:
                return lbl
            raw_name = ALL_LANGUAGE_NAMES.get(c, c.upper())
            return f"{raw_name} ({c})" if f"({c})" not in raw_name else raw_name

        def _matches_search_and_filter(
            self,
            searchable_text: str,
            languages: List[str],
            offline: Optional[bool],
            status_state: str,
        ) -> bool:
            flt = self.cb_filter.currentData() or "all"
            if flt == "offline" and offline is False:
                return False
            if flt == "cloud" and offline is True:
                return False
            if flt == "installed" and status_state not in ("installed", "partial"):
                return False
            if flt == "not_installed" and status_state in ("installed", "cloud_ready"):
                return False

            query = (self.txt_search.text() or "").strip().lower()
            if not query:
                return True
            if query in searchable_text.lower():
                return True
            for lc in languages:
                if query in lc.lower() or query in self._lang_display_name(lc).lower():
                    return True
            return False

        def _order_languages_for_tags(self, languages: List[str], query: str, installed_codes: Optional[Set[str]] = None) -> List[str]:
            """Sắp xếp chip ngôn ngữ: ưu tiên ngôn ngữ đang chọn, khớp tìm kiếm, đã cài, 9 core."""
            hl = self._highlight_set
            q = (query or "").strip().lower()
            inst = installed_codes or set()
            core_idx = {c: idx for idx, c in enumerate(CORE_LANGUAGE_ORDER)}

            def _sort_key(code: str):
                c = code.lower().split("-")[0].strip()
                in_hl = 0 if c in hl else 1
                in_q = 0 if (q and (q in c or q in self._lang_display_name(c).lower())) else 1
                in_inst = 0 if c in inst else 1
                in_core = core_idx.get(c, 999)
                return (in_hl, in_q, in_inst, in_core, c)

            return sorted(dict.fromkeys(languages), key=_sort_key)

        def _format_language_chips_html(
            self,
            languages: List[str],
            max_preview: int = 2,
            installed_codes: Optional[Set[str]] = None,
        ) -> Tuple[str, int]:
            """Tạo dải tag chip gọn gồm 1-2 ngôn ngữ nổi bật và badge tổng số ngôn ngữ hỗ trợ."""
            is_dark = self.current_theme == "dark"
            q = (self.txt_search.text() or "").strip().lower()
            ordered = self._order_languages_for_tags(languages, q, installed_codes)
            show_list = ordered[:max_preview]
            remaining = max(0, len(ordered) - len(show_list))
            inst = installed_codes or set()

            spans: List[str] = []
            for code in show_list:
                c = code.lower().split("-")[0].strip()
                is_q = bool(q and (q in c or q in self._lang_display_name(c).lower()))
                is_hl = c in self._highlight_set or is_q
                is_inst = c in inst

                if is_hl:
                    bg = "#0e7490" if is_dark else "#0284c7"
                    fg = "#ecfeff" if is_dark else "#ffffff"
                elif is_inst:
                    bg = "#064e3b" if is_dark else "#d1fae5"
                    fg = "#6ee7b7" if is_dark else "#065f46"
                else:
                    bg = "#1e293b" if is_dark else "#e2e8f0"
                    fg = "#cbd5e1" if is_dark else "#334155"

                chip_text = html.escape(c.upper() if len(ordered) > 3 else self._lang_display_name(c))
                spans.append(
                    f'<span style="background-color:{bg}; color:{fg}; font-size:10px; font-weight:600;">'
                    f'&nbsp;{chip_text}&nbsp;</span>'
                )

            if remaining > 0:
                more_bg = "#334155" if is_dark else "#cbd5e1"
                more_fg = "#cbd5e1" if is_dark else "#334155"
                spans.append(
                    f'<span style="background-color:{more_bg}; color:{more_fg}; font-size:10px; font-weight:600;">'
                    f'&nbsp;{len(ordered)} ngôn ngữ&nbsp;</span>'
                )

            return " ".join(spans), remaining

        def _build_langs_tooltip(self, languages: List[str], installed_codes: Optional[Set[str]] = None) -> str:
            """Tạo nội dung tooltip liệt kê đầy đủ các ngôn ngữ được hỗ trợ."""
            q = (self.txt_search.text() or "").strip().lower()
            ordered = self._order_languages_for_tags(languages, q, installed_codes)
            labels = [self._lang_display_name(c) for c in ordered]
            lines = [f"Ngôn ngữ hỗ trợ ({len(labels)}):"]
            chunk_size = 4
            for i in range(0, len(labels), chunk_size):
                lines.append("• " + ", ".join(labels[i : i + chunk_size]))
            return "\n".join(lines)

        def _build_card_tooltip(
            self,
            title: str,
            description: str,
            languages: List[str],
            libs: Optional[List[str]] = None,
            installed_codes: Optional[Set[str]] = None,
        ) -> str:
            parts = [title]
            if description:
                parts.append(description)
            if libs:
                parts.append(f"Thư viện: {', '.join(libs)}")
            parts.append("")
            parts.append(self._build_langs_tooltip(languages, installed_codes))
            return "\n".join(parts)

        def _make_grid_columns(self, outer_layout: QVBoxLayout) -> QGridLayout:
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(10)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            outer_layout.addLayout(grid)
            return grid

        def _rebuild_module_tab(self, module_key: str, cloud_map: Dict[str, bool]):
            view = self._module_views[module_key]
            content: QWidget = view["content"]
            outer: QVBoxLayout = view["outer"]

            content.setUpdatesEnabled(False)
            try:
                self._clear_layout(outer)
                cards = self.registry.get_module_engine_cards(module_key, cloud_status=cloud_map)
                filtered = [
                    item for item in cards
                    if self._matches_search_and_filter(
                        f"{item['label']} {item['engine_key']} {item['description']} {' '.join(item['libs'])}",
                        item["languages"],
                        item["offline"],
                        item["status_state"],
                    )
                ]

                mod_titles = {
                    "M4_ASR": "Engine & Thư viện Nhận diện Giọng nói (ASR)",
                    "M5_MT": "Engine, Thư viện & API Dịch máy (MT)",
                    "M6_TTS": "Engine, Thư viện & API Tổng hợp Giọng nói (TTS)",
                }
                lbl_hdr = CaptionLabel(
                    f"{mod_titles.get(module_key, module_key)} — Hiển thị {len(filtered)}/{len(cards)} mục",
                    content,
                )
                outer.addWidget(lbl_hdr)

                if not filtered:
                    lbl_empty = CaptionLabel(
                        "Không có thư viện/API/model nào trong module này khớp bộ lọc.",
                        content,
                    )
                    outer.addWidget(lbl_empty)
                else:
                    grid = self._make_grid_columns(outer)
                    for idx, item in enumerate(filtered):
                        card = self._create_module_grid_card(content, item)
                        grid.addWidget(card, idx // 2, idx % 2)

                outer.addStretch(1)
            finally:
                content.setUpdatesEnabled(True)
                outer.invalidate()
                content.updateGeometry()
                outer.activate()
                view["scroll"].updateGeometry()

        _INSTALLED_LIB_MODULE_MAP: Dict[str, str] = {
            "sherpa_onnx": "asr",
            "faster_whisper": "asr",
            "funasr_onnx": "asr",
            "argos_translate": "mt",
            "ctranslate2_mt": "mt",
            "piper_tts": "tts",
            "kokoro_onnx": "tts",
            "punct_tokenizers": "punct",
        }

        def _get_library_languages(self, lib_key: str) -> List[str]:
            langs: List[str] = []
            seen: Set[str] = set()
            for mod_engines in MODULE_CAPABILITY_MATRIX.values():
                for info in mod_engines.values():
                    if lib_key in info.get("libs", ()):
                        for lc in info.get("languages", ()):
                            if lc not in seen:
                                seen.add(lc)
                                langs.append(lc)
            return langs

        def _rebuild_installed_tab(self):
            view = self._installed_view
            content: QWidget = view["content"]
            outer: QVBoxLayout = view["outer"]

            content.setUpdatesEnabled(False)
            try:
                self._clear_layout(outer)
                summary = self.registry.get_installed_summary(ready_only=True)
                packs = summary["packs"]
                libs = summary["libraries"]

                flt = self.cb_filter.currentData() or "all"
                if flt in ("not_installed", "cloud"):
                    outer.addWidget(
                        CaptionLabel(
                            "Tab 'Đã cài đặt' chỉ hiển thị model & thư viện offline đã cài và sẵn sàng sử dụng.",
                            content,
                        )
                    )
                    outer.addStretch(1)
                    return

                q = (self.txt_search.text() or "").strip().lower()
                modules_order = [
                    ("asr", "ASR"),
                    ("mt", "MT"),
                    ("tts", "TTS"),
                    ("vad", "VAD"),
                    ("punct", "Hậu xử lý"),
                ]
                grouped: Dict[str, List[dict]] = {k: [] for k, _ in modules_order}

                for item in packs:
                    spec = item["spec"]
                    cat = spec.category if spec.category in grouped else "asr"
                    langs = list(spec.languages)
                    if q and not (
                        q in spec.name.lower()
                        or q in spec.engine.lower()
                        or q in cat.lower()
                        or any(q in lc.lower() or q in self._lang_display_name(lc).lower() for lc in langs)
                    ):
                        continue
                    grouped[cat].append({
                        "kind": "pack",
                        "pack_id": item["pack_id"],
                        "name": spec.name,
                        "description": spec.description,
                        "size_mb": float(item["disk_size_mb"]),
                        "languages": langs,
                    })

                for item in libs:
                    lk = item["lib_key"]
                    lspec = item["spec"]
                    cat = self._INSTALLED_LIB_MODULE_MAP.get(lk, "asr")
                    langs = self._get_library_languages(lk)
                    if q and not (
                        q in lspec.label.lower()
                        or q in lk.lower()
                        or q in cat.lower()
                        or any(q in lc.lower() or q in self._lang_display_name(lc).lower() for lc in langs)
                    ):
                        continue
                    grouped[cat].append({
                        "kind": "lib",
                        "lib_key": lk,
                        "name": lspec.label,
                        "description": lspec.description,
                        "size_mb": float(item.get("disk_size_mb", lspec.approx_size_mb)),
                        "languages": langs,
                    })

                shown_rows = 0
                for mod_key, mod_title in modules_order:
                    entries = grouped.get(mod_key, [])
                    if not entries:
                        continue
                    row_card = self._create_installed_module_row(content, mod_title, entries)
                    outer.addWidget(row_card)
                    shown_rows += 1

                if shown_rows == 0:
                    outer.addWidget(CaptionLabel("Không có module/ngôn ngữ nào đã cài khớp bộ lọc.", content))

                outer.addStretch(1)
            finally:
                content.setUpdatesEnabled(True)
                outer.invalidate()
                content.updateGeometry()
                outer.activate()
                view["scroll"].updateGeometry()

        def _create_module_grid_card(self, parent_w: QWidget, item: dict) -> QFrame:
            has_hl_lang = bool(self._highlight_set.intersection({c.lower().split("-")[0] for c in item["languages"]}))
            is_highlighted = has_hl_lang and item["status_state"] in ("installed", "partial", "cloud_ready")

            card = QFrame(parent_w)
            card.setObjectName("langPackCardHighlighted" if is_highlighted else "langPackCard")
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            card.setMinimumHeight(178 if item["card_type"] == "multi_pack" else 112)

            langs = item["languages"]
            inst_codes: Optional[Set[str]] = None
            if item["card_type"] == "argos":
                inst_codes = {"en"} | {
                    MODEL_PACK_SPECS[pid].argos_lang
                    for pid in item["installed_packs"]
                    if pid in MODEL_PACK_SPECS
                }

            card.setToolTip(
                self._build_card_tooltip(
                    title=item["label"],
                    description=item["description"],
                    languages=langs,
                    libs=item["libs"],
                    installed_codes=inst_codes,
                )
            )

            vbox = QVBoxLayout(card)
            vbox.setContentsMargins(10, 8, 10, 8)
            vbox.setSpacing(5)

            # Hàng 1: Tên Engine/API + Tag ngôn ngữ thu gọn (1-2 tag + '+...') + Badge Offline/Cloud
            hdr = QHBoxLayout()
            hdr.setSpacing(6)
            lbl_title = StrongBodyLabel(item["label"], card)
            lbl_title.setWordWrap(True)
            hdr.addWidget(lbl_title, stretch=1)

            mode_badge = QLabel("Offline" if item["offline"] else "Cloud API", card)
            if item["offline"]:
                mode_badge.setStyleSheet(
                    "background: rgba(16,185,129,0.16); color: #10b981; border-radius: 4px; "
                    "padding: 2px 6px; font-size: 10px; font-weight: bold;"
                )
            else:
                mode_badge.setStyleSheet(
                    "background: rgba(56,189,248,0.16); color: #38bdf8; border-radius: 4px; "
                    "padding: 2px 6px; font-size: 10px; font-weight: bold;"
                )
            hdr.addWidget(mode_badge, stretch=0, alignment=Qt.AlignmentFlag.AlignTop)
            vbox.addLayout(hdr)

            # Hàng 2: Trạng thái cài đặt + Dung lượng + Thư viện
            status_meta = {
                "installed": ("✓ Đã cài", "#10b981"),
                "partial": (f"◐ {len(item['installed_packs'])}/{len(item['pack_ids'])} gói", "#38bdf8"),
                "not_installed": ("○ Chưa cài", "#f59e0b"),
                "missing_lib": ("⚠ Thiếu lib", "#f97316"),
                "cloud_ready": ("✓ Sẵn sàng", "#10b981"),
                "cloud_no_key": ("○ Cần API Key", "#f59e0b"),
            }
            st_text, st_color = status_meta.get(item["status_state"], ("○ Chưa cài", "#94a3b8"))
            st_row = QHBoxLayout()
            st_row.setSpacing(8)
            lbl_st = QLabel(st_text, card)
            lbl_st.setStyleSheet(f"color: {st_color}; font-size: 11px; font-weight: bold;")
            st_row.addWidget(lbl_st)

            if item["offline"]:
                if item["disk_size_mb"] > 0:
                    sz_str = f"{item['disk_size_mb']:.1f} MB"
                elif item["pack_ids"]:
                    sz_str = f"~{item['est_size_mb']:.0f} MB"
                else:
                    sz_str = "Runtime"
            else:
                sz_str = "Cloud"
            st_row.addWidget(CaptionLabel(sz_str, card))

            chips_html, _ = self._format_language_chips_html(
                langs, max_preview=2, installed_codes=inst_codes
            )
            lbl_tags = QLabel(chips_html, card)
            if Qt_RichText is not None:
                lbl_tags.setTextFormat(Qt_RichText)
            lbl_tags.setObjectName("langChipStrip")
            lbl_tags.setToolTip(self._build_langs_tooltip(langs, inst_codes))
            st_row.addWidget(lbl_tags)
            st_row.addStretch(1)

            if item["libs"]:
                miss = item["missing_libs"]
                lib_txt = f"{', '.join(item['libs'])} ✓" if not miss else f"Thiếu {', '.join(miss)}"
                lbl_lib = CaptionLabel(lib_txt, card)
                lbl_lib.setStyleSheet(f"color: {'#94a3b8' if not miss else '#f97316'}; font-size: 10px;")
                st_row.addWidget(lbl_lib)
            vbox.addLayout(st_row)

            # Sub-rows nếu là multi_pack (Faster-Whisper tiny/base, Piper 3 voices)
            busy = self._is_busy()
            if item["card_type"] == "multi_pack":
                sub_box = QFrame(card)
                sub_box.setObjectName("langDetailBox")
                sub_l = QVBoxLayout(sub_box)
                sub_l.setContentsMargins(8, 4, 8, 4)
                sub_l.setSpacing(3)
                for pid in item["pack_ids"]:
                    spec = MODEL_PACK_SPECS[pid]
                    is_inst = pid in item["installed_packs"]
                    row = QHBoxLayout()
                    row.setSpacing(6)
                    badge = "✓" if is_inst else "○"
                    sz = f"{self.registry.get_pack_disk_size_mb(pid):.1f} MB" if is_inst else f"~{spec.size_mb:.0f} MB"
                    lbl_p = CaptionLabel(f"{badge} {spec.name} ({sz})", sub_box)
                    lbl_p.setToolTip(spec.description)
                    row.addWidget(lbl_p, stretch=1)
                    if is_inst:
                        b_rm = PushButton("Gỡ", sub_box)
                        b_rm.setFixedHeight(24)
                        b_rm.setEnabled(not busy)
                        b_rm.clicked.connect(lambda _, p=pid: self._on_uninstall_pack(p))
                        row.addWidget(b_rm)
                    else:
                        b_in = PushButton("Cài", sub_box)
                        b_in.setFixedHeight(24)
                        b_in.setEnabled(not busy and not (item["missing_libs"] and is_frozen_app()))
                        b_in.clicked.connect(lambda _, p=pid: self._on_install_pack(p))
                        row.addWidget(b_in)
                    sub_l.addLayout(row)
                vbox.addWidget(sub_box)

            vbox.addStretch(1)

            # Hàng cuối: Chân card với nút hành động gọn
            act_row = QHBoxLayout()
            act_row.setSpacing(6)
            self._populate_card_actions(card, act_row, item, busy)
            vbox.addLayout(act_row)
            return card

        def _populate_card_actions(self, card: QFrame, act_row: QHBoxLayout, item: dict, busy: bool):
            ctype = item["card_type"]
            miss_libs = item["missing_libs"]
            frozen = is_frozen_app()

            if ctype == "single_pack" and item["pack_ids"]:
                pid = item["pack_ids"][0]
                is_inst = pid in item["installed_packs"]
                if not is_inst:
                    btn_in = PrimaryPushButton(f"Cài đặt (~{item['est_size_mb']:.0f} MB)", card)
                    btn_in.setFixedHeight(30)
                    btn_in.setEnabled(not busy and not (miss_libs and frozen))
                    btn_in.clicked.connect(lambda _, p=pid: self._on_install_pack(p))
                    act_row.addWidget(btn_in)
                else:
                    if miss_libs and not frozen:
                        btn_lib = PushButton("Cài thư viện", card)
                        btn_lib.setFixedHeight(30)
                        btn_lib.setEnabled(not busy)
                        btn_lib.clicked.connect(lambda _, lk=list(miss_libs): self._on_install_libs(lk))
                        act_row.addWidget(btn_lib)
                    btn_rm = PushButton("Gỡ bỏ", card)
                    btn_rm.setFixedHeight(30)
                    btn_rm.setEnabled(not busy)
                    btn_rm.clicked.connect(lambda _, p=pid: self._on_uninstall_pack(p))
                    act_row.addWidget(btn_rm)
                act_row.addStretch(1)
                return

            if ctype == "argos":
                cb_lang = ComboBox(card)
                cb_lang.setFixedHeight(30)
                cb_lang.setMinimumWidth(145)
                default_pick = None
                for hl in self._highlight_set:
                    if hl != "en" and hl in ARGOS_SUPPORTED_LANGUAGES:
                        default_pick = hl
                        break
                if default_pick is None:
                    default_pick = "vi"
                pick_idx = 0
                for code in ARGOS_SUPPORTED_LANGUAGES:
                    if code == "en":
                        continue
                    pid = f"mt_argos_{code}"
                    mark = "✓ " if pid in item["installed_packs"] else "○ "
                    idx = cb_lang.count()
                    cb_lang.addItem(f"{mark}en ↔ {self._lang_display_name(code)}", userData=code)
                    if code == default_pick:
                        pick_idx = idx
                cb_lang.setCurrentIndex(pick_idx)
                act_row.addWidget(cb_lang, stretch=1)

                btn_argos = PrimaryPushButton("Cài gói", card)
                btn_argos.setFixedHeight(30)

                def _sync_argos_btn():
                    c_code = cb_lang.currentData() or "vi"
                    pid = f"mt_argos_{c_code}"
                    if pid in item["installed_packs"]:
                        btn_argos.setText(f"Gỡ en↔{c_code}")
                    else:
                        btn_argos.setText(f"Cài en↔{c_code}")
                    btn_argos.setEnabled(not busy and not (miss_libs and frozen and pid not in item["installed_packs"]))

                def _trigger_argos():
                    c_code = cb_lang.currentData() or "vi"
                    pid = f"mt_argos_{c_code}"
                    if pid in item["installed_packs"]:
                        self._on_uninstall_pack(pid)
                    else:
                        self._on_install_pack(pid)

                _sync_argos_btn()
                cb_lang.currentIndexChanged.connect(_sync_argos_btn)
                btn_argos.clicked.connect(_trigger_argos)
                act_row.addWidget(btn_argos)

                if miss_libs and not frozen:
                    btn_lib = PushButton("Cài pip", card)
                    btn_lib.setFixedHeight(30)
                    btn_lib.setEnabled(not busy)
                    btn_lib.clicked.connect(lambda _, lk=list(miss_libs): self._on_install_libs(lk))
                    act_row.addWidget(btn_lib)
                return

            if ctype in ("multi_pack", "shared_voice_runtime", "local_only", "runtime_lib"):
                if miss_libs and not frozen:
                    btn_lib = PushButton(f"Cài thư viện ({', '.join(miss_libs)})", card)
                    btn_lib.setFixedHeight(26)
                    btn_lib.setEnabled(not busy)
                    btn_lib.clicked.connect(lambda _, lk=list(miss_libs): self._on_install_libs(lk))
                    act_row.addWidget(btn_lib)
                if ctype == "shared_voice_runtime" and not item["installed_packs"]:
                    btn_v = PrimaryPushButton("Cài giọng Piper (VI + EN)", card)
                    btn_v.setFixedHeight(26)
                    btn_v.setEnabled(not busy)
                    btn_v.clicked.connect(self._on_install_piper_defaults)
                    act_row.addWidget(btn_v)
                elif ctype == "local_only":
                    if item["installed_packs"]:
                        pid = item["installed_packs"][0]
                        btn_rm = PushButton("Gỡ model", card)
                        btn_rm.setFixedHeight(26)
                        btn_rm.setEnabled(not busy)
                        btn_rm.clicked.connect(lambda _, p=pid: self._on_uninstall_pack(p))
                        act_row.addWidget(btn_rm)
                    else:
                        act_row.addWidget(CaptionLabel("Model nạp cục bộ nếu có sẵn trên đĩa.", card))
                elif ctype == "shared_voice_runtime" and not miss_libs:
                    act_row.addWidget(CaptionLabel("Dùng chung tệp giọng ONNX với Piper.", card))
                elif ctype == "runtime_lib" and not miss_libs:
                    note = (
                        "✓ Runtime CTranslate2 sẵn sàng."
                        if item["status_state"] == "installed"
                        else "Cài gói pip tùy chọn bên ngoài nếu cần."
                    )
                    act_row.addWidget(CaptionLabel(note, card))
                act_row.addStretch(1)
                return

            # Cloud API
            c_svc = item.get("cloud_service", "")
            tab_map = {"deepl": 0, "google_tts": 1, "elevenlabs": 2}
            if c_svc in tab_map:
                btn_api = PushButton(FIF.SETTING, "Cấu hình API", card)
                btn_api.setFixedHeight(26)
                btn_api.clicked.connect(lambda _, t_idx=tab_map[c_svc]: self._on_open_cloud_config(t_idx))
                act_row.addWidget(btn_api)
            else:
                act_row.addWidget(CaptionLabel("Không cần tải model hoặc API Key.", card))
            act_row.addStretch(1)

        def _create_installed_module_row(self, parent_w: QWidget, mod_title: str, entries: List[dict]) -> QFrame:
            """Tạo 1 dòng module trong tab Đã cài đặt: bên trái là tên module + tổng dung lượng; bên phải là tên model/thư viện, dung lượng & tag ngôn ngữ."""
            row_card = QFrame(parent_w)
            row_card.setObjectName("langPackCard")
            row_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

            hbox = QHBoxLayout(row_card)
            hbox.setContentsMargins(14, 10, 14, 10)
            hbox.setSpacing(14)

            pal = get_theme_palette(self.current_theme)
            is_dark = self.current_theme == "dark"
            mod_color = "#38bdf8" if is_dark else "#0284c7"
            total_mod_mb = round(sum(float(e.get("size_mb", 0.0)) for e in entries), 1)

            # Cột trái: Tên Module (ASR, MT, TTS, ...) + Tổng dung lượng của module
            left_box = QWidget(row_card)
            left_box.setFixedWidth(104)
            left_l = QVBoxLayout(left_box)
            left_l.setContentsMargins(0, 2, 0, 0)
            left_l.setSpacing(3)
            lbl_mod = StrongBodyLabel(mod_title, left_box)
            lbl_mod.setStyleSheet(f"color: {mod_color}; font-size: 13px; font-weight: bold;")
            left_l.addWidget(lbl_mod)
            lbl_mod_sz = CaptionLabel(f"{total_mod_mb:.1f} MB", left_box)
            left_l.addWidget(lbl_mod_sz)
            left_l.addStretch(1)
            hbox.addWidget(left_box, stretch=0)

            # Vách ngăn mảnh giữa cột Module và cột Model/Thư viện
            sep = QFrame(row_card)
            sep.setFixedWidth(1)
            sep.setStyleSheet(f"background-color: {pal['border']};")
            hbox.addWidget(sep)

            # Cột phải: Danh sách Model / Thư viện kèm dung lượng & tag ngôn ngữ (không chú thích)
            right_col = QVBoxLayout()
            right_col.setContentsMargins(0, 0, 0, 0)
            right_col.setSpacing(8)
            busy = self._is_busy()
            align_right = getattr(Qt.AlignmentFlag, "AlignRight", getattr(Qt, "AlignRight", 0x0002))
            align_vcenter = getattr(Qt.AlignmentFlag, "AlignVCenter", getattr(Qt, "AlignVCenter", 0x0080))

            for entry in entries:
                item_box = QFrame(row_card)
                item_box.setObjectName("langDetailBox")
                item_row = QHBoxLayout(item_box)
                item_row.setContentsMargins(10, 6, 10, 6)
                item_row.setSpacing(10)

                kind_txt = "Model" if entry["kind"] == "pack" else "Thư viện"
                kind_lbl = QLabel(kind_txt, item_box)
                if entry["kind"] == "pack":
                    k_bg = "rgba(16,185,129,0.16)" if is_dark else "#d1fae5"
                    k_fg = "#10b981" if is_dark else "#065f46"
                else:
                    k_bg = "rgba(56,189,248,0.16)" if is_dark else "#e0f2fe"
                    k_fg = "#38bdf8" if is_dark else "#0369a1"
                kind_lbl.setStyleSheet(
                    f"background: {k_bg}; color: {k_fg}; border-radius: 4px; "
                    f"padding: 2px 6px; font-size: 10px; font-weight: bold;"
                )
                kind_lbl.setFixedWidth(56)
                kind_lbl.setAlignment(getattr(Qt.AlignmentFlag, "AlignCenter", 0x0084))
                item_row.addWidget(kind_lbl, stretch=0)

                name_lbl = StrongBodyLabel(entry["name"], item_box)
                name_lbl.setWordWrap(True)
                name_lbl.setMinimumWidth(190)
                item_row.addWidget(name_lbl, stretch=2)

                sz_lbl = CaptionLabel(f"{float(entry.get('size_mb', 0.0)):.1f} MB", item_box)
                sz_lbl.setFixedWidth(72)
                sz_lbl.setAlignment(align_right | align_vcenter)
                item_row.addWidget(sz_lbl, stretch=0)

                chips_html, _ = self._format_language_chips_html(
                    entry["languages"], max_preview=2
                )
                tags_lbl = QLabel(chips_html, item_box)
                if Qt_RichText is not None:
                    tags_lbl.setTextFormat(Qt_RichText)
                tags_lbl.setToolTip(self._build_langs_tooltip(entry["languages"]))
                item_box.setToolTip(
                    self._build_card_tooltip(
                        title=entry["name"],
                        description=entry.get("description", ""),
                        languages=entry["languages"],
                    )
                )
                item_row.addWidget(tags_lbl, stretch=2)

                if entry["kind"] == "pack":
                    btn_rm = PushButton("Gỡ", item_box)
                    btn_rm.setFixedSize(48, 26)
                    btn_rm.setEnabled(not busy)
                    btn_rm.clicked.connect(lambda _, pid=entry["pack_id"]: self._on_uninstall_pack(pid))
                    item_row.addWidget(btn_rm, stretch=0)
                else:
                    spacer = QWidget(item_box)
                    spacer.setFixedWidth(48)
                    item_row.addWidget(spacer, stretch=0)

                right_col.addWidget(item_box)

            hbox.addLayout(right_col, stretch=1)
            return row_card

        def _on_open_cloud_config(self, tab_index: int = 0):
            from src.m1_ui.dialogs.cloud_config_dialog import CloudConfigDialog

            dlg = CloudConfigDialog(self.config, parent=self)
            if hasattr(dlg, "tabs") and 0 <= tab_index < dlg.tabs.count():
                dlg.tabs.setCurrentIndex(tab_index)
            parent_win = self.parent()
            if hasattr(dlg, "all_credentials_saved") and parent_win and hasattr(parent_win, "_on_cloud_credentials_saved"):
                dlg.all_credentials_saved.connect(parent_win._on_cloud_credentials_saved)
            dlg.exec()
            self._rebuild_all_tabs()

        def _is_busy(self) -> bool:
            return self._worker is not None and self._worker.isRunning()

        def _start_tasks(self, tasks: List[dict]):
            if self._is_busy():
                return
            self._worker = LanguageInstallWorker(self.installer, tasks, parent=self)
            self._worker.progress_updated.connect(self._on_worker_progress)
            self._worker.finished_ok.connect(self._on_worker_finished)

            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            self.btn_cancel_task.setVisible(True)
            self.btn_close.setEnabled(False)
            self._refresh_controls_enabled(False)
            self._worker.start()

        def _refresh_controls_enabled(self, enabled: bool):
            self.btn_install_default.setEnabled(enabled)
            self.btn_install_pair.setEnabled(enabled)
            self._rebuild_all_tabs()

        def _on_worker_progress(self, pct: int, msg: str):
            self.progress_bar.setValue(max(0, min(100, pct)))
            self.lbl_progress.setText(msg)
            pal = get_theme_palette(self.current_theme)
            self.lbl_progress.setStyleSheet(f"color: {pal['accent']};")

        def _on_worker_finished(self, ok: bool, msg: str):
            self.btn_cancel_task.setVisible(False)
            self.btn_close.setEnabled(True)
            self.progress_bar.setVisible(ok)
            if ok:
                self.progress_bar.setValue(100)
                self.lbl_progress.setStyleSheet("color: #10b981; font-weight: bold;")
                QTimer.singleShot(1200, lambda: self.progress_bar.setVisible(False))
                self.models_updated.emit()
            else:
                self.lbl_progress.setStyleSheet("color: #ef4444;")
            self.lbl_progress.setText(msg)
            self._worker = None
            self._refresh_all_views(force_rescan=True)
            self.btn_install_default.setEnabled(True)

        def _on_cancel_task(self):
            if self._worker and self._worker.isRunning():
                self.lbl_progress.setText("Đang hủy tác vụ...")
                self._worker.cancel()

        def _on_install_default_vi_en(self):
            tasks = [
                {"action": "install_pack", "pack_id": "vad_silero", "install_libs": True},
                {"action": "install_language", "lang_code": "vi", "install_libs": True},
                {"action": "install_language", "lang_code": "en", "install_libs": True},
            ]
            self._start_tasks(tasks)

        def _on_install_piper_defaults(self):
            tasks = [
                {"action": "install_pack", "pack_id": "tts_piper_vi_vais", "install_libs": True},
                {"action": "install_pack", "pack_id": "tts_piper_en_lessac", "install_libs": True},
            ]
            self._start_tasks(tasks)

        def _on_install_argos_pair(self):
            src = self.cb_pair_src.currentData() or "vi"
            tgt = self.cb_pair_tgt.currentData() or "en"
            self._start_tasks([{
                "action": "install_argos_pair",
                "src_lang": src,
                "tgt_lang": tgt,
                "bidirectional": False,
                "allow_pivot": True,
                "install_libs": True,
            }])

        def _on_install_pack(self, pack_id: str):
            self._start_tasks([{"action": "install_pack", "pack_id": pack_id, "install_libs": True}])

        def _on_uninstall_pack(self, pack_id: str):
            self._start_tasks([{"action": "uninstall_pack", "pack_id": pack_id}])

        def _on_install_libs(self, lib_keys: List[str]):
            self._start_tasks([{"action": "install_libs", "lib_keys": lib_keys}])

        def _apply_theme(self):
            pal = get_theme_palette(self.current_theme)
            is_dark = self.current_theme == "dark"
            tab_sel_bg = "rgba(56, 189, 248, 0.15)" if is_dark else pal["badge_bg"]
            tab_sel_fg = "#38bdf8" if is_dark else pal["badge_fg"]
            tab_bg = "rgba(255, 255, 255, 0.04)" if is_dark else pal["card_inner_bg"]

            self.setStyleSheet(f"""
                QDialog {{ background-color: {pal['window_bg']}; }}
                QFrame#langPackCard {{
                    background-color: {pal['card_bg']};
                    border: 1px solid {pal['border']};
                    border-radius: 8px;
                }}
                QFrame#langPackCardHighlighted {{
                    background-color: {pal['card_bg']};
                    border: 1.5px solid {pal['accent']};
                    border-radius: 8px;
                }}
                QFrame#langDetailBox {{
                    background-color: {pal['card_inner_bg']};
                    border: 1px solid {pal['border']};
                    border-radius: 6px;
                }}
                QToolTip {{
                    background-color: {pal['card_bg']};
                    color: {pal['text_primary']};
                    border: 1px solid {pal['accent']};
                    border-radius: 6px;
                    padding: 6px 8px;
                    font-size: 11px;
                }}
                {get_scrollbar_qss(self.current_theme)}
            """)
            self.pair_card.setStyleSheet(
                f"QFrame#langPairQuickCard {{ background-color: {pal['card_bg']}; border: 1px solid {pal['border']}; border-radius: 8px; }}"
            )
            self.tabs.setStyleSheet(f"""
                QTabWidget::pane {{
                    border: 1px solid {pal['border']};
                    border-radius: 8px;
                    padding: 6px;
                    background: {pal['card_inner_bg']};
                }}
                QTabBar::tab {{
                    padding: 7px 14px;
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
            """)
            apply_fluent_theme_overrides(self, self.current_theme, skip_widgets=(self.lbl_progress, self.lbl_pair_status))
            self.lbl_subtitle.setStyleSheet(f"color: {pal['text_secondary']};")
else:
    class LanguageInstallWorker:
        pass

    class LanguageManagerDialog:
        pass
