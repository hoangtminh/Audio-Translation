import sys
import os
import subprocess
from datetime import datetime
from typing import Optional, List, Dict

# Đảm bảo thư mục gốc dự án luôn nằm trong sys.path khi chạy trực tiếp file
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QFileDialog, QMessageBox, QSystemTrayIcon, QMenu
    )
    from PyQt6.QtCore import Qt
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
        from PySide6.QtCore import Qt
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

from src.m1_ui.controller import PipelineCoordinator, ModelDownloadWorker
from src.m2_capture.audio_capture import AudioCapture
from src.m8_virtual_mic.virtual_audio import VirtualAudioEndpoint

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette, init_app_fonts
from src.m1_ui.signals import PipelineSignals
from src.m1_ui.dialogs import (
    show_guide_dialog,
    show_about_dialog,
    show_architecture_dialog,
    AzureConfigDialog
)
from src.m1_ui.components import (
    AppMenuBar,
    HeaderBar,
    WaveformCard,
    TranscriptPanel,
    SettingsPanel,
    TelemetryFooter,
    OscilloscopeWidget
)

Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))


def detect_audio_devices(retries: int = 3):
    """
    Dò tìm thiết bị microphone (M2) và output/mic ảo PipeWire (M8) thật trên hệ thống.
    Thực hiện retry nhiều lần, không sử dụng danh sách giả lập hay mock data.
    """
    inputs = AudioCapture.list_input_devices(retries=retries)
    outputs = VirtualAudioEndpoint.list_output_devices(retries=retries)
    return inputs, outputs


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

            self.setWindowTitle("AI Audio Translator - SOICT / HUST")
            self.resize(890, 560)
            self.setMinimumSize(820, 500)

            # Cài đặt logo icon cho cửa sổ ứng dụng và TitleBar
            from src.core.paths import get_asset_path
            logo_path = get_asset_path("icons/app_logo.png")
            if os.path.exists(logo_path):
                app_icon = QIcon(logo_path)
                self.setWindowIcon(app_icon)
                if hasattr(self, "titleBar") and hasattr(self.titleBar, "setIcon"):
                    self.titleBar.setIcon(app_icon)

            # Ẩn nút Return (nút mũi tên quay lại) trên navigation
            if hasattr(self, "navigationInterface") and self.navigationInterface:
                self.navigationInterface.setReturnButtonVisible(False)

            # Khởi tạo và nạp font Roboto với cỡ chữ 9pt gọn gàng
            self.font_family = init_app_fonts()
            self.setFont(QFont(self.font_family, 9))

            # Khởi tạo signals luồng
            self.signals = PipelineSignals()
            self.signals.volume_signal.connect(self._on_coord_volume)
            self.signals.vad_signal.connect(self._on_coord_vad)
            self.signals.transcript_signal.connect(self._on_coord_transcript)
            self.signals.status_signal.connect(self._on_coord_status)

            self._init_components()
            self._bind_signals()
            self._bind_coordinator()
            self.set_theme("dark")

            # Hỗ trợ chạy nền (System Tray): Giữ app luôn chạy ngầm
            self._force_exit = False
            self._init_system_tray(app_icon if os.path.exists(logo_path) else None)

            # Nạp thiết bị và giọng đọc ban đầu
            self._refresh_devices()
            self._sync_voices()

        def _init_components(self):
            """Khởi tạo và lắp ráp các components vào Fluent Window sử dụng Sidebar bên trái."""
            self.home_interface = QWidget(self)
            self.home_interface.setObjectName("translatorInterface")

            main_vbox = QVBoxLayout(self.home_interface)
            main_vbox.setContentsMargins(10, 8, 10, 8)
            main_vbox.setSpacing(0)

            # Layout 2 cột chính
            content_layout = QHBoxLayout()
            content_layout.setContentsMargins(0, 0, 0, 0)
            content_layout.setSpacing(10)

            # =================================================================
            # CỘT TRÁI: SettingsPanel (275px)
            # =================================================================
            initial_vol = getattr(self.coordinator.config, "volume", 80)
            self.settings_panel = SettingsPanel(initial_volume=initial_vol, parent=self.home_interface)
            initial_asr = getattr(self.coordinator.config.asr, "engine", "auto")
            self.settings_panel.set_asr_engine(initial_asr)
            initial_mt = getattr(getattr(self.coordinator.config, "mt", None), "engine", "auto")
            self.settings_panel.set_mt_engine(initial_mt)
            content_layout.addWidget(self.settings_panel)

            # =================================================================
            # CỘT PHẢI: HeaderBar, WaveformCard, TranscriptPanel, TelemetryFooter
            # =================================================================
            right_container = QWidget(self.home_interface)
            right_layout = QVBoxLayout(right_container)
            right_layout.setContentsMargins(0, 0, 0, 0)
            right_layout.setSpacing(7)

            # Header trạng thái
            self.header_bar = HeaderBar(parent=right_container)
            right_layout.addWidget(self.header_bar)

            # Khung sóng âm Oscilloscope
            self.waveform_card = WaveformCard(parent=right_container)
            right_layout.addWidget(self.waveform_card)

            # Khung văn bản ASR & TTS
            self.transcript_panel = TranscriptPanel(parent=right_container)
            right_layout.addWidget(self.transcript_panel, stretch=1)

            # Footer Telemetry
            self.footer_bar = TelemetryFooter(parent=right_container)
            self.lbl_footer_metrics = self.footer_bar
            right_layout.addWidget(self.footer_bar)

            content_layout.addWidget(right_container, stretch=1)
            main_vbox.addLayout(content_layout, stretch=1)

            # 1. Trang làm việc chính trên Sidebar (Giao diện Phiên dịch)
            self.addSubInterface(self.home_interface, FIF.CHAT, "Phiên dịch")

            # 2. Chuyển các chức năng từ Menu Bar sang Sidebar bên trái
            if hasattr(self, "navigationInterface") and self.navigationInterface:
                self.navigationInterface.addItem(
                    routeKey="nav_reload",
                    icon=FIF.SYNC,
                    text="Làm mới thiết bị PipeWire",
                    onClick=self._refresh_devices,
                    selectable=False,
                    position=NavigationItemPosition.TOP
                )
                self.navigationInterface.addItem(
                    routeKey="nav_arch",
                    icon=FIF.TILES,
                    text="Kiến trúc M1-M8",
                    onClick=lambda: show_architecture_dialog(self),
                    selectable=False,
                    position=NavigationItemPosition.TOP
                )
                self.navigationInterface.addItem(
                    routeKey="nav_azure",
                    icon=FIF.SETTING,
                    text="Cấu hình Azure (F0)",
                    onClick=self._open_azure_config,
                    selectable=False,
                    position=NavigationItemPosition.TOP
                )

                # Chân trang Sidebar: Đổi giao diện (Sáng/Tối), Hướng dẫn, Giới thiệu & Thoát
                self.navigationInterface.addItem(
                    routeKey="nav_theme",
                    icon=FIF.BRUSH,
                    text="Đổi giao diện (Sáng/Tối)",
                    onClick=self._toggle_theme,
                    selectable=False,
                    position=NavigationItemPosition.BOTTOM
                )
                self.navigationInterface.addItem(
                    routeKey="nav_guide",
                    icon=FIF.HELP,
                    text="Hướng dẫn sử dụng",
                    onClick=self._show_help_dialog,
                    selectable=False,
                    position=NavigationItemPosition.BOTTOM
                )
                self.navigationInterface.addItem(
                    routeKey="nav_about",
                    icon=FIF.INFO,
                    text="Giới thiệu đề tài",
                    onClick=lambda: show_about_dialog(self),
                    position=NavigationItemPosition.BOTTOM
                )
                self.navigationInterface.addItem(
                    routeKey="nav_exit",
                    icon=FIF.POWER_BUTTON,
                    text="Thoát ứng dụng (Ctrl+Q)",
                    onClick=self.exit_app,
                    selectable=False,
                    position=NavigationItemPosition.BOTTOM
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
            self.settings_panel.azure_config_requested.connect(self._open_azure_config)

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
            self.coordinator.on_status = lambda txt, cls: self.signals.status_signal.emit(txt, cls)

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

                # 2. Khởi động pipeline âm thanh (M2 -> M8 realtime passthrough, VAD M3, Whisper M4)
                self.coordinator.start_pipeline()

                self.is_streaming = True
                self.is_paused = False
                self.settings_panel.set_recorder_state("recording")

                self.header_bar.set_status("Đang thu & phát trực tiếp tới Mic ảo (Bản ghi mới)", "streaming")
                self.waveform_card.set_active(True)
                self.waveform_card.update_vad("MUTED" if self.is_muted else "SPEECH")
                self.header_bar.reset_latency()
                self._notify("Đã bắt đầu bản ghi mới: Âm thanh chuyển trực tiếp ra Mic ảo (M2 ➔ M8) & Nhận diện tiếng Việt (M4).")
            except Exception as e:
                self.is_streaming = False
                self.is_paused = False
                self.settings_panel.set_recorder_state("idle")
                self.header_bar.set_status("Lỗi khởi động thu âm", "muted")
                self.waveform_card.set_active(False)
                QMessageBox.critical(self, "Lỗi khởi động", f"Không thể bắt đầu thu âm:\n{str(e)}")

        def _pause_stream(self):
            """Tạm dừng thu âm tạm thời (Pause)."""
            if not self.is_streaming or self.is_paused:
                return

            self.coordinator.pause_pipeline()
            self.is_paused = True
            self.settings_panel.set_recorder_state("paused")

            self.header_bar.set_status("Đang tạm dừng thu âm (Tạm dừng)", "muted")
            self.waveform_card.set_active(False)
            self.waveform_card.update_vad("PAUSED")
            self._notify("Đã tạm dừng thu âm tạm thời.")

        def _resume_stream(self):
            """Tiếp tục thu âm bản ghi hiện tại sau khi tạm dừng (Resume)."""
            if not self.is_streaming or not self.is_paused:
                return

            self.coordinator.resume_pipeline()
            self.is_paused = False
            self.settings_panel.set_recorder_state("recording")

            self.header_bar.set_status("Đang thu & phát trực tiếp tới Mic ảo", "streaming")
            self.waveform_card.set_active(True)
            self.waveform_card.update_vad("MUTED" if self.is_muted else "SPEECH")
            self._notify("Đã tiếp tục thu âm.")

        def _stop_and_new_record(self):
            """Dừng hẳn record hiện tại lại và làm 1 record mới (Stop & New Record)."""
            if not self.is_streaming and not self.is_paused:
                return

            self.is_streaming = False
            self.is_paused = False
            self.settings_panel.set_recorder_state("idle")

            try:
                self.coordinator.stop_pipeline()
            except Exception:
                pass

            # Dừng ghi nhưng giữ nguyên văn bản đã nhận diện (chỉ xóa khi người dùng bấm Xóa)
            self.footer_bar.clear()
            self.waveform_card.set_active(False)
            self.waveform_card.update_vad("STANDBY")
            self.header_bar.reset_latency()
            self.header_bar.set_status("Đã dừng thu âm", "normal")
            self._notify("Đã dừng bản ghi. Văn bản nhận diện được giữ nguyên cho tới khi bạn bấm Xóa.")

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

            if self.is_muted:
                self.header_bar.set_status("Đã tắt Mic (Muted)", "muted")
                self.waveform_card.update_vad("MUTED")
                self.waveform_card.set_active(False)
            else:
                current_status = "Đang thu & phát tới Mic ảo" if self.is_streaming else "Sẵn sàng thu"
                status_type = "streaming" if self.is_streaming else "normal"
                self.header_bar.set_status(current_status, status_type)
                self.waveform_card.update_vad("SPEECH" if self.is_streaming else "STANDBY")
                self.waveform_card.set_active(self.is_streaming)

        def _clear_transcripts(self):
            """Xóa trắng nội dung nhận dạng và dịch thuật khi người dùng chủ động yêu cầu."""
            self.transcript_panel.clear()
            self.footer_bar.clear()
            self.header_bar.reset_latency()
            self._notify("Đã xóa nội dung văn bản gốc và bản dịch.")

        def _swap_languages(self):
            """Đảo chiều ngôn ngữ nguồn và đích."""
            self.settings_panel.swap_languages()

        def _on_languages_swapped(self, src: str, tgt: str):
            """Đồng bộ huy hiệu ngôn ngữ trên khung văn bản khi ngôn ngữ đảo chiều."""
            self.transcript_panel.set_source_badge(src)
            self.transcript_panel.set_target_badge(tgt)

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
                mt_engine=cfg.get("mt_engine")
            )
            if "src_lang" in cfg:
                self.transcript_panel.set_source_badge(cfg["src_lang"])
            if "tgt_lang" in cfg:
                self.transcript_panel.set_target_badge(cfg["tgt_lang"])

        def _refresh_devices(self):
            """Làm mới danh sách thiết bị âm thanh thật từ hệ thống PipeWire / ALSA."""
            input_devices = AudioCapture.list_input_devices(retries=3, delay=0.1)
            output_devices = VirtualAudioEndpoint.list_output_devices(retries=3, delay=0.1)

            self.settings_panel.reload_devices(input_devices, output_devices)
            count_in = len(input_devices)
            count_out = len(output_devices)
            self._notify(f"Đã cập nhật: {count_in} microphone, {count_out} cổng phát PipeWire thật.")

        def _sync_voices(self):
            """Đồng bộ danh sách giọng đọc theo ngôn ngữ đích."""
            voice_map = getattr(self.coordinator.config.voices, "VOICE_MAP", {})
            self.settings_panel.set_voice_map(voice_map)

        def _export_log(self):
            """Xuất lịch sử phiên dịch ra file text."""
            asr_text = self.transcript_panel.get_asr_text() if hasattr(self.transcript_panel, "get_asr_text") else self.transcript_panel.txt_asr.toPlainText().strip()
            tts_text = self.transcript_panel.get_tts_text() if hasattr(self.transcript_panel, "get_tts_text") else self.transcript_panel.txt_tts.toPlainText().strip()
            src_badge = self.transcript_panel.badge_src_lang.text()
            tgt_badge = self.transcript_panel.badge_tgt_lang.text()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            content = (
                f"=== NHẬT KÝ PHIÊN DỊCH AUDIO - SOICT / HUST ===\n"
                f"Thời gian xuất: {timestamp}\n"
                f"Ngôn ngữ: {src_badge} ➔ {tgt_badge}\n"
                f"--------------------------------------------------\n"
                f"[VĂN BẢN GỐC (ASR)]:\n{asr_text if asr_text else '(Trống)'}\n\n"
                f"[BẢN DỊCH PHÁT SANG MIC ẢO (TTS)]:\n{tts_text if tts_text else '(Trống)'}\n"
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

        def _open_azure_config(self):
            """Mở hộp thoại cấu hình Dịch Thuật Đám Mây (Azure, DeepL, LibreTranslate)."""
            dlg = AzureConfigDialog(self.coordinator.config, self)
            dlg.credentials_saved.connect(self._on_azure_credentials_saved)
            if hasattr(dlg, "all_credentials_saved"):
                dlg.all_credentials_saved.connect(self._on_cloud_credentials_saved)
            dlg.exec()

        def _on_azure_credentials_saved(self, key: str, region: str):
            """Cập nhật thông tin xác thực Azure vào Coordinator."""
            self.coordinator.update_config(azure_key=key, azure_region=region)
            self._notify("Đã lưu cấu hình Microsoft Azure Translator (F0).", "success")

        def _on_cloud_credentials_saved(self, creds: dict):
            """Cập nhật toàn bộ thông tin xác thực đám mây vào Coordinator."""
            self.coordinator.update_config(
                azure_key=creds.get("azure_key"),
                azure_region=creds.get("azure_region"),
                deepl_key=creds.get("deepl_key"),
                libre_url=creds.get("libre_url"),
                libre_key=creds.get("libre_key")
            )
            self._notify("Đã đồng bộ cấu hình dịch thuật Cloud (Azure, DeepL, LibreTranslate).", "success")

        def _start_download_model(self, src: str, tgt: str):
            """Bắt đầu tải mô hình ngoại tuyến cho cặp ngôn ngữ trong luồng ngầm QThread."""
            self.settings_panel.set_downloading_state(True, f"Đang kiểm tra gói tải {src} ➔ {tgt}...")
            self.dl_worker = ModelDownloadWorker(self.coordinator.translator, src, tgt)
            self.dl_worker.progress_status.connect(self.settings_panel.set_download_status)
            self.dl_worker.finished.connect(self._on_model_download_finished)
            self.dl_worker.start()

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
            setThemeColor("#22d3ee" if is_dark else "#0284c7")

            self._apply_theme_styles()

            if hasattr(self, "menu_bar") and self.menu_bar:
                self.menu_bar.set_theme(self.current_theme)
            self.settings_panel.set_theme(self.current_theme)
            self.header_bar.set_theme(self.current_theme)
            self.waveform_card.set_theme(self.current_theme)
            self.transcript_panel.set_theme(self.current_theme)
            self.footer_bar.set_theme(self.current_theme)

        def toggle_theme(self):
            self._toggle_theme()

        def _apply_theme_styles(self):
            pal_dark = get_theme_palette("dark")
            pal_light = get_theme_palette("light")
            if hasattr(self, "setCustomBackgroundColor"):
                self.setCustomBackgroundColor(light=pal_light["window_bg"], dark=pal_dark["window_bg"])
            self.setStyleSheet(f"""
                QWidget {{
                    font-family: "{self.font_family}", "Roboto", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
                }}
            """)

        # =====================================================================
        # COORDINATOR EVENT LISTENERS (Nhận dữ liệu từ luồng nền)
        # =====================================================================
        def _on_coord_volume(self, vol: int, rms: float):
            is_speaking = getattr(getattr(self.coordinator, "vad", None), "is_speaking", False)
            self.waveform_card.update_volume(
                volume=vol,
                rms=rms,
                is_muted=self.is_muted,
                is_speaking=is_speaking,
                is_running=self.is_streaming
            )

        def _on_coord_vad(self, vad_state: str):
            effective_state = "MUTED" if self.is_muted else vad_state
            self.waveform_card.update_vad(effective_state)
            if effective_state == "SPEECH DETECTED":
                # Khi phát hiện câu nói mới, đặt trạng thái đo latency
                self.header_bar.set_latency_p90("...")

        def _on_coord_transcript(self, src: str, tgt: str, metrics: dict):
            # Cập nhật liên tục văn bản và tự động xuống dòng giữa các đoạn ngắt quãng
            self.transcript_panel.append_transcript(src, tgt)
            self.footer_bar.update_metrics(metrics)

            p90 = metrics.get('p90_latency', metrics.get('p95_latency', '--'))
            self.header_bar.set_latency_p90(p90)

        def _on_coord_status(self, text: str, state_type: str):
            self.header_bar.set_status(text, state_type)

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
            self.showNormal()
            self.activateWindow()

        def exit_app(self):
            """Thoát hoàn toàn ứng dụng và dừng mọi pipeline."""
            self._force_exit = True
            if self.is_streaming:
                self.coordinator.stop_pipeline()
            self.coordinator.close()
            if hasattr(self, "tray_icon") and self.tray_icon:
                self.tray_icon.hide()
            self.close()
            QApplication.quit()

        def closeEvent(self, event):
            """
            Khi bấm nút đóng [X]:
            - Dừng toàn bộ pipeline thu âm & nhận diện và giải phóng micro ảo
            - Ẩn tray icon nếu có
            - Chấp nhận sự kiện đóng cửa sổ để Qt thoát sạch sẽ (code 0).
            """
            if self.is_streaming:
                self.coordinator.stop_pipeline()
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
        def btn_start(self): return self.settings_panel.btn_start
        @property
        def btn_stop(self): return getattr(self.settings_panel, "btn_stop", None)
        @property
        def btn_toggle(self): return self.settings_panel.btn_start
        @property
        def btn_mute(self): return self.settings_panel.btn_mute
        @property
        def btn_save(self): return getattr(self.settings_panel, "btn_save", None)
        @property
        def btn_clear(self): return getattr(self.settings_panel, "btn_clear", None)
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
        def osc_card(self): return self.waveform_card
        @property
        def badge_vad(self): return self.waveform_card.badge_vad
        @property
        def oscilloscope(self): return self.waveform_card.oscilloscope
        @property
        def lbl_rms(self): return self.waveform_card.lbl_rms

        @property
        def asr_card(self): return self.transcript_panel.asr_card
        @property
        def badge_src_lang(self): return self.transcript_panel.badge_src_lang
        @property
        def btn_copy_asr(self): return self.transcript_panel.btn_copy_asr
        @property
        def txt_asr(self): return self.transcript_panel.txt_asr

        @property
        def tts_card(self): return self.transcript_panel.tts_card
        @property
        def badge_tgt_lang(self): return self.transcript_panel.badge_tgt_lang
        @property
        def btn_copy_tts(self): return self.transcript_panel.btn_copy_tts
        @property
        def txt_tts(self): return self.transcript_panel.txt_tts

    MainWindow = QtAudioTranslatorApp
else:
    class QtAudioTranslatorApp:
        def __init__(self, *args, **kwargs):
            pass
    MainWindow = QtAudioTranslatorApp

if __name__ == "__main__":
    from main import main
    main()
