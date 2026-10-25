"""
Module M1: Điều phối toàn bộ Pipeline (Pipeline Coordinator & Session Manager)
- Quản lý vòng đời và cấu hình của toàn bộ 8 module M2 - M8.
- Quản lý phiên (session_id) và phân đoạn tuần tự (segment_id).
- Tự động hủy các tác vụ cũ khi đổi cấu hình hoặc bấm Stop.
- Đo đạc độ trễ từng bước (M2 -> M3 -> M4 -> M5 -> M6 -> M7 -> M8).
"""

import time
import uuid
import queue
import threading
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Callable, Dict, List

try:
    from PyQt6.QtCore import QThread, pyqtSignal as Signal
except ImportError:
    try:
        from PySide6.QtCore import QThread, Signal
    except ImportError:
        QThread = object
        def Signal(*args): return None

from src.core.config import AppConfig
from src.m2_capture.audio_capture import AudioCapture
from src.m3_vad.vad import VoiceActivityDetector, SpeechSegment
from src.m4_asr.whisper_asr import SpeechRecognizer
from src.m5_mt.translator import TextTranslator
from src.m6_tts.tts_engine import TextToSpeechEngine
from src.m7_scheduler.playback_scheduler import PlaybackScheduler
from src.m8_virtual_mic.virtual_audio import VirtualAudioEndpoint


