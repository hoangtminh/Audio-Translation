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


def download_sherpa_models(target_lang: str = "vi"):
    """
    Tải mô hình Sherpa-ONNX ASR đơn ngữ chuyên biệt cho ngôn ngữ yêu cầu.
    TUYỆT ĐỐI KHÔNG tải mô hình đa ngôn ngữ cồng kềnh (SenseVoice / Whisper đa ngữ).
    Chỉ tải chính xác mô hình đơn ngữ tương ứng với target_lang.
    """
    asr_dir = Path(get_asset_path("models/asr"))
    asr_dir.mkdir(parents=True, exist_ok=True)

    models_info = {
        "vi": {
            "key": "sherpa_zipformer_vi",
            "name": "Sherpa-Zipformer Tiếng Việt Chuyên Biệt (30M int8)",
            "url": "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09.tar.bz2",
            "archive": "sherpa-onnx-zipformer-vi-30M-int8-2026-02-09.tar.bz2",
            "target": asr_dir / "sherpa_zipformer_vi"
        },
        "en": {
            "key": "sherpa_zipformer_en",
            "name": "Sherpa-Zipformer Tiếng Anh Chuyên Biệt (Small 2023-06-26)",
            "url": "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2",
            "archive": "sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2",
            "target": asr_dir / "sherpa_zipformer_en"
        }
    }

    if target_lang not in models_info:
        print(f"[*] Không có mô hình Zipformer đơn ngữ riêng cho '{target_lang}'. Bỏ qua.")
        return

    info = models_info[target_lang]
    target = info["target"]
    if target.is_dir() and any(target.iterdir()):
        print(f"[✓] {info['name']} đã có sẵn: {target}")
        return

    print(f"[*] Đang tải {info['name']} từ GitHub (Chính xác cho ngôn ngữ '{target_lang}')...")
    archive_path = asr_dir / info["archive"]
    try:
        urllib.request.urlretrieve(info["url"], archive_path)
        print(f"[*] Đang giải nén {info['archive']}...")
        with tarfile.open(archive_path, "r:bz2") as tar:
            tar.extractall(path=asr_dir)

        for cand in asr_dir.iterdir():
            if cand.is_dir() and cand != target:
                if ("zipformer-vi" in cand.name and target_lang == "vi") or \
                   ("zipformer" in cand.name and "en" in cand.name and target_lang == "en"):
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


def check_whisper_model(target_lang: str = "vi", enabled: bool = False):
    """
    Chỉ tải mô hình Whisper nếu người dùng yêu cầu tường minh (enabled=True).
    TUYỆT ĐỐI KHÔNG tải mô hình Whisper đa ngôn ngữ khổng lồ khi chạy offline tiếng Việt.
    Nếu tải cho tiếng Anh, chỉ tải bản chuyên biệt 'base.en' (monolingual).
    """
    if not enabled:
        print("[*] Bỏ qua tải Whisper đa ngôn ngữ theo nguyên tắc: Chỉ tải mô hình đơn ngữ chuyên biệt.")
        return

    model_name = "base.en" if target_lang == "en" else "base"
    asr_dir = Path(get_asset_path(f"models/asr/whisper-{model_name}-int8"))
    model_bin = asr_dir / "model.bin"
    if model_bin.is_file():
        print(f"[✓] Mô hình Faster-Whisper {model_name} đã có sẵn: {asr_dir}")
        return

    print(f"[*] Đang tải Faster-Whisper {model_name} (Chuyên biệt cho '{target_lang}')...")
    try:
        from faster_whisper import WhisperModel
        asr_dir.mkdir(parents=True, exist_ok=True)
        WhisperModel(model_name, device="cpu", compute_type="int8", download_root=str(asr_dir))
        print(f"[+] Đã tải mô hình Whisper thành công về: {asr_dir}")
    except Exception as e:
        print(f"[!] Lỗi khi nạp/tải mô hình Whisper: {e}")


