#!/usr/bin/env python3
"""
Công cụ CLI quản lý cài đặt có chọn lọc Model AI & Thư viện Python theo từng ngôn ngữ.
Thay vì tải toàn bộ ~4.2 GB model và toàn bộ thư viện ngay lập tức, người dùng có thể:
  - Xem danh sách ngôn ngữ & module hỗ trợ:
      python scripts/download_models.py --list
      python scripts/download_models.py --matrix
  - Cài đặt gói chuẩn cho các ngôn ngữ mong muốn (mặc định: vi,en):
      python scripts/download_models.py --langs vi,en --with-libs
  - Cài thêm cặp dịch Argos (trực tiếp hoặc tự động bắc cầu qua 'en'):
      python scripts/download_models.py --pair vi:ja --with-libs
  - Cài thêm gói dùng chung/đa ngữ (asr_whisper_base, mt_nllb_200, tts_kokoro_base, asr_sensevoice):
      python scripts/download_models.py --packs mt_nllb_200,tts_kokoro_base --with-libs
  - Gỡ bỏ model của ngôn ngữ hoặc gói để giải phóng dung lượng:
      python scripts/download_models.py --remove ja
"""

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.core.language_installer import LanguagePackInstaller
from src.core.language_registry import (
    LIBRARY_SPECS,
    MODEL_PACK_SPECS,
    MODULE_CAPABILITY_MATRIX,
    LanguagePackRegistry,
)


def print_module_matrix():
    print("=" * 72)
    print("  TỔNG HỢP TẤT CẢ NGÔN NGỮ CÓ THỂ SỬ DỤNG THEO TỪNG NHÓM MODULE")
    print("=" * 72)
    for mod_name, engines in MODULE_CAPABILITY_MATRIX.items():
        print(f"\n[{mod_name}]")
        for eng_key, info in engines.items():
            langs = info["languages"]
            mode = "Offline" if info["offline"] else "Online/Cloud"
            libs = ", ".join(info["libs"]) if info["libs"] else "core (requests/edge-tts)"
            preview = ", ".join(langs[:12]) + (f", ... (+{len(langs)-12})" if len(langs) > 12 else "")
            print(f"  • {eng_key:20s} ({mode}, {len(langs):3d} ngôn ngữ) | Libs: {libs}")
            print(f"      Ngôn ngữ: {preview}")


def print_status_list(registry: LanguagePackRegistry, show_all: bool = False):
    print("=" * 72)
    print("  TRẠNG THÁI GÓI NGÔN NGỮ & THƯ VIỆN AI")
    print(f"  Tổng dung lượng model trên đĩa: {registry.get_total_installed_models_mb():.1f} MB")
    print("=" * 72)

    print("\n[Thư viện Python theo Engine]")
    for key, spec in LIBRARY_SPECS.items():
        ok = registry.is_library_installed(key)
        mark = "✓ Đã cài" if ok else "✗ Chưa cài"
        print(f"  {mark:12s} | {spec.key:16s} | {spec.label} (~{spec.approx_size_mb:.0f} MB)")

    print("\n[Ngôn ngữ (Core 9 + Mở rộng Argos/Whisper/Kokoro)]")
    profiles = registry.list_all_language_profiles(include_extended=show_all)
    for p in profiles:
        if not show_all and not p["is_core_9"] and p["overall_status"] == "not_installed":
            continue
        asr_s = "✓" if p["asr_ready"] else ("-" if not p["asr_has_offline"] else "✗")
        mt_s = "✓" if p["mt_ready"] else ("-" if not p["mt_has_offline"] else "✗")
        tts_s = "✓" if p["tts_ready"] else ("-" if not p["tts_has_offline"] else "✗")
        print(
            f"  {p['code']:4s} | {p['label']:28s} | ASR:{asr_s} MT:{mt_s} TTS:{tts_s} "
            f"| {p['overall_status']:13s} | {p['installed_size_mb']:6.1f} MB"
        )

    print("\n[Gói dùng chung / Đa ngữ]")
    for item in registry.get_shared_packs():
        spec = item["spec"]
        mark = "✓" if item["installed"] else "✗"
        size_str = f"{item['disk_size_mb']:.1f} MB" if item["installed"] else f"~{spec.size_mb:.0f} MB"
        print(f"  {mark} {item['pack_id']:18s} | {spec.name:38s} | {size_str}")


