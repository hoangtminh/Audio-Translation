#!/usr/bin/env python3
"""
Tự động tải và chuẩn bị mô hình AI offline cho bộ đóng gói Desktop:
1. Silero VAD ONNX (~2 MB) -> assets/models/vad/silero_vad.onnx
2. Sherpa-ONNX Zipformer Vi (~26 MB int8) -> assets/models/asr/sherpa_zipformer_vi
3. Sherpa-ONNX SenseVoice (~163 MB int8) -> assets/models/asr/sherpa_sensevoice
4. Faster-Whisper Base int8 -> assets/models/asr/whisper-base-int8
"""

import os
import sys
import tarfile
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.core.paths import get_asset_path


def download_silero_vad():
    vad_dir = Path(get_asset_path("models/vad"))
    vad_dir.mkdir(parents=True, exist_ok=True)
    vad_path = vad_dir / "silero_vad.onnx"

    if vad_path.is_file() and vad_path.stat().st_size > 1_000_000:
        print(f"[✓] Silero VAD ONNX đã có sẵn: {vad_path}")
        return

    print("[*] Đang tải mô hình Silero VAD ONNX từ GitHub...")
    import requests
    url = "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx"
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        with open(vad_path, "wb") as f:
            f.write(r.content)
        print(f"[+] Đã lưu Silero VAD thành công: {vad_path}")
    except Exception as e:
        print(f"[!] Cảnh báo: Không thể tải silero_vad.onnx trực tiếp ({e}). Sẽ sử dụng VAD RMS mặc định.")


def download_sherpa_models():
    asr_dir = Path(get_asset_path("models/asr"))
    asr_dir.mkdir(parents=True, exist_ok=True)

    models_info = {
        "sherpa_zipformer_vi": {
            "name": "Sherpa-Zipformer Tiếng Việt (int8)",
            "url": "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09.tar.bz2",
            "archive": "sherpa-onnx-zipformer-vi-30M-int8-2026-02-09.tar.bz2",
            "target": asr_dir / "sherpa_zipformer_vi"
        },
        "sherpa_sensevoice": {
            "name": "Sherpa-SenseVoice Đa ngôn ngữ (int8)",
            "url": "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2",
            "archive": "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2",
            "target": asr_dir / "sherpa_sensevoice"
        }
    }

    for key, info in models_info.items():
        target = info["target"]
        if target.is_dir() and any(target.iterdir()):
            print(f"[✓] {info['name']} đã có sẵn: {target}")
            continue

        print(f"[*] Đang tải {info['name']} từ GitHub...")
        archive_path = asr_dir / info["archive"]
        try:
            urllib.request.urlretrieve(info["url"], archive_path)
            print(f"[*] Đang giải nén {info['archive']}...")
            with tarfile.open(archive_path, "r:bz2") as tar:
                tar.extractall(path=asr_dir)

            for cand in asr_dir.iterdir():
                if cand.is_dir() and cand != target:
                    if ("zipformer-vi" in cand.name and key == "sherpa_zipformer_vi") or \
                       ("sense-voice" in cand.name and key == "sherpa_sensevoice"):
                        if target.exists():
                            import shutil
                            shutil.rmtree(target)
                        cand.rename(target)
                        break

            if archive_path.exists():
                archive_path.unlink()
            print(f"[+] {info['name']} đã sẵn sàng tại {target}")
        except Exception as e:
            print(f"[!] Lỗi khi tải {info['name']}: {e}")


def check_whisper_model():
    asr_dir = Path(get_asset_path("models/asr/whisper-base-int8"))
    model_bin = asr_dir / "model.bin"
    if model_bin.is_file():
        print(f"[✓] Mô hình Faster-Whisper Base int8 đã có sẵn: {asr_dir}")
        return

    print("[*] Đang kiểm tra tải Faster-Whisper Base int8 qua faster_whisper.WhisperModel...")
    try:
        from faster_whisper import WhisperModel
        asr_dir.mkdir(parents=True, exist_ok=True)
        WhisperModel("base", device="cpu", compute_type="int8", download_root=str(asr_dir))
        print(f"[+] Đã tải mô hình Whisper thành công về: {asr_dir}")
    except Exception as e:
        print(f"[!] Lỗi khi nạp/tải mô hình Whisper: {e}")


def main():
    print("==========================================================")
    print("  CHUẨN BỊ MÔ HÌNH AI OFFLINE CHO BỘ ĐÓNG GÓI DESKTOP")
    print("==========================================================")
    download_silero_vad()
    download_sherpa_models()
    check_whisper_model()
    print("[*] Hoàn tất chuẩn bị tài nguyên mô hình!")


if __name__ == "__main__":
    main()
