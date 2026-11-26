"""
Bộ cài đặt & gỡ bỏ theo nhu cầu cho cả Thư viện Python (pip) và Model AI (ASR / MT / TTS / VAD).
Tách biệt hoàn toàn khỏi Qt để dùng chung được cho cả Modal UI (QThread) lẫn CLI scripts.
"""

from __future__ import annotations

import importlib
import logging
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from src.core.language_registry import (
    LIBRARY_SPECS,
    MODEL_PACK_SPECS,
    LanguagePackRegistry,
)
from src.core.paths import (
    get_translation_model_dir,
    get_writable_model_dir,
    is_frozen_app,
)

logger = logging.getLogger("LanguageInstaller")

ProgressCallback = Optional[Callable[[int, str], None]]
CancelCallback = Optional[Callable[[], bool]]


def _emit(cb: ProgressCallback, pct: int, msg: str):
    if cb:
        try:
            cb(max(0, min(100, int(pct))), msg)
        except Exception:
            pass


def _is_cancelled(cancel_check: CancelCallback) -> bool:
    if cancel_check:
        try:
            return bool(cancel_check())
        except Exception:
            return False
    return False


class LanguagePackInstaller:
    """Điều phối cài đặt thư viện pip còn thiếu và tải/gỡ model AI theo từng ngôn ngữ hoặc gói."""

    def __init__(self, registry: Optional[LanguagePackRegistry] = None):
        self.registry = registry or LanguagePackRegistry()

    def install_libraries(
        self,
        lib_keys: List[str],
        progress_cb: ProgressCallback = None,
        cancel_check: CancelCallback = None,
    ) -> Tuple[bool, str]:
        """Cài đặt các thư viện Python còn thiếu bằng pip (chỉ chạy trong môi trường Python/venv)."""
        missing = [k for k in lib_keys if k in LIBRARY_SPECS and not self.registry.is_library_installed(k)]
        if not missing:
            return True, "Tất cả thư viện cần thiết đã được cài đặt."

        if is_frozen_app():
            labels = ", ".join(LIBRARY_SPECS[k].label for k in missing)
            return False, (
                f"Bản đóng gói độc lập không thể chạy pip lúc runtime. Thiếu thư viện: {labels}."
            )

        total = len(missing)
        for idx, lib_key in enumerate(missing):
            if _is_cancelled(cancel_check):
                return False, "Đã hủy quá trình cài đặt thư viện."

            spec = LIBRARY_SPECS[lib_key]
            base_pct = int((idx / max(1, total)) * 100)
            _emit(progress_cb, base_pct, f"Đang cài đặt thư viện {spec.label}...")

            commands: List[List[str]] = []
            if spec.pip_packages:
                commands.append([sys.executable, "-m", "pip", "install", "--upgrade", *spec.pip_packages])
            if spec.no_deps_packages:
                commands.append([sys.executable, "-m", "pip", "install", "--no-deps", *spec.no_deps_packages])

            for cmd in commands:
                ok, err = self._run_pip_command(cmd, cancel_check)
                if not ok:
                    return False, f"Lỗi cài đặt {spec.label}: {err}"

        importlib.invalidate_caches()
        self.registry.invalidate_cache()
        _emit(progress_cb, 100, "Đã cài đặt xong các thư viện Python.")
        return True, "Cài đặt thư viện thành công."

    @staticmethod
    def _run_pip_command(cmd: List[str], cancel_check: CancelCallback = None) -> Tuple[bool, str]:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        output_lines: List[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                output_lines.append(line.rstrip())
                if _is_cancelled(cancel_check):
                    proc.terminate()
                    proc.wait(timeout=5)
                    return False, "Người dùng đã hủy."
            rc = proc.wait()
            if rc != 0:
                tail = "\n".join(output_lines[-6:])
                return False, f"pip exited ({rc}): {tail}"
            return True, ""
        except Exception as e:
            try:
                proc.kill()
            except Exception:
                pass
            return False, str(e)

    def _download_file_stream(
        self,
        url: str,
        dest_path: Path,
        progress_cb: ProgressCallback = None,
        cancel_check: CancelCallback = None,
        pct_start: int = 0,
        pct_end: int = 100,
        label: str = "",
    ) -> None:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        part_path = dest_path.with_suffix(dest_path.suffix + ".part")
        if part_path.exists():
            part_path.unlink()

        def _reporthook(block_num: int, block_size: int, total_size: int):
            if _is_cancelled(cancel_check):
                raise InterruptedError("Đã hủy tải xuống theo yêu cầu.")
            if total_size > 0:
                ratio = min(1.0, (block_num * block_size) / float(total_size))
                pct = int(pct_start + ratio * (pct_end - pct_start))
                mb_done = (block_num * block_size) / (1024 * 1024)
                mb_tot = total_size / (1024 * 1024)
                _emit(progress_cb, pct, f"Đang tải {label or dest_path.name}: {mb_done:.1f}/{mb_tot:.1f} MB")

        try:
            urllib.request.urlretrieve(url, str(part_path), reporthook=_reporthook)
            if _is_cancelled(cancel_check):
                raise InterruptedError("Đã hủy tải xuống theo yêu cầu.")
            part_path.replace(dest_path)
        except Exception:
            if part_path.exists():
                try:
                    part_path.unlink()
                except OSError:
                    pass
            raise

    def install_pack(
        self,
        pack_id: str,
        install_libs: bool = True,
        progress_cb: ProgressCallback = None,
        cancel_check: CancelCallback = None,
    ) -> Tuple[bool, str]:
        """Cài đặt một model pack cụ thể (kèm thư viện nếu cần)."""
        spec = MODEL_PACK_SPECS.get(pack_id)
        if not spec:
            return False, f"Không tìm thấy gói '{pack_id}'."

        if install_libs and spec.required_libs:
            ok_lib, msg_lib = self.install_libraries(
                list(spec.required_libs),
                progress_cb=lambda p, m: _emit(progress_cb, int(p * 0.25), m),
                cancel_check=cancel_check,
            )
            if not ok_lib:
                return False, msg_lib

        if self.registry.is_pack_installed(pack_id):
            _emit(progress_cb, 100, f"{spec.name} đã có sẵn.")
            return True, f"{spec.name} đã có sẵn."

        if spec.source_type == "local_only":
            return False, f"'{spec.name}' là mô hình cục bộ, không có nguồn tải tự động."

        try:
            if spec.source_type == "http_file":
                target_dir = get_writable_model_dir(spec.category_subdir, spec.subpath)
                n_urls = max(1, len(spec.source_urls))
                for idx, url in enumerate(spec.source_urls):
                    fname = url.split("/")[-1]
                    dest = target_dir / fname
                    if dest.is_file() and dest.stat().st_size > 1000:
                        continue
                    s_pct = 25 + int((idx / n_urls) * 70)
                    e_pct = 25 + int(((idx + 1) / n_urls) * 70)
                    self._download_file_stream(
                        url, dest, progress_cb=progress_cb, cancel_check=cancel_check,
                        pct_start=s_pct, pct_end=e_pct, label=fname
                    )

            elif spec.source_type == "tar_bz2":
                asr_root = get_writable_model_dir(spec.category_subdir)
                target_dir = asr_root / spec.subpath
                url = spec.source_urls[0]
                archive_name = url.split("/")[-1]
                archive_path = asr_root / archive_name

                self._download_file_stream(
                    url, archive_path, progress_cb=progress_cb, cancel_check=cancel_check,
                    pct_start=25, pct_end=80, label=spec.name
                )
                _emit(progress_cb, 85, f"Đang giải nén {archive_name}...")
                extracted_dirs_before = {p.name for p in asr_root.iterdir() if p.is_dir()}
                with tarfile.open(archive_path, "r:bz2") as tar:
                    tar.extractall(path=asr_root)
                if archive_path.exists():
                    archive_path.unlink()

                extracted_dirs_after = [
                    p for p in asr_root.iterdir()
                    if p.is_dir() and p.name not in extracted_dirs_before
                ]
                if extracted_dirs_after:
                    cand = extracted_dirs_after[0]
                    if cand != target_dir:
                        if target_dir.exists():
                            shutil.rmtree(target_dir)
                        cand.rename(target_dir)

            elif spec.source_type == "argos_bridge":
                ok, msg = self.install_argos_pair(
                    "en", spec.argos_lang, bidirectional=True, allow_pivot=False,
                    progress_cb=progress_cb, cancel_check=cancel_check
                )
                self.registry.invalidate_cache()
                return ok, msg

            elif spec.source_type == "hf_snapshot":
                from huggingface_hub import snapshot_download
                target_dir = get_writable_model_dir(spec.category_subdir, spec.subpath)
                _emit(progress_cb, 30, f"Đang tải {spec.name} từ Hugging Face ({spec.repo_id})...")
                dl_kwargs = {"repo_id": spec.repo_id, "local_dir": str(target_dir)}
                if getattr(spec, "allow_patterns", None):
                    dl_kwargs["allow_patterns"] = list(spec.allow_patterns)
                snapshot_download(**dl_kwargs)

            elif spec.source_type == "faster_whisper":
                from faster_whisper import WhisperModel
                target_dir = get_writable_model_dir(spec.category_subdir, spec.subpath)
                _emit(progress_cb, 30, f"Đang tải mô hình Faster-Whisper '{spec.repo_id}'...")
                WhisperModel(spec.repo_id, device="cpu", compute_type="int8", download_root=str(target_dir))
                # Nếu WhisperModel tạo subfolder models--Systran--faster-whisper-..., giữ download_root hợp lệ hoặc chuẩn hóa
                if not (target_dir / "model.bin").is_file():
                    for mb in target_dir.rglob("model.bin"):
                        snap_dir = mb.parent
                        if snap_dir != target_dir:
                            for item in snap_dir.iterdir():
                                dest_item = target_dir / item.name
                                if not dest_item.exists():
                                    shutil.copy2(item, dest_item) if item.is_file() else shutil.copytree(item, dest_item)
                            break

            self.registry.invalidate_cache()
            _emit(progress_cb, 100, f"Đã cài đặt xong: {spec.name}")
            return True, f"Đã cài đặt thành công {spec.name}."

        except InterruptedError as e:
            self.registry.invalidate_cache()
            return False, str(e)
        except Exception as e:
            logger.error(f"[LanguageInstaller] Lỗi cài đặt {pack_id}: {e}")
            self.registry.invalidate_cache()
            return False, f"Lỗi cài đặt {spec.name}: {e}"

    def install_argos_pair(
        self,
        src_lang: str,
        tgt_lang: str,
        bidirectional: bool = False,
        allow_pivot: bool = True,
        install_libs: bool = True,
        progress_cb: ProgressCallback = None,
        cancel_check: CancelCallback = None,
    ) -> Tuple[bool, str]:
        """Cài đặt cặp dịch Argos trực tiếp (hoặc tự động tải bắc cầu qua 'en')."""
        if install_libs and not self.registry.is_library_installed("argos_translate"):
            ok_lib, msg_lib = self.install_libraries(["argos_translate"], progress_cb=progress_cb, cancel_check=cancel_check)
            if not ok_lib:
                return False, msg_lib

        if _is_cancelled(cancel_check):
            return False, "Đã hủy cài đặt cặp Argos."

        from src.m5_mt.argos_engine import ArgosMTEngine
        argos_dir = str(get_translation_model_dir())
        engine = ArgosMTEngine(models_dir=argos_dir)

        _emit(progress_cb, 35, f"Đang tải gói dịch Argos {src_lang} ↔ {tgt_lang}...")
        ok = engine.ensure_model_downloaded(
            src_lang=src_lang,
            tgt_lang=tgt_lang,
            bidirectional=bidirectional,
            allow_pivot=allow_pivot,
            progress_callback=lambda m: _emit(progress_cb, 65, m),
        )
        self.registry.invalidate_cache()
        if ok:
            _emit(progress_cb, 100, f"Đã sẵn sàng gói dịch Argos {src_lang} ➔ {tgt_lang}.")
            return True, f"Đã sẵn sàng gói dịch Argos {src_lang} ➔ {tgt_lang}."
        return False, f"Không tìm thấy hoặc không thể tải gói Argos cho {src_lang} ➔ {tgt_lang}."

    def install_language(
        self,
        lang_code: str,
        pack_ids: Optional[List[str]] = None,
        install_libs: bool = True,
        progress_cb: ProgressCallback = None,
        cancel_check: CancelCallback = None,
    ) -> Tuple[bool, str]:
        """Cài đặt toàn bộ gói chuẩn (hoặc danh sách pack_ids chỉ định) cho một ngôn ngữ."""
        target_packs = pack_ids if pack_ids is not None else self.registry.get_default_packs_for_language(lang_code)
        if not target_packs:
            return True, f"Ngôn ngữ '{lang_code}' sử dụng dịch vụ Cloud, không cần tải model offline."

        if install_libs:
            missing_libs = self.registry.get_missing_libraries(target_packs)
            if missing_libs:
                ok_lib, msg_lib = self.install_libraries(
                    missing_libs,
                    progress_cb=lambda p, m: _emit(progress_cb, int(p * 0.25), m),
                    cancel_check=cancel_check,
                )
                if not ok_lib:
                    return False, msg_lib

        total = len(target_packs)
        for idx, pid in enumerate(target_packs):
            if _is_cancelled(cancel_check):
                return False, "Đã hủy quá trình cài đặt."
            base_p = 25 + int((idx / max(1, total)) * 75)
            span_p = max(1, int(75 / max(1, total)))

            def _sub_cb(p: int, m: str):
                _emit(progress_cb, min(99, base_p + int((p / 100.0) * span_p)), m)

            ok, msg = self.install_pack(
                pid, install_libs=False, progress_cb=_sub_cb, cancel_check=cancel_check
            )
            if not ok:
                return False, msg

        self.registry.invalidate_cache()
        _emit(progress_cb, 100, f"Đã hoàn tất cài đặt ngôn ngữ {lang_code.upper()}.")
        return True, f"Đã hoàn tất cài đặt gói ngôn ngữ {lang_code.upper()}."

    def uninstall_pack(self, pack_id: str) -> Tuple[bool, str]:
        """Gỡ bỏ một gói model khỏi đĩa."""
        spec = MODEL_PACK_SPECS.get(pack_id)
        if not spec:
            return False, f"Không tìm thấy gói '{pack_id}'."

        if spec.source_type == "argos_bridge":
            from src.m5_mt.argos_engine import ArgosMTEngine
            engine = ArgosMTEngine(models_dir=str(get_translation_model_dir()))
            removed = engine.uninstall_language(spec.argos_lang)
            for loc in self.registry.find_pack_locations(pack_id):
                if loc.is_dir():
                    try:
                        shutil.rmtree(loc)
                        removed = True
                    except OSError:
                        pass
            self.registry.invalidate_cache()
            return (True, f"Đã gỡ bỏ {spec.name}.") if removed else (False, f"Không có dữ liệu {spec.name} để gỡ.")

        locs = self.registry.find_pack_locations(pack_id)
        if not locs:
            return False, f"{spec.name} chưa được cài đặt."

        removed_any = False
        for loc in locs:
            try:
                if loc.is_dir():
                    shutil.rmtree(loc)
                    removed_any = True
                elif loc.is_file():
                    loc.unlink()
                    removed_any = True
            except OSError as e:
                logger.warning(f"[LanguageInstaller] Không thể xóa {loc}: {e}")

        self.registry.invalidate_cache()
        if removed_any:
            return True, f"Đã gỡ bỏ {spec.name}."
        return False, f"Không thể gỡ bỏ {spec.name} (kiểm tra quyền ghi)."

    def uninstall_language(self, lang_code: str, remove_shared_unused: bool = True) -> Tuple[bool, str]:
        """Gỡ bỏ các model riêng của ngôn ngữ (chỉ gỡ model dùng chung nếu không còn ngôn ngữ nào khác dùng)."""
        packs = self.registry.get_default_packs_for_language(lang_code)
        removed_names: List[str] = []
        kept_shared: List[str] = []

        for pid in packs:
            if not self.registry.is_pack_installed(pid):
                continue
            spec = MODEL_PACK_SPECS[pid]
            if spec.shared:
                if not remove_shared_unused:
                    kept_shared.append(spec.name)
                    continue
                can_rm, others = self.registry.can_safely_remove_pack(pid, excluding_lang=lang_code)
                if not can_rm:
                    kept_shared.append(f"{spec.name} (đang dùng bởi {', '.join(others)})")
                    continue
            ok, _ = self.uninstall_pack(pid)
            if ok:
                removed_names.append(spec.name)

        self.registry.invalidate_cache()
        if not removed_names and not kept_shared:
            return False, f"Ngôn ngữ {lang_code.upper()} chưa có model cục bộ để gỡ."
        msg = f"Đã gỡ: {', '.join(removed_names)}." if removed_names else "Không có gói riêng để gỡ."
        if kept_shared:
            msg += f" Giữ lại gói dùng chung: {', '.join(kept_shared)}."
        return True, msg
