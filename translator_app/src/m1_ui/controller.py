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
from typing import Optional, Callable, Dict, List, Tuple

logger = logging.getLogger("Controller")

from src.core.config import AppConfig
from src.core.device_utils import (
    match_device_by_id_or_name,
    parse_pipewire_target_id,
    query_pipewire_speaker_devices,
)
from src.core.system_audio_router import PipeWireSystemAudioRouter
from src.m2_capture.audio_capture import AudioCapture
from src.m2_capture.audio_recorder import AudioRecorder
from src.m3_vad.vad import VoiceActivityDetector, SpeechSegment
from src.m4_asr.whisper_asr import SpeechRecognizer
from src.m4_asr.text_postprocessor import ASRTextPostProcessor
from src.m4_asr.streaming_segmenter import (
    StreamingSentenceTracker,
    compute_audio_cut_sample,
    split_completed_sentences,
)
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
        self.on_live_asr: Optional[Callable[[str], None]] = None                # (live_draft_text)
        self.on_sentence_committed: Optional[Callable[[int, str, Dict], None]] = None  # (commit_id, src_text, asr_meta)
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
        self._vad_flow_lock = threading.Lock()
        self._drain_lock = threading.Lock()
        self._drain_cv = threading.Condition(self._drain_lock)
        self._pause_epoch = 0
        self._is_draining_pause = False
        self._is_stopping_drain = False
        self._asr_processing_final = False
        self._inflight_tx_count = 0
        self._playing_tts_item = False
        self._drain_threads: set = set()
        self._last_overflow_report_by_msg: Dict[str, float] = {}

        # Lịch sử đo đạc hiệu năng (Metrics) - Reset sau mỗi câu nói
        self.latency_records: List[float] = []
        self.current_sentence_latencies: List[float] = []

        # Khởi tạo các module M2 - M8
        self._init_modules()
        self._suppress_capture_on_tts: bool = self._should_suppress_input_on_tts()

    def _init_modules(self):
        # M2: Thu âm (tích hợp bộ khử vọng Full-Duplex) và bộ ghi âm WAV độc lập
        self.audio_recorder = AudioRecorder(
            sample_rate=self.config.audio.sample_rate,
            channels=self.config.audio.channels,
        )
        self.capture = AudioCapture(
            sample_rate=self.config.audio.sample_rate,
            frame_duration_ms=self.config.audio.frame_duration_ms,
            channels=self.config.audio.channels,
            high_pass_filter=getattr(self.config.audio, "high_pass_filter", 80),
            on_volume_callback=self._handle_volume,
            on_audio_frame_callback=self._handle_capture_frame,
            on_buffer_overflow_callback=self._handle_buffer_overflow,
            on_error_callback=self._handle_device_error,
        )
        if hasattr(self.capture, "set_capture_mode"):
            self.capture.set_capture_mode(getattr(self.config, "input_mode", "mic"))
        if hasattr(self.capture, "echo_canceller"):
            self.capture.echo_canceller.enabled = bool(getattr(self.config, "enable_echo_cancellation", True))

        # M3: VAD & Phân đoạn (Dynamic Silence Hangover + Soft-split; luôn dùng ngưỡng trần an toàn Streaming ASR)
        vad_max_sec = float(getattr(self.config.asr, "streaming_safety_max_seconds", 15.0))
        self.vad = VoiceActivityDetector(
            sample_rate=self.config.audio.sample_rate,
            silence_threshold=self.config.vad.silence_threshold,
            silence_frames_limit=self.config.vad.silence_frames_limit,
            min_speech_frames=self.config.vad.min_speech_frames,
            max_duration_seconds=vad_max_sec,
            min_chunk_duration=getattr(self.config.vad, "min_chunk_duration", 1.0),
            micropause_frames_limit=getattr(self.config.vad, "micropause_frames_limit", 15),
            pre_speech_frames=self.config.vad.pre_speech_frames,
            dynamic_hangover=getattr(self.config.vad, "dynamic_hangover", True),
            hangover_early_ms=getattr(self.config.vad, "hangover_early_ms", 900),
            hangover_mid_ms=getattr(self.config.vad, "hangover_mid_ms", 650),
            hangover_ceil_ms=getattr(self.config.vad, "hangover_ceil_ms", 450),
            soft_split_window_sec=getattr(self.config.vad, "soft_split_window_sec", 2.0),
            silero_threshold=getattr(self.config.vad, "silero_threshold", 0.35),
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
            on_playback_ready=self._handle_playback_ready,
            on_buffer_overflow=self._handle_buffer_overflow,
        )

        # M8: Endpoint Virtual Mic & cấu hình khử vọng PipeWire WebRTC AEC
        self.virtual_audio = VirtualAudioEndpoint(
            sample_rate=self.config.audio.output_sample_rate,
            channels=2,
            on_error_callback=self._handle_device_error
        )
        self.system_audio_router = PipeWireSystemAudioRouter()
        if not getattr(self.config, "mock_mode", False):
            self.system_audio_router.recover_orphaned_routing()
        self.virtual_audio.ensure_pipewire_virtual_mic()
        if getattr(self.config, "enable_echo_cancellation", True) and hasattr(self.virtual_audio, "ensure_pipewire_echo_cancel"):
            self.virtual_audio.ensure_pipewire_echo_cancel()

        # ThreadPoolExecutor quản lý tài nguyên xử lý nhận diện & dịch thuật
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pipeline_worker")
        self._processing_thread = None
        self._asr_worker_thread = None
        self._asr_stage_queue = queue.Queue(maxsize=32)
        self._asr_wakeup = threading.Event()
        self._commit_seq_lock = threading.Lock()
        self._next_commit_id = 0
        self._last_live_text = ""
        self._sentence_tracker = StreamingSentenceTracker()
        self._passthrough_thread = None
        self._playback_queue = queue.Queue(maxsize=32)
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

    @staticmethod
    def _drain_queue(q: queue.Queue) -> None:
        while not q.empty():
            try:
                q.get_nowait()
            except Exception:
                break

    @property
    def is_draining_pause(self) -> bool:
        """Trả về True khi vừa bấm Tạm dừng và hệ thống đang dịch/phát nốt câu cuối."""
        return self._is_draining_pause

    @property
    def is_draining_stop(self) -> bool:
        """Trả về True khi vừa bấm Dừng và hệ thống đang dịch/phát nốt câu cuối."""
        return self._is_stopping_drain

    @property
    def is_draining(self) -> bool:
        """Trả về True khi pipeline đang hoàn tất câu cuối trước khi Tạm dừng hoặc Dừng."""
        return self._is_draining_pause or self._is_stopping_drain

    def _is_playback_aborted(self) -> bool:
        if not self.is_running:
            return True
        aborted_fn = getattr(self.virtual_audio, "is_playback_aborted", None)
        return callable(aborted_fn) and bool(aborted_fn())

    def _has_pending_translation_or_playback_locked(self) -> bool:
        sched_pending = (
            self.scheduler.has_pending()
            if hasattr(self.scheduler, "has_pending")
            else bool(getattr(self.scheduler, "pending_segments", None))
        )
        return (
            not self._asr_stage_queue.empty()
            or self._asr_processing_final
            or self._inflight_tx_count > 0
            or sched_pending
            or not self._playback_queue.empty()
            or self._playing_tts_item
            or self.is_tts_playing
            or (getattr(self.virtual_audio, "is_playing", False) is True)
        )

    def _finish_inflight_tx(self):
        with self._drain_lock:
            if self._inflight_tx_count > 0:
                self._inflight_tx_count -= 1
            self._drain_cv.notify_all()

    @staticmethod
    def _put_sentinel_nonblocking(q: queue.Queue):
        try:
            q.put_nowait(None)
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            try:
                q.put_nowait(None)
            except Exception:
                pass

    def _handle_buffer_overflow(self, err_msg: str):
        if not (self.is_running or self.is_passthrough or self.is_audio_recording()):
            return
        now = time.monotonic()
        with self._drain_lock:
            last_ts = self._last_overflow_report_by_msg.get(err_msg, float("-inf"))
            if (now - last_ts) < 2.5:
                return
            self._last_overflow_report_by_msg[err_msg] = now
        logger.warning(f"[Controller] Tràn bộ đệm: {err_msg}")
        if self.on_error:
            self.on_error(err_msg)
        self._set_status(f"Lỗi bộ đệm: {err_msg}", "error")

    def _enqueue_final_segment(
        self,
        segment: SpeechSegment,
        session_id: str,
        sentence_latencies: Optional[List[float]] = None,
    ):
        item = ("FINAL", segment, session_id, sentence_latencies)
        overflowed = False
        with self._drain_lock:
            try:
                self._asr_stage_queue.put_nowait(item)
            except queue.Full:
                overflowed = True
                try:
                    self._asr_stage_queue.get_nowait()
                    self._asr_stage_queue.put_nowait(item)
                except Exception:
                    pass
            self._drain_cv.notify_all()
        self._asr_wakeup.set()
        if overflowed:
            self._handle_buffer_overflow("Bộ đệm hàng đợi nhận diện giọng nói (ASR) bị đầy")

    def _stop_playback_worker(self):
        """Dừng worker phát âm thanh và dọn dẹp hàng đợi."""
        if self._playback_thread and self._playback_thread.is_alive():
            with self._drain_lock:
                self._put_sentinel_nonblocking(self._playback_queue)
                self._drain_cv.notify_all()
            self._playback_thread.join(timeout=0.4)
        self._playback_thread = None
        self._drain_queue(self._playback_queue)
        with self._drain_lock:
            self._playing_tts_item = False
            self._drain_cv.notify_all()

    def _is_speaker_mode(self) -> bool:
        """Kiểm tra pipeline đang ở chế độ thu âm thanh phát ra từ Loa (System Audio)."""
        return str(getattr(self.config, "input_mode", "mic")).strip().lower() == "speaker"

    @staticmethod
    def _extract_device_id(dev_id: Optional[str]) -> Optional[str]:
        return parse_pipewire_target_id(dev_id)

    def _resolve_effective_input_sink_id(self) -> Optional[str]:
        if not self._is_speaker_mode():
            return None
        dev_id = self._extract_device_id(getattr(self.config, "input_device", None))
        if dev_id:
            return dev_id
        try:
            speakers = query_pipewire_speaker_devices(retries=1, delay=0.05)
            if speakers:
                return str(speakers[0]["id"])
        except Exception:
            pass
        return None

    def _resolve_effective_output_sink_id(self) -> Optional[str]:
        dev_id = self._extract_device_id(getattr(self.config, "output_device", None))
        if dev_id:
            return dev_id
        try:
            speakers = query_pipewire_speaker_devices(retries=1, delay=0.05)
            for dev in speakers:
                if dev.get("is_default"):
                    return str(dev["id"])
            if speakers:
                return str(speakers[0]["id"])
        except Exception:
            pass
        return None

    def _resolve_effective_playback_device_id(self) -> Optional[str]:
        out_dev = getattr(self.config, "output_device", None)
        if hasattr(self, "system_audio_router") and self.system_audio_router.is_active():
            safe_target = self.system_audio_router.get_playback_target_id(out_dev)
            if safe_target:
                return safe_target
        return out_dev

    def _has_speaker_output_collision(self) -> bool:
        """
        Trả về True khi đang thu trực tiếp monitor của Loa (M2) và đầu ra M8 phát trùng vào đúng sink Loa đó.
        Nếu PipeWireSystemAudioRouter đang bật (tách luồng máy tính vào Capture Sink riêng, M8 phát ra loa thật),
        không xảy ra tự thu vòng lặp nên chạy Full-Duplex (trả về False).
        """
        if not self._is_speaker_mode():
            return False
        if hasattr(self, "system_audio_router") and self.system_audio_router.is_active():
            return False
        in_sink = self._resolve_effective_input_sink_id()
        out_sink = self._resolve_effective_output_sink_id()
        if in_sink and out_sink:
            return in_sink == out_sink
        return self._extract_device_id(getattr(self.config, "output_device", None)) is None

    def _should_suppress_input_on_tts(self) -> bool:
        return bool(getattr(self.config.audio, "lock_mic_on_playback", False)) or self._has_speaker_output_collision()

    def _update_capture_suppression(self) -> bool:
        self._suppress_capture_on_tts = self._should_suppress_input_on_tts()
        return self._suppress_capture_on_tts

    def _flush_capture_queue(self):
        if hasattr(self, "capture") and hasattr(self.capture, "frame_queue"):
            self._drain_queue(self.capture.frame_queue)

    def _play_pcm_with_fallback(
        self,
        pcm_data: np.ndarray,
        duration_sec: float,
        device_id: Optional[str],
        sample_rate: Optional[int] = None,
        channels: Optional[int] = None,
        report_status: bool = False,
    ) -> None:
        """Phát PCM qua PipeWire M8; chỉ fallback sang sounddevice và báo lỗi khi gặp lỗi thực sự ngoài ý muốn."""
        if not self.is_running:
            return

        played_ok = False
        try:
            kwargs = {"pcm_data": pcm_data, "duration_sec": duration_sec, "device_id": device_id}
            if sample_rate is not None:
                kwargs["sample_rate"] = sample_rate
            if channels is not None:
                kwargs["channels"] = channels
            played_ok = self.virtual_audio.play_pcm(**kwargs)
        except Exception as e:
            if not self._is_playback_aborted():
                logger.error(f"[Controller] Lỗi phát âm thanh M8 PipeWire: {e}")
                if report_status:
                    self._set_status(f"TTS lỗi phát PipeWire: {e}", "error")
            else:
                return

        if not played_ok and not self._is_playback_aborted():
            try:
                import sounddevice as sd
                sd.play(pcm_data, sample_rate or self.config.audio.output_sample_rate)
                sd.wait()
            except Exception as e_sd:
                if not self._is_playback_aborted():
                    logger.error(f"[Controller] Lỗi fallback sounddevice: {e_sd}")
                    if report_status:
                        self._set_status(f"TTS lỗi phát âm thanh: {e_sd}", "error")

    def _apply_tts_hangover(self) -> None:
        hangover_sec = 0.45 if self._has_speaker_output_collision() else 0.20
        self._tts_hangover_until = time.time() + hangover_sec
        if hasattr(self, "vad") and self.vad:
            self.vad.reset()
        if self._has_speaker_output_collision():
            self._flush_capture_queue()

    def _playback_worker_loop(self):
        """Worker chạy ngầm tiếp nhận tuần tự các audio segment từ M7 và phát ra M8."""
        while self.is_running:
            with self._drain_lock:
                while self.is_running and self._playback_queue.empty():
                    self._drain_cv.wait(timeout=0.2)
                if not self.is_running:
                    break
                try:
                    item = self._playback_queue.get_nowait()
                except queue.Empty:
                    continue
                if item is None:
                    self._drain_cv.notify_all()
                    break
                self._playing_tts_item = True

            session_id = ""
            try:
                session_id, seg_id, pcm_to_play, duration = item
                if session_id != self.current_session_id or not self.is_running:
                    continue

                # Kích hoạt trạng thái phát TTS (giữ Full-Duplex; WebRTC AEC3 chạy ở PipeWire)
                self.is_tts_playing = True
                draining_now = self._is_draining_pause or self._is_stopping_drain
                if not self.is_paused or draining_now:
                    self._set_status(
                        "Đang phát nốt giọng nói cuối..." if draining_now else "Đang phát giọng nói...",
                        "streaming" if not draining_now else "processing",
                    )
                try:
                    self._play_pcm_with_fallback(
                        pcm_data=pcm_to_play,
                        duration_sec=duration,
                        device_id=self._resolve_effective_playback_device_id(),
                        report_status=True,
                    )
                finally:
                    self.is_tts_playing = False
                    if self._should_suppress_input_on_tts():
                        self._apply_tts_hangover()
                    if (
                        self.is_running
                        and session_id == self.current_session_id
                        and not self.is_paused
                        and not self._is_stopping_drain
                        and not self.is_muted
                    ):
                        if getattr(self.vad, "is_speaking", False):
                            self._set_status("Đang nói...", "streaming")
                        elif self._playback_queue.empty():
                            self._set_status(
                                "Đang thu âm từ Loa..." if self._is_speaker_mode() else "Đang lắng nghe...",
                                "streaming"
                            )
            finally:
                with self._drain_lock:
                    self._playing_tts_item = False
                    self._drain_cv.notify_all()

    def _handle_volume(self, volume: int, rms: float):
        if self.on_volume:
            now = time.time()
            suppress = getattr(self, "_suppress_capture_on_tts", False) or getattr(self.config.audio, "lock_mic_on_playback", False)
            if suppress and (self.is_tts_playing or (now < self._tts_hangover_until)):
                self.on_volume(0, 0.0)
            else:
                self.on_volume(volume, rms)

    def _handle_capture_frame(self, pcm_frame: np.ndarray) -> None:
        if hasattr(self, "audio_recorder") and self.audio_recorder is not None:
            self.audio_recorder.write_frame(pcm_frame)

    def get_audio_record_state(self) -> str:
        if hasattr(self, "audio_recorder") and self.audio_recorder is not None:
            return self.audio_recorder.get_state()
        return "idle"

    def get_audio_record_elapsed(self) -> float:
        if hasattr(self, "audio_recorder") and self.audio_recorder is not None:
            return self.audio_recorder.get_elapsed_seconds()
        return 0.0

    def is_audio_recording(self) -> bool:
        return self.get_audio_record_state() in ("recording", "paused")

    def _sync_capture_for_recording(
        self,
        target_override: Optional[str] = None,
        force_restart: bool = False,
    ) -> None:
        """Đảm bảo M2 AudioCapture đang chạy đúng nguồn thu để phục vụ đoạn ghi âm hiện tại."""
        if not self.is_audio_recording():
            return

        mode = "speaker" if self._is_speaker_mode() else "mic"
        target_id = target_override
        if target_id is None:
            if mode == "speaker" and hasattr(self, "system_audio_router") and self.system_audio_router.is_active():
                target_id = self.system_audio_router.get_capture_sink_id()
            else:
                target_id = self.config.input_device

        if hasattr(self.capture, "set_capture_mode"):
            self.capture.set_capture_mode(mode)
        self.capture.set_muted(self.is_muted)

        capture_active = bool(getattr(self.capture, "is_recording", False))
        need_restart = capture_active and (
            force_restart
            or getattr(self.capture, "capture_mode", None) != mode
            or getattr(self.capture, "current_device_id", None) != target_id
        )
        if need_restart:
            self.capture.stop()
            capture_active = False

        if not capture_active:
            self.capture.start(target_id)

    def _sync_capture_queue_mode(self) -> None:
        if hasattr(self, "capture") and hasattr(self.capture, "set_queue_enabled"):
            self.capture.set_queue_enabled(bool(self.is_running or self.is_passthrough))

    def start_audio_recording(self) -> bool:
        """Bắt đầu ghi âm luồng đầu vào M2 ra WAV tạm (độc lập với trạng thái phiên dịch)."""
        with self._state_lock:
            self.audio_recorder.start(
                sample_rate=self.config.audio.sample_rate,
                channels=self.config.audio.channels,
            )
            try:
                self._sync_capture_queue_mode()
                self._sync_capture_for_recording()
                return True
            except Exception:
                self.audio_recorder.discard()
                raise

    def pause_audio_recording(self) -> bool:
        """Tạm dừng ghi âm hiện tại mà không đóng luồng dịch/passthrough."""
        with self._state_lock:
            return self.audio_recorder.pause()

    def resume_audio_recording(self) -> bool:
        """Tiếp tục ghi âm vào cùng đoạn record sau khi tạm dừng."""
        with self._state_lock:
            ok = self.audio_recorder.resume()
            if ok:
                self._sync_capture_queue_mode()
                self._sync_capture_for_recording()
            return ok

    def stop_audio_recording(self) -> Tuple[Optional[str], float]:
        """Dừng hẳn đoạn record, trả về (đường_dẫn_wav_tạm, thời_lượng_giây) và giải phóng M2 nếu rảnh."""
        with self._state_lock:
            temp_path, duration_sec = self.audio_recorder.stop()
            self._sync_capture_queue_mode()
            if not self.is_running and not self.is_passthrough:
                self.capture.stop()
            return (str(temp_path) if temp_path is not None else None), float(duration_sec)

    def discard_audio_recording(self) -> None:
        """Hủy bỏ bản ghi tạm chưa lưu và dừng M2 nếu không có luồng khác sử dụng."""
        with self._state_lock:
            if hasattr(self, "audio_recorder") and self.audio_recorder is not None:
                self.audio_recorder.discard()
            self._sync_capture_queue_mode()
            if not self.is_running and not self.is_passthrough:
                self.capture.stop()

    def _handle_device_error(self, err_msg: str):
        if not self.is_running and not self.is_passthrough and not self.is_audio_recording():
            return
        logger.warning(f"[Controller] Lỗi thiết bị âm thanh: {err_msg}")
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

    def _emit_live_asr(self, live_text: str = "", session_id: Optional[str] = None):
        if session_id is not None and session_id != self.current_session_id:
            return
        clean = (live_text or "").strip()
        if self.on_live_asr:
            self.on_live_asr(clean)
        if clean:
            self._emit_partial("asr_live", clean, session_id=session_id)
        else:
            self._emit_partial("clear", "", session_id=session_id)

    def _clear_live_asr_state(self):
        self._sentence_tracker.reset()
        self._last_live_text = ""
        self._emit_live_asr("", session_id=self.current_session_id)

    def _sync_vad_streaming_ceiling(self):
        if hasattr(self, "vad") and hasattr(self.vad, "set_max_duration_seconds"):
            sec = float(getattr(self.config.asr, "streaming_safety_max_seconds", 15.0))
            self.vad.set_max_duration_seconds(sec)

    def _allocate_commit_id(self) -> int:
        with self._commit_seq_lock:
            self._next_commit_id += 1
            return self._next_commit_id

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
        Tự động tắt khi ở chế độ thu từ Loa để tránh lặp âm thanh.
        """
        with self._state_lock:
            if self.is_running:
                return False
            if self._is_speaker_mode():
                if self.is_passthrough:
                    self.stop_passthrough()
                self._set_status(
                    "Đã tắt Mic (Muted)" if self.is_muted else "Sẵn sàng thu âm từ Loa (Tắt passthrough tránh lặp âm)",
                    "muted" if self.is_muted else "normal",
                )
                return False
            if self.is_passthrough:
                return True
            try:
                if hasattr(self.capture, "set_capture_mode"):
                    self.capture.set_capture_mode("mic")
                self.capture.set_muted(self.is_muted)
                self.is_passthrough = True
                self._sync_capture_queue_mode()
                self.capture.start(self.config.input_device)
                self.virtual_audio.start_stream(
                    sample_rate=self.config.audio.sample_rate,
                    channels=self.config.audio.channels,
                    device_id=self.config.output_device
                )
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
            self._sync_capture_queue_mode()
            thread = self._passthrough_thread
            self._passthrough_thread = None

        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=0.5)

        if not self.is_running and not self.is_audio_recording():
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
            if self._is_stopping_drain:
                self.stop_pipeline(resume_passthrough=False, drain_pending=False)
            else:
                return

        # Dừng chế độ truyền thẳng M2->M8 trước khi bước vào phiên dịch M2->M8 đầy đủ
        self.stop_passthrough()

        # Tạo session_id mới
        self.current_session_id = str(uuid.uuid4())[:8]
        self.is_running = True
        self.is_paused = False
        self.is_tts_playing = False
        self._tts_hangover_until = 0.0
        self._sync_capture_queue_mode()
        if hasattr(self.capture, "set_capture_mode"):
            self.capture.set_capture_mode(getattr(self.config, "input_mode", "mic"))

        capture_target = self.config.input_device
        if self._is_speaker_mode() and not getattr(self.config, "mock_mode", False) and hasattr(self, "system_audio_router"):
            target_spk = self._resolve_effective_input_sink_id()
            routed_sink = self.system_audio_router.start_routing(target_speaker_id=target_spk)
            if routed_sink:
                capture_target = routed_sink

        self._update_capture_suppression()
        self.capture.set_muted(self.is_muted)

        # Reset các module
        self._sync_vad_streaming_ceiling()
        with self._drain_lock:
            self._pause_epoch += 1
            self._is_draining_pause = False
            self._is_stopping_drain = False
            self._asr_processing_final = False
            self._inflight_tx_count = 0
            self._playing_tts_item = False
            self._drain_cv.notify_all()
        with self._commit_seq_lock:
            self._next_commit_id = 0
        self._last_live_text = ""
        self._sentence_tracker.reset()
        while not self._asr_stage_queue.empty():
            try:
                self._asr_stage_queue.get_nowait()
            except queue.Empty:
                break
        self._asr_wakeup.clear()

        if hasattr(self.vad, "reset_session"):
            self.vad.reset_session()
        else:
            self.vad.reset()
        self.translator.clear_session()
        self.scheduler.start_session(self.current_session_id)

        # Khởi động thu âm M2 (nếu đang thu ở nguồn khác do audio recorder trước đó thì chuyển sang nguồn mới)
        desired_mode = "speaker" if self._is_speaker_mode() else "mic"
        if getattr(self.capture, "is_recording", False) and (
            getattr(self.capture, "capture_mode", None) != desired_mode
            or getattr(self.capture, "current_device_id", None) != capture_target
        ):
            self.capture.stop()
        try:
            self.capture.start(capture_target)
        except Exception:
            if hasattr(self, "system_audio_router"):
                self.system_audio_router.stop_routing()
            self.is_running = False
            raise

        # Khởi động hàng đợi phát âm thanh tuần tự cho M8
        self._start_playback_worker()

        # Khởi động luồng ASR Streaming tuần tự (chỉ giải mã 1 nhịp tại 1 thời điểm, không nghẽn _worker_loop)
        self._asr_worker_thread = threading.Thread(
            target=self._asr_streaming_worker,
            args=(self.current_session_id,),
            daemon=True,
            name="asr_streaming_worker",
        )
        self._asr_worker_thread.start()

        # Khởi động luồng xử lý trung tâm (M2 -> M3 -> M4 -> M5 -> M6 -> M7 -> M8)
        self._processing_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._processing_thread.start()

        if self.is_muted:
            self._clear_live_asr_state()
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            if self._is_speaker_mode():
                spk_status = (
                    "Đang thu & tách luồng âm thanh máy tính..."
                    if (hasattr(self, "system_audio_router") and self.system_audio_router.is_active())
                    else "Đang thu âm từ Loa..."
                )
            else:
                spk_status = "Đang lắng nghe..."
            self._set_status(spk_status, "streaming")
            if self.on_vad:
                self.on_vad("STANDBY")

    def _flush_vad_on_hold_locked(self, active_session: str) -> None:
        """Đẩy nốt frame chưa xử lý vào VAD rồi ép chốt phân đoạn đang nói dở (chạy dưới `_vad_flow_lock`)."""
        suppress_now = getattr(self, "_suppress_capture_on_tts", False) and (
            self.is_tts_playing or time.time() < self._tts_hangover_until
        )
        while (
            active_session
            and not self.is_muted
            and not suppress_now
            and hasattr(self, "capture")
            and hasattr(self.capture, "frame_queue")
        ):
            try:
                frame_time, pcm_frame, rms = self.capture.frame_queue.get_nowait()
            except queue.Empty:
                break
            try:
                result = self.vad.process_frame(
                    frame_time=frame_time,
                    pcm_frame=pcm_frame,
                    rms=rms,
                    session_id=active_session,
                )
            except Exception:
                break
            if isinstance(result, tuple) and len(result) == 2 and result[0] is not None:
                sentence_lats = list(self.current_sentence_latencies)
                self.current_sentence_latencies = []
                self._enqueue_final_segment(result[0], active_session, sentence_lats)

        flushed_seg = None
        if hasattr(self.vad, "flush_active_segment"):
            flushed_seg = self.vad.flush_active_segment(active_session)
        elif hasattr(self.vad, "reset"):
            self.vad.reset()

        if flushed_seg is not None and active_session:
            sentence_lats = list(self.current_sentence_latencies)
            self.current_sentence_latencies = []
            self._enqueue_final_segment(flushed_seg, active_session, sentence_lats)

    def _wait_drain_until_idle(
        self,
        expected_epoch: int,
        predicate: Callable[[], bool],
        label: str,
        timeout_sec: float = 25.0,
    ) -> bool:
        """Chờ toàn bộ hàng đợi ASR/M5/M6/M7/M8 rút sạch dưới `_drain_lock`."""
        deadline = time.monotonic() + timeout_sec
        with self._drain_lock:
            while (
                self.is_running
                and self._pause_epoch == expected_epoch
                and predicate()
                and self._has_pending_translation_or_playback_locked()
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    logger.warning(f"[Controller] Hết thời gian chờ hoàn tất câu cuối khi {label}.")
                    break
                self._drain_cv.wait(timeout=min(0.1, remaining))

            return self.is_running and self._pause_epoch == expected_epoch and predicate()

    def _enter_paused_passthrough(self, expected_epoch: int):
        """Chuyển hẳn sang trạng thái tạm dừng (truyền thẳng M2->M8 ở chế độ Mic hoặc tạm trả loa thật)."""
        with self._drain_lock:
            if not self.is_running or not self.is_paused or self._pause_epoch != expected_epoch:
                return
            self._is_draining_pause = False

        if not self._is_speaker_mode():
            self.virtual_audio.start_stream(
                sample_rate=self.config.audio.sample_rate,
                channels=self.config.audio.channels,
                device_id=self.config.output_device
            )
        elif hasattr(self, "system_audio_router"):
            self.system_audio_router.pause_routing()
            if self.is_audio_recording():
                try:
                    self._sync_capture_for_recording(target_override=self.config.input_device, force_restart=True)
                except Exception as exc:
                    logger.warning(f"[Controller] Không thể chuyển nguồn ghi âm sang loa thật khi Pause: {exc}")

        if not self.is_running or not self.is_paused:
            return
        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
        elif self._is_speaker_mode():
            self._set_status("Đang tạm dừng (Thu âm từ Loa)", "normal")
        else:
            self._set_status("Đang tạm dừng (Mic truyền trực tiếp)", "normal")
        if self.on_vad:
            self.on_vad("PAUSED")
        if self.on_volume:
            self.on_volume(0, 0.0)

    def _drain_then_pause(self, expected_epoch: int):
        """Chờ dịch và phát TTS xong nốt câu cuối rồi mới bật luồng passthrough/tạm dừng."""
        try:
            should_finish = self._wait_drain_until_idle(
                expected_epoch,
                lambda: self.is_paused and not self._is_stopping_drain,
                "tạm dừng",
            )
            if not should_finish:
                return
            self._clear_live_asr_state()
            self._enter_paused_passthrough(expected_epoch)
        finally:
            self._drain_threads.discard(threading.current_thread())

    def pause_pipeline(self):
        """Tạm dừng dịch tạm thời; nếu còn câu nói/bản dịch/TTS đang xử lý dở sẽ dịch và phát nốt trước khi bật passthrough."""
        if not self.is_running or self.is_paused or self._is_stopping_drain:
            return

        with self._vad_flow_lock:
            if not self.is_running or self.is_paused or self._is_stopping_drain:
                return
            self.is_paused = True
            self._flush_vad_on_hold_locked(self.current_session_id)

        with self._drain_lock:
            self._pause_epoch += 1
            pause_epoch = self._pause_epoch
            pending = self._has_pending_translation_or_playback_locked()
            self._is_draining_pause = pending
            self._drain_cv.notify_all()

        if not pending:
            self._clear_live_asr_state()
            self._enter_paused_passthrough(pause_epoch)
            return

        # Xóa bản nháp live trên ASR nhưng giữ tiến trình dịch/phát câu cuối cho tới khi hoàn tất
        self._sentence_tracker.reset()
        self._last_live_text = ""
        if self.on_live_asr:
            self.on_live_asr("")
        self._set_status("Đang hoàn hoàn câu cuối trước khi tạm dừng..." if False else "Đang hoàn tất câu cuối trước khi tạm dừng...", "processing")
        t = threading.Thread(
            target=self._drain_then_pause,
            args=(pause_epoch,),
            daemon=True,
            name="pause_drain",
        )
        self._drain_threads.add(t)
        t.start()

    def resume_pipeline(self):
        """Tiếp tục dịch phiên hiện tại sau khi tạm dừng."""
        if not self.is_running or not self.is_paused or self._is_stopping_drain:
            return
        with self._drain_lock:
            self._pause_epoch += 1
            self._is_draining_pause = False
            self._drain_cv.notify_all()
        if not self._is_speaker_mode():
            self.virtual_audio.stop_stream()
        elif hasattr(self, "system_audio_router"):
            self.system_audio_router.resume_routing()
            if self.is_audio_recording():
                routed_sink = self.system_audio_router.get_capture_sink_id()
                if routed_sink:
                    try:
                        self._sync_capture_for_recording(target_override=routed_sink, force_restart=True)
                    except Exception as exc:
                        logger.warning(f"[Controller] Không thể khôi phục nguồn ghi âm Capture Sink khi Resume: {exc}")
        self._update_capture_suppression()
        self._clear_live_asr_state()
        if hasattr(self.vad, "reset"):
            self.vad.reset()
        self._flush_capture_queue()
        self.is_paused = False
        if self.is_muted:
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            self._set_status("Đang thu âm từ Loa..." if self._is_speaker_mode() else "Đang lắng nghe...", "streaming")
            if self.on_vad:
                self.on_vad("STANDBY")

    def _finalize_stop_pipeline(self, resume_passthrough: bool = True):
        """Giải phóng hoàn toàn phiên dịch, dừng worker và khôi phục passthrough/trạng thái rảnh."""
        try:
            with self._drain_lock:
                self._is_draining_pause = False
                self._asr_processing_final = False
                self.is_running = False
                self.is_paused = False
                self._drain_cv.notify_all()

            self._sync_capture_queue_mode()
            self.is_tts_playing = False
            self._tts_hangover_until = 0.0
            self._last_live_text = ""
            self._sentence_tracker.reset()
            if self.on_live_asr:
                self.on_live_asr("")
            self._emit_partial("clear", "")
            self._put_sentinel_nonblocking(self._asr_stage_queue)
            self._asr_wakeup.set()

            asr_thread = self._asr_worker_thread
            self._asr_worker_thread = None
            if asr_thread and asr_thread.is_alive() and asr_thread is not threading.current_thread():
                asr_thread.join(timeout=0.4)

            proc_thread = self._processing_thread
            self._processing_thread = None
            if proc_thread and proc_thread.is_alive() and proc_thread is not threading.current_thread():
                proc_thread.join(timeout=0.3)

            self._drain_queue(self._asr_stage_queue)
            self.virtual_audio.stop_stream()
            if hasattr(self.virtual_audio, "stop_playback_stream"):
                self.virtual_audio.stop_playback_stream()
            was_speaker_mode = self._is_speaker_mode()
            if not self.is_audio_recording():
                self.capture.stop()
            if hasattr(self, "system_audio_router"):
                self.system_audio_router.stop_routing()
            self._stop_playback_worker()
            self.scheduler.stop_session()
            self.current_session_id = ""

            if resume_passthrough and self.start_passthrough():
                if self.on_vad:
                    self.on_vad("MUTED" if self.is_muted else "STANDBY")
                return

            if self.is_audio_recording():
                try:
                    self._sync_capture_for_recording(
                        target_override=self.config.input_device,
                        force_restart=was_speaker_mode,
                    )
                except Exception as exc:
                    logger.warning(f"[Controller] Không thể duy trì M2 cho ghi âm sau khi dừng dịch: {exc}")

            idle_msg = (
                "Đã tắt Mic (Muted)"
                if self.is_muted
                else ("Sẵn sàng thu âm từ Loa (Tắt passthrough tránh lặp âm)" if self._is_speaker_mode() else "Sẵn sàng thu âm")
            )
            self._set_status(idle_msg, "muted" if self.is_muted else "normal")
            if self.on_vad:
                self.on_vad("STANDBY")
            if self.on_volume:
                self.on_volume(0, 0.0)
        finally:
            with self._drain_lock:
                self._is_stopping_drain = False
                self._drain_cv.notify_all()

    def _drain_then_stop(self, expected_epoch: int, resume_passthrough: bool):
        """Chờ dịch và phát nốt câu cuối rồi mới dừng hẳn pipeline."""
        try:
            should_finish = self._wait_drain_until_idle(
                expected_epoch,
                lambda: self._is_stopping_drain,
                "dừng",
            )
            if not should_finish:
                return
            self._finalize_stop_pipeline(resume_passthrough=resume_passthrough)
        finally:
            self._drain_threads.discard(threading.current_thread())

    def stop_pipeline(self, resume_passthrough: bool = True, drain_pending: Optional[bool] = None):
        """Dừng pipeline dịch; nếu còn câu nói đang xử lý và cho phép rút, dịch & phát nốt trước khi dừng."""
        if not self.is_running:
            if not resume_passthrough:
                self.stop_passthrough()
            if hasattr(self, "system_audio_router"):
                self.system_audio_router.stop_routing()
            return

        should_drain = bool(resume_passthrough) if drain_pending is None else bool(drain_pending)
        if not should_drain:
            with self._drain_lock:
                self._pause_epoch += 1
                self._is_draining_pause = False
                self._is_stopping_drain = False
                self._drain_cv.notify_all()
            self._finalize_stop_pipeline(resume_passthrough=resume_passthrough)
            return

        with self._vad_flow_lock:
            if not self.is_running:
                return
            self._is_stopping_drain = True
            self._flush_vad_on_hold_locked(self.current_session_id)

        with self._drain_lock:
            self._pause_epoch += 1
            stop_epoch = self._pause_epoch
            self._is_draining_pause = False
            pending = self._has_pending_translation_or_playback_locked()
            self._is_stopping_drain = pending
            self._drain_cv.notify_all()

        if not pending:
            self._finalize_stop_pipeline(resume_passthrough=resume_passthrough)
            return

        self._sentence_tracker.reset()
        self._last_live_text = ""
        if self.on_live_asr:
            self.on_live_asr("")
        self._set_status("Đang hoàn tất câu cuối trước khi dừng...", "processing")
        t = threading.Thread(
            target=self._drain_then_stop,
            args=(stop_epoch, resume_passthrough),
            daemon=True,
            name="stop_drain",
        )
        self._drain_threads.add(t)
        t.start()

    def close(self):
        """Dừng hoàn toàn pipeline, passthrough M2->M8, ghi âm tạm và giải phóng endpoint ảo."""
        self.discard_audio_recording()
        self.stop_pipeline(resume_passthrough=False, drain_pending=False)
        for t in list(self._drain_threads):
            if t.is_alive() and t is not threading.current_thread():
                t.join(timeout=0.5)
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
            self._clear_live_asr_state()
            self._set_status("Đã tắt Mic (Muted)", "muted")
            if self.on_vad:
                self.on_vad("MUTED")
        else:
            if self.is_running and not self.is_paused:
                self._set_status("Đang thu âm từ Loa..." if self._is_speaker_mode() else "Đang lắng nghe...", "streaming")
                if self.on_vad:
                    self.on_vad("STANDBY")
            elif self.is_paused:
                self._set_status(
                    "Đang tạm dừng (Thu âm từ Loa)" if self._is_speaker_mode() else "Đang tạm dừng (Mic truyền trực tiếp)",
                    "normal"
                )
                if self.on_vad:
                    self.on_vad("PAUSED")
            elif self.is_passthrough:
                self._set_status("Sẵn sàng thu âm (Mic truyền trực tiếp)", "normal")
                if self.on_vad:
                    self.on_vad("STANDBY")
            else:
                self._set_status(
                    "Sẵn sàng thu âm từ Loa (Tắt passthrough tránh lặp âm)" if self._is_speaker_mode() else "Sẵn sàng thu âm",
                    "normal"
                )
        return self.is_muted

    @staticmethod
    def _same_device_selection(a: Optional[str], b: Optional[str]) -> bool:
        if a == b:
            return True
        pa = parse_pipewire_target_id(a)
        pb = parse_pipewire_target_id(b)
        return (pa is not None) and (pa == pb)

    def update_config(
        self,
        src_lang: Optional[str] = None,
        tgt_lang: Optional[str] = None,
        voice: Optional[str] = None,
        volume: Optional[int] = None,
        input_mode: Optional[str] = None,
        input_dev: Optional[str] = None,
        output_dev: Optional[str] = None,
        asr_engine: Optional[str] = None,
        mt_engine: Optional[str] = None,
        tts_engine: Optional[str] = None,
        deepl_key: Optional[str] = None,
        enable_voice_translation: Optional[bool] = None
    ):
        """Cập nhật cấu hình an toàn luồng. Chỉ restart capture/router khi nguồn/đích thiết bị thực sự thay đổi."""
        normalized_mode = None
        if input_mode is not None:
            normalized_mode = "speaker" if str(input_mode).strip().lower() == "speaker" else "mic"

        mode_changed = (
            normalized_mode is not None
            and normalized_mode != getattr(self.config, "input_mode", "mic")
        )
        next_input = None if (mode_changed and normalized_mode == "mic" and input_dev is None) else input_dev
        device_changed = (
            mode_changed
            or (next_input is not None and not self._same_device_selection(next_input, self.config.input_device))
            or (output_dev is not None and not self._same_device_selection(output_dev, self.config.output_device))
        )

        prev_src_lang = self.config.src_lang
        prev_asr_engine = self.config.asr.engine
        src_lang_changed = bool(src_lang and src_lang != prev_src_lang)
        asr_engine_changed = bool(asr_engine is not None and asr_engine != prev_asr_engine)

        dirty = any([
            mode_changed,
            device_changed,
            src_lang_changed,
            asr_engine_changed,
            bool(tgt_lang and tgt_lang != self.config.tgt_lang),
            bool(voice and voice != self.config.selected_voice),
            bool(volume is not None and volume != self.config.volume),
            bool(mt_engine is not None and mt_engine != self.config.mt.engine),
            bool(tts_engine is not None and tts_engine != self.config.tts_engine),
            bool(deepl_key is not None and deepl_key != self.config.mt.deepl_key),
            bool(
                enable_voice_translation is not None
                and bool(enable_voice_translation) != bool(getattr(self.config, "enable_voice_translation", True))
            ),
        ])

        was_running = self.is_running and device_changed
        was_paused = self.is_paused and was_running
        was_passthrough = (not self.is_running) and self.is_passthrough and device_changed
        if was_running:
            self.stop_pipeline(resume_passthrough=False, drain_pending=False)
        elif was_passthrough:
            self.stop_passthrough()

        if enable_voice_translation is not None:
            self.config.enable_voice_translation = enable_voice_translation

        if src_lang_changed or asr_engine_changed:
            if self.is_running and not was_running:
                with self._vad_flow_lock:
                    if hasattr(self.vad, "reset"):
                        self.vad.reset()
                    self._clear_live_asr_state()
                    self._drain_queue(self._asr_stage_queue)
            if src_lang:
                self.config.src_lang = src_lang
            if asr_engine is not None:
                self.config.asr.engine = asr_engine
            if hasattr(self.asr, "set_engine"):
                self.asr.set_engine(self.config.asr.engine, src_lang=self.config.src_lang)

        if tgt_lang:
            self.config.tgt_lang = tgt_lang
            if hasattr(self, "summary_manager"):
                self.summary_manager.set_target_lang(tgt_lang)
        if voice:
            self.config.selected_voice = voice
        if volume is not None:
            self.config.volume = volume
        if normalized_mode is not None:
            self.config.input_mode = normalized_mode
            if hasattr(self.capture, "set_capture_mode"):
                self.capture.set_capture_mode(normalized_mode)
        if input_dev is not None:
            self.config.input_device = input_dev
        elif mode_changed and normalized_mode == "mic":
            self.config.input_device = None
        if output_dev is not None:
            self.config.output_device = output_dev
        self._update_capture_suppression()

        if mt_engine is not None and hasattr(self, "translator"):
            self.config.mt.engine = mt_engine
            self.translator.set_mode(mt_engine)

        if tts_engine is not None:
            self.config.tts_engine = tts_engine

        if deepl_key is not None:
            self.config.mt.deepl_key = deepl_key
            if hasattr(self, "translator"):
                self.translator.set_deepl_credentials(api_key=deepl_key)

        # Chỉ lưu lại settings khi cấu hình thực sự thay đổi
        if dirty:
            self.config.save_user_settings()

        if was_running:
            self.start_pipeline()
            if was_paused:
                self.pause_pipeline()
        elif mode_changed and not self.is_running:
            if self._is_speaker_mode():
                self.stop_passthrough()
                self._set_status(
                    "Đã tắt Mic (Muted)" if self.is_muted else "Sẵn sàng thu âm từ Loa (Tắt passthrough tránh lặp âm)",
                    "muted" if self.is_muted else "normal",
                )
            elif not getattr(self.config, "mock_mode", False):
                self.start_passthrough()
        elif was_passthrough:
            self.start_passthrough()

        if self.is_audio_recording() and device_changed and not self.is_running:
            try:
                self._sync_capture_for_recording(force_restart=True)
            except Exception as exc:
                logger.warning(f"[Controller] Không thể chuyển nguồn ghi âm sang thiết bị mới: {exc}")

    def _worker_loop(self):
        """Vòng lặp thu âm M2 -> Phân đoạn VAD M3 -> Gửi nhận diện & dịch thuật (M4-M8)."""
        active_session = self.current_session_id
        prev_vad_state = None

        while self.is_running and self.current_session_id == active_session:
            try:
                frame_time, pcm_frame, rms = self.capture.frame_queue.get(timeout=0.08)
            except queue.Empty:
                continue

            # 1. Khi đang tạm dừng hoặc rút câu cuối trước khi dừng: không phân đoạn VAD mới
            if self.is_paused or self._is_stopping_drain:
                prev_vad_state = None
                while self.capture.frame_queue.qsize() > 8:
                    try:
                        _, pcm_frame, _ = self.capture.frame_queue.get_nowait()
                    except queue.Empty:
                        break
                if (
                    not self._is_draining_pause
                    and not self._is_stopping_drain
                    and not self._is_speaker_mode()
                    and not self.is_tts_playing
                    and not self._playing_tts_item
                ):
                    self._write_passthrough_frame(pcm_frame)
                continue

            # 2. Khi đang tắt mic ở chế độ dịch: bỏ qua không phân đoạn VAD/ASR
            if self.is_muted:
                prev_vad_state = None
                continue

            # 3. Bảo vệ chống tự thu vòng lặp khi lock_mic_on_playback bật
            #    hoặc khi đang thu từ Loa và đầu ra M8 phát vào cùng sink Loa đó.
            now = time.time()
            suppress = getattr(self, "_suppress_capture_on_tts", False) or getattr(self.config.audio, "lock_mic_on_playback", False)
            if suppress:
                if self.is_tts_playing or (now < self._tts_hangover_until):
                    if getattr(self.vad, "is_speaking", False):
                        self.vad.reset()
                    continue

            # M3: VAD Phân đoạn câu nói (đồng bộ khóa với thao tác flush khi bấm Tạm dừng)
            with self._vad_flow_lock:
                if self.is_paused or self._is_stopping_drain or self.current_session_id != active_session:
                    continue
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
                        self._set_status("Đang thu âm từ Loa..." if self._is_speaker_mode() else "Đang lắng nghe...", "streaming")
                    prev_vad_state = vad_state

                if vad_state == "SPEECH DETECTED" and segment is None:
                    self._asr_wakeup.set()

                if segment is not None:
                    # Đưa đoạn âm thanh vào luồng Streaming ASR/M4.5 tuần tự
                    sentence_latencies = list(self.current_sentence_latencies)
                    self.current_sentence_latencies = []
                    self._enqueue_final_segment(segment, active_session, sentence_latencies)

    def _run_asr_and_postprocess(self, audio_pcm: np.ndarray, sample_rate: int, need_timestamps: bool = True):
        """Chạy M4 ASR kèm M4.5 khôi phục dấu câu/viết hoa đa ngữ."""
        if hasattr(self.asr, "transcribe_detailed"):
            res = self.asr.transcribe_detailed(
                audio_pcm=audio_pcm,
                sample_rate=sample_rate,
                language=self.config.src_lang,
                need_timestamps=need_timestamps,
            )
            raw_text = (res.text or "").strip()
            asr_duration = float(res.latency_ms or 0.0) / 1000.0
            words = res.words
        else:
            raw_text, asr_duration = self.asr.transcribe(
                audio_pcm=audio_pcm,
                sample_rate=sample_rate,
                language=self.config.src_lang,
            )
            raw_text = (raw_text or "").strip()
            words = ()

        if not raw_text:
            return "", "", float(asr_duration), 0.0, words

        post_text = raw_text
        postprocess_duration = 0.0
        if hasattr(self, "asr_postprocessor") and self.asr_postprocessor:
            t_post = time.perf_counter()
            try:
                post_text = self.asr_postprocessor.process(
                    text=raw_text,
                    lang=self.config.src_lang,
                    engine_name=self.asr.active_engine_name,
                )
            except Exception as e_post:
                logger.warning(f"[Controller] Lỗi hậu xử lý câu ASR: {e_post}")
            postprocess_duration = time.perf_counter() - t_post

        return raw_text, (post_text or "").strip(), float(asr_duration), float(postprocess_duration), words

    def _dispatch_committed_sentence(
        self,
        commit_id: int,
        session_id: str,
        src_text: str,
        asr_duration: float,
        postprocess_duration: float,
        seg_end_time: float,
        seg_wait_time: float,
        sentence_latencies: Optional[List[float]] = None,
    ):
        """Thông báo chốt câu nguồn ngay trên UI và đẩy sang luồng M5 (MT) -> M6 (TTS) -> M7 (Scheduler) -> M8."""
        if not self.is_running or session_id != self.current_session_id:
            self.scheduler.skip_segment(session_id, commit_id)
            return

        if self.on_sentence_committed:
            self.on_sentence_committed(
                commit_id,
                src_text,
                {
                    "segment_id": commit_id,
                    "session_id": session_id,
                    "completed_at": time.strftime("%H:%M:%S"),
                    "asr_duration": round(asr_duration, 3),
                    "asr_postprocess_duration": round(postprocess_duration, 3),
                },
            )

        def _run_translation_task():
            try:
                self._translate_and_publish_sentence(
                    commit_id=commit_id,
                    session_id=session_id,
                    src_text=src_text,
                    asr_duration=asr_duration,
                    postprocess_duration=postprocess_duration,
                    seg_end_time=seg_end_time,
                    seg_wait_time=seg_wait_time,
                    sentence_latencies=sentence_latencies,
                )
            finally:
                self._finish_inflight_tx()

        with self._drain_lock:
            self._inflight_tx_count += 1
        try:
            self._executor.submit(_run_translation_task)
        except Exception:
            self._finish_inflight_tx()
            self.scheduler.skip_segment(session_id, commit_id)

    def _run_streaming_asr_step(self, active_session: str):
        """Một nhịp nhận diện trực tiếp trên buffer audio đang nói; tự động tách câu nếu hậu ASR thấy hết câu."""
        min_ms = float(getattr(self.config.asr, "streaming_min_audio_ms", 750))
        min_samples = int(self.config.audio.sample_rate * max(0.25, min_ms / 1000.0))
        snap = self.vad.get_live_audio_snapshot(min_samples=min_samples)
        if not snap:
            return False, 0.0

        audio_pcm, start_time, total_samples, speech_epoch = snap
        t_start = time.perf_counter()
        try:
            raw_text, post_text, asr_dur, post_dur, words = self._run_asr_and_postprocess(
                audio_pcm, self.config.audio.sample_rate, need_timestamps=True
            )
        except Exception as e_stream_asr:
            logger.debug(f"[Controller] Bỏ qua lỗi streaming ASR tạm thời: {e_stream_asr}")
            return True, time.perf_counter() - t_start

        decode_wall = time.perf_counter() - t_start
        if not self.is_running or active_session != self.current_session_id or self.is_paused or self._is_stopping_drain or self.is_muted:
            return True, decode_wall
        if not post_text:
            return True, decode_wall

        speech_dur = total_samples / float(self.config.audio.sample_rate)
        safety_max = float(getattr(self.config.asr, "streaming_safety_max_seconds", 15.0))
        clause_after = max(6.0, safety_max - 1.5)

        committed_sents, remainder = self._sentence_tracker.evaluate(
            post_text,
            speech_duration_sec=speech_dur,
            clause_fallback_after_sec=clause_after,
        )

        if not committed_sents:
            if post_text != self._last_live_text:
                self._last_live_text = post_text
                self._emit_live_asr(post_text, session_id=active_session)
            return True, decode_wall

        committed_joined = " ".join(committed_sents)
        cut_sample = compute_audio_cut_sample(
            completed_text=committed_joined,
            full_text=post_text,
            words=words,
            audio_pcm=audio_pcm,
            sample_rate=self.config.audio.sample_rate,
        )

        if self.vad.trim_committed_prefix(cut_sample, expected_epoch=speech_epoch):
            cut_time = start_time + (cut_sample / float(self.config.audio.sample_rate))
            wait_sec = max(0.05, cut_time - start_time)
            sentence_lats = list(self.current_sentence_latencies)
            self.current_sentence_latencies = []

            for idx, sent in enumerate(committed_sents):
                commit_id = self._allocate_commit_id()
                self._dispatch_committed_sentence(
                    commit_id=commit_id,
                    session_id=active_session,
                    src_text=sent,
                    asr_duration=asr_dur if idx == 0 else 0.0,
                    postprocess_duration=post_dur if idx == 0 else 0.0,
                    seg_end_time=cut_time,
                    seg_wait_time=wait_sec if idx == 0 else 0.0,
                    sentence_latencies=sentence_lats if idx == 0 else [],
                )

            self._last_live_text = remainder
            self._emit_live_asr(remainder, session_id=active_session)
        return True, decode_wall

    def _process_final_streaming_segment(
        self,
        segment: SpeechSegment,
        session_id: str,
        sentence_latencies: Optional[List[float]] = None,
    ):
        """Xử lý phần audio cuối cùng sau khi VAD dứt câu; tự tách thành các câu độc lập nếu có nhiều dấu hết câu."""
        if not self.is_running or session_id != self.current_session_id:
            return

        self._set_status("Đang hoàn thiện câu ASR...", "processing")
        try:
            _, post_text, asr_dur, post_dur, _ = self._run_asr_and_postprocess(
                segment.audio_pcm, segment.sample_rate, need_timestamps=False
            )
        except Exception as e_asr:
            logger.error(f"[Controller] Lỗi ASR M4 (final): {e_asr}")
            if session_id == self.current_session_id:
                self._clear_live_asr_state()
            self._set_status(f"Lỗi ASR: {e_asr}", "error")
            if self.on_error:
                self.on_error(f"Lỗi ASR: {e_asr}")
            return

        if session_id == self.current_session_id:
            self._clear_live_asr_state()

        if not post_text or session_id != self.current_session_id:
            if self.is_running and session_id == self.current_session_id and not self.is_paused and not self._is_stopping_drain and not self.is_muted:
                if not getattr(self.vad, "is_speaking", False):
                    self._set_status("Đang thu âm từ Loa..." if self._is_speaker_mode() else "Đang lắng nghe...", "streaming")
            return

        final_sents, _ = split_completed_sentences(post_text, allow_terminal_at_end=True)
        for idx, sent in enumerate(final_sents):
            commit_id = self._allocate_commit_id()
            self._dispatch_committed_sentence(
                commit_id=commit_id,
                session_id=session_id,
                src_text=sent,
                asr_duration=asr_dur if idx == 0 else 0.0,
                postprocess_duration=post_dur if idx == 0 else 0.0,
                seg_end_time=segment.end_time,
                seg_wait_time=segment.segmentation_wait_time if idx == 0 else 0.0,
                sentence_latencies=sentence_latencies if idx == 0 else [],
            )

    def _asr_streaming_worker(self, active_session: str):
        """Luồng tuần tự hóa suy luận M4/M4.5: ưu tiên xử lý FINAL theo FIFO, xen kẽ streaming live snapshot."""
        last_hop_time = 0.0
        last_decode_sec = 0.0

        while self.is_running and self.current_session_id == active_session:
            self._asr_wakeup.clear()
            drained_final = False
            while self.is_running and self.current_session_id == active_session:
                with self._drain_lock:
                    try:
                        item = self._asr_stage_queue.get_nowait()
                    except queue.Empty:
                        break
                    if item is None:
                        self._drain_cv.notify_all()
                        return
                    self._asr_processing_final = True
                try:
                    drained_final = True
                    kind, segment, sess_id, lat_list = item
                    if kind == "FINAL" and sess_id == active_session:
                        self._process_final_streaming_segment(segment, sess_id, lat_list)
                        self._sentence_tracker.reset()
                        last_decode_sec = 0.0
                        last_hop_time = time.monotonic()
                finally:
                    with self._drain_lock:
                        self._asr_processing_final = False
                        self._drain_cv.notify_all()

            if drained_final:
                continue

            if not self.is_paused and not self._is_stopping_drain and not self.is_muted and getattr(self.vad, "is_speaking", False):
                base_hop = max(0.03, float(getattr(self.config.asr, "streaming_hop_ms", 400)) / 1000.0)
                adaptive_hop = max(base_hop, last_decode_sec * 1.15)
                if (time.monotonic() - last_hop_time) >= adaptive_hop:
                    did_decode, dec_sec = self._run_streaming_asr_step(active_session)
                    last_hop_time = time.monotonic()
                    if did_decode:
                        last_decode_sec = dec_sec
                        continue
            elif not getattr(self.vad, "is_speaking", False):
                last_decode_sec = 0.0

            self._asr_wakeup.wait(timeout=0.05)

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

        # M4: ASR (Nhận diện giọng nói) + M4.5 hậu xử lý
        self._set_status("Đang nhận diện giọng nói (ASR)...", "processing")
        self._emit_partial("asr", "Đang nhận diện câu nói...", session_id=session_id)
        try:
            _, src_text, asr_duration, postprocess_duration, _ = self._run_asr_and_postprocess(
                segment.audio_pcm, segment.sample_rate, need_timestamps=False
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

        self._translate_and_publish_sentence(
            commit_id=segment.segment_id,
            session_id=session_id,
            src_text=src_text,
            asr_duration=asr_duration,
            postprocess_duration=postprocess_duration,
            seg_end_time=segment.end_time,
            seg_wait_time=segment.segmentation_wait_time,
            sentence_latencies=sentence_latencies,
        )

    def _translate_and_publish_sentence(
        self,
        commit_id: int,
        session_id: str,
        src_text: str,
        asr_duration: float,
        postprocess_duration: float,
        seg_end_time: float,
        seg_wait_time: float,
        sentence_latencies: Optional[List[float]] = None,
    ):
        """M5 Dịch -> M6 TTS -> M7 PlaybackScheduler (đúng thứ tự commit_id) -> M8 & UI Transcript."""
        if not self.is_running or session_id != self.current_session_id:
            self.scheduler.skip_segment(session_id, commit_id)
            return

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

        if session_id != self.current_session_id or not self.is_running:
            self._emit_partial("clear", "", session_id=session_id)
            self.scheduler.skip_segment(session_id, commit_id)
            return

        # Nếu không dịch được (ví dụ khi không có kết nối mạng), giữ nguyên câu gốc
        if not tgt_text or not tgt_text.strip():
            tgt_text = src_text
            if not mt_error:
                mt_error = "Không thể dịch văn bản (giữ nguyên câu gốc)"
            self._set_status(f"Lỗi dịch: {mt_error}", "error")
        elif not mt_error:
            self._emit_partial("translated", tgt_text, session_id=session_id)

        # M6 & M7: Tổng hợp giọng nói TTS và phát hành bản dịch lên UI trước khi đẩy lịch phát M8
        tts_duration = 0.0
        tts_error = None
        ready_tts_pcm = None
        ready_tts_sr = 0
        want_tts = bool(getattr(self.config, "enable_voice_translation", True) and tgt_text.strip())
        if want_tts:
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
                if not self.is_running or session_id != self.current_session_id:
                    self.scheduler.skip_segment(session_id, commit_id)
                    return
                if len(tts_pcm) > 0:
                    ready_tts_pcm = tts_pcm
                    ready_tts_sr = tts_sr
                else:
                    tts_error = err_msg or "Không tạo được âm thanh"
                    self._set_status(f"TTS lỗi: {tts_error}", "error")
            except Exception as e_tts:
                if not self.is_running or session_id != self.current_session_id:
                    self.scheduler.skip_segment(session_id, commit_id)
                    return
                tts_error = str(e_tts)
                self._set_status(f"TTS lỗi: {tts_error}", "error")
        elif not mt_error and self.is_running and session_id == self.current_session_id and not self.is_paused and not self._is_stopping_drain and not self.is_muted:
            if not getattr(self.vad, "is_speaking", False):
                self._set_status("Đang lắng nghe...", "streaming")

        # Đo đạc độ trễ đầu cuối cho câu nói này (từ lúc kết thúc âm thanh đến khi hoàn tất dịch/TTS)
        raw_e2e = time.time() - seg_end_time
        if raw_e2e < 0 or raw_e2e > 3600:
            end_to_end_latency = round(asr_duration + trans_duration + tts_duration + 0.05, 3)
        else:
            end_to_end_latency = round(raw_e2e, 3)

        latencies_for_sentence = list(sentence_latencies or self.current_sentence_latencies or [])
        latencies_for_sentence.append(asr_duration)
        latencies_for_sentence.append(trans_duration)
        if tts_duration > 0:
            latencies_for_sentence.append(tts_duration)
        latencies_for_sentence.append(end_to_end_latency)

        p90_latency = float(np.percentile(latencies_for_sentence, 90)) if latencies_for_sentence else end_to_end_latency

        self.current_sentence_latencies = []
        self.latency_records = [end_to_end_latency]

        mt_engine_name = getattr(self.translator, "active_engine_name", "Dịch M5")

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
            "segment_id": commit_id,
            "session_id": session_id,
            "completed_at": time.strftime("%H:%M:%S"),
            "wait_time": round(seg_wait_time, 3),
            "asr_duration": round(asr_duration, 3),
            "asr_postprocess_duration": round(postprocess_duration, 3),
            "trans_duration": round(trans_duration, 3),
            "mt_engine": mt_engine_name,
            "tts_engine": getattr(self.tts, "active_engine_name", "TTS"),
            "tts_duration": round(tts_duration, 3),
            "asr_error": None,
            "tts_error": tts_error,
            "mt_error": mt_error,
            "slow_warning": slow_warning,
            "latency_e2e": round(end_to_end_latency, 3),
            "p90_latency": round(p90_latency, 3),
            "p95_latency": round(p90_latency, 3)
        }

        # Cập nhật UI TRƯỚC khi submit âm thanh vào scheduler để không bao giờ kẹt "⏳ Đang dịch..." khi bắt đầu phát
        if session_id == self.current_session_id:
            if hasattr(self, "summary_manager"):
                self.summary_manager.add_utterance(src_text, tgt_text)
            if self.on_transcript:
                self.on_transcript(src_text, tgt_text, metrics)

        if ready_tts_pcm is not None:
            self.scheduler.submit_segment(
                session_id=session_id,
                segment_id=commit_id,
                audio_pcm=ready_tts_pcm,
                sample_rate=ready_tts_sr,
                volume_pct=self.config.volume
            )
        else:
            self.scheduler.skip_segment(session_id, commit_id)

    def _handle_playback_ready(self, segment_id: int, pcm_to_play: np.ndarray, duration: float):
        """M8: Nhận âm thanh tuần tự từ M7 và đưa vào hàng đợi phát M8."""
        if not self.is_running or len(pcm_to_play) == 0:
            return
        item = (self.current_session_id, segment_id, pcm_to_play, duration)
        overflowed = False
        with self._drain_lock:
            try:
                self._playback_queue.put_nowait(item)
            except queue.Full:
                overflowed = True
                try:
                    self._playback_queue.get_nowait()
                    self._playback_queue.put_nowait(item)
                except Exception:
                    pass
            self._drain_cv.notify_all()
        if overflowed:
            self._handle_buffer_overflow("Bộ đệm hàng đợi phát âm thanh TTS bị đầy")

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
        output_dev = self._resolve_effective_playback_device_id()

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
                    in_ch = 1 if pcm.ndim == 1 else pcm.shape[1]
                    self._play_pcm_with_fallback(
                        pcm_data=pcm,
                        duration_sec=dur,
                        device_id=output_dev,
                        sample_rate=sr,
                        channels=in_ch,
                        report_status=False,
                    )
            except Exception as e:
                logger.error(f"[Controller] Lỗi phát âm thanh TTS: {e}")
            finally:
                self.is_tts_playing = False
                self._apply_tts_hangover()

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