def download_tts_models(target_lang: str = "vi", bundle_only: bool = True):
    """
    Chỉ tải mô hình TTS đơn ngữ cho chính xác ngôn ngữ yêu cầu (target_lang).
    TUYỆT ĐỐI KHÔNG tải toàn bộ danh mục giọng đọc đa ngữ.
    """
    from src.core.paths import get_tts_models_dir, get_tts_catalog_path
    import json

    catalog_path = Path(get_tts_catalog_path())
    tts_dir = Path(get_tts_models_dir())
    tts_dir.mkdir(parents=True, exist_ok=True)

    if not catalog_path.is_file():
        print(f"[!] Không tìm thấy tts_catalog.json tại {catalog_path}")
        return

    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    # Lọc nghiêm ngặt: Chỉ tải các giọng đọc thuộc đúng ngôn ngữ yêu cầu
    matched_voices = [
        v for v in catalog.get("voices", [])
        if v.get("lang") == target_lang and (not bundle_only or v.get("is_bundled", False))
    ]

    if not matched_voices:
        print(f"[*] Không có giọng đọc TTS bundle sẵn cho ngôn ngữ '{target_lang}'.")
        return

    for voice in matched_voices:
        voice_id = voice["id"]
        urls = voice.get("files", [])
        if not urls:
            continue

        print(f"[*] Kiểm tra mô hình TTS đơn ngữ ({target_lang}): {voice.get('name', voice_id)}")
        for url in urls:
            fname = url.split("/")[-1]
            target_path = tts_dir / fname
            if target_path.is_file() and target_path.stat().st_size > 1000:
                print(f"  [✓] Đã có sẵn: {fname}")
                continue
            print(f"  [*] Đang tải {fname} ({voice.get('size_mb', '?')} MB)...")
            try:
                urllib.request.urlretrieve(url, target_path)
                print(f"  [+] Đã tải xong: {fname}")
            except Exception as e:
                print(f"  [!] Lỗi khi tải {fname}: {e}")


def download_argos_models(src_lang: str = "vi", tgt_lang: str = "en"):
    """
    Cài đặt chính xác gói mô hình dịch thuật cặp ngôn ngữ (Pairwise .argosmodel).
    TUYỆT ĐỐI KHÔNG sử dụng mô hình đa ngôn ngữ cồng kềnh (NLLB-200 / mBART).
    """
    try:
        import argostranslate.package
        import argostranslate.translate

        print(f"[*] Kiểm tra gói dịch offline Argos cho cặp '{src_lang} -> {tgt_lang}'...")
        installed = argostranslate.package.get_installed_packages()
        has_pair = any(p.from_code == src_lang and p.to_code == tgt_lang for p in installed)
        if has_pair:
            print(f"[✓] Gói dịch Argos '{src_lang} -> {tgt_lang}' đã được cài đặt sẵn.")
            return

        print(f"[*] Đang cập nhật danh mục gói Argos Translate...")
        argostranslate.package.update_package_index()
        available = argostranslate.package.get_available_packages()
        package_to_install = next(
            (p for p in available if p.from_code == src_lang and p.to_code == tgt_lang),
            None
        )
        if package_to_install:
            print(f"[*] Đang tải và cài đặt gói đơn cặp: {package_to_install}...")
            download_path = package_to_install.download()
            argostranslate.package.install_from_path(download_path)
            print(f"[+] Đã cài đặt thành công gói '{src_lang} -> {tgt_lang}'!")
        else:
            print(f"[!] Không tìm thấy gói Argos đơn cặp cho '{src_lang} -> {tgt_lang}'.")
    except Exception as e:
        print(f"[!] Không thể tự động nạp gói Argos: {e}")


def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="Tự động tải chính xác các mô hình AI offline đơn ngữ theo ngôn ngữ yêu cầu."
    )
    parser.add_argument("--lang", type=str, default="vi", help="Ngôn ngữ cần tải mô hình (Mặc định: vi)")
    parser.add_argument("--include-whisper", action="store_true", help="Cho phép tải mô hình Whisper nếu cần")
    args = parser.parse_args()

    print("==========================================================")
    print("  CHUẨN BỊ MÔ HÌNH AI OFFLINE ĐƠN NGỮ CHUYÊN BIỆT")
    print(f"  Ngôn ngữ chỉ định: {args.lang.upper()}")
    print("  Quy tắc: Tuyệt đối không dùng mô hình offline đa ngữ")
    print("==========================================================")
    download_silero_vad()
    download_sherpa_models(target_lang=args.lang)
    check_whisper_model(target_lang=args.lang, enabled=args.include_whisper)
    download_tts_models(target_lang=args.lang, bundle_only=True)
    if args.lang in ("vi", "en"):
        download_argos_models(src_lang="vi", tgt_lang="en")
        download_argos_models(src_lang="en", tgt_lang="vi")
    print("[*] Hoàn tất chuẩn bị tài nguyên mô hình đơn ngữ chuyên biệt!")


if __name__ == "__main__":
    main()
