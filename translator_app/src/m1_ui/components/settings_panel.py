

from typing import Dict, List, Optional
try:
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
    from PyQt6.QtCore import Qt, pyqtSignal as Signal
    from PyQt6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor
    from qfluentwidgets import (
        CardWidget, SubtitleLabel, CaptionLabel, StrongBodyLabel,
        ComboBox, Slider, PrimaryPushButton, PushButton,
        TransparentToolButton, FluentIcon as FIF,
        InfoBar, InfoBarPosition, isDarkTheme, ProgressBar
    )
    PYQT6_AVAILABLE = True
except ImportError:
    try:
        from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
        from PySide6.QtCore import Qt, Signal
        from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor
        from qfluentwidgets import (
            CardWidget, SubtitleLabel, CaptionLabel, StrongBodyLabel,
            ComboBox, Slider, PrimaryPushButton, PushButton,
            TransparentToolButton, FluentIcon as FIF,
            InfoBar, InfoBarPosition, isDarkTheme, ProgressBar
        )
        PYQT6_AVAILABLE = True
    except ImportError:
        PYQT6_AVAILABLE = False

from src.m1_ui.styles import THEME_PALETTE, get_theme_palette

Qt_Horizontal = getattr(Qt.Orientation, "Horizontal", getattr(Qt, "Horizontal", None))
Font_Bold = getattr(QFont.Weight, "Bold", getattr(QFont, "Bold", 75))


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
        """Khung Cột Trái Fluent 275px chuẩn thiết kế translator.py."""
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
        azure_config_requested = Signal()

        def __init__(self, initial_volume: int = 80, parent=None):
            super().__init__(parent)
            self.initial_volume = initial_volume
            self._voice_map: Dict[str, List[Dict[str, str]]] = {}
            self.current_theme = "dark"
            self.recorder_state = "idle"  # "idle" | "recording" | "paused"
            self.is_streaming = False
            self.is_muted = False
            self._init_ui()

        def _init_ui(self):
            self.setFixedWidth(275)
            left_layout = QVBoxLayout(self)
            left_layout.setContentsMargins(12, 10, 12, 10)
            left_layout.setSpacing(5)

            # Cỡ chữ nhỏ gọn gàng chuẩn (11px)
            f_title = QFont("Roboto", 10, Font_Bold)
            f_label = QFont("Roboto", 8)
            f_label.setPixelSize(11)
            weight_med = getattr(QFont.Weight, "Medium", getattr(QFont, "Medium", 500))
            f_label.setWeight(weight_med)

            f_ctrl = QFont("Roboto", 8)
            f_ctrl.setPixelSize(11)

            f_btn = QFont("Roboto", 8)
            f_btn.setPixelSize(11)
            f_btn.setWeight(weight_med)

            # Tiêu đề Cột Trái
            self.lbl_left_title = SubtitleLabel("Cấu hình & Điều khiển")
            self.lbl_left_title.setFont(f_title)
            self.lbl_panel_title = self.lbl_left_title
            left_layout.addWidget(self.lbl_left_title)
            left_layout.addSpacing(1)

            CTRL_HEIGHT = 26
            TOOL_BTN_SIZE = 22
            ACTION_BTN_HEIGHT = 27

            # 1. Microphone thu (M2) - Dòng 1: Label + Nút quét / Dòng 2: ComboBox
            mic_hdr = QHBoxLayout()
            mic_hdr.setContentsMargins(0, 0, 0, 0)
            self.lbl_mic = CaptionLabel("MICROPHONE THU (M2):")
            self.lbl_mic.setFont(f_label)
            self.btn_refresh_devices = TransparentToolButton(FIF.SYNC)
            self.btn_refresh_devices.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_refresh_devices.setToolTip("Quét lại thiết bị Microphone & PipeWire (F5)")
            self.btn_refresh_devices.clicked.connect(self.refresh_devices_clicked.emit)
            mic_hdr.addWidget(self.lbl_mic)
            mic_hdr.addStretch()
            mic_hdr.addWidget(self.btn_refresh_devices)
            left_layout.addLayout(mic_hdr)

            self.cb_mic = ComboBox()
            self.cb_mic.setFont(f_ctrl)
            self.cb_mic.setFixedHeight(CTRL_HEIGHT)
            self.cb_mic.currentIndexChanged.connect(self._emit_settings_changed)
            left_layout.addWidget(self.cb_mic)

            # 2. Mic ảo PipeWire (M8) - Dòng 1: Label / Dòng 2: ComboBox
            self.lbl_sink = CaptionLabel("MIC ẢO PIPEWIRE (M8):")
            self.lbl_sink.setFont(f_label)
            left_layout.addWidget(self.lbl_sink)

            self.cb_sink = ComboBox()
            self.cb_sink.setFont(f_ctrl)
            self.cb_sink.setFixedHeight(CTRL_HEIGHT)
            self.cb_sink.currentIndexChanged.connect(self._emit_settings_changed)
            left_layout.addWidget(self.cb_sink)

            # 3. Cặp ngôn ngữ - Dòng 1: Label / Dòng 2: Src + Swap + Tgt
            self.lbl_lang = CaptionLabel("CẶP NGÔN NGỮ:")
            self.lbl_lang.setFont(f_label)
            left_layout.addWidget(self.lbl_lang)

            lang_row = QHBoxLayout()
            lang_row.setSpacing(4)
            self.cb_src = ComboBox()
            self.cb_src.setFont(f_ctrl)
            self.cb_src.setFixedHeight(CTRL_HEIGHT)
            src_languages = [
                ("Tiếng Việt (vi)", "vi"),
                ("English (en)", "en"),
                ("日本語 (ja)", "ja"),
                ("中文 (zh)", "zh"),
                ("한국어 (ko)", "ko"),
                ("Français (fr)", "fr"),
                ("Deutsch (de)", "de"),
                ("Español (es)", "es"),
                ("Русский (ru)", "ru")
            ]
            for label, code in src_languages:
                self.cb_src.addItem(label, userData=code)
            self.cb_src.currentIndexChanged.connect(self._on_src_changed)

            self.btn_swap = TransparentToolButton(FIF.SYNC)
            self.btn_swap.setFixedSize(24, CTRL_HEIGHT)
            self.btn_swap.setToolTip("Đảo chiều ngôn ngữ (Ctrl+T)")
            self.btn_swap.clicked.connect(self.swap_languages)

            self.cb_tgt = ComboBox()
            self.cb_tgt.setFont(f_ctrl)
            self.cb_tgt.setFixedHeight(CTRL_HEIGHT)
            tgt_languages = [
                ("English (en)", "en"),
                ("Tiếng Việt (vi)", "vi"),
                ("日本語 (ja)", "ja"),
                ("中文 (zh)", "zh"),
                ("한국어 (ko)", "ko"),
                ("Français (fr)", "fr"),
                ("Deutsch (de)", "de"),
                ("Español (es)", "es"),
                ("Русский (ru)", "ru")
            ]
            for label, code in tgt_languages:
                self.cb_tgt.addItem(label, userData=code)
            self.cb_tgt.currentIndexChanged.connect(self._on_tgt_changed)

            lang_row.addWidget(self.cb_src, 1)
            lang_row.addWidget(self.btn_swap, 0)
            lang_row.addWidget(self.cb_tgt, 1)
            left_layout.addLayout(lang_row)

            # 4. Mô hình nhận diện (ASR M4) - Dòng 1: Label / Dòng 2: ComboBox
            self.lbl_asr = CaptionLabel("MÔ HÌNH NHẬN DIỆN (ASR M4):")
            self.lbl_asr.setFont(f_label)
            left_layout.addWidget(self.lbl_asr)

            self.cb_asr_model = ComboBox()
            self.cb_asr_model.setFont(f_ctrl)
            self.cb_asr_model.setFixedHeight(CTRL_HEIGHT)
            self.cb_asr_model.addItem("Tự động (Tối ưu theo ngôn ngữ)", userData="auto")
            self.cb_asr_model.addItem("Sherpa Zipformer (Tiếng Việt)", userData="sherpa_zipformer")
            self.cb_asr_model.addItem("Sherpa SenseVoice (Đa ngữ)", userData="sherpa_sensevoice")
            self.cb_asr_model.addItem("Faster-Whisper (OpenAI Whisper)", userData="faster_whisper")
            self.cb_asr_model.addItem("FunASR-ONNX (SenseVoice Alibaba)", userData="funasr_onnx")
            self.cb_asr_model.currentIndexChanged.connect(self._emit_settings_changed)
            left_layout.addWidget(self.cb_asr_model)

            # 4.5. Mô hình dịch thuật (MT M5) - Dòng 1: Label + Tải + Cấu hình / Dòng 2: ComboBox
            mt_hdr = QHBoxLayout()
            mt_hdr.setContentsMargins(0, 0, 0, 0)
            self.lbl_mt = CaptionLabel("MÔ HÌNH DỊCH THUẬT (MT M5):")
            self.lbl_mt.setFont(f_label)

            self.btn_download_model = TransparentToolButton(FIF.DOWNLOAD)
            self.btn_download_model.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_download_model.setToolTip("Tải gói mô hình ngoại tuyến cho cặp ngôn ngữ đang chọn")
            self.btn_download_model.clicked.connect(self._on_download_model_clicked)

            self.btn_azure_config = TransparentToolButton(FIF.SETTING)
            self.btn_azure_config.setFixedSize(TOOL_BTN_SIZE, TOOL_BTN_SIZE)
            self.btn_azure_config.setToolTip("Cấu hình API Dịch Thuật Đám Mây (Azure, DeepL, LibreTranslate)")
            self.btn_azure_config.clicked.connect(self.azure_config_requested.emit)

            mt_hdr.addWidget(self.lbl_mt)
            mt_hdr.addStretch()
            mt_hdr.addWidget(self.btn_download_model)
            mt_hdr.addWidget(self.btn_azure_config)
            left_layout.addLayout(mt_hdr)

            self.cb_mt_model = ComboBox()
            self.cb_mt_model.setFont(f_ctrl)
            self.cb_mt_model.setFixedHeight(CTRL_HEIGHT)
            self.cb_mt_model.addItem("Tự động (Cache ➔ Offline ➔ Cloud)", userData="auto")
            self.cb_mt_model.addItem("Argos Translate (Offline vi <-> en)", userData="argos")
            self.cb_mt_model.addItem("NLLB-200 INT8 (Offline 200+ ngôn ngữ)", userData="nllb")
            self.cb_mt_model.addItem("Bergamot Translator (Cục bộ)", userData="bergamot")
            self.cb_mt_model.addItem("Azure Translator (Cloud F0)", userData="azure")
            self.cb_mt_model.addItem("DeepL Translator (Cloud Free)", userData="deepl")
            self.cb_mt_model.addItem("LibreTranslate API (Tự do/Cục bộ)", userData="libre")
            self.cb_mt_model.addItem("Google Translate API (Online)", userData="google_api")
            self.cb_mt_model.currentIndexChanged.connect(self._on_mt_model_changed)
            left_layout.addWidget(self.cb_mt_model)

            # Nhãn trạng thái/cảnh báo tương thích ngôn ngữ cho MT
            self.lbl_mt_status = CaptionLabel("")
            self.lbl_mt_status.setFont(f_label)
            self.lbl_mt_status.setWordWrap(True)
            self.lbl_mt_status.setVisible(False)
            left_layout.addWidget(self.lbl_mt_status)

            # Thanh tiến trình và nhãn trạng thái khi tải model
            self.dl_progress = ProgressBar()
            self.dl_progress.setFixedHeight(4)
            self.dl_progress.setVisible(False)
            left_layout.addWidget(self.dl_progress)

            self.lbl_dl_status = CaptionLabel("")
            self.lbl_dl_status.setFont(f_label)
            self.lbl_dl_status.setWordWrap(True)
            self.lbl_dl_status.setVisible(False)
            left_layout.addWidget(self.lbl_dl_status)

            # 5. Giọng đọc TTS (M6) - Dòng 1: Label / Dòng 2: ComboBox
            self.lbl_voice = CaptionLabel("GIỌNG ĐỌC (TTS M6):")
            self.lbl_voice.setFont(f_label)
            left_layout.addWidget(self.lbl_voice)

            self.cb_voice = ComboBox()
            self.cb_voice.setFont(f_ctrl)
            self.cb_voice.setFixedHeight(CTRL_HEIGHT)
            self.cb_voice.currentIndexChanged.connect(self._emit_settings_changed)
            left_layout.addWidget(self.cb_voice)

            # 6. Âm lượng Mic ảo - Dòng 1: Label + % / Dòng 2: Slider
            vol_hdr = QHBoxLayout()
            vol_hdr.setContentsMargins(0, 0, 0, 0)
            self.lbl_vol_title = CaptionLabel("ÂM LƯỢNG MIC ẢO:")
            self.lbl_vol_title.setFont(f_label)
            self.lbl_vol_val = StrongBodyLabel(f"{self.initial_volume}%")
            self.lbl_vol_val.setFont(f_ctrl)
            vol_hdr.addWidget(self.lbl_vol_title)
            vol_hdr.addStretch()
            vol_hdr.addWidget(self.lbl_vol_val)
            left_layout.addLayout(vol_hdr)

            self.slider_vol = Slider(Qt_Horizontal)
            self.slider_vol.setRange(0, 100)
            self.slider_vol.setValue(self.initial_volume)
            self.slider_vol.setFixedHeight(18)
            self.slider_vol.valueChanged.connect(self._on_vol_changed)
            left_layout.addWidget(self.slider_vol)

            left_layout.addStretch(1)

            # 7. Cụm nút điều khiển tinh chỉnh (Kích thước nút nhỏ gọn vừa vặn)
            ctrl_box = QVBoxLayout()
            ctrl_box.setSpacing(5)
            ctrl_box.setContentsMargins(0, 2, 0, 0)

            # Hàng 1: Play/Pause và Stop
            row_playback = QHBoxLayout()
            row_playback.setSpacing(5)

            self.btn_start = PrimaryPushButton(FIF.PLAY, "Bắt đầu")
            self.btn_start.setFont(f_btn)
            self.btn_start.setFixedHeight(ACTION_BTN_HEIGHT)
            self.btn_start.setToolTip("Bắt đầu thu âm / Tạm dừng tạm thời (Play / Pause)")
            self.btn_start.clicked.connect(self._on_start_clicked)

            self.btn_stop = PushButton(get_stop_icon(), "Dừng")
            self.btn_stop.setFont(f_btn)
            self.btn_stop.setFixedHeight(ACTION_BTN_HEIGHT)
            self.btn_stop.setToolTip("Dừng hẳn bản ghi hiện tại và tạo bản ghi mới (Stop)")
            self.btn_stop.setEnabled(False)
            self.btn_stop.clicked.connect(self._on_stop_clicked)

            row_playback.addWidget(self.btn_start, 1)
            row_playback.addWidget(self.btn_stop, 1)
            ctrl_box.addLayout(row_playback)

            # Hàng 2: Micro và Save
            row_actions = QHBoxLayout()
            row_actions.setSpacing(5)

            self.btn_mute = PushButton(FIF.MICROPHONE, "Tắt Mic")
            self.btn_mute.setFont(f_btn)
            self.btn_mute.setFixedHeight(ACTION_BTN_HEIGHT)
            self.btn_mute.setToolTip("Bật / Tắt Microphone (Micro)")
            self.btn_mute.clicked.connect(self.mute_clicked.emit)

            self.btn_save = PushButton(FIF.SAVE, "Lưu record")
            self.btn_save.setFont(f_btn)
            self.btn_save.setFixedHeight(ACTION_BTN_HEIGHT)
            self.btn_save.setToolTip("Lưu lại bản ghi nhật ký âm thanh & văn bản (Save - Ctrl+S)")
            self.btn_save.clicked.connect(self.save_record_clicked.emit)

            row_actions.addWidget(self.btn_mute, 1)
            row_actions.addWidget(self.btn_save, 1)
            ctrl_box.addLayout(row_actions)

            left_layout.addLayout(ctrl_box)

            # Thuộc tính tương thích ngược
            self.btn_toggle = self.btn_start
            self.btn_clear = PushButton(FIF.DELETE, "Xóa")
            self.btn_clear.setFont(f_btn)
            self.btn_clear.setFixedHeight(ACTION_BTN_HEIGHT)
            self.btn_theme = PushButton(FIF.BRUSH, "Giao diện: Tối")
            self.btn_theme.setFont(f_btn)
            self.btn_theme.setFixedHeight(ACTION_BTN_HEIGHT)
            self.btn_theme_toggle = self.btn_theme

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
            """
            Cập nhật trạng thái cụm nút điều khiển:
            - 'idle': Sẵn sàng thu âm mới -> btn_start: 'Bắt đầu' (Play), btn_stop: disabled
            - 'recording': Đang thu âm -> btn_start: 'Tạm dừng' (Pause), btn_stop: enabled
            - 'paused': Đang tạm dừng tạm thời -> btn_start: 'Tiếp tục' (Play), btn_stop: enabled
            """
            self.recorder_state = state
            if state == "recording":
                self.is_streaming = True
                self.btn_start.setText("Tạm dừng")
                self.btn_start.setIcon(FIF.PAUSE)
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(True)
            elif state == "paused":
                self.is_streaming = True
                self.btn_start.setText("Tiếp tục")
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(True)
            else:  # idle / stopped
                self.recorder_state = "idle"
                self.is_streaming = False
                self.btn_start.setText("Bắt đầu")
                self.btn_start.setIcon(FIF.PLAY)
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(False)

        def set_running_state(self, is_running: bool):
            """Hàm tương thích ngược."""
            self.set_recorder_state("recording" if is_running else "idle")

        def set_theme(self, theme_name: str):
            """Cập nhật style Cột Trái theo theme."""
            self.current_theme = theme_name.lower()
            pal = get_theme_palette(self.current_theme)

            if hasattr(self, "btn_theme") and self.btn_theme:
                if self.current_theme == "light":
                    self.btn_theme.setText("Giao diện: Sáng")
                else:
                    self.btn_theme.setText("Giao diện: Tối")

            self.lbl_vol_val.setStyleSheet(f"color: {pal['accent']}; font-weight: bold;")

        def set_muted_state(self, is_muted: bool):
            """Cập nhật nút khi bật/tắt micro."""
            self.is_muted = is_muted
            if is_muted:
                self.btn_mute.setText("Bật Mic")
                self.btn_mute.setIcon(FIF.MUTE)
            else:
                self.btn_mute.setText("Tắt Mic")
                self.btn_mute.setIcon(FIF.MICROPHONE)

        def _get_lang_code(self, combo: ComboBox) -> str:
            data = combo.currentData()
            if data:
                return str(data)
            text = combo.currentText()
            return text.split("(")[-1].replace(")", "").strip()

        def set_voice_map(self, voice_map: Dict[str, List[Dict[str, str]]]):
            """Thiết lập danh mục giọng đọc theo ngôn ngữ."""
            self._voice_map = voice_map
            self.sync_voices()

        def sync_voices(self):
            """Làm mới danh sách giọng đọc dựa trên mã ngôn ngữ đích hiện tại."""
            tgt_code = self._get_lang_code(self.cb_tgt)
            self.cb_voice.blockSignals(True)
            self.cb_voice.clear()
            voices = self._voice_map.get(tgt_code, [])
            if not voices:
                # Danh mục mặc định nếu chưa nạp voice map
                default_voices = {
                    "vi": [
                        {"name": "Edge-TTS - HoaiMy (Nữ)", "id": "vi-VN-HoaiMyNeural"},
                        {"name": "Edge-TTS - NamMinh (Nam)", "id": "vi-VN-NamMinhNeural"}
                    ],
                    "en": [
                        {"name": "Neural - Nữ (Jenny Multilingual)", "id": "en-US-JennyMultilingualNeural"},
                        {"name": "Neural - Nam (Guy Natural)", "id": "en-US-GuyNeural"}
                    ],
                    "ja": [
                        {"name": "Neural - Nữ (Nanami)", "id": "ja-JP-NanamiNeural"},
                        {"name": "Neural - Nam (Keita)", "id": "ja-JP-KeitaNeural"}
                    ]
                }
                voices = default_voices.get(tgt_code, [
                    {"name": "Neural - Nữ (Jenny Multilingual)", "id": "en-US-JennyMultilingualNeural"}
                ])

            for v in voices:
                self.cb_voice.addItem(v["name"], userData=v["id"])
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

            self.sync_voices()
            self._check_and_adjust_mt_engine(auto_switch=True)
            self.language_swapped.emit(new_src, new_tgt)
            self._emit_settings_changed()

        def reset_defaults(self):
            """Khôi phục cài đặt mặc định."""
            self.cb_src.setCurrentIndex(0)  # vi
            self.cb_tgt.setCurrentIndex(0)  # en
            self.slider_vol.setValue(80)
            self.sync_voices()
            self._emit_settings_changed()

        def _on_src_changed(self):
            src_code = self._get_lang_code(self.cb_src)
            tgt_code = self._get_lang_code(self.cb_tgt)
            self._check_and_adjust_mt_engine(auto_switch=True)
            self.language_swapped.emit(src_code, tgt_code)
            self._emit_settings_changed()

        def _on_tgt_changed(self):
            self.sync_voices()
            src_code = self._get_lang_code(self.cb_src)
            tgt_code = self._get_lang_code(self.cb_tgt)
            self._check_and_adjust_mt_engine(auto_switch=True)
            self.language_swapped.emit(src_code, tgt_code)
            self._emit_settings_changed()

        def _on_mt_model_changed(self):
            self._check_and_adjust_mt_engine(auto_switch=True)
            self._emit_settings_changed()

        def _check_and_adjust_mt_engine(self, auto_switch: bool = True) -> bool:
            """
            Kiểm tra tính tương thích của model dịch với cặp ngôn ngữ được chọn.
            Nếu không tương thích: Tự động chuyển đổi sang model phù hợp và thông báo rõ.
            """
            if not hasattr(self, "cb_mt_model"):
                return True

            src = self._get_lang_code(self.cb_src)
            tgt = self._get_lang_code(self.cb_tgt)
            mt_key = self.cb_mt_model.currentData() or "auto"
            is_vi_pair = (src == "vi" or tgt == "vi")

            if mt_key == "deepl" and is_vi_pair:
                if hasattr(self, "lbl_mt_status"):
                    self.lbl_mt_status.setVisible(True)
                    self.lbl_mt_status.setText("⚠️ DeepL chưa hỗ trợ tiếng Việt ('vi'). Tự động chuyển sang mô hình tương thích.")
                    self.lbl_mt_status.setStyleSheet("color: #f59e0b; font-size: 11px;")
                if auto_switch:
                    fallback = "argos" if ((src == "vi" and tgt == "en") or (src == "en" and tgt == "vi")) else "auto"
                    self.set_mt_engine(fallback)
                return False

            elif mt_key == "bergamot" and is_vi_pair:
                if hasattr(self, "lbl_mt_status"):
                    self.lbl_mt_status.setVisible(True)
                    self.lbl_mt_status.setText("⚠️ Bergamot hiện chưa hỗ trợ tiếng Việt. Tự động chuyển sang mô hình tương thích.")
                    self.lbl_mt_status.setStyleSheet("color: #f59e0b; font-size: 11px;")
                if auto_switch:
                    fallback = "argos" if ((src == "vi" and tgt == "en") or (src == "en" and tgt == "vi")) else "auto"
                    self.set_mt_engine(fallback)
                return False

            elif mt_key == "argos" and not ((src == "vi" and tgt == "en") or (src == "en" and tgt == "vi")):
                if hasattr(self, "lbl_mt_status"):
                    self.lbl_mt_status.setVisible(True)
                    self.lbl_mt_status.setText(f"ℹ️ Cặp ({src} ➔ {tgt}) cần bấm 'Tải Offline' hoặc chọn chế độ Tự động.")
                    self.lbl_mt_status.setStyleSheet("color: #38bdf8; font-size: 11px;")
                return True

            else:
                if hasattr(self, "lbl_mt_status"):
                    self.lbl_mt_status.setVisible(False)
                    self.lbl_mt_status.setText("")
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

            return {
                "src_lang": self._get_lang_code(self.cb_src),
                "tgt_lang": self._get_lang_code(self.cb_tgt),
                "voice": self.cb_voice.currentData(),
                "volume": self.slider_vol.value(),
                "input_dev": self.cb_mic.currentData(),
                "output_dev": self.cb_sink.currentData(),
                "asr_engine": asr_key,
                "mt_engine": mt_key
            }
else:
    class SettingsPanel: pass
