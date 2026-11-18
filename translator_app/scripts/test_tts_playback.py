#!/usr/bin/env python3
"""
scripts/test_tts_playback.py
Script kiểm tra kết nối trực tiếp từ Text-to-Speech tới cổng phát âm thanh (Speakers / Headphones / Virtual Mic).
AI Audio Translator (SOICT / HUST)
"""

import sys
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.m6_tts.tts_engine import TextToSpeechEngine
import sounddevice as sd


def main():
    parser = argparse.ArgumentParser(description="Kiểm tra phát âm thanh TTS trực tiếp ra loa/tai nghe.")
    parser.add_argument("--text", type=str, default=None, help="Văn bản cần phát âm thanh")
    parser.add_argument("--lang", type=str, default="vi", choices=["vi", "en", "ja", "zh"], help="Ngôn ngữ (vi, en, ja, zh)")
    parser.add_argument("--engine", type=str, default="auto", choices=["auto", "piper", "sherpa", "edge_tts", "kokoro", "google_tts", "elevenlabs"], help="Động cơ TTS (auto, piper, sherpa, edge_tts, kokoro, google_tts, elevenlabs)")
    parser.add_argument("--voice", type=str, default=None, help="Tên giọng đọc (tùy chọn)")
    parser.add_argument("--speed", type=float, default=1.0, help="Tốc độ nói (0.5 - 2.0)")
    args = parser.parse_args()

    default_texts = {
        "vi": "Xin chào! Phân hệ Text to Speech đã được kết nối thành công tới cổng âm thanh đầu ra.",
        "en": "Hello! Text to speech module is now successfully connected to the audio output.",
        "ja": "こんにちは、音声合成がオーディオ出力に正常に接続されました。",
        "zh": "你好，语音合成模块已成功连接到音频输出。"
    }

    text = args.text or default_texts.get(args.lang, default_texts["vi"])
    print(f"\n[*] Đang khởi tạo TextToSpeechEngine...")
    engine = TextToSpeechEngine()

    print(f"[*] Engine: {args.engine.upper()} | Ngôn ngữ: {args.lang.upper()}")
    print(f"[*] Văn bản: \"{text}\"")
    print(f"[*] Đang tổng hợp âm thanh...")

    pcm, sr, duration = engine.synthesize(
        text=text,
        lang=args.lang,
        voice_id=args.voice,
        speed=args.speed,
        engine=args.engine
    )

    if len(pcm) == 0:
        print("[!] Không tạo được âm thanh. Vui lòng kiểm tra lại cấu hình mô hình hoặc kết nối mạng.")
        sys.exit(1)

    audio_len = len(pcm) / sr
    print(f"[+] Tổng hợp thành công qua engine: {engine.active_engine_name}")
    print(f"    - Số mẫu PCM: {len(pcm)}")
    print(f"    - Tần số lấy mẫu: {sr} Hz")
    print(f"    - Độ dài âm thanh: {audio_len:.2f} giây")
    print(f"    - Thời gian tính toán: {duration * 1000:.1f} ms")
    print(f"    - Hệ số thời gian thực (RTF): {duration / audio_len:.3f}")

    print(f"\n[*] Đang phát âm thanh ra cổng thiết bị mặc định (Speakers / Headphones)...")
    try:
        sd.play(pcm, sr)
        sd.wait()
        print("[✓] Đã phát âm thanh hoàn tất!")
    except Exception as e:
        print(f"[!] Lỗi khi phát âm thanh qua sounddevice: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

