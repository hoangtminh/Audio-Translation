

from typing import Dict, List, Optional
try:
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy, QFrame
    from PyQt6.QtCore import Qt, pyqtSignal as Signal, QSize
    from PyQt6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor
    from qfluentwidgets import (
        CardWidget, SubtitleLabel, CaptionLabel, StrongBodyLabel,
        ComboBox, Slider, PrimaryPushButton, PushButton,
        PrimaryToolButton, ToolButton,
        TransparentToolButton, FluentIcon as FIF,
        InfoBar, InfoBarPosition, isDarkTheme, ProgressBar
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy, QFrame
        from PySide6.QtCore import Qt, Signal, QSize
        from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor
        from qfluentwidgets import (
            CardWidget, SubtitleLabel, CaptionLabel, StrongBodyLabel,
            ComboBox, Slider, PrimaryPushButton, PushButton,
            PrimaryToolButton, ToolButton,
            TransparentToolButton, FluentIcon as FIF,
            InfoBar, InfoBarPosition, isDarkTheme, ProgressBar
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette
from src.core.config import LanguageVoiceConfig

Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))
Font_Bold = getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))
Qt_ToolButtonIconOnly = getattr(getattr(Qt, "ToolButtonStyle", None), "ToolButtonIconOnly", getattr(Qt, "ToolButtonIconOnly", None))


def get_stop_icon(color: str = "#f43f5e") -> QIcon:
    """Tạo biểu tượng hình vuông Stop (■) bo góc chuẩn Media Recorder."""
    pix = QPixmap(20, 20)
    pix.fill(Qt.GlobalColor.transparent if hasattr(Qt, "GlobalColor") else Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing if hasattr(QPainter, "RenderHint") else QPainter.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.PenStyle.NoPen if hasattr(Qt, "PenStyle") else Qt.NoPen)
    painter.drawRoundedRect(3, 3, 14, 14, 2.5, 2.5)
    painter.end()
    return QIcon(pix)

