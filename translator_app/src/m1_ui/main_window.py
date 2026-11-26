import sys
import os
from datetime import datetime
from typing import Optional

# Đảm bảo thư mục gốc dự án luôn nằm trong sys.path khi chạy trực tiếp file
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QFileDialog, QMessageBox, QSystemTrayIcon, QMenu
    )
    from PyQt6.QtCore import Qt, QTimer, QEvent
    from PyQt6.QtGui import QFont, QColor, QKeySequence, QShortcut, QIcon
    from qfluentwidgets import (
        FluentWindow, FluentIcon as FIF, NavigationItemPosition,
        setTheme, Theme, setThemeColor, isDarkTheme,
        InfoBar, InfoBarPosition
    )
    PYQT6_AVAILABLE = True
    PYSIDE_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import (
            QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
            QFileDialog, QMessageBox, QSystemTrayIcon, QMenu
        )
        from PySide6.QtCore import Qt, QTimer, QEvent
        from PySide6.QtGui import QFont, QColor, QKeySequence, QShortcut, QIcon
        from qfluentwidgets import (
            FluentWindow, FluentIcon as FIF, NavigationItemPosition,
            setTheme, Theme, setThemeColor, isDarkTheme,
            InfoBar, InfoBarPosition
        )
        PYQT6_AVAILABLE = True
        PYSIDE_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False
        PYSIDE_AVAILABLE = False

from src.m1_ui.controller import PipelineCoordinator
from src.core.device_utils import query_pipewire_all_devices
from src.core.runtime_cache import get_cache_section, set_cache_section

from src.m1_ui.styles import (
    get_theme_palette,
    init_app_fonts,
    get_scrollbar_qss,
    apply_app_palette,
    apply_fluent_theme_overrides,
)
from src.m1_ui.signals import PipelineSignals
from src.m1_ui.dialogs import (
    show_guide_dialog,
    CloudConfigDialog,
    AppSettingsDialog,
    ExitConfirmDialog,
    LanguageManagerDialog,
)
from src.m1_ui.components import (
    HeaderBar,
    TranscriptPanel,
    SummaryPanel,
    SettingsPanel,
    TelemetryFooter,
    FloatingMiniWindow,
)

Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))


def detect_audio_devices(retries: int = 3):
    """
    Dò tìm thiết bị microphone (M2) và output/mic ảo PipeWire (M8) thật trên hệ thống
    bằng MỘT lệnh `wpctl status` dùng chung thay vì quét tách rời hai lần.
    """
    return query_pipewire_all_devices(retries=retries, delay=0.15)


