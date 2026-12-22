

from typing import Dict, List, Optional, Set
try:
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy
    from PyQt6.QtCore import Qt, pyqtSignal as Signal, QSize
    from PyQt6.QtGui import QFont
    from qfluentwidgets import (
        CardWidget, SimpleCardWidget, SubtitleLabel, CaptionLabel, StrongBodyLabel,
        ComboBox, Slider, PrimaryPushButton, PushButton,
        PrimaryToolButton, ToolButton,
        TransparentToolButton, FluentIcon as FIF,
        InfoBar, InfoBarPosition, isDarkTheme, ProgressBar
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy
        from PySide6.QtCore import Qt, Signal, QSize
        from PySide6.QtGui import QFont
        from qfluentwidgets import (
            CardWidget, SimpleCardWidget, SubtitleLabel, CaptionLabel, StrongBodyLabel,
            ComboBox, Slider, PrimaryPushButton, PushButton,
            PrimaryToolButton, ToolButton,
            TransparentToolButton, FluentIcon as FIF,
            InfoBar, InfoBarPosition, isDarkTheme, ProgressBar
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import get_theme_palette
from src.m1_ui.components.media_controls import (
    MediaControlsMixin,
    get_record_idle_icon,
    get_record_stop_icon,
    apply_translation_button_state,
)
from src.core.config import LanguageVoiceConfig
from src.core.device_utils import (
    _is_virtual_translator_sink,
    extract_speaker_input_devices,
    find_preferred_headset,
    match_device_by_id_or_name,
)

Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))
Font_Bold = getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))
Qt_ToolButtonIconOnly = getattr(getattr(Qt, "ToolButtonStyle", None), "ToolButtonIconOnly", getattr(Qt, "ToolButtonIconOnly", None))


_TTS_STATUS_HINTS = {
    "piper": ("Piper TTS: Mô hình offline ONNX siêu nhẹ (<200MB RAM, RTF ~0.08x) cho {lang}", "#10b981"),
    "sherpa": ("Sherpa-ONNX: Động cơ C++ Offline siêu tốc (k2-fsa, RTF < 0.1x) cho {lang}", "#06b6d4"),
    "kokoro": ("Kokoro-82M: Giọng đọc offline tự nhiên cao cấp cho {lang}", "#a855f7"),
    "edge_tts": ("Edge-TTS: Giọng đọc Cloud Neural chất lượng phòng thu (Microsoft Edge) cho {lang}", "#38bdf8"),
}