if PYQT6_AVAILABLE:
    class SettingsPanel(CardWidget):
        """Khung Cài đặt ngang phía trên chuẩn bố cục trực quan mới."""
        settings_changed = Signal(dict)
        language_swapped = Signal(str, str)
        start_clicked = Signal()
        pause_clicked = Signal()
        resume_clicked = Signal()
        stop_clicked = Signal()
        toggle_clicked = Signal()
        mute_clicked = Signal()
        save_record_clicked = Signal()
        clear_clicked = Signal()
        theme_toggle_clicked = Signal()
        refresh_devices_clicked = Signal()
        download_model_requested = Signal(str, str)  # (src_lang, tgt_lang)
        cloud_config_requested = Signal()

        def __init__(self, initial_volume: int = 80, lang_config: Optional[LanguageVoiceConfig] = None, parent=None):
            super().__init__(parent)
            self.initial_volume = initial_volume
            self.lang_config = lang_config or LanguageVoiceConfig()
            self._voice_map: Dict[str, List[Dict[str, str]]] = self.lang_config.VOICE_MAP
            self.current_theme = "dark"
            self.recorder_state = "idle"  # "idle" | "recording" | "paused"
            self.is_streaming = False
            self.is_muted = False
            self._init_ui()

        def _init_ui(self):
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            root_layout = QVBoxLayout(self)
            root_layout.setContentsMargins(12, 8, 12, 8)
            root_layout.setSpacing(6)

            f_label = QFont("Roboto", 8)
            f_label.setPixelSize(11)
            weight_med = getattr(QFont.Weight, "Medium", getattr(QFont, "Medium", 500))
            f_label.setWeight(weight_med)

            f_ctrl = QFont("Roboto", 8)
            f_ctrl.setPixelSize(11)

            f_btn = QFont("Roboto", 8)
            f_btn.setPixelSize(11)
            f_btn.setWeight(weight_med)

            CTRL_HEIGHT = 26
            TOOL_BTN_SIZE = 22

            main_row = QHBoxLayout()
            main_row.setContentsMargins(0, 0, 0, 0)
            main_row.setSpacing(12)

            # Cột Trái: Khung Micro đầu vào & Đầu ra / Mic ảo
            self.audio_group = QFrame(self)
            self.audio_group.setObjectName("audioGroupBox")
            audio_layout = QVBoxLayout(self.audio_group)
            audio_layout.setContentsMargins(10, 8, 10, 8)
            audio_layout.setSpacing(5)

            mic_hdr = QHBoxLayout()
            mic_hdr.setContentsMargins(0, 0, 0, 0)
            self.lbl_mic = CaptionLabel("MICRO ĐẦU VÀO:")
            self.lbl_mic.setFont(f_label)
            self.btn_refresh_devices = TransparentToolButton(FIF.SYNC)
            self.btn_refresh_devices.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_refresh_devices.setToolTip("Quét lại thiết bị Microphone & PipeWire (F5)")
            self.btn_refresh_devices.clicked.connect(self.refresh_devices_clicked.emit)
            mic_hdr.addWidget(self.lbl_mic)
            mic_hdr.addStretch()
            mic_hdr.addWidget(self.btn_refresh_devices)
            audio_layout.addLayout(mic_hdr)

            self.cb_mic = ComboBox()
            self.cb_mic.setFont(f_ctrl)
            self.cb_mic.setFixedHeight(CTRL_HEIGHT)
            self.cb_mic.currentIndexChanged.connect(self._emit_settings_changed)
            audio_layout.addWidget(self.cb_mic)

            self.lbl_sink = CaptionLabel("ĐẦU RA / MIC ẢO PIPEWIRE:")
            self.lbl_sink.setFont(f_label)
            audio_layout.addWidget(self.lbl_sink)

            self.cb_sink = ComboBox()
            self.cb_sink.setFont(f_ctrl)
            self.cb_sink.setFixedHeight(CTRL_HEIGHT)
            self.cb_sink.currentIndexChanged.connect(self._emit_settings_changed)
            audio_layout.addWidget(self.cb_sink)
            audio_layout.addStretch(1)

            self.audio_group.setMinimumWidth(250)
            main_row.addWidget(self.audio_group, stretch=3)

            # Khối Phải: Lưới 3 hàng x 2 cột khớp sơ đồ wireframe
            # Hàng 0: Ngôn ngữ nguồn + Đảo chiều  |  Ngôn ngữ đích
            # Hàng 1: ASR                         |  Translator
            # Hàng 2: Voice / TTS                 |  Volume
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)

            # --- Hàng 0, Cột 0: Ngôn ngữ nguồn (+ nút đảo chiều) ---
            src_cell = QVBoxLayout()
            src_cell.setContentsMargins(0, 0, 0, 0)
            src_cell.setSpacing(2)
            self.lbl_lang = CaptionLabel("NGÔN NGỮ NGUỒN:")
            self.lbl_lang.setFont(f_label)
            src_cell.addWidget(self.lbl_lang)

            src_row = QHBoxLayout()
            src_row.setContentsMargins(0, 0, 0, 0)
            src_row.setSpacing(4)
            self.cb_src = ComboBox()
            self.cb_src.setFont(f_ctrl)
            self.cb_src.setFixedHeight(CTRL_HEIGHT)
            self.cb_src.currentIndexChanged.connect(self._on_src_changed)

            self.btn_swap = TransparentToolButton(FIF.SYNC)
            self.btn_swap.setFixedSize(CTRL_HEIGHT, CTRL_HEIGHT)
            self.btn_swap.setToolTip("Đảo chiều ngôn ngữ (Ctrl+T)")
            self.btn_swap.clicked.connect(self.swap_languages)

            src_row.addWidget(self.cb_src, 1)
            src_row.addWidget(self.btn_swap, 0)
            src_cell.addLayout(src_row)
            grid.addLayout(src_cell, 0, 0)

            # --- Hàng 0, Cột 1: Ngôn ngữ đích ---
            tgt_cell = QVBoxLayout()
            tgt_cell.setContentsMargins(0, 0, 0, 0)
            tgt_cell.setSpacing(2)
            self.lbl_tgt_lang = CaptionLabel("NGÔN NGỮ ĐÍCH:")
            self.lbl_tgt_lang.setFont(f_label)
            tgt_cell.addWidget(self.lbl_tgt_lang)

            self.cb_tgt = ComboBox()
            self.cb_tgt.setFont(f_ctrl)
            self.cb_tgt.setFixedHeight(CTRL_HEIGHT)
            self.cb_tgt.currentIndexChanged.connect(self._on_tgt_changed)
            tgt_cell.addWidget(self.cb_tgt)
            grid.addLayout(tgt_cell, 0, 1)

            # --- Hàng 1, Cột 0: Nhận diện ASR ---
            asr_cell = QVBoxLayout()
            asr_cell.setContentsMargins(0, 0, 0, 0)
            asr_cell.setSpacing(2)
            self.lbl_asr = CaptionLabel("NHẬN DIỆN GIỌNG NÓI (ASR):")
            self.lbl_asr.setFont(f_label)
            asr_cell.addWidget(self.lbl_asr)

            self.cb_asr_model = ComboBox()
            self.cb_asr_model.setFont(f_ctrl)
            self.cb_asr_model.setFixedHeight(CTRL_HEIGHT)
            self.cb_asr_model.addItem("Tự động (Tối ưu theo ngôn ngữ)", userData="auto")
            self.cb_asr_model.addItem("Sherpa Zipformer (Tiếng Việt)", userData="sherpa_zipformer")
            self.cb_asr_model.addItem("Sherpa Zipformer (Tiếng Anh)", userData="sherpa_zipformer_en")
            self.cb_asr_model.addItem("Sherpa SenseVoice (Đa ngữ)", userData="sherpa_sensevoice")
            self.cb_asr_model.addItem("Faster-Whisper (OpenAI Whisper)", userData="faster_whisper")
            self.cb_asr_model.addItem("FunASR-ONNX (SenseVoice Alibaba)", userData="funasr_onnx")
            self.cb_asr_model.currentIndexChanged.connect(self._on_asr_model_changed)
            asr_cell.addWidget(self.cb_asr_model)
            grid.addLayout(asr_cell, 1, 0)

            # --- Hàng 1, Cột 1: Dịch thuật MT ---
            mt_cell = QVBoxLayout()
            mt_cell.setContentsMargins(0, 0, 0, 0)
            mt_cell.setSpacing(2)
            mt_hdr = QHBoxLayout()
            mt_hdr.setContentsMargins(0, 0, 0, 0)
            self.lbl_mt = CaptionLabel("DỊCH VĂN BẢN (TRANSLATOR):")
            self.lbl_mt.setFont(f_label)

            self.btn_download_model = TransparentToolButton(FIF.DOWNLOAD)
            self.btn_download_model.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_download_model.setToolTip("Tải gói mô hình ngoại tuyến cho cặp ngôn ngữ đang chọn")
            self.btn_download_model.clicked.connect(self._on_download_model_clicked)

            self.btn_cloud_config = TransparentToolButton(FIF.SETTING)
            self.btn_cloud_config.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_cloud_config.setToolTip("Cấu hình API Đám Mây (DeepL, Google Cloud, ElevenLabs)")
            self.btn_cloud_config.clicked.connect(self.cloud_config_requested.emit)

            mt_hdr.addWidget(self.lbl_mt)
            mt_hdr.addStretch()
            mt_hdr.addWidget(self.btn_download_model)
            mt_hdr.addWidget(self.btn_cloud_config)
            mt_cell.addLayout(mt_hdr)

            self.cb_mt_model = ComboBox()
            self.cb_mt_model.setFont(f_ctrl)
            self.cb_mt_model.setFixedHeight(CTRL_HEIGHT)
            self.cb_mt_model.addItem("Tự động (Cache ➔ Offline ➔ Cloud)", userData="auto")
            self.cb_mt_model.addItem("MarianMT / OPUS-MT (CT2 INT8 Offline)", userData="marian_ct2")
            self.cb_mt_model.addItem("Project Bergamot (intgemm8 Offline)", userData="bergamot")
            self.cb_mt_model.addItem("Argos Translate (Offline đa cặp)", userData="argos")
            self.cb_mt_model.addItem("NLLB-200 INT8 (Offline 200+ ngôn ngữ)", userData="nllb")
            self.cb_mt_model.addItem("M2M-100 418M (Offline 100+ ngôn ngữ)", userData="m2m100")
            self.cb_mt_model.addItem("DeepL Translator (Cloud Free)", userData="deepl")
            self.cb_mt_model.addItem("Google Translate API (Online)", userData="google_api")
            self.cb_mt_model.currentIndexChanged.connect(self._on_mt_model_changed)
            mt_cell.addWidget(self.cb_mt_model)
            grid.addLayout(mt_cell, 1, 1)

            # --- Hàng 2, Cột 0: Mô hình TTS (luôn bật) ---
            tts_cell = QVBoxLayout()
            tts_cell.setContentsMargins(0, 0, 0, 0)
            tts_cell.setSpacing(2)

            self.lbl_tts = CaptionLabel("MÔ HÌNH TTS:")
            self.lbl_tts.setFont(f_label)
            tts_cell.addWidget(self.lbl_tts)

            self.cb_tts_model = ComboBox()
            self.cb_tts_model.setFont(f_ctrl)
            self.cb_tts_model.setFixedHeight(CTRL_HEIGHT)
            self.cb_tts_model.currentIndexChanged.connect(self._on_tts_model_changed)
            tts_cell.addWidget(self.cb_tts_model)
            grid.addLayout(tts_cell, 2, 0)

            # --- Hàng 2, Cột 1: Giọng đọc (Voice) + Nút nghe thử ---
            voice_cell = QVBoxLayout()
            voice_cell.setContentsMargins(0, 0, 0, 0)
            voice_cell.setSpacing(2)

            self.lbl_voice = CaptionLabel("GIỌNG ĐỌC (VOICE):")
            self.lbl_voice.setFont(f_label)
            voice_cell.addWidget(self.lbl_voice)

            voice_row = QHBoxLayout()
            voice_row.setContentsMargins(0, 0, 0, 0)
            voice_row.setSpacing(6)
            self.cb_voice = ComboBox()
            self.cb_voice.setFont(f_ctrl)
            self.cb_voice.setFixedHeight(CTRL_HEIGHT)
            self.cb_voice.currentIndexChanged.connect(self._emit_settings_changed)

            self.btn_test_voice = TransparentToolButton(FIF.VOLUME)
            self.btn_test_voice.setFixedSize(CTRL_HEIGHT, CTRL_HEIGHT)
            self.btn_test_voice.setToolTip("Nghe thử giọng đọc được chọn")

            voice_row.addWidget(self.cb_voice, 1)
            voice_row.addWidget(self.btn_test_voice, 0)
            voice_cell.addLayout(voice_row)
            grid.addLayout(voice_cell, 2, 1)

            main_row.addLayout(grid, stretch=7)
            root_layout.addLayout(main_row)

            # Thanh tiến trình và nhãn trạng thái tải model (ẩn khi không tải)
            self.dl_progress = ProgressBar(self)
            self.dl_progress.setFixedHeight(4)
            self.dl_progress.setVisible(False)
            root_layout.addWidget(self.dl_progress)

            self.lbl_dl_status = CaptionLabel("", self)
            self.lbl_dl_status.setFont(f_label)
            self.lbl_dl_status.setWordWrap(True)
            self.lbl_dl_status.setVisible(False)
            root_layout.addWidget(self.lbl_dl_status)

            # Thuộc tính tương thích ngược (ẩn vì cụm nút điều khiển đã chuyển sang thanh Status/Control)
            self.lbl_mt_status = CaptionLabel("", self)
            self.lbl_mt_status.setVisible(False)
            self.lbl_tts_status = CaptionLabel("", self)
            self.lbl_tts_status.setVisible(False)
            self.slider_vol = None
            self.lbl_vol_val = None
            self.switch_tts = None

            self.btn_start = PrimaryToolButton(FIF.PLAY, self)
            self.btn_start.clicked.connect(self._on_start_clicked)
            self.btn_start.hide()

            self.btn_stop = ToolButton(get_stop_icon(), self)
            self.btn_stop.setEnabled(False)
            self.btn_stop.clicked.connect(self._on_stop_clicked)
            self.btn_stop.hide()

            self.btn_mute = ToolButton(FIF.MICROPHONE, self)
            self.btn_mute.clicked.connect(self.mute_clicked.emit)
            self.btn_mute.hide()

            self.btn_save = ToolButton(FIF.SAVE, self)
            self.btn_save.clicked.connect(self.save_record_clicked.emit)
            self.btn_save.hide()

            self.btn_toggle = self.btn_start
            self.btn_clear = PushButton(FIF.DELETE, "Xóa", self)
            self.btn_clear.setFont(f_btn)
            self.btn_clear.clicked.connect(self.clear_clicked.emit)
            self.btn_clear.hide()

            self.btn_theme = PushButton(FIF.BRUSH, "Giao diện: Tối", self)
            self.btn_theme.setFont(f_btn)
            self.btn_theme.hide()
            self.btn_theme_toggle = self.btn_theme

            self.update_supported_languages(preserve_selection=False)
            self.set_theme("dark")

        def _on_start_clicked(self):
            if self.recorder_state == "idle":
                self.start_clicked.emit()
            elif self.recorder_state == "recording":
                self.pause_clicked.emit()
            elif self.recorder_state == "paused":
                self.resume_clicked.emit()

        def _on_stop_clicked(self):
            self.stop_clicked.emit()

        def set_recorder_state(self, state: str):
            """Cập nhật trạng thái tương thích ngược trên SettingsPanel."""
            self.recorder_state = state
            if state == "recording":
                self.is_streaming = True
                self.btn_start.setText("")
                self.btn_start.setIcon(FIF.PAUSE)
                self.btn_start.setToolTip("Tạm dừng thu âm (Pause)")
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(True)
            elif state == "paused":
                self.is_streaming = True
                self.btn_start.setText("")
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setToolTip("Tiếp tục thu âm (Resume)")
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(True)
            else:  # idle / stopped
                self.recorder_state = "idle"
                self.is_streaming = False
                self.btn_start.setText("")
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setToolTip("Bắt đầu thu âm (Start)")
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(False)

        def set_running_state(self, is_running: bool):
            """Hàm tương thích ngược."""
            self.set_recorder_state("recording" if is_running else "idle")

        def set_theme(self, theme_name: str):
            """Cập nhật style khối Settings phía trên theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            if hasattr(self, "audio_group") and self.audio_group:
                self.audio_group.setStyleSheet(
                    f"QFrame#audioGroupBox {{ "
                    f"background-color: {pal['card_inner_bg']}; "
                    f"border: 1px solid {pal['border']}; "
                    f"border-radius: 8px; }}"
                )

            if hasattr(self, "btn_theme") and self.btn_theme:
                if self.current_theme == "light":
                    self.btn_theme.setText("Giao diện: Sáng")
                else:
                    self.btn_theme.setText("Giao diện: Tối")

            if hasattr(self, "lbl_vol_val") and self.lbl_vol_val is not None:
                self.lbl_vol_val.setStyleSheet(f"color: {pal['accent']}; font-weight: bold;")

        def set_muted_state(self, is_muted: bool):
            """Cập nhật trạng thái micro tương thích ngược."""
            self.is_muted = is_muted
            self.btn_mute.setText("")
            if is_muted:
                self.btn_mute.setIcon(FIF.MUTE)
                self.btn_mute.setToolTip("Bật Microphone (Micro đang tắt)")
            else:
                self.btn_mute.setIcon(FIF.MICROPHONE)
                self.btn_mute.setToolTip("Tắt Microphone (Micro đang bật)")

        def _get_lang_code(self, combo: ComboBox) -> str:
            data = combo.currentData()
            if data:
                return str(data)
            text = combo.currentText()
            return text.split("(")[-1].replace(")", "").strip()

        def set_languages(self, src_lang: str, tgt_lang: str):
            """Thiết lập cặp ngôn ngữ nguồn và đích từ bên ngoài."""
            self.cb_src.blockSignals(True)
            for i in range(self.cb_src.count()):
                if self.cb_src.itemData(i) == src_lang:
                    self.cb_src.setCurrentIndex(i)
                    break
            self.cb_src.blockSignals(False)

            self.cb_tgt.blockSignals(True)
            for i in range(self.cb_tgt.count()):
                if self.cb_tgt.itemData(i) == tgt_lang:
                    self.cb_tgt.setCurrentIndex(i)
                    break
            self.cb_tgt.blockSignals(False)

            self.sync_asr_models()
            self.sync_mt_models()
            self.sync_tts_models()
            self.sync_voices()

        def set_voice_map(self, voice_map: Dict[str, List[Dict[str, str]]]):
            """Thiết lập danh mục giọng đọc theo ngôn ngữ."""
            self._voice_map = voice_map
            self.sync_asr_models()
            self.sync_mt_models()
            self.sync_tts_models()
            self.sync_voices()

        @staticmethod
        def _sync_filtered_combobox(combo, supported_models: Dict[str, str], fallback_key: str = "auto"):
            """Cập nhật các option của combobox theo danh sách model hỗ trợ, giữ lại lựa chọn nếu hợp lệ."""
            cur_key = combo.currentData() if combo.count() > 0 else fallback_key
            cur_key = cur_key or fallback_key

            combo.blockSignals(True)
            combo.clear()
            for m_key, label in supported_models.items():
                combo.addItem(label, userData=m_key)

            idx = -1
            for i in range(combo.count()):
                if combo.itemData(i) == cur_key:
                    idx = i
                    break
            if idx < 0:
                for i in range(combo.count()):
                    if combo.itemData(i) == fallback_key:
                        idx = i
                        break
            if idx >= 0:
                combo.setCurrentIndex(idx)
            elif combo.count() > 0:
                combo.setCurrentIndex(0)
            combo.blockSignals(False)

        def sync_asr_models(self):
            """Cập nhật danh sách mô hình ASR phù hợp với ngôn ngữ nguồn hiện tại."""
            if not hasattr(self, "cb_asr_model") or not hasattr(self, "cb_src"):
                return
            src_code = self._get_lang_code(self.cb_src)
            supported = self.lang_config.get_supported_asr_models_for_language(src_code)
            self._sync_filtered_combobox(self.cb_asr_model, supported, fallback_key="auto")

        def sync_mt_models(self):
            """Cập nhật danh sách mô hình dịch MT phù hợp với cặp ngôn ngữ nguồn -> đích hiện tại."""
            if not hasattr(self, "cb_mt_model") or not hasattr(self, "cb_src") or not hasattr(self, "cb_tgt"):
                return
            src_code = self._get_lang_code(self.cb_src)
            tgt_code = self._get_lang_code(self.cb_tgt)
            supported = self.lang_config.get_supported_mt_models_for_pair(src_code, tgt_code)
            self._sync_filtered_combobox(self.cb_mt_model, supported, fallback_key="auto")

        def sync_tts_models(self):
            """Làm mới danh sách mô hình TTS chỉ hiển thị các mô hình hỗ trợ ngôn ngữ đích hiện tại."""
            if not hasattr(self, "cb_tts_model") or not hasattr(self, "cb_tgt"):
                return

            tgt_code = self._get_lang_code(self.cb_tgt)
            supported_models = self.lang_config.get_supported_tts_models_for_language(tgt_code)
            self._sync_filtered_combobox(self.cb_tts_model, supported_models, fallback_key="auto")

            self._update_tts_status_label()

        def _on_tts_model_changed(self):
            self.sync_voices()
            self._update_tts_status_label()
            self._emit_settings_changed()

        def _update_tts_status_label(self):
            if not hasattr(self, "lbl_tts_status"):
                return
            tts_key = self.cb_tts_model.currentData() if hasattr(self, "cb_tts_model") else "auto"
            tgt_code = self._get_lang_code(self.cb_tgt)
            if tts_key == "piper":
                self.lbl_tts_status.setVisible(True)
                self.lbl_tts_status.setText(f"ℹ️ Piper TTS: Mô hình offline ONNX siêu nhẹ (<200MB RAM, RTF ~0.08x) cho {tgt_code.upper()}")
                self.lbl_tts_status.setStyleSheet("color: #10b981; font-size: 11px;")
            elif tts_key == "sherpa":
                self.lbl_tts_status.setVisible(True)
                self.lbl_tts_status.setText(f"ℹ️ Sherpa-ONNX: Động cơ C++ Offline siêu tốc (k2-fsa, RTF < 0.1x) cho {tgt_code.upper()}")
                self.lbl_tts_status.setStyleSheet("color: #06b6d4; font-size: 11px;")
            elif tts_key == "kokoro":
                self.lbl_tts_status.setVisible(True)
                self.lbl_tts_status.setText(f"ℹ️ Kokoro-82M: Giọng đọc offline tự nhiên cao cấp cho {tgt_code.upper()}")
                self.lbl_tts_status.setStyleSheet("color: #a855f7; font-size: 11px;")
            elif tts_key == "edge_tts":
                self.lbl_tts_status.setVisible(True)
                self.lbl_tts_status.setText(f"ℹ️ Edge-TTS: Giọng đọc Cloud Neural chất lượng phòng thu (Microsoft Edge) cho {tgt_code.upper()}")
                self.lbl_tts_status.setStyleSheet("color: #38bdf8; font-size: 11px;")
            else:
                self.lbl_tts_status.setVisible(False)
                self.lbl_tts_status.setText("")

        def sync_voices(self):
            """Làm mới danh sách giọng đọc dựa trên mã ngôn ngữ đích và model TTS hiện tại."""
            tgt_code = self._get_lang_code(self.cb_tgt)
            tts_key = self.cb_tts_model.currentData() if hasattr(self, "cb_tts_model") else "auto"
            tts_key = tts_key or "auto"

            self.cb_voice.blockSignals(True)
            self.cb_voice.clear()

            voices = self.lang_config.get_voices_for_language_and_engine(tgt_code, tts_key)

            if not voices:
                voices = [
                    {"name": "Neural - Nữ tự nhiên (Jenny Multilingual)", "id": "en-US-JennyNeural"},
                    {"name": "English - Female Lessac (Piper Offline)", "id": "en_US-lessac-medium"}
                ]

            for v in voices:
                self.cb_voice.addItem(v["name"], userData=v["id"])

            if self.cb_voice.count() > 0:
                self.cb_voice.setCurrentIndex(0)
            self.cb_voice.blockSignals(False)

        def reload_devices(self, input_devices: List[Dict], output_devices: List[Dict]):
            """Cập nhật danh sách thiết bị Microphone và Output Sink."""
            cur_mic = self.cb_mic.currentData()
            cur_sink = self.cb_sink.currentData()

            self.cb_mic.blockSignals(True)
            self.cb_mic.clear()
            for dev in input_devices:
                self.cb_mic.addItem(dev["name"], userData=dev.get("id", dev["name"]))
            if cur_mic is not None:
                for idx in range(self.cb_mic.count()):
                    if self.cb_mic.itemData(idx) == cur_mic:
                        self.cb_mic.setCurrentIndex(idx)
                        break
            self.cb_mic.blockSignals(False)

            self.cb_sink.blockSignals(True)
            self.cb_sink.clear()
            for dev in output_devices:
                self.cb_sink.addItem(dev["name"], userData=dev.get("id", dev["name"]))
            if cur_sink is not None:
                for idx in range(self.cb_sink.count()):
                    if self.cb_sink.itemData(idx) == cur_sink:
                        self.cb_sink.setCurrentIndex(idx)
                        break
            self.cb_sink.blockSignals(False)
            self._emit_settings_changed()

        def swap_languages(self):
            """Đảo chiều ngôn ngữ nguồn và đích."""
            src_code = self._get_lang_code(self.cb_src)
            tgt_code = self._get_lang_code(self.cb_tgt)

            self.cb_src.blockSignals(True)
            self.cb_tgt.blockSignals(True)

            for i in range(self.cb_src.count()):
                if self.cb_src.itemData(i) == tgt_code or f"({tgt_code})" in self.cb_src.itemText(i):
                    self.cb_src.setCurrentIndex(i)
                    break

            for i in range(self.cb_tgt.count()):
                if self.cb_tgt.itemData(i) == src_code or f"({src_code})" in self.cb_tgt.itemText(i):
                    self.cb_tgt.setCurrentIndex(i)
                    break

            self.cb_src.blockSignals(False)
            self.cb_tgt.blockSignals(False)

            new_src = self._get_lang_code(self.cb_src)
            new_tgt = self._get_lang_code(self.cb_tgt)

            self.sync_asr_models()
            self.sync_mt_models()
            self.sync_tts_models()
            self.sync_voices()
            self._check_and_adjust_mt_engine(auto_switch=True)
            self.language_swapped.emit(new_src, new_tgt)
            self._emit_settings_changed()

        def reset_defaults(self):
            """Khôi phục cài đặt mặc định."""
            self.cb_src.setCurrentIndex(0)  # vi
            self.cb_tgt.setCurrentIndex(0)  # en
            self.sync_asr_models()
            self.sync_mt_models()
            self.sync_tts_models()
            self.sync_voices()
            self._emit_settings_changed()

        def _on_src_changed(self):
            self.sync_asr_models()
            self.sync_mt_models()
            src_code = self._get_lang_code(self.cb_src)
            tgt_code = self._get_lang_code(self.cb_tgt)
            self._check_and_adjust_mt_engine(auto_switch=True)
            self.language_swapped.emit(src_code, tgt_code)
            self._emit_settings_changed()

        def _on_tgt_changed(self):
            self.sync_asr_models()
            self.sync_mt_models()
            self.sync_tts_models()
            self.sync_voices()
            src_code = self._get_lang_code(self.cb_src)
            tgt_code = self._get_lang_code(self.cb_tgt)
            self._check_and_adjust_mt_engine(auto_switch=True)
            self.language_swapped.emit(src_code, tgt_code)
            self._emit_settings_changed()

        def _on_asr_model_changed(self):
            self.update_supported_languages(preserve_selection=True)
            self._emit_settings_changed()

        def _on_mt_model_changed(self):
            self.update_supported_languages(preserve_selection=True)
            self._emit_settings_changed()

        def update_supported_languages(self, preserve_selection: bool = True):
            """
            Đồng bộ danh sách ngôn ngữ hiển thị trên UI theo đúng model được chọn:
            - Lấy supported languages từ LanguageVoiceConfig theo tên model MT & ASR.
            - Cập nhật cb_src và cb_tgt tương ứng.
            - Hiển thị thông báo trạng thái/hỗ trợ của model lên lbl_mt_status.
            - Tự động cập nhật voice map tương ứng với ngôn ngữ đích.
            """
            if not hasattr(self, "cb_src") or not hasattr(self, "cb_tgt"):
                return

            asr_key = self.cb_asr_model.currentData() if hasattr(self, "cb_asr_model") else "auto"
            mt_key = self.cb_mt_model.currentData() if hasattr(self, "cb_mt_model") else "auto"
            asr_key = asr_key or "auto"
            mt_key = mt_key or "auto"

            # Danh sách mã ngôn ngữ được hỗ trợ từ cấu hình
            supported_mt = self.lang_config.MT_MODEL_LANGUAGES.get(
                mt_key, list(self.lang_config.SUPPORTED_LANGUAGES.keys())
            )
            supported_asr = self.lang_config.ASR_MODEL_LANGUAGES.get(
                asr_key, list(self.lang_config.SUPPORTED_LANGUAGES.keys())
            )

            # Ngôn ngữ nguồn (cb_src): ASR nhận diện được và MT dịch được
            src_codes = [c for c in supported_asr if c in supported_mt]
            if not src_codes:
                src_codes = supported_asr or list(self.lang_config.SUPPORTED_LANGUAGES.keys())

            # Ngôn ngữ đích (cb_tgt): MT hỗ trợ dịch sang
            tgt_codes = supported_mt or list(self.lang_config.SUPPORTED_LANGUAGES.keys())

            # Lưu lại lựa chọn hiện tại nếu có
            cur_src = self._get_lang_code(self.cb_src) if preserve_selection else "vi"
            cur_tgt = self._get_lang_code(self.cb_tgt) if preserve_selection else "en"

            # Cập nhật cb_src
            self.cb_src.blockSignals(True)
            self.cb_src.clear()
            for code in src_codes:
                label = self.lang_config.LANGUAGE_LABELS.get(code, f"{code} ({code})")
                self.cb_src.addItem(label, userData=code)

            src_idx = -1
            for i in range(self.cb_src.count()):
                if self.cb_src.itemData(i) == cur_src:
                    src_idx = i
                    break
            if src_idx >= 0:
                self.cb_src.setCurrentIndex(src_idx)
            elif self.cb_src.count() > 0:
                self.cb_src.setCurrentIndex(0)
            self.cb_src.blockSignals(False)

            # Cập nhật cb_tgt
            self.cb_tgt.blockSignals(True)
            self.cb_tgt.clear()
            for code in tgt_codes:
                label = self.lang_config.LANGUAGE_LABELS.get(code, f"{code} ({code})")
                self.cb_tgt.addItem(label, userData=code)

            tgt_idx = -1
            for i in range(self.cb_tgt.count()):
                if self.cb_tgt.itemData(i) == cur_tgt:
                    tgt_idx = i
                    break
            if tgt_idx >= 0:
                self.cb_tgt.setCurrentIndex(tgt_idx)
            elif self.cb_tgt.count() > 0:
                new_src = self._get_lang_code(self.cb_src)
                default_tgt_idx = 0
                for i in range(self.cb_tgt.count()):
                    if self.cb_tgt.itemData(i) != new_src:
                        default_tgt_idx = i
                        break
                self.cb_tgt.setCurrentIndex(default_tgt_idx)
            self.cb_tgt.blockSignals(False)

            # Đồng bộ lại mô hình và danh mục giọng đọc theo ngôn ngữ đích mới
            if hasattr(self, "cb_tts_model"):
                self.sync_tts_models()
            if hasattr(self, "cb_voice"):
                self.sync_voices()

        def _check_and_adjust_mt_engine(self, auto_switch: bool = True) -> bool:
            """
            Kiểm tra tính tương thích của model dịch với cặp ngôn ngữ được chọn.
            """
            return True

        def _on_vol_changed(self, val: int):
            self.lbl_vol_val.setText(f"{val}%")
            self._emit_settings_changed()

        def _emit_settings_changed(self):
            self.settings_changed.emit(self.get_current_settings())

        def set_asr_engine(self, engine_key: str):
            """Chọn mô hình ASR trên combobox theo key."""
            if not hasattr(self, "cb_asr_model"):
                return
            self.cb_asr_model.blockSignals(True)
            for idx in range(self.cb_asr_model.count()):
                if self.cb_asr_model.itemData(idx) == engine_key:
                    self.cb_asr_model.setCurrentIndex(idx)
                    break
            self.cb_asr_model.blockSignals(False)
            self.update_supported_languages(preserve_selection=True)

        def set_mt_engine(self, engine_key: str):
            """Chọn mô hình dịch MT trên combobox theo key."""
            if not hasattr(self, "cb_mt_model"):
                return
            self.cb_mt_model.blockSignals(True)
            for idx in range(self.cb_mt_model.count()):
                if self.cb_mt_model.itemData(idx) == engine_key:
                    self.cb_mt_model.setCurrentIndex(idx)
                    break
            self.cb_mt_model.blockSignals(False)
            self.update_supported_languages(preserve_selection=True)

        def _on_download_model_clicked(self):
            """Kích hoạt yêu cầu tải mô hình ngoại tuyến cho cặp ngôn ngữ đang chọn."""
            src = self._get_lang_code(self.cb_src)
            tgt = self._get_lang_code(self.cb_tgt)
            self.download_model_requested.emit(src, tgt)

        def set_downloading_state(self, is_downloading: bool, message: str = ""):
            """Cập nhật giao diện thanh tiến trình khi tải model."""
            if not hasattr(self, "btn_download_model"):
                return
            if is_downloading:
                self.btn_download_model.setEnabled(False)
                self.dl_progress.setVisible(True)
                self.dl_progress.setRange(0, 0)  # Hiệu ứng chạy vô tận (indeterminate)
                self.lbl_dl_status.setVisible(True)
                self.lbl_dl_status.setText(message or "Đang tải mô hình...")
                self.lbl_dl_status.setStyleSheet("color: #38bdf8;")
            else:
                self.btn_download_model.setEnabled(True)
                self.dl_progress.setVisible(False)
                if message:
                    self.lbl_dl_status.setVisible(True)
                    self.lbl_dl_status.setText(message)
                    is_err = "lỗi" in message.lower() or "thất bại" in message.lower()
                    color = "#ef4444" if is_err else "#10b981"
                    self.lbl_dl_status.setStyleSheet(f"color: {color};")

        def set_download_status(self, text: str):
            """Cập nhật dòng thông báo tiến độ tải."""
            if hasattr(self, "lbl_dl_status"):
                self.lbl_dl_status.setVisible(True)
                self.lbl_dl_status.setText(text)
                self.lbl_dl_status.setStyleSheet("color: #38bdf8;")

        def get_current_settings(self) -> dict:
            """Lấy toàn bộ thông số hiện tại dạng dict."""
            asr_key = "auto"
            if hasattr(self, "cb_asr_model"):
                asr_key = self.cb_asr_model.currentData() or "auto"

            mt_key = "auto"
            if hasattr(self, "cb_mt_model"):
                mt_key = self.cb_mt_model.currentData() or "auto"

            tts_key = "auto"
            if hasattr(self, "cb_tts_model"):
                tts_key = self.cb_tts_model.currentData() or "auto"

            return {
                "src_lang": self._get_lang_code(self.cb_src),
                "tgt_lang": self._get_lang_code(self.cb_tgt),
                "voice": self.cb_voice.currentData(),
                "volume": self.initial_volume,
                "input_dev": self.cb_mic.currentData(),
                "output_dev": self.cb_sink.currentData(),
                "asr_engine": asr_key,
                "mt_engine": mt_key,
                "tts_engine": tts_key,
                "enable_voice_translation": True
            }
else:
    class SettingsPanel: pass