def main():
    parser = argparse.ArgumentParser(
        description="Cài đặt/gỡ bỏ có chọn lọc Model AI & Thư viện theo ngôn ngữ."
    )
    parser.add_argument("--langs", type=str, default=None, help="Danh sách mã ngôn ngữ cách nhau bởi dấu phẩy (vd: vi,en,ja)")
    parser.add_argument("--lang", type=str, default=None, help="Tương thích ngược: cài 1 ngôn ngữ (vd: vi)")
    parser.add_argument("--packs", type=str, default=None, help="Danh sách pack_id cần cài (vd: mt_nllb_200,tts_kokoro_base)")
    parser.add_argument("--pair", type=str, default=None, help="Cài cặp dịch Argos src:tgt (vd: vi:ja hoặc en:fr)")
    parser.add_argument("--with-libs", action="store_true", help="Tự động cài thư viện Python còn thiếu bằng pip")
    parser.add_argument("--include-whisper", action="store_true", help="Cài thêm Faster-Whisper Base")
    parser.add_argument("--list", action="store_true", help="Hiển thị trạng thái gói cài đặt hiện tại")
    parser.add_argument("--all", action="store_true", help="Hiển thị toàn bộ 118+ ngôn ngữ khi dùng --list")
    parser.add_argument("--matrix", action="store_true", help="Hiển thị ma trận tất cả ngôn ngữ theo từng module")
    parser.add_argument("--remove", type=str, default=None, help="Gỡ bỏ ngôn ngữ hoặc pack_id (vd: ja hoặc mt_nllb_200)")
    args = parser.parse_args()

    registry = LanguagePackRegistry()
    installer = LanguagePackInstaller(registry=registry)

    if args.matrix:
        print_module_matrix()
        return

    if args.list:
        print_status_list(registry, show_all=args.all)
        return

    def _progress(pct: int, msg: str):
        print(f"  [{pct:3d}%] {msg}")

    if args.remove:
        target = args.remove.strip()
        if target in MODEL_PACK_SPECS:
            ok, msg = installer.uninstall_pack(target)
        else:
            ok, msg = installer.uninstall_language(target)
        print(f"[{'✓' if ok else '!'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.pair:
        if ":" not in args.pair:
            print("[!] Định dạng --pair phải là src:tgt (ví dụ: vi:ja)")
            sys.exit(1)
        s, t = [x.strip() for x in args.pair.split(":", 1)]
        ok, msg = installer.install_argos_pair(
            s, t, bidirectional=False, allow_pivot=True, install_libs=args.with_libs, progress_cb=_progress
        )
        print(f"[{'✓' if ok else '!'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.packs:
        pack_list = [p.strip() for p in args.packs.split(",") if p.strip()]
        for pid in pack_list:
            ok, msg = installer.install_pack(pid, install_libs=args.with_libs, progress_cb=_progress)
            print(f"[{'✓' if ok else '!'}] {msg}")
        return

    raw_langs = args.langs or args.lang or "vi,en"
    lang_list = [x.strip().lower() for x in raw_langs.split(",") if x.strip()]

    print("==========================================================")
    print("  CÀI ĐẶT CÓ CHỌN LỌC MODEL AI & THƯ VIỆN THEO NGÔN NGỮ")
    print(f"  Ngôn ngữ đã chọn: {', '.join(lang_list)}")
    print("==========================================================")

    ok_vad, msg_vad = installer.install_pack("vad_silero", install_libs=args.with_libs, progress_cb=_progress)
    print(f"[{'✓' if ok_vad else '!'}] {msg_vad}")

    for lang in lang_list:
        print(f"\n[*] Đang chuẩn bị gói ngôn ngữ: {lang.upper()}...")
        ok, msg = installer.install_language(lang, install_libs=args.with_libs, progress_cb=_progress)
        print(f"[{'✓' if ok else '!'}] {msg}")

    if args.include_whisper:
        ok_w, msg_w = installer.install_pack("asr_whisper_base", install_libs=args.with_libs, progress_cb=_progress)
        print(f"[{'✓' if ok_w else '!'}] {msg_w}")


if __name__ == "__main__":
    main()