if PYQT6_AVAILABLE:
    class QtAudioTranslatorApp(FluentWindow):
        """Cửa sổ ứng dụng Desktop Fluent Window dạng Component-Based theo chuẩn Fluent Design."""
        def __init__(self, coordinator: PipelineCoordinator):
            # Cấu hình mặc định theme tối trước khi khởi tạo Fluent Window
            setTheme(Theme.DARK)
            setThemeColor("#22d3ee")

            super().__init__()
            self.coordinator = coordinator
            self.current_theme = "dark"
            self.is_streaming = False
            self.is_paused = False
            self.is_muted = False
            self._is_mini_mode = False
            self._closing_app = False

            self.setWindowTitle("AI Audio Translator - SOICT / HUST")
            self.resize(980, 660)
            self.setMinimumSize(860, 560)

            # Cài đặt logo icon cho cửa sổ ứng dụng và TitleBar
            from src.core.paths import get_asset_path
            logo_path = get_asset_path("icons/app_logo.png")
            if os.path.exists(logo_path):
                app_icon = QIcon(logo_path)
                self.setWindowIcon(app_icon)
                if hasattr(self, "titleBar") and hasattr(self.titleBar, "setIcon"):
                    self.titleBar.setIcon(app_icon)

            # Ẩn nút Return & nút mở rộng Sidebar; giữ cố định chế độ chỉ hiển thị Icon (48px)
            if hasattr(self, "navigationInterface") and self.navigationInterface:
                self.navigationInterface.setReturnButtonVisible(False)
                self.navigationInterface.setMenuButtonVisible(False)
                self.navigationInterface.setMinimumExpandWidth(100000)
                self.navigationInterface.setFixedWidth(48)

            # Khởi tạo và nạp font Roboto với cỡ chữ 9pt gọn gàng
            self.font_family = init_app_fonts()
            self.setFont(QFont(self.font_family, 9))

            # Khởi tạo signals luồng
            self.signals = PipelineSignals()
            self.signals.volume_signal.connect(self._on_coord_volume)
            self.signals.vad_signal.connect(self._on_coord_vad)
            self.signals.transcript_signal.connect(self._on_coord_transcript)
            self.signals.partial_transcript_signal.connect(self._on_coord_partial_transcript)
            self.signals.status_signal.connect(self._on_coord_status)
            self.signals.error_signal.connect(self._on_coord_error)
            self.signals.summary_signal.connect(self._on_coord_summary)
            self.signals.summary_status_signal.connect(self._on_coord_summary_status)

            self.summary_timer = QTimer(self)
            interval_sec = max(30, min(45, int(getattr(self.coordinator.config, "summary_interval_sec", 35))))
            self.summary_timer.setInterval(interval_sec * 1000)
            self.summary_timer.timeout.connect(self._on_summary_timer_tick)

            self._init_components()
            self._bind_signals()
            self._bind_coordinator()
            self.set_theme("dark")

            # Hỗ trợ chạy nền (System Tray): Giữ app luôn chạy ngầm
            self._force_exit = False
            self._init_system_tray(app_icon if os.path.exists(logo_path) else None)

            # Nạp thiết bị từ cache ngay lập tức (nếu có) và đồng bộ thật qua 1 lần quét wpctl
            self._refresh_devices(use_cache_first=True)
            self._sync_voices()

            # Khi vừa mở app (chưa bật thu âm để dịch), luôn truyền âm thanh gốc M2 -> M8
            if not getattr(self.coordinator.config, "mock_mode", False):
                if self.coordinator.start_passthrough():
                    self._sync_status("Sẵn sàng thu âm (Mic truyền trực tiếp)", "normal")

        def _init_components(self):
            """Khởi tạo và lắp ráp các components theo bố cục Settings trên đỉnh & 2 hộp hội thoại song song."""
            self.home_interface = QWidget(self)
            self.home_interface.setObjectName("translatorInterface")

            main_vbox = QVBoxLayout(self.home_interface)
            main_vbox.setContentsMargins(10, 8, 10, 8)
            main_vbox.setSpacing(8)

            # =================================================================
            # 1. HÀNG TRÊN CÙNG: SettingsPanel (ngang)
            # =================================================================
            initial_vol = getattr(self.coordinator.config, "volume", 80)
            lang_cfg = getattr(self.coordinator.config, "voices", None)
            self.settings_panel = SettingsPanel(
                initial_volume=initial_vol,
                lang_config=lang_cfg,
                parent=self.home_interface
            )
            initial_asr = getattr(self.coordinator.config.asr, "engine", "auto")
            self.settings_panel.set_asr_engine(initial_asr)
            initial_mt = getattr(getattr(self.coordinator.config, "mt", None), "engine", "argos")
            self.settings_panel.set_mt_engine(initial_mt)
            self.settings_panel.set_languages(
                self.coordinator.config.src_lang,
                self.coordinator.config.tgt_lang
            )
            main_vbox.addWidget(self.settings_panel, stretch=0)

            # =================================================================
            # 2. THANH TRẠNG THÁI & CỤM NÚT ĐIỀU KHIỂN (Ngay dưới Settings)
            # =================================================================
            self.header_bar = HeaderBar(parent=self.home_interface)
            main_vbox.addWidget(self.header_bar, stretch=0)

            # Bỏ thành phần Oscilloscope theo yêu cầu giao diện mới
            self.waveform_card = None

            # =================================================================
            # 3. HAI HỘP HỘI THOẠI SONG SONG (KẾT QUẢ ASR | KẾT QUẢ DỊCH)
            # =================================================================
            self.transcript_panel = TranscriptPanel(parent=self.home_interface)
            main_vbox.addWidget(self.transcript_panel, stretch=1)

            # =================================================================
            # 3.5. TÓM TẮT HỘI THOẠI ĐỊNH KỲ (GEMINI AI)
            # =================================================================
            self.summary_panel = SummaryPanel(parent=self.home_interface)
            self.summary_panel.set_auto_summary_enabled(
                bool(getattr(self.coordinator.config, "enable_auto_summary", True))
            )
            main_vbox.addWidget(self.summary_panel, stretch=0)

            # =================================================================
            # 4. FOOTER TELEMETRY GỌN GÀNG Ở ĐÁY
            # =================================================================
            self.footer_bar = TelemetryFooter(parent=self.home_interface)
            self.lbl_footer_metrics = self.footer_bar
            main_vbox.addWidget(self.footer_bar, stretch=0)

            # Cửa sổ thu gọn nổi (khi thu nhỏ ứng dụng)
            self.mini_window = FloatingMiniWindow()
            self.mini_window.set_target_badge(self.coordinator.config.tgt_lang)

            # 1. Trang làm việc chính trên Sidebar (Giao diện Phiên dịch)
            self.addSubInterface(self.home_interface, FIF.CHAT, "Phiên dịch")

            # 2. Chuyển các chức năng từ Menu Bar sang Sidebar bên trái (Icon-only kèm tooltip)
            if hasattr(self, "navigationInterface") and self.navigationInterface:
                lang_icon = getattr(FIF, "LANGUAGE", getattr(FIF, "GLOBE", FIF.DOWNLOAD))
                self.navigationInterface.addItem(
                    routeKey="nav_reload",
                    icon=FIF.SYNC,
                    text="Làm mới thiết bị PipeWire",
                    onClick=self._refresh_devices,
                    selectable=False,
                    position=NavigationItemPosition.TOP,
                    tooltip="Làm mới thiết bị PipeWire (F5)",
                )
                self.navigationInterface.addItem(
                    routeKey="nav_language_models",
                    icon=lang_icon,
                    text="Gói ngôn ngữ & Mô hình AI",
                    onClick=lambda: self._open_language_manager(),
                    selectable=False,
                    position=NavigationItemPosition.TOP,
                    tooltip="Cài đặt & quản lý gói ngôn ngữ / mô hình AI",
                )
                self.navigationInterface.addItem(
                    routeKey="nav_cloud",
                    icon=FIF.CLOUD,
                    text="Cấu hình API Đám Mây",
                    onClick=self._open_cloud_config,
                    selectable=False,
                    position=NavigationItemPosition.TOP,
                    tooltip="Cấu hình API Đám Mây (Keyring)",
                )
                self.navigationInterface.addItem(
                    routeKey="nav_app_settings",
                    icon=FIF.SETTING,
                    text="Cài đặt ứng dụng",
                    onClick=self._open_app_settings,
                    selectable=False,
                    position=NavigationItemPosition.TOP,
                    tooltip="Cài đặt ứng dụng",
                )

                # Chân trang Sidebar: Đổi giao diện (Sáng/Tối) và Hướng dẫn
                self.navigationInterface.addItem(
                    routeKey="nav_theme",
                    icon=FIF.BRUSH,
                    text="Đổi giao diện (Sáng/Tối)",
                    onClick=self._toggle_theme,
                    selectable=False,
                    position=NavigationItemPosition.BOTTOM,
                    tooltip="Đổi giao diện (Sáng/Tối)",
                )
                self.navigationInterface.addItem(
                    routeKey="nav_guide",
                    icon=FIF.HELP,
                    text="Hướng dẫn sử dụng",
                    onClick=self._show_help_dialog,
                    selectable=False,
                    position=NavigationItemPosition.BOTTOM,
                    tooltip="Hướng dẫn sử dụng (F1)",
                )

        def _bind_signals(self):
            """Kết nối các sự kiện từ các components con và cấu hình phím tắt."""
            # Settings Panel signals
            self.settings_panel.settings_changed.connect(self._on_settings_changed)
            self.settings_panel.language_swapped.connect(self._on_languages_swapped)
            self.settings_panel.start_clicked.connect(self._start_stream)
            self.settings_panel.pause_clicked.connect(self._pause_stream)
            self.settings_panel.resume_clicked.connect(self._resume_stream)
            self.settings_panel.stop_clicked.connect(self._stop_and_new_record)
            self.settings_panel.mute_clicked.connect(self._toggle_mute)
            self.settings_panel.save_record_clicked.connect(self._export_log)
            self.settings_panel.clear_clicked.connect(self._clear_transcripts)
            self.settings_panel.theme_toggle_clicked.connect(self._toggle_theme)
            self.settings_panel.refresh_devices_clicked.connect(self._refresh_devices)
            self.settings_panel.download_model_requested.connect(self._start_download_model)
            self.settings_panel.cloud_config_requested.connect(self._open_cloud_config)

            # HeaderBar & FloatingMiniWindow signals (cùng bộ nút action đồng bộ)
            for bar in (self.header_bar, self.mini_window):
                bar.start_clicked.connect(self._start_stream)
                bar.pause_clicked.connect(self._pause_stream)
                bar.resume_clicked.connect(self._resume_stream)
                bar.stop_clicked.connect(self._stop_and_new_record)
                bar.mute_clicked.connect(self._toggle_mute)
                bar.save_record_clicked.connect(self._export_log)
                bar.clear_clicked.connect(self._clear_transcripts)

            self.mini_window.expand_clicked.connect(self.restore_from_mini_mode)
            self.mini_window.quit_requested.connect(self._on_mini_quit_requested)
            self.mini_window.copy_clicked.connect(self.transcript_panel.copy_tgt)
            self.mini_window.play_tts_clicked.connect(self._play_current_tts)

            # Nối phát âm thanh TTS trực tiếp
            if hasattr(self.transcript_panel, "btn_play_tts"):
                self.transcript_panel.btn_play_tts.clicked.connect(self._play_current_tts)
            if hasattr(self.settings_panel, "btn_test_voice"):
                self.settings_panel.btn_test_voice.clicked.connect(self._play_test_voice)
            self.summary_panel.summarize_now_clicked.connect(self._summarize_now)
            self.summary_panel.auto_summary_toggled.connect(self._on_auto_summary_toggled)

            # Phím tắt thao tác nhanh
            try:
                QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self._export_log)
                QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.exit_app)
                QShortcut(QKeySequence("F5"), self).activated.connect(self._refresh_devices)
                QShortcut(QKeySequence("Ctrl+T"), self).activated.connect(self._swap_languages)
                QShortcut(QKeySequence("F1"), self).activated.connect(self._show_help_dialog)
            except Exception:
                pass

        def _bind_coordinator(self):
            """Gắn các callback từ Coordinator vào Qt Signals."""
            self.coordinator.on_volume = lambda vol, rms: self.signals.volume_signal.emit(vol, rms)
            self.coordinator.on_vad = lambda vad: self.signals.vad_signal.emit(vad)
            self.coordinator.on_transcript = lambda src, tgt, m: self.signals.transcript_signal.emit(src, tgt, m)
            self.coordinator.on_partial_transcript = lambda stage, txt: self.signals.partial_transcript_signal.emit(stage, txt)
            self.coordinator.on_status = lambda txt, cls: self.signals.status_signal.emit(txt, cls)
            self.coordinator.on_error = lambda msg: self.signals.error_signal.emit(msg)
            self.coordinator.on_summary = lambda txt, meta: self.signals.summary_signal.emit(txt, meta)
            self.coordinator.on_summary_status = lambda txt, st: self.signals.summary_status_signal.emit(txt, st)

        def _sync_recorder_state(self, state: str):
            self.settings_panel.set_recorder_state(state)
            self.header_bar.set_recorder_state(state)
            self.mini_window.set_recorder_state(state)

        def _sync_status(self, text: str, state_type: str = "normal"):
            self.header_bar.set_status(text, state_type)
            self.mini_window.set_status(text, state_type)

        def _sync_alert(self, msg: str, level: str = "warning"):
            self.header_bar.set_alert(msg, level)
            self.mini_window.set_alert(msg, level)

        def _clear_alert(self):
            self.header_bar.clear_alert()
            self.mini_window.clear_alert()

        # =====================================================================
        # CÁC HÀM XỬ LÝ HÀNH ĐỘNG (ACTION HANDLERS)
        # =====================================================================
        def _start_stream(self):
            """Bắt đầu thu âm bản ghi mới (Play)."""
            if self.is_streaming:
                return

            try:
                # 1. Cập nhật và đồng bộ thiết bị âm thanh từ SettingsPanel
                self._on_settings_changed(self.settings_panel.get_current_settings())

                # 2. Khởi động pipeline âm thanh
                self.coordinator.start_pipeline()

                self.is_streaming = True
                self.is_paused = False
                self._sync_recorder_state("recording")
                if getattr(self.coordinator.config, "enable_auto_summary", True):
                    self.summary_timer.start()

                if self.is_muted:
                    self._sync_status("Đã tắt Mic (Muted)", "muted")
                else:
                    self._sync_status("Đang lắng nghe...", "streaming")
                self._clear_alert()
                self._notify("Đã bắt đầu bản ghi mới: Âm thanh chuyển trực tiếp ra Mic ảo & Nhận diện giọng nói.")
            except Exception as e:
                self.is_streaming = False
                self.is_paused = False
                self._sync_recorder_state("idle")
                self._sync_status(f"Lỗi khởi động thu âm: {e}", "error")
                QMessageBox.critical(self, "Lỗi khởi động", f"Không thể bắt đầu thu âm:\n{str(e)}")

        def _pause_stream(self):
            """Tạm dừng thu âm tạm thời (Pause)."""
            if not self.is_streaming or self.is_paused:
                return

            self.coordinator.pause_pipeline()
            self.is_paused = True
            self.summary_timer.stop()
            self._sync_recorder_state("paused")

            if self.is_muted:
                self._sync_status("Đã tắt Mic (Muted)", "muted")
            else:
                self._sync_status("Đang tạm dừng (Mic truyền trực tiếp)", "normal")
            self._notify("Đã tạm dừng dịch. Âm thanh gốc vẫn đang truyền qua đầu ra.")

        def _resume_stream(self):
            """Tiếp tục thu âm bản ghi hiện tại sau khi tạm dừng (Resume)."""
            if not self.is_streaming or not self.is_paused:
                return

            self.coordinator.resume_pipeline()
            self.is_paused = False
            if getattr(self.coordinator.config, "enable_auto_summary", True):
                self.summary_timer.start()
            self._sync_recorder_state("recording")

            if self.is_muted:
                self._sync_status("Đã tắt Mic (Muted)", "muted")
            else:
                self._sync_status("Đang lắng nghe...", "streaming")
            self._notify("Đã tiếp tục thu âm.")

        def _stop_and_new_record(self):
            """Dừng hẳn record hiện tại lại và làm 1 record mới (Stop & New Record)."""
            if not self.is_streaming and not self.is_paused:
                return

            self.is_streaming = False
            self.is_paused = False
            self.summary_timer.stop()
            self._sync_recorder_state("idle")

            try:
                self.coordinator.stop_pipeline(resume_passthrough=True)
            except Exception:
                pass

            # Dừng dịch -> giữ nguyên văn bản đã nhận diện và truyền trực tiếp âm thanh gốc M2 -> M8
            self.footer_bar.clear()
            self._clear_alert()
            self.mini_window.set_pending_translation("clear", "")
            if self.is_muted:
                self._sync_status("Đã tắt Mic (Muted)", "muted")
            elif getattr(self.coordinator, "is_passthrough", False):
                self._sync_status("Sẵn sàng thu âm (Mic truyền trực tiếp)", "normal")
            else:
                self._sync_status("Sẵn sàng thu âm", "normal")
            self._notify("Đã dừng dịch. Âm thanh gốc từ Micro đang truyền thẳng qua đầu ra.")

        def _stop_stream(self):
            """Dừng hẳn record (hàm tương thích ngược)."""
            self._stop_and_new_record()

        def _toggle_stream(self):
            """Bật/tắt/tạm dừng luồng thu âm."""
            if not self.is_streaming:
                self._start_stream()
            elif self.is_paused:
                self._resume_stream()
            else:
                self._pause_stream()

        def _toggle_mute(self):
            """Bật/tắt chế độ Mute mic."""
            self.is_muted = not self.is_muted
            self.coordinator.toggle_mute()
            self.settings_panel.set_muted_state(self.is_muted)
            self.header_bar.set_muted_state(self.is_muted)
            self.mini_window.set_muted_state(self.is_muted)

            if self.is_muted:
                self._sync_status("Đã tắt Mic (Muted)", "muted")
            else:
                if self.is_paused:
                    self._sync_status("Đang tạm dừng (Mic truyền trực tiếp)", "normal")
                elif self.is_streaming:
                    self._sync_status("Đang lắng nghe...", "streaming")
                elif getattr(self.coordinator, "is_passthrough", False):
                    self._sync_status("Sẵn sàng thu âm (Mic truyền trực tiếp)", "normal")
                else:
                    self._sync_status("Sẵn sàng thu âm", "normal")

        def _clear_transcripts(self):
            """Xóa trắng nội dung nhận dạng và dịch thuật khi người dùng chủ động yêu cầu."""
            self.transcript_panel.clear()
            self.summary_panel.clear()
            if hasattr(self.coordinator, "summary_manager"):
                self.coordinator.summary_manager.reset()
            self.mini_window.clear_translations()
            self.footer_bar.clear()
            self._clear_alert()
            self._notify("Đã xóa nội dung văn bản gốc, bản dịch và tóm tắt.")

        def _swap_languages(self):
            """Đảo chiều ngôn ngữ nguồn và đích."""
            self.settings_panel.swap_languages()

        def _on_languages_swapped(self, src: str, tgt: str):
            """Đồng bộ huy hiệu ngôn ngữ trên khung văn bản khi ngôn ngữ đảo chiều."""
            self.transcript_panel.set_source_badge(src)
            self.transcript_panel.set_target_badge(tgt)
            self.mini_window.set_target_badge(tgt)

        def _on_settings_changed(self, cfg: dict = None):
            """Đồng bộ thiết lập người dùng vào Pipeline Coordinator."""
            if cfg is None:
                cfg = self.settings_panel.get_current_settings()

            self.coordinator.update_config(
                src_lang=cfg.get("src_lang"),
                tgt_lang=cfg.get("tgt_lang"),
                voice=cfg.get("voice"),
                volume=cfg.get("volume"),
                input_dev=cfg.get("input_dev"),
                output_dev=cfg.get("output_dev"),
                asr_engine=cfg.get("asr_engine"),
                mt_engine=cfg.get("mt_engine"),
                tts_engine=cfg.get("tts_engine"),
                enable_voice_translation=cfg.get("enable_voice_translation")
            )
            if "src_lang" in cfg:
                self.transcript_panel.set_source_badge(cfg["src_lang"])
            if "tgt_lang" in cfg:
                self.transcript_panel.set_target_badge(cfg["tgt_lang"])
                self.mini_window.set_target_badge(cfg["tgt_lang"])

        def _refresh_devices(self, use_cache_first: bool = False):
            """Làm mới danh sách thiết bị âm thanh thật từ hệ thống PipeWire / ALSA (1 lệnh wpctl + cache)."""
            if use_cache_first:
                cached = get_cache_section("devices_snapshot")
                if isinstance(cached, dict) and cached.get("inputs") and cached.get("outputs"):
                    self.settings_panel.reload_devices(cached["inputs"], cached["outputs"])
                input_devices, output_devices = query_pipewire_all_devices(retries=1, delay=0.05)
            else:
                input_devices, output_devices = query_pipewire_all_devices(
                    retries=3, delay=0.1, force_refresh=True
                )

            if input_devices or output_devices:
                set_cache_section(
                    "devices_snapshot",
                    {"inputs": input_devices, "outputs": output_devices},
                )
            self.settings_panel.reload_devices(input_devices, output_devices)
            count_in = len(input_devices)
            count_out = len(output_devices)
            self._notify(f"Đã cập nhật: {count_in} microphone, {count_out} cổng phát PipeWire thật.")

        def _sync_voices(self):
            """Đồng bộ danh sách giọng đọc theo ngôn ngữ đích."""
            voice_map = getattr(self.coordinator.config.voices, "VOICE_MAP", {})
            self.settings_panel.set_voice_map(voice_map)

        def _play_current_tts(self):
            """Phát âm thanh của bản dịch hiện tại trên màn hình qua TTS."""
            text = self.transcript_panel.get_tts_text() if hasattr(self.transcript_panel, "get_tts_text") else ""
            if not text:
                text = self.transcript_panel.txt_tts.toPlainText().strip()
            if not text:
                self._notify("Chưa có bản dịch để phát âm thanh.")
                return
            self._notify("Đang phát âm thanh bản dịch...")
            self.coordinator.play_tts_text(text)

        def _play_test_voice(self):
            """Nghe thử giọng đọc được chọn."""
            cfg = self.settings_panel.get_current_settings()
            voice_id = cfg.get("voice")
            tgt_lang = cfg.get("tgt_lang")
            tts_engine = cfg.get("tts_engine", "auto")

            # Đồng bộ cấu hình mới nhất vào coordinator
            self._on_settings_changed(cfg)

            voice_label = self.settings_panel.cb_voice.currentText()
            self._notify(f"Đang phát âm thanh thử nghiệm: {voice_label} ({tgt_lang.upper()})...")
            self.coordinator.play_test_voice(voice_id=voice_id, lang=tgt_lang, engine=tts_engine)

        def _export_log(self):
            """Xuất lịch sử phiên dịch ra file text."""
            asr_text = self.transcript_panel.get_asr_text() if hasattr(self.transcript_panel, "get_asr_text") else self.transcript_panel.txt_asr.toPlainText().strip()
            tts_text = self.transcript_panel.get_tts_text() if hasattr(self.transcript_panel, "get_tts_text") else self.transcript_panel.txt_tts.toPlainText().strip()
            summary_text = self.summary_panel.get_summary_text() if hasattr(self, "summary_panel") else ""
            src_badge = self.transcript_panel.badge_src_lang.text()
            tgt_badge = self.transcript_panel.badge_tgt_lang.text()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            content = (
                f"=== NHẬT KÝ PHIÊN DỊCH AUDIO - SOICT / HUST ===\n"
                f"Thời gian xuất: {timestamp}\n"
                f"Ngôn ngữ: {src_badge} ➔ {tgt_badge}\n"
                f"--------------------------------------------------\n"
                f"[VĂN BẢN GỐC (ASR)]:\n{asr_text if asr_text else '(Trống)'}\n\n"
                f"[BẢN DỊCH PHÁT SANG MIC ẢO (TTS)]:\n{tts_text if tts_text else '(Trống)'}\n\n"
                f"[TÓM TẮT HỘI THOẠI (GEMINI)]:\n{summary_text if summary_text else '(Trống)'}\n"
                f"==================================================\n"
            )

            file_path, _ = QFileDialog.getSaveFileName(
                self, "Lưu nhật ký phiên dịch", "translation_log.txt", "Text Files (*.txt);;All Files (*)"
            )
            if file_path:
                try:
                    with open(file_path, "w", encoding="utf-8") as f:
                        f.write(content)
                    self._notify(f"Đã lưu bản ghi phiên dịch vào: {os.path.basename(file_path)}")
                except Exception as e:
                    QMessageBox.warning(self, "Lỗi lưu file", f"Không thể lưu file: {str(e)}")
            elif asr_text or tts_text:
                self._notify("Đã sao chép nhật ký phiên dịch.")

        def _open_cloud_config(self):
            """Mở hộp thoại cấu hình API Đám Mây (DeepL, Google Cloud, ElevenLabs)."""
            dlg = CloudConfigDialog(self.coordinator.config, self)
            if hasattr(dlg, "all_credentials_saved"):
                dlg.all_credentials_saved.connect(self._on_cloud_credentials_saved)
            dlg.exec()

        def _open_app_settings(self):
            """Mở hộp thoại cài đặt chung của ứng dụng (cảnh báo thoát & khử vọng AEC)."""
            dlg = AppSettingsDialog(self.coordinator.config, self.current_theme, self)
            if dlg.exec():
                aec_enabled = bool(getattr(self.coordinator.config, "enable_echo_cancellation", True))
                if hasattr(self.coordinator, "capture") and hasattr(self.coordinator.capture, "echo_canceller"):
                    self.coordinator.capture.echo_canceller.enabled = aec_enabled
                if aec_enabled and hasattr(self.coordinator, "virtual_audio") and hasattr(self.coordinator.virtual_audio, "ensure_pipewire_echo_cancel"):
                    self.coordinator.virtual_audio.ensure_pipewire_echo_cancel()
                summary_enabled = bool(getattr(self.coordinator.config, "enable_auto_summary", True))
                interval_sec = max(30, min(45, int(getattr(self.coordinator.config, "summary_interval_sec", 35))))
                if hasattr(self.coordinator, "summary_manager"):
                    self.coordinator.summary_manager.enabled = summary_enabled
                    self.coordinator.summary_manager.set_interval(interval_sec)
                self.summary_panel.set_auto_summary_enabled(summary_enabled)
                self.summary_timer.setInterval(interval_sec * 1000)
                if self.is_streaming and not self.is_paused:
                    if summary_enabled:
                        self.summary_timer.start()
                    else:
                        self.summary_timer.stop()
                if hasattr(self.coordinator, "asr_postprocessor") and self.coordinator.asr_postprocessor:
                    asr_cfg = getattr(self.coordinator.config, "asr", None)
                    self.coordinator.asr_postprocessor.configure(
                        mode=getattr(asr_cfg, "postprocess_mode", "auto"),
                        restore_punctuation=bool(getattr(asr_cfg, "restore_punctuation", True)),
                        restore_casing=bool(getattr(asr_cfg, "restore_casing", True)),
                    )
                self._notify("Đã lưu cài đặt ứng dụng.", "success")

        def _on_cloud_credentials_saved(self, creds: dict):
            """Cập nhật thông tin xác thực đám mây vào Coordinator."""
            eleven_key = creds.get("elevenlabs_key", "")
            self.coordinator.config.elevenlabs_key = eleven_key
            if hasattr(self.coordinator, "tts") and hasattr(self.coordinator.tts, "manager"):
                mgr = self.coordinator.tts.manager
                if hasattr(mgr, "elevenlabs_engine"):
                    mgr.elevenlabs_engine._explicit_key = eleven_key or None
            gemini_key = creds.get("gemini_api_key", "")
            self.coordinator.config.gemini_api_key = gemini_key
            if hasattr(self.coordinator, "summary_manager"):
                self.coordinator.summary_manager.set_api_key(gemini_key)
            self.coordinator.update_config(deepl_key=creds.get("deepl_key"))
            self._notify("Đã lưu cấu hình API Đám Mây vào OS Keyring.", "success")

        def _open_language_manager(self, highlight_langs=None):
            """Mở Modal quản lý cài đặt/gỡ bỏ gói ngôn ngữ, model AI và thư viện."""
            dlg = LanguageManagerDialog(
                config=self.coordinator.config,
                theme_name=self.current_theme,
                highlight_langs=highlight_langs,
                parent=self,
            )
            dlg.models_updated.connect(self._on_models_updated)
            dlg.exec()

        def _on_models_updated(self):
            """Nạp lại model sau khi cài/gỡ trong Modal và đồng bộ UI."""
            if hasattr(self.coordinator, "reload_installed_models"):
                self.coordinator.reload_installed_models()
            self.settings_panel.sync_asr_models()
            self.settings_panel.sync_mt_models()
            self.settings_panel.sync_tts_models()
            self.settings_panel.sync_voices()
            self._notify("Đã cập nhật danh sách mô hình & gói ngôn ngữ.", "success")

        def _start_download_model(self, src: str, tgt: str):
            """Chuyển nút tải ở SettingsPanel sang mở Modal Quản lý Ngôn ngữ cho cặp đang chọn."""
            self._open_language_manager(highlight_langs=(src, tgt))

        def _on_model_download_finished(self, success: bool, message: str):
            """Xử lý sau khi luồng tải mô hình kết thúc."""
            self.settings_panel.set_downloading_state(False, message)
            if success:
                self._notify(message, "success")
            else:
                self._notify(message, "warning")

        def _show_help_dialog(self):
            """Hiển thị hướng dẫn sử dụng."""
            show_guide_dialog(self)

        def _notify(self, message: str, level: str = "success"):
            """Hiển thị thông báo góc trên bên phải."""
            if level == "error":
                InfoBar.error(
                    title="Lỗi",
                    content=message,
                    orient=Qt_Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP_RIGHT,
                    duration=3000,
                    parent=self
                )
            elif level == "warning":
                InfoBar.warning(
                    title="Cảnh báo",
                    content=message,
                    orient=Qt_Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP_RIGHT,
                    duration=3000,
                    parent=self
                )
            else:
                InfoBar.success(
                    title="Thông báo",
                    content=message,
                    orient=Qt_Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP_RIGHT,
                    duration=2500,
                    parent=self
                )

        # =====================================================================
        # QUẢN LÝ GIAO DIỆN & THEME
        # =====================================================================
        def _toggle_theme(self):
            new_theme = "light" if self.current_theme == "dark" else "dark"
            self.set_theme(new_theme)

        def set_theme(self, theme_name: str):
            """Chuyển đổi giao diện sang Sáng hoặc Tối đồng bộ toàn bộ components."""
            self.current_theme = theme_name.lower()
            is_dark = (self.current_theme == "dark")

            setTheme(Theme.DARK if is_dark else Theme.LIGHT)
            setThemeColor("#22d3ee" if is_dark else "#0369a1")
            apply_app_palette(QApplication.instance(), self.current_theme)

            self._apply_theme_styles()
            apply_fluent_theme_overrides(
                self,
                self.current_theme,
                skip_widgets=(self.header_bar.lbl_status_text, self.settings_panel.lbl_dl_status),
            )
            if hasattr(self, "titleBar") and hasattr(self.titleBar, "titleLabel"):
                pal = get_theme_palette(self.current_theme)
                self.titleBar.titleLabel.setStyleSheet(f"color: {pal['text_primary']};")

            self.settings_panel.set_theme(self.current_theme)
            self.header_bar.set_theme(self.current_theme)
            self.transcript_panel.set_theme(self.current_theme)
            self.summary_panel.set_theme(self.current_theme)
            self.footer_bar.set_theme(self.current_theme)
            self.mini_window.set_theme(self.current_theme)

        def toggle_theme(self):
            self._toggle_theme()

        def _apply_theme_styles(self):
            pal_dark = get_theme_palette("dark")
            pal_light = get_theme_palette("light")
            pal = get_theme_palette(self.current_theme)
            if hasattr(self, "setCustomBackgroundColor"):
                self.setCustomBackgroundColor(light=pal_light["window_bg"], dark=pal_dark["window_bg"])
            sb_qss = get_scrollbar_qss(self.current_theme)
            self.setStyleSheet(f"""
                QWidget {{
                    font-family: "{self.font_family}", "Roboto", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
                }}
                FluentLabelBase {{
                    color: {pal['text_primary']};
                }}
                {sb_qss}
            """)

        # =====================================================================
        # COORDINATOR EVENT LISTENERS (Nhận dữ liệu từ luồng nền)
        # =====================================================================
        def _on_coord_volume(self, vol: int, rms: float):
            pass

        def _on_coord_vad(self, vad_state: str):
            pass

        def _on_coord_transcript(self, src: str, tgt: str, metrics: dict):
            # Cập nhật 2 hộp hội thoại song song kèm thời điểm hoàn thành và thời gian xử lý
            self.transcript_panel.append_transcript(src, tgt, metrics=metrics)
            self.mini_window.append_translation(tgt, metrics=metrics)
            self.footer_bar.update_metrics(metrics)

            # Kiểm tra lỗi hoặc xử lý chậm để hiển thị ngay cạnh trạng thái
            err_parts = []
            if metrics.get("asr_error"):
                err_parts.append(f"ASR lỗi: {metrics['asr_error']}")
            if metrics.get("mt_error"):
                err_parts.append(f"Dịch lỗi: {metrics['mt_error']}")
            if metrics.get("tts_error"):
                err_parts.append(f"TTS lỗi: {metrics['tts_error']}")

            if err_parts:
                self._sync_alert(" | ".join(err_parts), "error")
                return

            slow_msg = metrics.get("slow_warning")
            if not slow_msg:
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
                    slow_msg = f"Xử lý chậm ({', '.join(slow_parts)})"
                elif e2e_d >= 3.0:
                    slow_msg = f"Xử lý chậm ({e2e_d:.2f}s)"

            if slow_msg:
                self._sync_alert(slow_msg, "warning")
            else:
                self._clear_alert()

        def _on_coord_partial_transcript(self, stage: str, text: str):
            """Cập nhật câu đang nhận diện/dịch trực tiếp sang cửa sổ thu gọn."""
            self.mini_window.set_pending_translation(stage, text)

        def _on_coord_status(self, text: str, state_type: str):
            self._sync_status(text, state_type)

        def _on_coord_error(self, err_msg: str):
            self._sync_alert(err_msg, "error")

        def _on_auto_summary_toggled(self, enabled: bool):
            """Bật/tắt chế độ tự động tóm tắt hội thoại trực tiếp trên giao diện."""
            self.coordinator.config.enable_auto_summary = bool(enabled)
            if hasattr(self.coordinator, "summary_manager"):
                self.coordinator.summary_manager.enabled = bool(enabled)
            self.coordinator.config.save_user_settings()
            if self.is_streaming and not self.is_paused:
                if enabled:
                    self.summary_timer.start()
                else:
                    self.summary_timer.stop()

        def _on_summary_timer_tick(self):
            """Chạy mỗi 30-45s để tóm tắt nếu có câu thoại mới, tự ngắt khi im lặng."""
            if not self.is_streaming or self.is_paused:
                return
            if hasattr(self.coordinator, "summary_manager"):
                self.coordinator.summary_manager.tick(force=False, async_mode=True)

        def _summarize_now(self):
            """Kích hoạt tóm tắt thủ công ngay lập tức cho các câu thoại chờ."""
            if hasattr(self.coordinator, "summary_manager"):
                triggered = self.coordinator.summary_manager.tick(force=True, async_mode=True)
                if not triggered and not self.coordinator.summary_manager.has_pending_utterances():
                    self._notify("Chưa có câu thoại mới để tóm tắt.", "warning")

        def _on_coord_summary(self, summary_text: str, meta: dict):
            self.summary_panel.set_summary(summary_text, meta)

        def _on_coord_summary_status(self, status_text: str, state_type: str):
            self.summary_panel.set_status(status_text, state_type)

        # =====================================================================
        # CHẾ ĐỘ CỬA SỔ THU GỌN NỔI (FLOATING MINI WINDOW) KHI THU NHỎ
        # =====================================================================
        def enter_mini_mode(self):
            """Thu nhỏ cửa sổ chính vào nền và mở cửa sổ nổi nhỏ trên màn hình."""
            if self._closing_app or self._force_exit:
                return
            self._is_mini_mode = True
            self.mini_window.set_theme(self.current_theme)
            self.mini_window.set_target_badge(self.coordinator.config.tgt_lang)
            self.mini_window.set_recorder_state(self.header_bar.recorder_state)
            self.mini_window.set_muted_state(self.is_muted)
            if not self.mini_window._recent_completed and getattr(self.transcript_panel, "_tgt_lines", None):
                self.mini_window.sync_translations(self.transcript_panel._tgt_lines)
            self.hide()
            self.mini_window.show_floating()

        def restore_from_mini_mode(self):
            """Đóng cửa sổ nổi nhỏ và mở rộng lại cửa sổ chính đầy đủ."""
            self._is_mini_mode = False
            self.mini_window.hide()
            minimized_flag = getattr(Qt.WindowState, "WindowMinimized", getattr(Qt, "WindowMinimized", None))
            if minimized_flag is not None:
                self.setWindowState(self.windowState() & ~minimized_flag)
            self.showNormal()
            self.raise_()
            self.activateWindow()

        def _on_mini_quit_requested(self):
            """Xử lý khi bấm nút thoát trên cửa sổ mini (tôn trọng cấu hình confirm_before_exit)."""
            if not getattr(self.coordinator.config, "confirm_before_exit", True):
                self.exit_app()
                return

            dlg = ExitConfirmDialog(self.current_theme, self.mini_window)
            if dlg.exec():
                if dlg.dont_ask_again:
                    self.coordinator.config.confirm_before_exit = False
                    self.coordinator.config.save_user_settings()
                self.exit_app()

        def changeEvent(self, event):
            """Chỉ khi bấm Thu nhỏ (Minimize) mới chuyển sang cửa sổ mini nổi."""
            win_state_evt = getattr(QEvent.Type, "WindowStateChange", getattr(QEvent, "WindowStateChange", None))
            if win_state_evt is not None and event.type() == win_state_evt:
                if self.isMinimized() and not self._closing_app and not self._force_exit and not self._is_mini_mode:
                    QTimer.singleShot(0, self.enter_mini_mode)
            super().changeEvent(event)

        def _init_system_tray(self, icon: Optional[QIcon]):
            """Khởi tạo khay hệ thống (System Tray) để app tiếp tục chạy ngầm trong nền."""
            if not QSystemTrayIcon.isSystemTrayAvailable():
                self.tray_icon = None
                return

            self.tray_icon = QSystemTrayIcon(self)
            if icon:
                self.tray_icon.setIcon(icon)
            self.tray_icon.setToolTip("AI Audio Translator - Đang chạy nền")

            tray_menu = QMenu()
            action_show = tray_menu.addAction("Mở giao diện")
            action_show.triggered.connect(self._show_from_tray)

            action_toggle = tray_menu.addAction("Bật / Dừng thu âm")
            action_toggle.triggered.connect(self._toggle_stream)

            tray_menu.addSeparator()
            action_exit = tray_menu.addAction("Thoát ứng dụng hoàn toàn")
            action_exit.triggered.connect(self.exit_app)

            self.tray_icon.setContextMenu(tray_menu)
            self.tray_icon.activated.connect(self._on_tray_activated)
            self.tray_icon.show()

        def _on_tray_activated(self, reason):
            if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
                self._show_from_tray()

        def _show_from_tray(self):
            if self._is_mini_mode:
                self.restore_from_mini_mode()
                return
            self.showNormal()
            self.activateWindow()

        def exit_app(self):
            """Thoát hoàn toàn ứng dụng và dừng mọi pipeline."""
            self._force_exit = True
            self._closing_app = True
            self._is_mini_mode = False
            if hasattr(self, "mini_window") and self.mini_window:
                self.mini_window.hide()
                self.mini_window.close()
            if self.is_streaming:
                self.coordinator.stop_pipeline(resume_passthrough=False)
            self.coordinator.close()
            if hasattr(self, "tray_icon") and self.tray_icon:
                self.tray_icon.hide()
            self.close()
            QApplication.quit()

        def closeEvent(self, event):
            """
            Khi bấm nút đóng [X] trên cửa sổ chính:
            - Dừng toàn bộ pipeline thu âm & nhận diện và giải phóng micro ảo
            - Đóng cửa sổ mini (nếu có) và ẩn tray icon
            - Chấp nhận sự kiện đóng cửa sổ để Qt thoát sạch sẽ (code 0).
            """
            self._closing_app = True
            self._is_mini_mode = False
            if hasattr(self, "mini_window") and self.mini_window:
                self.mini_window.hide()
                self.mini_window.close()
            if self.is_streaming:
                self.coordinator.stop_pipeline(resume_passthrough=False)
            self.coordinator.close()
            if hasattr(self, "tray_icon") and self.tray_icon:
                self.tray_icon.hide()
            event.accept()

        # =====================================================================
        # PROXY PROPERTIES (Đảm bảo tương thích ngược 100% với mã gọi trực tiếp)
        # =====================================================================
        @property
        def left_card(self): return self.settings_panel
        @property
        def cb_mic(self): return self.settings_panel.cb_mic
        @property
        def cb_sink(self): return self.settings_panel.cb_sink
        @property
        def cb_src(self): return self.settings_panel.cb_src
        @property
        def cb_tgt(self): return self.settings_panel.cb_tgt
        @property
        def btn_swap(self): return self.settings_panel.btn_swap
        @property
        def cb_voice(self): return self.settings_panel.cb_voice
        @property
        def slider_vol(self): return self.settings_panel.slider_vol
        @property
        def lbl_vol_val(self): return self.settings_panel.lbl_vol_val
        @property
        def btn_start(self): return self.header_bar.btn_start
        @property
        def btn_stop(self): return self.header_bar.btn_stop
        @property
        def btn_toggle(self): return self.header_bar.btn_start
        @property
        def btn_mute(self): return self.header_bar.btn_mute
        @property
        def btn_save(self): return self.header_bar.btn_save
        @property
        def btn_clear(self): return self.header_bar.btn_clear
        @property
        def btn_theme(self): return getattr(self.settings_panel, "btn_theme", None)
        @property
        def menu_bar(self): return None

        @property
        def lbl_status_dot(self): return self.header_bar.lbl_status_dot
        @property
        def lbl_status_text(self): return self.header_bar.lbl_status_text
        @property
        def lbl_p95_top(self): return self.header_bar.lbl_p95_top
        @property
        def badge_pipewire(self): return self.header_bar.badge_pipewire

        @property
        def osc_card(self): return None
        @property
        def badge_vad(self): return None
        @property
        def oscilloscope(self): return None
        @property
        def lbl_rms(self): return None

        @property
        def asr_card(self): return self.transcript_panel.asr_card
        @property
        def badge_src_lang(self): return self.transcript_panel.badge_src_lang
        @property
        def btn_copy_asr(self): return self.transcript_panel.btn_copy_asr
        @property
        def txt_asr(self): return self.transcript_panel.scroll_asr

        @property
        def tts_card(self): return self.transcript_panel.tts_card
        @property
        def badge_tgt_lang(self): return self.transcript_panel.badge_tgt_lang
        @property
        def btn_copy_tts(self): return self.transcript_panel.btn_copy_tts
        @property
        def txt_tts(self): return self.transcript_panel.scroll_tts

    MainWindow = QtAudioTranslatorApp
else:
    class QtAudioTranslatorApp:
        def __init__(self, *args, **kwargs):
            pass
    MainWindow = QtAudioTranslatorApp

if __name__ == "__main__":
    from main import main
    main()