if PYQT6_AVAILABLE:
    class SettingsPanel(MediaControlsMixin, CardWidget):
        """Khung Cài đặt ngang phía trên chuẩn bố cục trực quan mới."""
        settings_changed = Signal(dict)
        language_swapped = Signal(str, str)
        start_clicked = Signal()
        pause_clicked = Signal()
        resume_clicked = Signal()
        stop_clicked = Signal()
        record_start_clicked = Signal()
        record_pause_clicked = Signal()
        record_resume_clicked = Signal()
        record_stop_clicked = Signal()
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
            self._init_media_state()
            self.is_streaming = False
            self._input_mode: str = "mic"  # "mic" | "speaker"
            self._mic_devices: List[Dict] = []
            self._speaker_devices: List[Dict] = []
            self._output_devices: List[Dict] = []
            self._last_device_by_mode: Dict[str, Optional[str]] = {"mic": None, "speaker": None}
            self._last_device_name_by_mode: Dict[str, Optional[str]] = {"mic": None, "speaker": None}
            self._last_output_device: Optional[str] = None
            self._last_output_by_mode: Dict[str, Optional[str]] = {"mic": None, "speaker": None}
            self._last_output_name_by_mode: Dict[str, Optional[str]] = {"mic": None, "speaker": None}
            self._known_mic_ids: Optional[Set[str]] = None
            self._known_speaker_ids: Optional[Set[str]] = None
            self._known_output_ids: Optional[Set[str]] = None
            self.last_reload_info: Dict[str, Optional[object]] = {
                "changed": False,
                "auto_switched_headset": None,
                "disconnected_device": None,
            }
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
            self.audio_group = SimpleCardWidget(self)
            self.audio_group.setObjectName("audioGroupBox")
            audio_layout = QVBoxLayout(self.audio_group)
            audio_layout.setContentsMargins(10, 8, 10, 8)
            audio_layout.setSpacing(4)

            mic_hdr = QHBoxLayout()
            mic_hdr.setContentsMargins(0, 0, 0, 0)
            self.lbl_input_mode = CaptionLabel("NGUỒN THU ÂM THANH (M2):")
            self.lbl_input_mode.setFont(f_label)
            self.btn_refresh_devices = TransparentToolButton(FIF.SYNC)
            self.btn_refresh_devices.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_refresh_devices.setToolTip("Quét lại thiết bị Microphone, Loa & PipeWire (F5)")
            self.btn_refresh_devices.clicked.connect(self.refresh_devices_clicked.emit)
            mic_hdr.addWidget(self.lbl_input_mode)
            mic_hdr.addStretch()
            mic_hdr.addWidget(self.btn_refresh_devices)
            audio_layout.addLayout(mic_hdr)

            self.cb_input_mode = ComboBox()
            self.cb_input_mode.setFont(f_ctrl)
            self.cb_input_mode.setFixedHeight(CTRL_HEIGHT)
            self.cb_input_mode.addItem("Microphone (Mic / AEC)", userData="mic")
            self.cb_input_mode.addItem("Âm thanh từ Loa (Zoom, Teams, Web)", userData="speaker")
            self.cb_input_mode.setToolTip(
                "Chọn nguồn thu âm thanh: Microphone thật hoặc luồng âm thanh máy tính "
                "(tự chuyển âm thanh vào App dịch rồi phát ra Loa M8)"
            )
            self.cb_input_mode.currentIndexChanged.connect(self._on_input_mode_changed)
            audio_layout.addWidget(self.cb_input_mode)

            self.lbl_mic = CaptionLabel("THIẾT BỊ MICROPHONE:")
            self.lbl_mic.setFont(f_label)
            audio_layout.addWidget(self.lbl_mic)

            self.cb_mic = ComboBox()
            self.cb_mic.setFont(f_ctrl)
            self.cb_mic.setFixedHeight(CTRL_HEIGHT)
            self.cb_mic.currentIndexChanged.connect(self._on_input_device_changed)
            audio_layout.addWidget(self.cb_mic)

            self.lbl_sink = CaptionLabel("ĐẦU RA / MIC ẢO PIPEWIRE:")
            self.lbl_sink.setFont(f_label)
            audio_layout.addWidget(self.lbl_sink)

            self.cb_sink = ComboBox()
            self.cb_sink.setFont(f_ctrl)
            self.cb_sink.setFixedHeight(CTRL_HEIGHT)
            self.cb_sink.setToolTip("Khuyến nghị chọn Virtual Mic Sink để đẩy bản dịch sang ứng dụng khác, hoặc chọn Loa/Tai nghe để nghe trực tiếp")
            self.cb_sink.currentIndexChanged.connect(self._on_output_device_changed)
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
            self.cb_src.setToolTip("Chọn ngôn ngữ nguồn cần nhận diện giọng nói")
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
            self.cb_tgt.setToolTip("Chọn ngôn ngữ đích cần dịch và phát giọng nói")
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
            self.cb_asr_model.setToolTip("Chọn mô hình nhận diện giọng nói đầu vào (ASR)")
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

            mt_hdr.addWidget(self.lbl_mt)
            mt_hdr.addStretch()
            mt_cell.addLayout(mt_hdr)

            self.cb_mt_model = ComboBox()
            self.cb_mt_model.setFont(f_ctrl)
            self.cb_mt_model.setFixedHeight(CTRL_HEIGHT)
            self.cb_mt_model.setToolTip("Chọn bộ dịch văn bản từ ngôn ngữ nguồn sang ngôn ngữ đích (Translator)")
            self.cb_mt_model.addItem("Argos Translate (Mặc định Offline - Hỗ trợ bắc cầu)", userData="argos")
            self.cb_mt_model.addItem("Tự động (Cache ➔ Argos ➔ Offline ➔ Cloud)", userData="auto")
            self.cb_mt_model.addItem("MarianMT / OPUS-MT (CT2 INT8 Offline)", userData="marian_ct2")
            self.cb_mt_model.addItem("Project Bergamot (intgemm8 Offline)", userData="bergamot")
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
            self.cb_tts_model.setToolTip("Chọn mô hình tổng hợp giọng nói đầu ra (TTS)")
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
            self.cb_voice.setToolTip("Chọn giọng đọc đầu ra (Voice)")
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

            self.btn_record = ToolButton(get_record_idle_icon(), self)
            self.btn_record.clicked.connect(self._on_record_clicked)

            self.btn_record_stop = ToolButton(get_record_stop_icon(), self)
            self.btn_record_stop.setEnabled(False)
            self.btn_record_stop.clicked.connect(self.record_stop_clicked.emit)

            self.btn_stop = self.btn_record_stop

            self.btn_mute = ToolButton(FIF.MICROPHONE, self)
            self.btn_mute.clicked.connect(self.mute_clicked.emit)

            self.btn_save = ToolButton(FIF.SAVE, self)
            self.btn_save.clicked.connect(self.save_record_clicked.emit)

            self.btn_toggle = self.btn_start
            self.btn_clear = PushButton(FIF.DELETE, "Xóa", self)
            self.btn_clear.setFont(f_btn)
            self.btn_clear.clicked.connect(self.clear_clicked.emit)

            self.btn_theme = PushButton(FIF.BRUSH, "Giao diện: Tối", self)
            self.btn_theme.setFont(f_btn)
            self.btn_theme_toggle = self.btn_theme

            # Đánh dấu các stub tương thích ngược không nằm trong layout để không bao giờ tự hiện lên góc (0, 0)
            for _stub in (
                self.btn_start,
                self.btn_record,
                self.btn_record_stop,
                self.btn_mute,
                self.btn_save,
                self.btn_clear,
                self.btn_theme,
            ):
                _stub.setProperty("_hidden_stub", True)
                _stub.hide()

            self.update_supported_languages(preserve_selection=False)
            self.set_theme("dark")

        def _on_stop_clicked(self):
            self.stop_clicked.emit()

        def set_recorder_state(self, state: str):
            """Cập nhật trạng thái tương thích ngược trên SettingsPanel."""
            super().set_recorder_state(state)
            self.is_streaming = self.recorder_state in ("recording", "paused")

        def set_running_state(self, is_running: bool):
            """Hàm tương thích ngược."""
            self.set_recorder_state("recording" if is_running else "idle")

        def set_theme(self, theme_name: str):
            """Cập nhật style khối Settings phía trên theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            if hasattr(self, "audio_group") and self.audio_group:
                self.audio_group.setStyleSheet(
                    f"SimpleCardWidget#audioGroupBox {{ "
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

            apply_translation_button_state(self.btn_start, self.recorder_state, self.current_theme)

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
            hint = _TTS_STATUS_HINTS.get(tts_key)
            if hint:
                tmpl, color = hint
                self.lbl_tts_status.setVisible(True)
                self.lbl_tts_status.setText(tmpl.format(lang=tgt_code.upper()))
                self.lbl_tts_status.setStyleSheet(f"color: {color}; font-size: 11px;")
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

        @staticmethod
        def _select_combo_by_data(combo, target_data) -> bool:
            if target_data is None:
                return False
            target_str = str(target_data)
            for idx in range(combo.count()):
                val = combo.itemData(idx)
                if val == target_data or (val is not None and str(val) == target_str):
                    combo.setCurrentIndex(idx)
                    return True
            return False

        def get_input_mode(self) -> str:
            """Trả về chế độ nguồn thu hiện tại: 'mic' hoặc 'speaker'."""
            if hasattr(self, "cb_input_mode"):
                data = self.cb_input_mode.currentData()
                return "speaker" if data == "speaker" else "mic"
            return self._input_mode

        def set_preferred_devices(self, input_dev: Optional[str] = None, output_dev: Optional[str] = None):
            """Lưu lại thiết bị ưu tiên ban đầu từ cấu hình trước khi danh sách PipeWire được nạp."""
            if input_dev is not None:
                self._last_device_by_mode[self._input_mode] = input_dev
            if output_dev is not None:
                self._last_output_device = output_dev
                self._last_output_by_mode[self._input_mode] = output_dev

        def _default_output_for_mode(self, mode: str) -> Optional[str]:
            """Chọn đầu ra M8 mặc định phù hợp: chế độ Loa ưu tiên Loa/Tai nghe thật, chế độ Mic ưu tiên Virtual Mic Sink."""
            if not self._output_devices:
                return None
            if mode == "speaker":
                physical = [
                    d for d in self._output_devices
                    if not _is_virtual_translator_sink(str(d.get("name", "")))
                ]
                for dev in physical:
                    if dev.get("is_default"):
                        return dev.get("id", dev.get("name"))
                if physical:
                    return physical[0].get("id", physical[0].get("name"))
            else:
                for dev in self._output_devices:
                    if _is_virtual_translator_sink(str(dev.get("name", ""))):
                        return dev.get("id", dev.get("name"))
            first = self._output_devices[0]
            return first.get("id", first.get("name"))

        def _sync_output_device_combo(self, mode: str, prefer_output: Optional[str] = None):
            """Đồng bộ thiết bị đầu ra M8 theo chế độ hiện tại (tự chọn Loa thật khi chuyển sang chế độ Loa)."""
            if not hasattr(self, "cb_sink") or self.cb_sink.count() == 0:
                return
            self.cb_sink.blockSignals(True)
            selected = False
            if prefer_output is not None:
                selected = self._select_combo_by_data(self.cb_sink, prefer_output)
            if not selected:
                default_out = self._default_output_for_mode(mode)
                if default_out is not None:
                    selected = self._select_combo_by_data(self.cb_sink, default_out)
                if not selected and self.cb_sink.count() > 0:
                    self.cb_sink.setCurrentIndex(0)
            self._last_output_device = self.cb_sink.currentData()
            self._last_output_by_mode[mode] = self._last_output_device
            cur_out_dev = next((d for d in self._output_devices if str(d.get("id", d.get("name"))) == str(self._last_output_device)), None)
            if cur_out_dev:
                self._last_output_name_by_mode[mode] = str(cur_out_dev.get("raw_name") or cur_out_dev.get("name") or "")
            self.cb_sink.blockSignals(False)

        def set_input_mode(self, mode: str, device_id: Optional[str] = None, emit_signal: bool = False):
            """Thiết lập chế độ nguồn thu ('mic' | 'speaker') và đồng bộ danh sách thiết bị."""
            target = "speaker" if str(mode or "").strip().lower() == "speaker" else "mic"
            prev_mode = self._input_mode
            if prev_mode != target and hasattr(self, "cb_sink") and self.cb_sink.count() > 0:
                self._last_output_by_mode[prev_mode] = self.cb_sink.currentData()
            self._input_mode = target
            if device_id is not None:
                self._last_device_by_mode[target] = device_id
            if hasattr(self, "cb_input_mode"):
                self.cb_input_mode.blockSignals(True)
                self._select_combo_by_data(self.cb_input_mode, target)
                self.cb_input_mode.blockSignals(False)
            self._sync_input_device_combo(prefer_device=self._last_device_by_mode.get(target))
            self._sync_output_device_combo(mode=target, prefer_output=self._last_output_by_mode.get(target))
            if emit_signal:
                self._emit_settings_changed()

        def _on_input_mode_changed(self):
            prev_mode = self._input_mode
            if hasattr(self, "cb_mic") and self.cb_mic.count() > 0:
                self._last_device_by_mode[prev_mode] = self.cb_mic.currentData()
            if hasattr(self, "cb_sink") and self.cb_sink.count() > 0:
                self._last_output_by_mode[prev_mode] = self.cb_sink.currentData()
            self._input_mode = self.get_input_mode()
            self._sync_input_device_combo(prefer_device=self._last_device_by_mode.get(self._input_mode))
            self._sync_output_device_combo(
                mode=self._input_mode,
                prefer_output=self._last_output_by_mode.get(self._input_mode),
            )
            self._emit_settings_changed()

        def _on_input_device_changed(self):
            if hasattr(self, "cb_mic"):
                cur_id = self.cb_mic.currentData()
                self._last_device_by_mode[self._input_mode] = cur_id
                active_list = self._speaker_devices if self._input_mode == "speaker" else self._mic_devices
                matched = match_device_by_id_or_name(active_list, cur_id)
                if matched:
                    self._last_device_name_by_mode[self._input_mode] = str(matched.get("raw_name") or matched.get("name") or "")
            self._emit_settings_changed()

        def _on_output_device_changed(self):
            if hasattr(self, "cb_sink"):
                cur_id = self.cb_sink.currentData()
                self._last_output_device = cur_id
                self._last_output_by_mode[self._input_mode] = cur_id
                matched = match_device_by_id_or_name(self._output_devices, cur_id)
                if matched:
                    self._last_output_name_by_mode[self._input_mode] = str(matched.get("raw_name") or matched.get("name") or "")
            self._emit_settings_changed()

        def _sync_input_device_combo(self, prefer_device: Optional[str] = None):
            """Cập nhật nhãn và danh sách thiết bị đầu vào theo chế độ 'mic' hoặc 'speaker'."""
            if not hasattr(self, "cb_mic"):
                return
            mode = self.get_input_mode()
            self._input_mode = mode
            if hasattr(self, "lbl_mic"):
                self.lbl_mic.setText("THIẾT BỊ LOA ĐẦU VÀO:" if mode == "speaker" else "THIẾT BỊ MICROPHONE:")

            if mode == "speaker":
                self.cb_mic.setToolTip(
                    "Chọn Loa của máy tính để thu âm thanh (Zoom, Teams, Web) đi vào App dịch; "
                    "App tự tách luồng và phát bản dịch ra Đầu ra M8."
                )
            else:
                self.cb_mic.setToolTip("Chọn Microphone thu giọng nói (ưu tiên Echo Cancellation Source)")

            self.cb_mic.blockSignals(True)
            self.cb_mic.clear()
            if mode == "speaker":
                if self._speaker_devices:
                    for dev in self._speaker_devices:
                        self.cb_mic.addItem(dev["name"], userData=dev.get("id", dev["name"]))
                    self.cb_mic.addItem("Tự động (Loa mặc định hệ thống)", userData=None)
                else:
                    self.cb_mic.addItem("Tự động (Loa mặc định hệ thống)", userData=None)
            else:
                for dev in self._mic_devices:
                    self.cb_mic.addItem(dev["name"], userData=dev.get("id", dev["name"]))

            if prefer_device is not None:
                self._select_combo_by_data(self.cb_mic, prefer_device)
            elif self.cb_mic.count() > 0:
                self.cb_mic.setCurrentIndex(0)
            self._last_device_by_mode[mode] = self.cb_mic.currentData()
            active_list = self._speaker_devices if mode == "speaker" else self._mic_devices
            matched = match_device_by_id_or_name(active_list, self._last_device_by_mode[mode])
            if matched:
                self._last_device_name_by_mode[mode] = str(matched.get("raw_name") or matched.get("name") or "")
            self.cb_mic.blockSignals(False)

        def reload_devices(
            self,
            input_devices: List[Dict],
            output_devices: List[Dict],
            speaker_devices: Optional[List[Dict]] = None,
            auto_select_headset: bool = False,
        ):
            """Cập nhật danh sách thiết bị; tự ưu tiên tai nghe khi mới kết nối và chỉ emit khi lựa chọn thực tế đổi."""
            cur_mode = self.get_input_mode()
            had_prev_mic = self.cb_mic.count() > 0
            had_prev_sink = self.cb_sink.count() > 0
            prev_effective_input = self.cb_mic.currentData() if had_prev_mic else None
            prev_effective_output = self.cb_sink.currentData() if had_prev_sink else None

            cur_input = prev_effective_input if had_prev_mic else self._last_device_by_mode.get(cur_mode)
            cur_sink = prev_effective_output if had_prev_sink else (
                self._last_output_by_mode.get(cur_mode) if self._last_output_by_mode.get(cur_mode) is not None else self._last_output_device
            )

            self._mic_devices = list(input_devices or [])
            self._output_devices = list(output_devices or [])
            self._speaker_devices = (
                list(speaker_devices)
                if speaker_devices is not None
                else extract_speaker_input_devices(self._output_devices)
            )

            cur_mic_ids = {str(d.get("id", "")) for d in self._mic_devices if d.get("id") is not None}
            cur_spk_ids = {str(d.get("id", "")) for d in self._speaker_devices if d.get("id") is not None}
            cur_out_ids = {str(d.get("id", "")) for d in self._output_devices if d.get("id") is not None}

            new_mics = [d for d in self._mic_devices if self._known_mic_ids is not None and str(d.get("id", "")) not in self._known_mic_ids]
            new_speakers = [d for d in self._speaker_devices if self._known_speaker_ids is not None and str(d.get("id", "")) not in self._known_speaker_ids]
            new_outputs = [
                d for d in self._output_devices
                if self._known_output_ids is not None
                and str(d.get("id", "")) not in self._known_output_ids
                and not _is_virtual_translator_sink(str(d.get("name", "")))
            ]

            auto_switched_headset: Optional[str] = None
            disconnected_device: Optional[str] = None

            active_in_list = self._speaker_devices if cur_mode == "speaker" else self._mic_devices
            matched_in = match_device_by_id_or_name(
                active_in_list,
                cur_input,
                self._last_device_name_by_mode.get(cur_mode),
            )
            matched_out = match_device_by_id_or_name(
                self._output_devices,
                cur_sink,
                self._last_output_name_by_mode.get(cur_mode),
            )

            # 1. Phát hiện tai nghe mới kết nối (hotplug) -> tự động chọn tai nghe
            new_headset_mic = find_preferred_headset(new_mics)
            new_headset_spk = find_preferred_headset(new_speakers)
            new_headset_out = find_preferred_headset(new_outputs)

            prefer_input_id: Optional[str] = None
            prefer_output_id: Optional[str] = None

            if auto_select_headset:
                if cur_mode == "mic":
                    if new_headset_mic is not None:
                        prefer_input_id = new_headset_mic.get("id", new_headset_mic.get("name"))
                        auto_switched_headset = str(new_headset_mic.get("raw_name") or new_headset_mic.get("name") or "")
                    elif matched_in is None:
                        fallback_hs = find_preferred_headset(self._mic_devices)
                        if fallback_hs is not None:
                            prefer_input_id = fallback_hs.get("id", fallback_hs.get("name"))
                            if cur_input is None:
                                auto_switched_headset = str(fallback_hs.get("raw_name") or fallback_hs.get("name") or "")
                else:
                    if new_headset_spk is not None:
                        prefer_input_id = new_headset_spk.get("id", new_headset_spk.get("name"))
                        auto_switched_headset = str(new_headset_spk.get("raw_name") or new_headset_spk.get("name") or "")
                    elif matched_in is None:
                        fallback_hs_spk = find_preferred_headset(self._speaker_devices)
                        if fallback_hs_spk is not None:
                            prefer_input_id = fallback_hs_spk.get("id", fallback_hs_spk.get("name"))
                            if cur_input is None:
                                auto_switched_headset = str(fallback_hs_spk.get("raw_name") or fallback_hs_spk.get("name") or "")

                    if new_headset_out is not None:
                        prefer_output_id = new_headset_out.get("id", new_headset_out.get("name"))
                        auto_switched_headset = auto_switched_headset or str(new_headset_out.get("raw_name") or new_headset_out.get("name") or "")
                    elif matched_out is None:
                        physical_outs = [d for d in self._output_devices if not _is_virtual_translator_sink(str(d.get("name", "")))]
                        fallback_hs_out = find_preferred_headset(physical_outs)
                        if fallback_hs_out is not None:
                            prefer_output_id = fallback_hs_out.get("id", fallback_hs_out.get("name"))

                # Ghi nhớ trước tai nghe cho chế độ còn lại để khi người dùng chuyển Mic <-> Loa sẽ thấy ngay
                if cur_mode == "mic":
                    if new_headset_spk is not None:
                        self._last_device_by_mode["speaker"] = new_headset_spk.get("id", new_headset_spk.get("name"))
                        self._last_device_name_by_mode["speaker"] = str(new_headset_spk.get("raw_name") or new_headset_spk.get("name") or "")
                    if new_headset_out is not None:
                        self._last_output_by_mode["speaker"] = new_headset_out.get("id", new_headset_out.get("name"))
                        self._last_output_name_by_mode["speaker"] = str(new_headset_out.get("raw_name") or new_headset_out.get("name") or "")
                elif new_headset_mic is not None:
                    self._last_device_by_mode["mic"] = new_headset_mic.get("id", new_headset_mic.get("name"))
                    self._last_device_name_by_mode["mic"] = str(new_headset_mic.get("raw_name") or new_headset_mic.get("name") or "")

            if prefer_input_id is None:
                if matched_in is not None:
                    prefer_input_id = matched_in.get("id", matched_in.get("name"))
                elif cur_input is not None and (had_prev_mic or self._known_mic_ids is not None):
                    disconnected_device = self._last_device_name_by_mode.get(cur_mode) or str(cur_input)

            if prefer_output_id is None:
                if matched_out is not None:
                    prefer_output_id = matched_out.get("id", matched_out.get("name"))
                elif cur_sink is not None and (had_prev_sink or self._known_output_ids is not None):
                    disconnected_device = disconnected_device or (self._last_output_name_by_mode.get(cur_mode) or str(cur_sink))

            self._sync_input_device_combo(prefer_device=prefer_input_id)

            self.cb_sink.blockSignals(True)
            self.cb_sink.clear()
            for dev in self._output_devices:
                self.cb_sink.addItem(dev["name"], userData=dev.get("id", dev["name"]))
            self.cb_sink.blockSignals(False)
            self._sync_output_device_combo(mode=cur_mode, prefer_output=prefer_output_id)

            self._known_mic_ids = cur_mic_ids
            self._known_speaker_ids = cur_spk_ids
            self._known_output_ids = cur_out_ids

            new_effective_input = self.cb_mic.currentData() if self.cb_mic.count() > 0 else None
            new_effective_output = self.cb_sink.currentData() if self.cb_sink.count() > 0 else None
            selection_changed = (
                (not had_prev_mic and self.cb_mic.count() > 0)
                or (not had_prev_sink and self.cb_sink.count() > 0)
                or (new_effective_input != prev_effective_input)
                or (new_effective_output != prev_effective_output)
            )
            self.last_reload_info = {
                "changed": bool(selection_changed),
                "auto_switched_headset": auto_switched_headset,
                "disconnected_device": disconnected_device,
            }
            if selection_changed:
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
            self._check_and_adjust_mt_engine(auto_switch=True)
            self._emit_settings_changed()

        def _on_tgt_changed(self):
            self.sync_mt_models()
            self.sync_tts_models()
            self.sync_voices()
            self._check_and_adjust_mt_engine(auto_switch=True)
            self._emit_settings_changed()

        def _on_asr_model_changed(self):
            self._emit_settings_changed()

        def _on_mt_model_changed(self):
            self._emit_settings_changed()

        def update_supported_languages(self, preserve_selection: bool = True):
            """
            Luôn hiển thị đầy đủ danh sách ngôn ngữ nguồn và đích bất kể model/API nào đang chọn,
            đồng thời đồng bộ các model ASR, MT, TTS và giọng đọc theo ngôn ngữ hiện tại.
            """
            if not hasattr(self, "cb_src") or not hasattr(self, "cb_tgt"):
                return

            all_codes = list(self.lang_config.SUPPORTED_LANGUAGES.keys())
            src_codes = all_codes
            tgt_codes = all_codes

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
                "input_mode": self.get_input_mode(),
                "input_dev": self.cb_mic.currentData(),
                "output_dev": self.cb_sink.currentData(),
                "asr_engine": asr_key,
                "mt_engine": mt_key,
                "tts_engine": tts_key,
                "enable_voice_translation": True
            }
else:
    class SettingsPanel: pass