class PipelineCoordinator:
    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or AppConfig()

        # Callbacks cập nhật cho giao diện người dùng
        self.on_status: Optional[Callable[[str, str], None]] = None       # (text, status_class)
        self.on_volume: Optional[Callable[[int, float], None]] = None      # (volume_pct, rms)
        self.on_vad: Optional[Callable[[str], None]] = None               # (vad_status)
        self.on_transcript: Optional[Callable[[str, str, Dict], None]] = None  # (src_text, tgt_text, metrics)
        self.on_error: Optional[Callable[[str], None]] = None             # (error_message)

        # Trạng thái phiên
        self.is_running = False
        self.is_paused = False
        self.is_muted = False
        self.current_session_id = ""

        # Lịch sử đo đạc hiệu năng (Metrics) - Reset sau mỗi câu nói
        self.latency_records: List[float] = []
        self.current_sentence_latencies: List[float] = []

        # Khởi tạo các module M2 - M8
        self._init_modules()

    def _init_modules(self):
        # M2: Thu âm
        self.capture = AudioCapture(
            sample_rate=self.config.audio.sample_rate,
            frame_duration_ms=self.config.audio.frame_duration_ms,
            channels=self.config.audio.channels,
            on_volume_callback=self._handle_volume
        )

        # M3: VAD & Phân đoạn
        self.vad = VoiceActivityDetector(
            sample_rate=self.config.audio.sample_rate,
            silence_threshold=self.config.vad.silence_threshold,
            silence_frames_limit=self.config.vad.silence_frames_limit,
            min_speech_frames=self.config.vad.min_speech_frames,
            max_duration_seconds=self.config.vad.max_segment_seconds
        )

        # M4: ASR (Sherpa-ONNX / Faster-Whisper / FunASR)
        self.asr = SpeechRecognizer(
            engine_name=self.config.asr.engine,
            model_size=self.config.asr.model_size,
            device=self.config.asr.device,
            compute_type=self.config.asr.compute_type,
            download_root=self.config.asr.download_root,
            hf_token=self.config.asr.hf_token
        )

        # M5: Dịch văn bản đa tầng (Cache -> Offline -> Cloud Pro -> Fallback)
        self.translator = TextTranslator(
            mode=self.config.mt.engine,
            azure_key=self.config.mt.azure_key,
            azure_region=self.config.mt.azure_region,
            offline_model_dir=self.config.mt.offline_model_dir,
            deepl_key=self.config.mt.deepl_key,
            libre_url=self.config.mt.libre_url,
            libre_key=self.config.mt.libre_key,
            nllb_model_dir=self.config.mt.nllb_model_dir,
            enable_cache=self.config.mt.enable_cache
        )

        # M6: TTS (Edge-TTS / gTTS)
        self.tts = TextToSpeechEngine()

        # M7: Scheduler sắp xếp thứ tự
        self.scheduler = PlaybackScheduler(
            target_sample_rate=self.config.audio.output_sample_rate,
            target_channels=2,
            on_playback_ready=self._handle_playback_ready
        )

        # M8: Endpoint Virtual Mic
        self.virtual_audio = VirtualAudioEndpoint(
            sample_rate=self.config.audio.output_sample_rate,
            channels=2,
            on_error_callback=self._handle_device_error
        )
        self.virtual_audio.ensure_pipewire_virtual_mic()

        # ThreadPoolExecutor quản lý tài nguyên xử lý nhận diện & dịch thuật
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pipeline_worker")
        self._processing_thread = None

    def _handle_volume(self, volume: int, rms: float):
        if self.on_volume:
            self.on_volume(volume, rms)

    def _handle_device_error(self, err_msg: str):
        if self.on_error:
            self.on_error(err_msg)
        self._set_status(f"Lỗi thiết bị: {err_msg}", "muted")

    def _set_status(self, text: str, state_type: str = "normal"):
        if self.on_status:
            self.on_status(text, state_type)

    def start_pipeline(self):
        """Khởi động toàn bộ pipeline xử lý âm thanh."""
        if self.is_running:
            return

        # Tạo session_id mới
        self.current_session_id = str(uuid.uuid4())[:8]
        self.is_running = True
        self.is_paused = False
        self.is_muted = False
        self.capture.set_muted(False)

        # Reset các module
        self.vad.reset()
        self.translator.clear_session()
        self.scheduler.start_session(self.current_session_id)

        # Khởi động thu âm M2
        self.capture.start(self.config.input_device)

        # Khởi động luồng phát realtime M8 passthrough trực tiếp sang Virtual Mic
        self.virtual_audio.start_stream(
            sample_rate=self.config.audio.sample_rate,
            channels=self.config.audio.channels,
            device_id=self.config.output_device
        )

        # Khởi động luồng xử lý trung tâm (M3 -> M4)
        self._processing_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._processing_thread.start()

        self._set_status("Đang thu & phát trực tiếp tới Mic ảo (Passthrough)", "streaming")
        if self.on_vad:
            self.on_vad("STANDBY")

    def pause_pipeline(self):
        """Tạm dừng thu âm và nhận diện tạm thời (giữ nguyên session hiện tại)."""
        if not self.is_running or self.is_paused:
            return
        self.is_paused = True
        self._set_status("Đang tạm dừng thu âm", "muted")
        if self.on_vad:
            self.on_vad("PAUSED")
        if self.on_volume:
            self.on_volume(0, 0.0)

    def resume_pipeline(self):
        """Tiếp tục thu âm phiên hiện tại sau khi tạm dừng."""
        if not self.is_running or not self.is_paused:
            return
        self.is_paused = False
        self._set_status("Đang thu & phát trực tiếp tới Mic ảo (Passthrough)", "streaming")
        if self.on_vad:
            self.on_vad("STANDBY")

    def stop_pipeline(self):
        """Dừng pipeline và hủy bỏ mọi tác vụ dở dang của phiên."""
        if not self.is_running:
            return

        self.is_running = False
        self.is_paused = False
        self.capture.stop()
        self.virtual_audio.stop_stream()
        self.scheduler.stop_session()
        self.current_session_id = ""

        self._set_status("Tạm dừng", "normal")
        if self.on_vad:
            self.on_vad("STANDBY")
        if self.on_volume:
            self.on_volume(0, 0.0)

    def close(self):
        """Dừng hoàn toàn pipeline và giải phóng endpoint ảo."""
        self.stop_pipeline()
        if hasattr(self, "_executor") and self._executor:
            try:
                self._executor.shutdown(wait=False)
            except Exception:
                pass
        if hasattr(self, "virtual_audio") and self.virtual_audio:
            self.virtual_audio.close()

    def toggle_mute(self) -> bool:
        """Bật/tắt trạng thái thu âm."""
        self.is_muted = not self.is_muted
        self.capture.set_muted(self.is_muted)
        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            if self.is_running:
                self._set_status("Đang phát tới Mic ảo", "streaming")
                if self.on_vad:
                    self.on_vad("STANDBY")
        return self.is_muted

    def update_config(
        self,
        src_lang: Optional[str] = None,
        tgt_lang: Optional[str] = None,
        voice: Optional[str] = None,
        volume: Optional[int] = None,
        input_dev: Optional[str] = None,
        output_dev: Optional[str] = None,
        asr_engine: Optional[str] = None,
        mt_engine: Optional[str] = None,
        azure_key: Optional[str] = None,
        azure_region: Optional[str] = None,
        deepl_key: Optional[str] = None,
        libre_url: Optional[str] = None,
        libre_key: Optional[str] = None,
        enable_voice_translation: Optional[bool] = None
    ):
        """Cập nhật cấu hình. Nếu đang chạy và đổi thiết bị, khởi động lại luồng âm thanh."""
        device_changed = (
            (input_dev is not None and input_dev != self.config.input_device) or
            (output_dev is not None and output_dev != self.config.output_device)
        )
        was_running = self.is_running and device_changed
        if was_running:
            self.stop_pipeline()

        if enable_voice_translation is not None:
            self.config.enable_voice_translation = enable_voice_translation

        if src_lang:
            self.config.src_lang = src_lang
            if hasattr(self.asr, "set_engine"):
                self.asr.set_engine(self.config.asr.engine, src_lang=src_lang)

        if tgt_lang: self.config.tgt_lang = tgt_lang
        if voice: self.config.selected_voice = voice
        if volume is not None: self.config.volume = volume
        if input_dev is not None: self.config.input_device = input_dev
        if output_dev is not None: self.config.output_device = output_dev

        if asr_engine is not None and asr_engine != self.config.asr.engine:
            self.config.asr.engine = asr_engine
            if hasattr(self.asr, "set_engine"):
                self.asr.set_engine(asr_engine, src_lang=self.config.src_lang)

        if mt_engine is not None and hasattr(self, "translator"):
            self.config.mt.engine = mt_engine
            self.translator.set_mode(mt_engine)

        if azure_key is not None or azure_region is not None:
            if azure_key is not None:
                self.config.mt.azure_key = azure_key
            if azure_region is not None:
                self.config.mt.azure_region = azure_region
            if hasattr(self, "translator"):
                self.translator.set_azure_credentials(
                    api_key=self.config.mt.azure_key,
                    region=self.config.mt.azure_region
                )

        if deepl_key is not None:
            self.config.mt.deepl_key = deepl_key
            if hasattr(self, "translator"):
                self.translator.set_deepl_credentials(api_key=deepl_key)

        if libre_url is not None or libre_key is not None:
            if libre_url is not None:
                self.config.mt.libre_url = libre_url
            if libre_key is not None:
                self.config.mt.libre_key = libre_key
            if hasattr(self, "translator"):
                self.translator.set_libre_credentials(
                    api_url=self.config.mt.libre_url,
                    api_key=self.config.mt.libre_key
                )

        # Lưu tự động cấu hình người dùng
        self.config.save_user_settings()

        if was_running:
            self.start_pipeline()

    def _worker_loop(self):
        """Vòng lặp lấy khung âm thanh M2 -> Truyền trực tiếp sang M8 (Passthrough) -> VAD M3 -> Gửi nhận diện tiếng Việt (M4)."""
        active_session = self.current_session_id

        while self.is_running and self.current_session_id == active_session:
            try:
                frame_time, pcm_frame, rms = self.capture.frame_queue.get(timeout=0.08)
            except queue.Empty:
                continue

            # Khi đang tạm dừng tạm thời: phát silent frame sang mic ảo và bỏ qua VAD / Whisper
            if self.is_paused:
                silent_frame = np.zeros_like(pcm_frame)
                self.virtual_audio.write_stream(silent_frame, volume_pct=0)
                continue

            # Chuyển trực tiếp âm thanh thu được từ M2 ra M8 (Realtime Passthrough)
            if self.is_muted:
                silent_frame = np.zeros_like(pcm_frame)
                self.virtual_audio.write_stream(silent_frame, volume_pct=0)
            else:
                self.virtual_audio.write_stream(pcm_frame, volume_pct=self.config.volume)

            # M3: VAD Phân đoạn
            segment, vad_state = self.vad.process_frame(
                frame_time=frame_time,
                pcm_frame=pcm_frame,
                rms=rms,
                session_id=active_session
            )

            # Thu thập độ trễ các frame trong câu nói hiện tại
            frame_latency = max(0.0, time.time() - frame_time)
            if vad_state == "SPEECH DETECTED":
                self.current_sentence_latencies.append(frame_latency)

            if self.on_vad and not self.is_muted:
                self.on_vad(vad_state)

            if segment is not None:
                # Đưa đoạn âm thanh vào xử lý nhận diện (M4) trong pool kiểm soát luồng
                sentence_latencies = list(self.current_sentence_latencies)
                self.current_sentence_latencies = []
                self._executor.submit(
                    self._process_segment_pipeline,
                    segment,
                    active_session,
                    sentence_latencies
                )

    def _process_segment_pipeline(
        self,
        segment: SpeechSegment,
        session_id: str,
        sentence_latencies: Optional[List[float]] = None
    ):
        """
        Nhận diện âm thanh từ M2 & M3 qua M4 (Sherpa-ONNX / Faster-Whisper),
        dịch qua M5 và tùy chọn tổng hợp TTS (M6) phát vào scheduler (M7).
        Đo độ trễ P90 độc lập và reset sau mỗi câu nói.
        """
        if not self.is_running or session_id != self.current_session_id:
            self.scheduler.skip_segment(session_id, segment.segment_id)
            return

        # M4: ASR (Nhận diện giọng nói)
        src_text, asr_duration = self.asr.transcribe(
            audio_pcm=segment.audio_pcm,
            sample_rate=segment.sample_rate,
            language=self.config.src_lang
        )

        if not src_text.strip() or session_id != self.current_session_id:
            self.scheduler.skip_segment(session_id, segment.segment_id)
            return

        # M5: Dịch văn bản thời gian thực (Machine Translation)
        tgt_text, trans_duration = self.translator.translate(
            text=src_text,
            src_lang=self.config.src_lang,
            tgt_lang=self.config.tgt_lang
        )

        if session_id != self.current_session_id:
            self.scheduler.skip_segment(session_id, segment.segment_id)
            return

        # Nếu không dịch được (ví dụ khi không có kết nối mạng), giữ nguyên câu gốc
        if not tgt_text or not tgt_text.strip():
            tgt_text = src_text

        # M6 & M7: Tổng hợp giọng nói TTS và lập lịch phát ra mic ảo
        tts_duration = 0.0
        if getattr(self.config, "enable_voice_translation", False) and tgt_text.strip():
            try:
                tts_pcm, tts_sr, tts_dur = self.tts.synthesize(
                    text=tgt_text,
                    lang=self.config.tgt_lang,
                    voice_id=self.config.selected_voice
                )
                tts_duration = tts_dur
                if len(tts_pcm) > 0 and session_id == self.current_session_id:
                    self.scheduler.submit_segment(
                        session_id=session_id,
                        segment_id=segment.segment_id,
                        audio_pcm=tts_pcm,
                        sample_rate=tts_sr,
                        volume_pct=self.config.volume
                    )
                else:
                    self.scheduler.skip_segment(session_id, segment.segment_id)
            except Exception:
                self.scheduler.skip_segment(session_id, segment.segment_id)
        else:
            self.scheduler.skip_segment(session_id, segment.segment_id)

        # Đo đạc độ trễ đầu cuối cho câu nói này (từ lúc kết thúc âm thanh đến khi dịch xong)
        raw_e2e = time.time() - segment.end_time
        if raw_e2e < 0 or raw_e2e > 3600:
            end_to_end_latency = round(asr_duration + trans_duration + tts_duration + 0.05, 3)
        else:
            end_to_end_latency = round(raw_e2e, 3)

        # Tập hợp các mốc đo độ trễ của riêng câu nói này (bao gồm frame, ASR, Translation, TTS, E2E)
        latencies_for_sentence = list(sentence_latencies or self.current_sentence_latencies or [])
        latencies_for_sentence.append(asr_duration)
        latencies_for_sentence.append(trans_duration)
        if tts_duration > 0:
            latencies_for_sentence.append(tts_duration)
        latencies_for_sentence.append(end_to_end_latency)

        # Tính P90 riêng cho câu nói này (reset sau mỗi câu nói)
        p90_latency = float(np.percentile(latencies_for_sentence, 90)) if latencies_for_sentence else end_to_end_latency

        # Reset bộ nhớ độ trễ lịch sử để câu nói tiếp theo đo độc lập hoàn toàn
        self.current_sentence_latencies = []
        self.latency_records = [end_to_end_latency]

        mt_engine_name = getattr(self.translator, "active_engine_name", "Dịch M5")

        metrics = {
            "segment_id": segment.segment_id,
            "wait_time": round(segment.segmentation_wait_time, 3),
            "asr_duration": round(asr_duration, 3),
            "trans_duration": round(trans_duration, 3),
            "mt_engine": mt_engine_name,
            "tts_duration": round(tts_duration, 3),
            "latency_e2e": round(end_to_end_latency, 3),
            "p90_latency": round(p90_latency, 3),
            "p95_latency": round(p90_latency, 3)
        }

        # Cập nhật kết quả lên UI: Văn bản gốc (ASR M4) và Bản dịch (M5)
        if self.on_transcript and session_id == self.current_session_id:
            self.on_transcript(src_text, tgt_text, metrics)

    def _handle_playback_ready(self, segment_id: int, pcm_to_play: np.ndarray, duration: float):
        """M8: Nhận âm thanh tuần tự từ M7 và phát ra endpoint micro ảo."""
        if not self.is_running:
            return
        self.virtual_audio.play_pcm(
            pcm_data=pcm_to_play,
            duration_sec=duration,
            device_id=self.config.output_device
        )


class ModelDownloadWorker(QThread):
    """
    Luồng chạy ngầm phụ trách tải mô hình ngoại tuyến Argos theo nhu cầu.
    Không làm đơ hay giật giao diện chính (UI Thread).
    """
    progress_status = Signal(str)
    finished = Signal(bool, str)

    def __init__(self, translator: TextTranslator, src_lang: str, tgt_lang: str):
        super().__init__()
        self.translator = translator
        self.src_lang = src_lang
        self.tgt_lang = tgt_lang

    def run(self):
        try:
            success = self.translator.ensure_model_downloaded(
                self.src_lang,
                self.tgt_lang,
                progress_callback=self._emit_status
            )
            if success:
                self.finished.emit(True, f"Đã tải và cài đặt xong mô hình {self.src_lang} ➔ {self.tgt_lang}.")
            else:
                self.finished.emit(False, f"Không tìm thấy gói tải khả dụng cho {self.src_lang} ➔ {self.tgt_lang}.")
        except Exception as e:
            self.finished.emit(False, f"Lỗi trong quá trình tải: {str(e)}")

    def _emit_status(self, msg: str):
        if hasattr(self, "progress_status") and self.progress_status:
            self.progress_status.emit(msg)


