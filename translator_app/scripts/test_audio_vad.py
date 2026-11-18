#!/usr/bin/env python3
"""
translator_app/scripts/test_audio_vad.py
Script kiểm tra độc lập luồng Thu âm Micro (M2) và Nhận diện tiếng nói / Ngắt câu VAD (M3).
Cho phép thay đổi thông số động và bật/tắt các bộ lọc từ dòng lệnh (CLI).
"""

import sys
import time
import argparse
from pathlib import Path
import numpy as np

# Đảm bảo import đúng cấu trúc thư mục
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.m2_capture.audio_capture import AudioCapture
from src.m3_vad.vad import VoiceActivityDetector


def main():
    parser = argparse.ArgumentParser(
        description="Kiểm tra độc lập Module M2 (Audio Capture) & Module M3 (VAD) thời gian thực."
    )
    parser.add_argument("--device", type=str, default=None, help="ID hoặc tên Microphone phần cứng (mặc định: auto)")
    parser.add_argument("--list-devices", action="store_true", help="Liệt kê danh sách micro phần cứng rồi thoát")
    parser.add_argument("--sample-rate", type=int, default=16000, help="Tần số lấy mẫu Hz (Mặc định: 16000)")
    parser.add_argument("--frame-ms", type=int, default=30, help="Thời lượng frame ms (Mặc định: 30)")
    parser.add_argument("--high-pass", type=int, default=80, help="Tần số cắt bộ lọc thông cao Hz (Mặc định: 80)")
    parser.add_argument("--silence-thresh", type=float, default=0.04, help="Ngưỡng năng lượng RMS (Mặc định: 0.04)")
    parser.add_argument("--silence-frames", type=int, default=17, help="Số frame im lặng để chốt ngắt câu ~500ms (Mặc định: 17)")
    parser.add_argument("--min-speech-frames", type=int, default=8, help="Số frame tối thiểu tính là tiếng nói (Mặc định: 8)")
    parser.add_argument("--max-duration", type=float, default=2.0, help="Thời lượng tối đa của một đoạn PCM để giảm trễ (Mặc định: 2.0s)")
    parser.add_argument("--min-chunk", type=float, default=1.0, help="Thời lượng tối thiểu trước khi cho phép ngắt vi mô (Mặc định: 1.0s)")
    parser.add_argument("--micropause-frames", type=int, default=4, help="Số frame ngắt nhẹ giữa từ để tách tự nhiên (Mặc định: 4)")
    parser.add_argument("--use-rms-only", action="store_true", help="Bắt buộc dùng bộ dò RMS, tắt mạng nơ-ron Silero VAD")
    args = parser.parse_args()

    if args.list_devices:
        print("\n" + "=" * 65)
        print("🎙 DANH SÁCH THIẾT BỊ MICROPHONE THẬT PHÁT HIỆN ĐƯỢC (PIPEWIRE / ALSA)")
        print("=" * 65)
        devices = AudioCapture.list_input_devices()
        if not devices:
            print("[!] Không tìm thấy thiết bị Microphone nào đang hoạt động.")
        for idx, dev in enumerate(devices):
            def_tag = " [MẶC ĐỊNH]" if dev.get("is_default") else ""
            print(f" [{idx + 1}] ID: {dev['id']} | Tên: {dev['name']}{def_tag}")
            print(f"     Kênh: {dev['channels']} | Tần số mẫu: {dev['sample_rate']} Hz")
        print("=" * 65)
        sys.exit(0)

    print("\n" + "=" * 65)
    print("▶ KHỞI ĐỘNG KIỂM THỬ ĐỘC LẬP MODULE M2 (CAPTURE) & M3 (VAD)")
    print("=" * 65)
    print(f"[*] Cấu hình Micro:")
    print(f"    - Thiết bị: {args.device or 'Mặc định hệ thống'}")
    print(f"    - Tần số lấy mẫu: {args.sample_rate} Hz | Frame: {args.frame_ms} ms")
    print(f"[*] Cấu hình Bộ lọc VAD:")
    print(f"    - Chế độ VAD: {'CHỈ DÙNG RMS ENERGY (Silero TẮT)' if args.use_rms_only else 'MẠNG NƠ-RON SILERO VAD (Fallback RMS)'}")
    print(f"    - Ngưỡng RMS (silence_thresh): {args.silence_thresh}")
    print(f"    - Frame im lặng chốt câu (silence_frames): {args.silence_frames} (~{args.silence_frames * args.frame_ms} ms)")
    print(f"    - Frame tối thiểu phát ngôn (min_speech): {args.min_speech_frames} (~{args.min_speech_frames * args.frame_ms} ms)")
    print(f"    - Thời lượng tối đa 1 câu (max_duration): {args.max_duration} s")
    print("=" * 65)
    print("[*] Nhấn Ctrl+C để dừng kiểm thử bất kỳ lúc nào.\n")

    vad = VoiceActivityDetector(
        sample_rate=args.sample_rate,
        silence_threshold=args.silence_thresh,
        silence_frames_limit=args.silence_frames,
        min_speech_frames=args.min_speech_frames,
        max_duration_seconds=args.max_duration,
        min_chunk_duration=args.min_chunk,
        micropause_frames_limit=args.micropause_frames,
        model_path=None if args.use_rms_only else None
    )
    if args.use_rms_only:
        vad._silero_detector = None

    print(f"[+] Trạng thái Silero VAD hoạt động: {'BẬT (ONNX)' if vad.is_silero_active else 'TẮT (Dùng bộ dò RMS)'}")

    last_vol_pct = 0
    last_rms = 0.0

    def on_volume(pct: int, rms_val: float):
        nonlocal last_vol_pct, last_rms
        last_vol_pct = pct
        last_rms = rms_val

    capture = AudioCapture(
        sample_rate=args.sample_rate,
        frame_duration_ms=args.frame_ms,
        channels=1,
        high_pass_filter=args.high_pass,
        on_volume_callback=on_volume
    )

    try:
        capture.start(device_id=args.device)
    except Exception as e:
        print(f"[!] Lỗi khi mở micro: {e}")
        sys.exit(1)

    print("[*] Micro đang thu âm trực tiếp... Hãy nói thử vào micro!")
    session_id = f"test_cli_{int(time.time())}"
    completed_count = 0

    try:
        while True:
            try:
                frame_time, pcm_frame, rms = capture.frame_queue.get(timeout=0.1)
            except Exception:
                continue

            segment, state = vad.process_frame(
                frame_time=frame_time,
                pcm_frame=pcm_frame,
                rms=rms,
                session_id=session_id
            )

            # Vẽ thanh đo volume ASCII
            bar_len = 25
            filled_len = int(bar_len * (last_vol_pct / 100.0))
            meter = "█" * filled_len + "░" * (bar_len - filled_len)

            state_color = "\033[92m[NÓI / SPEECH]\033[0m" if state == "SPEECH DETECTED" else "\033[90m[IM LẶNG / SILENCE]\033[0m"

            sys.stdout.write(
                f"\r{state_color} Âm lượng: [{meter}] {last_vol_pct:3d}% (RMS: {last_rms:.4f}) | Đã chốt: {completed_count} câu"
            )
            sys.stdout.flush()

            if segment is not None:
                completed_count += 1
                dur = len(segment.audio_data) / args.sample_rate
                sys.stdout.write(
                    f"\n\033[96m[✓ CHỐT CÂU #{segment.segment_id}]\033[0m Thời lượng: {dur:.2f}s | "
                    f"Mẫu PCM: {len(segment.audio_data)} | RMS trung bình: {np.sqrt(np.mean(segment.audio_data**2)):.4f}\n"
                )
                sys.stdout.flush()

    except KeyboardInterrupt:
        print("\n\n[*] Đang dừng thu âm và dọn dẹp tài nguyên...")
    finally:
        capture.stop()
        print(f"[✓] Đã kết thúc kiểm thử. Tổng số câu chốt được: {completed_count}")


if __name__ == "__main__":
    main()
