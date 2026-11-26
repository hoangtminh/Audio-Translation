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
import logging
import threading
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Callable, Dict, List

logger = logging.getLogger("Controller")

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
from src.m4_asr.text_postprocessor import ASRTextPostProcessor
from src.m5_mt.translator import TextTranslator
from src.m6_tts.tts_engine import TextToSpeechEngine
from src.m7_scheduler.playback_scheduler import PlaybackScheduler
from src.m8_virtual_mic.virtual_audio import VirtualAudioEndpoint
from src.m9_summary.gemini_summarizer import GeminiSummarizer, ConversationSummaryManager


class PipelineCoordinator:
    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or AppConfig()

        # Callbacks cập nhật cho giao diện người dùng
        self.on_status: Optional[Callable[[str, str], None]] = None       # (text, status_class)
        self.on_volume: Optional[Callable[[int, float], None]] = None      # (volume_pct, rms)
        self.on_vad: Optional[Callable[[str], None]] = None               # (vad_status)
        self.on_transcript: Optional[Callable[[str, str, Dict], None]] = None  # (src_text, tgt_text, metrics)
        self.on_partial_transcript: Optional[Callable[[str, str], None]] = None  # (stage, preview_text)
        self.on_error: Optional[Callable[[str], None]] = None             # (error_message)
        self.on_summary: Optional[Callable[[str, Dict], None]] = None      # (summary_text, metadata)
        self.on_summary_status: Optional[Callable[[str, str], None]] = None # (status_text, state_type)

        # Trạng thái phiên
        self.is_running = False
        self.is_paused = False
        self.is_muted = False
        self.is_passthrough = False
        self.current_session_id = ""
        self._state_lock = threading.RLock()

        # Lịch sử đo đạc hiệu năng (Metrics) - Reset sau mỗi câu nói
        self.latency_records: List[float] = []
        self.current_sentence_latencies: List[float] = []

        # Khởi tạo các module M2 - M8
        self._init_modules()

    def _init_modules(self):
        # M2: Thu âm (tích hợp bộ khử vọng Full-Duplex)
        self.capture = AudioCapture(
            sample_rate=self.config.audio.sample_rate,
            frame_duration_ms=self.config.audio.frame_duration_ms,
            channels=self.config.audio.channels,
            high_pass_filter=getattr(self.config.audio, "high_pass_filter", 80),
            on_volume_callback=self._handle_volume
        )
        if hasattr(self.capture, "echo_canceller"):
            self.capture.echo_canceller.enabled = bool(getattr(self.config, "enable_echo_cancellation", True))

        # M3: VAD & Phân đoạn (Dynamic Silence Hangover + Soft-split)
        self.vad = VoiceActivityDetector(
            sample_rate=self.config.audio.sample_rate,
            silence_threshold=self.config.vad.silence_threshold,
            silence_frames_limit=self.config.vad.silence_frames_limit,
            min_speech_frames=self.config.vad.min_speech_frames,
            max_duration_seconds=self.config.vad.max_segment_seconds,
            min_chunk_duration=getattr(self.config.vad, "min_chunk_duration", 1.0),
            micropause_frames_limit=getattr(self.config.vad, "micropause_frames_limit", 10),
            pre_speech_frames=self.config.vad.pre_speech_frames,
            dynamic_hangover=getattr(self.config.vad, "dynamic_hangover", True),
            hangover_early_ms=getattr(self.config.vad, "hangover_early_ms", 700),
            hangover_mid_ms=getattr(self.config.vad, "hangover_mid_ms", 400),
            hangover_ceil_ms=getattr(self.config.vad, "hangover_ceil_ms", 180),
            soft_split_window_sec=getattr(self.config.vad, "soft_split_window_sec", 2.0),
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

        # M4.5: Chuẩn hóa dấu câu & viết hoa/thường đa ngữ (88 ngôn ngữ) sau ASR
        self.asr_postprocessor = ASRTextPostProcessor(
            mode=getattr(self.config.asr, "postprocess_mode", "auto"),
            restore_punctuation=bool(getattr(self.config.asr, "restore_punctuation", True)),
            restore_casing=bool(getattr(self.config.asr, "restore_casing", True)),
            num_threads=getattr(self.config.asr, "num_threads", 2),
        )

        # M5: Dịch văn bản đa tầng (Cache -> Offline -> Cloud Pro -> Fallback)
        self.translator = TextTranslator(
            mode=self.config.mt.engine,
            offline_model_dir=self.config.mt.offline_model_dir,
            deepl_key=self.config.mt.deepl_key,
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

        # M8: Endpoint Virtual Mic & cấu hình khử vọng PipeWire WebRTC AEC
        self.virtual_audio = VirtualAudioEndpoint(
            sample_rate=self.config.audio.output_sample_rate,
            channels=2,
            on_error_callback=self._handle_device_error
        )
        self.virtual_audio.ensure_pipewire_virtual_mic()
        if getattr(self.config, "enable_echo_cancellation", True) and hasattr(self.virtual_audio, "ensure_pipewire_echo_cancel"):
            self.virtual_audio.ensure_pipewire_echo_cancel()

        # ThreadPoolExecutor quản lý tài nguyên xử lý nhận diện & dịch thuật
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pipeline_worker")
        self._processing_thread = None
        self._passthrough_thread = None
        self._playback_queue = queue.Queue()
        self._playback_thread = None

        # Chống lặp và chống dội âm (Acoustic Echo Cancellation / Ducking)
        self.is_tts_playing = False
        self._tts_hangover_until = 0.0

        # M9: Tóm tắt hội thoại định kỳ bằng Gemini API
        self.summary_manager = ConversationSummaryManager(
            summarizer=GeminiSummarizer(
                api_key=getattr(self.config, "gemini_api_key", ""),
                model=getattr(self.config, "gemini_model", "gemini-flash-lite-latest"),
            ),
            interval_sec=getattr(self.config, "summary_interval_sec", 35),
            enabled=bool(getattr(self.config, "enable_auto_summary", True)),
            target_lang=self.config.tgt_lang,
        )
        self.summary_manager.on_summary_ready = self._handle_summary_ready
        self.summary_manager.on_summary_status = self._handle_summary_status

    def _handle_summary_ready(self, summary_text: str, meta: Dict):
        if self.on_summary:
            self.on_summary(summary_text, meta)

    def _handle_summary_status(self, status_text: str, state_type: str):
        if self.on_summary_status:
            self.on_summary_status(status_text, state_type)

    def _start_playback_worker(self):
        """Khởi động worker phát âm thanh tuần tự cho M8 (Virtual Mic & Speakers)."""
        self._stop_playback_worker()
        self._playback_thread = threading.Thread(target=self._playback_worker_loop, daemon=True)
        self._playback_thread.start()

    def _stop_playback_worker(self):
        """Dừng worker phát âm thanh và dọn dẹp hàng đợi."""
        if self._playback_thread and self._playback_thread.is_alive():
            self._playback_queue.put(None)
            self._playback_thread.join(timeout=0.4)
        self._playback_thread = None
        while not self._playback_queue.empty():
            try:
                self._playback_queue.get_nowait()
            except queue.Empty:
                break

    def _playback_worker_loop(self):
        """Worker chạy ngầm tiếp nhận tuần tự các audio segment từ M7 và phát ra M8."""
        while self.is_running:
            try:
                item = self._playback_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                break

            session_id, seg_id, pcm_to_play, duration = item
            if session_id != self.current_session_id or not self.is_running:
                continue

            # Kích hoạt trạng thái phát TTS (giữ Full-Duplex; WebRTC AEC3 chạy ở PipeWire)
            self.is_tts_playing = True
            self._set_status("Đang phát giọng nói...", "streaming")
            try:
                played_ok = False
                # 1. Phát âm thanh ra PipeWire Virtual Mic / Output Sink đã cấu hình
                try:
                    played_ok = self.virtual_audio.play_pcm(
                        pcm_data=pcm_to_play,
                        duration_sec=duration,
                        device_id=self.config.output_device
                    )
                except Exception as e:
                    logger.error(f"[Controller] Lỗi phát âm thanh M8 PipeWire: {e}")
                    self._set_status(f"TTS lỗi phát PipeWire: {e}", "error")

                # 2. CHỈ phát fallback qua sounddevice NẾU PipeWire pw-play thất bại
                # Tuyệt đối không phát kép cả pw-play và sounddevice gây lặp âm thanh
                if not played_ok:
                    try:
                        import sounddevice as sd
                        sd.play(pcm_to_play, self.config.audio.output_sample_rate)
                        sd.wait()
                    except Exception as e_sd:
                        logger.error(f"[Controller] Lỗi fallback sounddevice: {e_sd}")
                        self._set_status(f"TTS lỗi phát âm thanh: {e_sd}", "error")
            finally:
                self.is_tts_playing = False
                # Không khóa mic lại (Full-Duplex): Mic mở liên tục để thu và dịch song song
                if getattr(self.config.audio, "lock_mic_on_playback", False):
                    self._tts_hangover_until = time.time() + 0.20
                    if hasattr(self, "vad") and self.vad:
                        self.vad.reset()
                if self.is_running and session_id == self.current_session_id and not self.is_paused and not self.is_muted:
                    if getattr(self.vad, "is_speaking", False):
                        self._set_status("Đang nói...", "streaming")
                    elif self._playback_queue.empty():
                        self._set_status("Đang lắng nghe...", "streaming")

    def _handle_volume(self, volume: int, rms: float):
        if self.on_volume:
            now = time.time()
            if getattr(self.config.audio, "lock_mic_on_playback", False) and (self.is_tts_playing or (now < self._tts_hangover_until)):
                self.on_volume(0, 0.0)
            else:
                self.on_volume(volume, rms)

    def _handle_device_error(self, err_msg: str):
        if self.on_error:
            self.on_error(err_msg)
        self._set_status(f"Lỗi thiết bị: {err_msg}", "error")

    def _set_status(self, text: str, state_type: str = "normal"):
        if self.on_status:
            self.on_status(text, state_type)

    def _emit_partial(self, stage: str, text: str = "", session_id: Optional[str] = None):
        if session_id is not None and session_id != self.current_session_id:
            return
        if self.on_partial_transcript:
            self.on_partial_transcript(stage, text)

    def _write_passthrough_frame(self, pcm_frame: np.ndarray):
        """Gửi trực tiếp khung âm thanh M2 -> M8 (gửi im lặng khi tắt Mic)."""
        if self.is_muted:
            silence = np.zeros_like(pcm_frame, dtype=np.float32)
            self.virtual_audio.write_stream(silence, volume_pct=100)
        else:
            self.virtual_audio.write_stream(pcm_frame, volume_pct=100)

    def start_passthrough(self) -> bool:
        """
        Khởi động luồng truyền âm thanh gốc trực tiếp từ Micro (M2) tới đầu ra (M8)
        khi ứng dụng đang mở nhưng chưa kích hoạt phiên dịch.
        """
        with self._state_lock:
            if self.is_running:
                return False
            if self.is_passthrough:
                return True
            try:
                self.capture.set_muted(self.is_muted)
                self.capture.start(self.config.input_device)
                self.virtual_audio.start_stream(
                    sample_rate=self.config.audio.sample_rate,
                    channels=self.config.audio.channels,
                    device_id=self.config.output_device
                )
                self.is_passthrough = True
                self._passthrough_thread = threading.Thread(
                    target=self._passthrough_loop, daemon=True
                )
                self._passthrough_thread.start()
                if self.is_muted:
                    self._set_status("Đã tắt Mic (Muted)", "muted")
                else:
                    self._set_status("Sẵn sàng thu âm (Mic truyền trực tiếp)", "normal")
                return True
            except Exception as e:
                logger.warning(f"[Controller] Không thể bật truyền âm thanh trực tiếp M2->M8: {e}")
                self.stop_passthrough()
                return False

    def stop_passthrough(self):
        """Dừng luồng truyền âm thanh trực tiếp M2 -> M8."""
        with self._state_lock:
            was_active = self.is_passthrough
            self.is_passthrough = False
            thread = self._passthrough_thread
            self._passthrough_thread = None

        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=0.5)

        if not self.is_running:
            self.capture.stop()
        if was_active or not self.is_running:
            self.virtual_audio.stop_stream()

    def _passthrough_loop(self):
        """Vòng lặp truyền thẳng PCM từ M2 sang M8 với độ trễ thấp nhất."""
        while self.is_passthrough and not self.is_running:
            try:
                _, pcm_frame, _ = self.capture.frame_queue.get(timeout=0.08)
            except queue.Empty:
                continue

            # Xả các frame cũ nếu bị dồn hàng đợi để giữ độ trễ realtime thấp nhất
            while self.capture.frame_queue.qsize() > 8:
                try:
                    _, pcm_frame, _ = self.capture.frame_queue.get_nowait()
                except queue.Empty:
                    break

            if not self.is_passthrough or self.is_running:
                break
            self._write_passthrough_frame(pcm_frame)

    def start_pipeline(self):
        """Khởi động toàn bộ pipeline xử lý âm thanh chuẩn M1 -> M8."""
        if self.is_running:
            return

        # Dừng chế độ truyền thẳng M2->M8 trước khi bước vào phiên dịch M2->M8 đầy đủ
        self.stop_passthrough()

        # Tạo session_id mới
        self.current_session_id = str(uuid.uuid4())[:8]
        self.is_running = True
        self.is_paused = False
        self.is_tts_playing = False
        self._tts_hangover_until = 0.0
        self.capture.set_muted(self.is_muted)

        # Reset các module
        if hasattr(self.vad, "reset_session"):
            self.vad.reset_session()
        else:
            self.vad.reset()
        self.translator.clear_session()
        self.scheduler.start_session(self.current_session_id)

        # Khởi động thu âm M2
        self.capture.start(self.config.input_device)

        # Khởi động hàng đợi phát âm thanh tuần tự cho M8
        self._start_playback_worker()

        # Khởi động luồng xử lý trung tâm (M2 -> M3 -> M4 -> M5 -> M6 -> M7 -> M8)
        self._processing_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._processing_thread.start()

        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            self._set_status("Đang lắng nghe...", "streaming")
            if self.on_vad:
                self.on_vad("STANDBY")

    def pause_pipeline(self):
        """Tạm dừng dịch tạm thời và chuyển sang truyền âm thanh gốc trực tiếp M2 -> M8."""
        if not self.is_running or self.is_paused:
            return
        self.is_paused = True
        if hasattr(self.vad, "reset"):
            self.vad.reset()
        self.virtual_audio.start_stream(
            sample_rate=self.config.audio.sample_rate,
            channels=self.config.audio.channels,
            device_id=self.config.output_device
        )
        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
        else:
            self._set_status("Đang tạm dừng (Mic truyền trực tiếp)", "normal")
        if self.on_vad:
            self.on_vad("PAUSED")
        if self.on_volume:
            self.on_volume(0, 0.0)

    def resume_pipeline(self):
        """Tiếp tục dịch phiên hiện tại sau khi tạm dừng (tắt luồng passthrough trực tiếp)."""
        if not self.is_running or not self.is_paused:
            return
        self.virtual_audio.stop_stream()
        if hasattr(self.vad, "reset"):
            self.vad.reset()
        while not self.capture.frame_queue.empty():
            try:
                self.capture.frame_queue.get_nowait()
            except Exception:
                break
        self.is_paused = False
        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            self._set_status("Đang lắng nghe...", "streaming")
            if self.on_vad:
                self.on_vad("STANDBY")

    def stop_pipeline(self, resume_passthrough: bool = True):
        """Dừng pipeline dịch và tự động chuyển về truyền âm thanh gốc M2 -> M8 (trừ khi đóng app)."""
        if not self.is_running:
            if not resume_passthrough:
                self.stop_passthrough()
            return

        self.is_running = False
        self.is_paused = False
        self.is_tts_playing = False
        self._tts_hangover_until = 0.0
        proc_thread = self._processing_thread
        self._processing_thread = None
        if proc_thread and proc_thread.is_alive() and proc_thread is not threading.current_thread():
            proc_thread.join(timeout=0.3)
        self.virtual_audio.stop_stream()
        self.capture.stop()
        self._stop_playback_worker()
        self.scheduler.stop_session()
        self.current_session_id = ""

        if resume_passthrough and self.start_passthrough():
            if self.on_vad:
                self.on_vad("MUTED" if self.is_muted else "STANDBY")
            return

        self._set_status("Đã tắt Mic (Muted)" if self.is_muted else "Sẵn sàng thu âm", "muted" if self.is_muted else "normal")
        if self.on_vad:
            self.on_vad("STANDBY")
        if self.on_volume:
            self.on_volume(0, 0.0)

    def close(self):
        """Dừng hoàn toàn pipeline, passthrough M2->M8 và giải phóng endpoint ảo."""
        self.stop_pipeline(resume_passthrough=False)
        self.stop_passthrough()
        if hasattr(self, "_executor") and self._executor:
            try:
                self._executor.shutdown(wait=False)
            except Exception:
                pass
        if hasattr(self, "virtual_audio") and self.virtual_audio:
            self.virtual_audio.close()

    def toggle_mute(self) -> bool:
        """Bật/tắt Micro trong app (áp dụng cho cả dịch M2->M8 lẫn truyền thẳng M2->M8)."""
        self.is_muted = not self.is_muted
        self.capture.set_muted(self.is_muted)
        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            if self.is_running and not self.is_paused:
                self._set_status("Đang lắng nghe...", "streaming")
                if self.on_vad:
                    self.on_vad("STANDBY")
            elif self.is_paused:
                self._set_status("Đang tạm dừng (Mic truyền trực tiếp)", "normal")
                if self.on_vad:
                    self.on_vad("PAUSED")
            elif self.is_passthrough:
                self._set_status("Sẵn sàng thu âm (Mic truyền trực tiếp)", "normal")
                if self.on_vad:
                    self.on_vad("STANDBY")
            else:
                self._set_status("Sẵn sàng thu âm", "normal")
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
        tts_engine: Optional[str] = None,
        deepl_key: Optional[str] = None,
        enable_voice_translation: Optional[bool] = None
    ):
        """Cập nhật cấu hình. Nếu đang chạy và đổi thiết bị, khởi động lại luồng âm thanh."""
        device_changed = (
            (input_dev is not None and input_dev != self.config.input_device) or
            (output_dev is not None and output_dev != self.config.output_device)
        )
        was_running = self.is_running and device_changed
        was_paused = self.is_paused and was_running
        was_passthrough = (not self.is_running) and self.is_passthrough and device_changed
        if was_running:
            self.stop_pipeline(resume_passthrough=False)
        elif was_passthrough:
            self.stop_passthrough()

        if enable_voice_translation is not None:
            self.config.enable_voice_translation = enable_voice_translation

        if src_lang:
            self.config.src_lang = src_lang
            if hasattr(self.asr, "set_engine"):
                self.asr.set_engine(self.config.asr.engine, src_lang=src_lang)

        if tgt_lang:
            self.config.tgt_lang = tgt_lang
            if hasattr(self, "summary_manager"):
                self.summary_manager.set_target_lang(tgt_lang)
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

        if tts_engine is not None:
            self.config.tts_engine = tts_engine

        if deepl_key is not None:
            self.config.mt.deepl_key = deepl_key
            if hasattr(self, "translator"):
                self.translator.set_deepl_credentials(api_key=deepl_key)

        # Lưu tự động cấu hình người dùng
        self.config.save_user_settings()

        if was_running:
            self.start_pipeline()
            if was_paused:
                self.pause_pipeline()
        elif was_passthrough:
            self.start_passthrough()

    def _worker_loop(self):
        """Vòng lặp thu âm M2 -> Phân đoạn VAD M3 -> Gửi nhận diện & dịch thuật (M4-M8)."""
        active_session = self.current_session_id
        prev_vad_state = None

        while self.is_running and self.current_session_id == active_session:
            try:
                frame_time, pcm_frame, rms = self.capture.frame_queue.get(timeout=0.08)
            except queue.Empty:
                continue

            # 1. Khi đang tạm dừng: truyền thẳng âm thanh gốc M2 -> M8 (hoặc im lặng nếu tắt mic)
            if self.is_paused:
                prev_vad_state = None
                while self.capture.frame_queue.qsize() > 8:
                    try:
                        _, pcm_frame, _ = self.capture.frame_queue.get_nowait()
                    except queue.Empty:
                        break
                if not self.is_tts_playing:
                    self._write_passthrough_frame(pcm_frame)
                continue

            # 2. Khi đang tắt mic ở chế độ dịch: bỏ qua không phân đoạn VAD/ASR
            if self.is_muted:
                prev_vad_state = None
                continue

            # 2. Không khóa mic lại (Full-duplex liên tục):
            # Mic luôn mở để người dùng có thể nói liên tục trong khi các đoạn trước đang phát.
            # Chỉ kích hoạt khóa mic nếu cấu hình lock_mic_on_playback được bật tường minh.
            now = time.time()
            if getattr(self.config.audio, "lock_mic_on_playback", False):
                if self.is_tts_playing or (now < self._tts_hangover_until):
                    if getattr(self.vad, "is_speaking", False):
                        self.vad.reset()
                    continue

            # M3: VAD Phân đoạn câu nói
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

            if self.on_vad and not self.is_muted and vad_state != prev_vad_state:
                self.on_vad(vad_state)
            if vad_state != prev_vad_state:
                if vad_state == "SPEECH DETECTED":
                    self._set_status("Đang nói...", "streaming")
                elif prev_vad_state == "SPEECH DETECTED" and segment is None:
                    self._set_status("Đang lắng nghe...", "streaming")
                prev_vad_state = vad_state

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
        self._set_status("Đang nhận diện giọng nói (ASR)...", "processing")
        self._emit_partial("asr", "Đang nhận diện câu nói...", session_id=session_id)
        asr_error = None
        try:
            src_text, asr_duration = self.asr.transcribe(
                audio_pcm=segment.audio_pcm,
                sample_rate=segment.sample_rate,
                language=self.config.src_lang
            )
        except Exception as e_asr:
            logger.error(f"[Controller] Lỗi ASR M4: {e_asr}")
            self._emit_partial("clear", "", session_id=session_id)
            self._set_status(f"Lỗi ASR: {e_asr}", "error")
            if self.on_error:
                self.on_error(f"Lỗi ASR: {e_asr}")
            self.scheduler.skip_segment(session_id, segment.segment_id)
            return

        if not src_text.strip() or session_id != self.current_session_id:
            self._emit_partial("clear", "", session_id=session_id)
            self.scheduler.skip_segment(session_id, segment.segment_id)
            if self.is_running and session_id == self.current_session_id and not self.is_paused and not self.is_muted:
                if not getattr(self.vad, "is_speaking", False):
                    self._set_status("Đang lắng nghe...", "streaming")
            return

        # M4.5: Khôi phục dấu câu & viết hoa/thường đa ngữ (88 ngôn ngữ) trước UI, M5 MT & M9 Summary
        postprocess_duration = 0.0
        if hasattr(self, "asr_postprocessor") and self.asr_postprocessor:
            t_post = time.perf_counter()
            try:
                src_text = self.asr_postprocessor.process(
                    text=src_text,
                    lang=self.config.src_lang,
                    engine_name=self.asr.active_engine_name,
                )
            except Exception as e_post:
                logger.warning(f"[Controller] Lỗi hậu xử lý câu ASR: {e_post}")
            postprocess_duration = time.perf_counter() - t_post

        # M5: Dịch văn bản thời gian thực (Machine Translation)
        self._set_status("Đang dịch văn bản...", "processing")
        self._emit_partial("translating", src_text, session_id=session_id)
        mt_error = None
        try:
            tgt_text, trans_duration = self.translator.translate(
                text=src_text,
                src_lang=self.config.src_lang,
                tgt_lang=self.config.tgt_lang
            )
        except Exception as e_mt:
            logger.error(f"[Controller] Lỗi dịch M5: {e_mt}")
            tgt_text, trans_duration = "", 0.0
            mt_error = str(e_mt)

        if session_id != self.current_session_id:
            self._emit_partial("clear", "", session_id=session_id)
            self.scheduler.skip_segment(session_id, segment.segment_id)
            return

        # Nếu không dịch được (ví dụ khi không có kết nối mạng), giữ nguyên câu gốc
        if not tgt_text or not tgt_text.strip():
            tgt_text = src_text
            if not mt_error:
                mt_error = "Không thể dịch văn bản (giữ nguyên câu gốc)"
            self._set_status(f"Lỗi dịch: {mt_error}", "error")
        elif not mt_error:
            self._emit_partial("translated", tgt_text, session_id=session_id)

        # M6 & M7: Tổng hợp giọng nói TTS và lập lịch phát ra mic ảo
        tts_duration = 0.0
        tts_error = None
        if getattr(self.config, "enable_voice_translation", True) and tgt_text.strip():
            self._set_status("Đang tổng hợp giọng nói (TTS)...", "processing")
            try:
                tts_pcm, tts_sr, tts_dur = self.tts.synthesize(
                    text=tgt_text,
                    lang=self.config.tgt_lang,
                    voice_id=self.config.selected_voice,
                    speed=getattr(self.config, "tts_speed", 1.0),
                    engine=getattr(self.config, "tts_engine", "auto")
                )
                tts_duration = tts_dur
                err_msg = getattr(self.tts, "last_error", None)
                if len(tts_pcm) > 0 and session_id == self.current_session_id:
                    self.scheduler.submit_segment(
                        session_id=session_id,
                        segment_id=segment.segment_id,
                        audio_pcm=tts_pcm,
                        sample_rate=tts_sr,
                        volume_pct=self.config.volume
                    )
                else:
                    tts_error = err_msg or "Không tạo được âm thanh"
                    self._set_status(f"TTS lỗi: {tts_error}", "error")
                    self.scheduler.skip_segment(session_id, segment.segment_id)
            except Exception as e_tts:
                tts_error = str(e_tts)
                self._set_status(f"TTS lỗi: {tts_error}", "error")
                self.scheduler.skip_segment(session_id, segment.segment_id)
        else:
            self.scheduler.skip_segment(session_id, segment.segment_id)
            if not mt_error and self.is_running and session_id == self.current_session_id and not self.is_paused and not self.is_muted:
                if not getattr(self.vad, "is_speaking", False):
                    self._set_status("Đang lắng nghe...", "streaming")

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

        # Phát hiện xử lý chậm theo từng chặng hoặc tổng độ trễ đầu cuối
        slow_parts = []
        if asr_duration >= 1.5:
            slow_parts.append(f"ASR {asr_duration:.2f}s")
        if trans_duration >= 1.5:
            slow_parts.append(f"Dịch {trans_duration:.2f}s")
        if tts_duration >= 2.5:
            slow_parts.append(f"TTS {tts_duration:.2f}s")
        if slow_parts:
            slow_warning = f"Xử lý chậm ({', '.join(slow_parts)})"
        elif end_to_end_latency >= 3.0:
            slow_warning = f"Xử lý chậm ({end_to_end_latency:.2f}s)"
        else:
            slow_warning = None

        metrics = {
            "segment_id": segment.segment_id,
            "completed_at": time.strftime("%H:%M:%S"),
            "wait_time": round(segment.segmentation_wait_time, 3),
            "asr_duration": round(asr_duration, 3),
            "asr_postprocess_duration": round(postprocess_duration, 3),
            "trans_duration": round(trans_duration, 3),
            "mt_engine": mt_engine_name,
            "tts_engine": getattr(self.tts, "active_engine_name", "TTS"),
            "tts_duration": round(tts_duration, 3),
            "asr_error": asr_error,
            "tts_error": tts_error,
            "mt_error": mt_error,
            "slow_warning": slow_warning,
            "latency_e2e": round(end_to_end_latency, 3),
            "p90_latency": round(p90_latency, 3),
            "p95_latency": round(p90_latency, 3)
        }

        # Cập nhật kết quả lên UI: Văn bản gốc (ASR M4) và Bản dịch (M5)
        if session_id == self.current_session_id:
            if hasattr(self, "summary_manager"):
                self.summary_manager.add_utterance(src_text, tgt_text)
            if self.on_transcript:
                self.on_transcript(src_text, tgt_text, metrics)

    def _handle_playback_ready(self, segment_id: int, pcm_to_play: np.ndarray, duration: float):
        """M8: Nhận âm thanh tuần tự từ M7 và đưa vào hàng đợi phát M8."""
        if not self.is_running or len(pcm_to_play) == 0:
            return
        self._playback_queue.put((self.current_session_id, segment_id, pcm_to_play, duration))

    def play_tts_text(
        self,
        text: str,
        voice_id: Optional[str] = None,
        lang: Optional[str] = None,
        engine: Optional[str] = None
    ):
        """
        Nối trực tiếp Text-To-Speech tới đầu ra âm thanh và phát tức thời.
        Hỗ trợ phát độc lập qua PipeWire pw-play và SoundDevice.
        """
        text_clean = text.strip()
        if not text_clean:
            return

        target_lang = lang or self.config.tgt_lang
        target_voice = voice_id or self.config.selected_voice
        target_speed = getattr(self.config, "tts_speed", 1.0)
        target_engine = engine or getattr(self.config, "tts_engine", "auto")
        output_dev = self.config.output_device

        def _play_worker():
            self.is_tts_playing = True
            try:
                pcm, sr, dur = self.tts.synthesize(
                    text=text_clean,
                    lang=target_lang,
                    voice_id=target_voice,
                    speed=target_speed,
                    engine=target_engine
                )
                if len(pcm) > 0:
                    played_ok = False
                    # 1. Thử phát qua VirtualAudioEndpoint (PipeWire với đúng Sample Rate thực tế)
                    try:
                        in_ch = 1 if pcm.ndim == 1 else pcm.shape[1]
                        played_ok = self.virtual_audio.play_pcm(
                            pcm_data=pcm,
                            duration_sec=dur,
                            device_id=output_dev,
                            sample_rate=sr,
                            channels=in_ch
                        )
                    except Exception as e:
                        logger.error(f"[Controller] Lỗi phát PipeWire: {e}")
                        played_ok = False

                    # 2. CHỈ fallback sounddevice nếu PipeWire không khả dụng / thất bại
                    if not played_ok:
                        try:
                            import sounddevice as sd
                            sd.play(pcm, sr)
                            sd.wait()
                        except Exception as e_sd:
                            logger.error(f"[Controller] Lỗi phát fallback sounddevice: {e_sd}")
            except Exception as e:
                logger.error(f"[Controller] Lỗi phát âm thanh TTS: {e}")
            finally:
                self.is_tts_playing = False
                self._tts_hangover_until = time.time() + 0.20
                if hasattr(self, "vad") and self.vad:
                    self.vad.reset()

        threading.Thread(target=_play_worker, daemon=True).start()

    def play_test_voice(
        self,
        voice_id: Optional[str] = None,
        lang: Optional[str] = None,
        engine: Optional[str] = None
    ):
        """Phát câu thử nghiệm để kiểm tra giọng đọc được chọn."""
        target_lang = lang or self.config.tgt_lang
        target_voice = voice_id or self.config.selected_voice
        target_engine = engine or getattr(self.config, "tts_engine", "auto")
        sample_texts = {
            "vi": "Xin chào! Đây là âm thanh thử nghiệm từ hệ thống chuyển đổi văn bản sang giọng nói.",
            "en": "Hello! This is a test of the text to speech audio output.",
            "ja": "こんにちは、音声合成のテストです。",
            "zh": "你好，这是语音合成测试。",
            "ko": "안녕하세요, 음성 합성 테스트입니다。",
            "fr": "Bonjour, ceci est un test de synthèse vocale.",
            "de": "Hallo, dies ist ein Test der Sprachsynthese.",
            "es": "Hola, esta es una prueba de síntesis de voz.",
            "ru": "Здравствуйте, это тест синтеза речи."
        }
        text = sample_texts.get(target_lang, sample_texts["en"])
        self.play_tts_text(text, voice_id=target_voice, lang=target_lang, engine=target_engine)

    def reload_installed_models(self):
        """Nạp lại toàn bộ model VAD / ASR / MT / TTS từ đĩa sau khi cài hoặc gỡ gói ngôn ngữ."""
        try:
            if hasattr(self, "vad") and self.vad and hasattr(self.vad, "_init_silero_vad"):
                if not getattr(self.vad, "is_silero_active", False):
                    self.vad._init_silero_vad()
        except Exception as e:
            logger.warning(f"[Controller] Lỗi reload VAD: {e}")

        try:
            from src.m4_asr.engine_factory import ASREngineFactory
            ASREngineFactory.clear_cache()
            if hasattr(self, "asr") and self.asr:
                self.asr._active_engine = None
        except Exception as e:
            logger.warning(f"[Controller] Lỗi reload ASR: {e}")

        try:
            if hasattr(self, "asr_postprocessor") and self.asr_postprocessor:
                self.asr_postprocessor.reload()
        except Exception as e:
            logger.warning(f"[Controller] Lỗi reload ASRPostProcessor: {e}")

        try:
            if hasattr(self, "translator") and self.translator and hasattr(self.translator, "reload_models"):
                self.translator.reload_models()
        except Exception as e:
            logger.warning(f"[Controller] Lỗi reload MT: {e}")

        try:
            if hasattr(self, "tts") and self.tts and hasattr(self.tts, "manager") and hasattr(self.tts.manager, "reload_models"):
                self.tts.manager.reload_models()
        except Exception as e:
            logger.warning(f"[Controller] Lỗi reload TTS: {e}")

    def warmup_async(self):
        """Khởi động trước các mô hình đang chọn ở luồng nền sau khi UI đã hiển thị."""
        if getattr(self.config, "mock_mode", False):
            return

        def _bg_warmup():
            try:
                if hasattr(self.asr, "ensure_loaded"):
                    self.asr.ensure_loaded(language=self.config.src_lang)
            except Exception as e:
                logger.debug(f"[Warmup] Bỏ qua warmup ASR: {e}")
            try:
                if hasattr(self, "asr_postprocessor") and self.asr_postprocessor:
                    if getattr(self.asr_postprocessor, "mode", "auto") != "off":
                        with self.asr_postprocessor._lock:
                            self.asr_postprocessor._ensure_loaded_locked()
            except Exception as e:
                logger.debug(f"[Warmup] Bỏ qua warmup PostProcessor: {e}")
            try:
                if hasattr(self, "translator") and self.translator and hasattr(self.translator, "argos"):
                    mt_mode = getattr(self.translator, "mode", "argos")
                    if mt_mode in ("argos", "auto", "offline_first"):
                        self.translator.argos.is_available(self.config.src_lang, self.config.tgt_lang)
            except Exception as e:
                logger.debug(f"[Warmup] Bỏ qua warmup Argos: {e}")

        threading.Thread(target=_bg_warmup, daemon=True, name="model_warmup").start()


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


