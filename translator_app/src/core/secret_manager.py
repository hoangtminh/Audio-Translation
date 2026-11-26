"""
src/core/secret_manager.py
Quản lý khóa bí mật an toàn (API Keys & Private Credentials) cho ứng dụng Desktop AI Audio Translator.

Nguyên tắc bảo mật:
1. Lưu trữ trực tiếp trong OS Keyring (GNOME Keyring / SecretService, KWallet, Windows Credential Manager, macOS Keychain).
2. Chỉ fallback sang kho lưu trữ người dùng tại thư mục OS (chmod 600) khi môi trường không có Keyring hoạt động.
3. Tuyệt đối KHÔNG đọc/gắn key vào biến môi trường (os.environ) hoặc file cấu hình nằm trong thư mục app.
"""

import os
import json
import logging
import threading
from typing import Dict, Optional

logger = logging.getLogger("SecretManager")

try:
    import keyring
    HAS_KEYRING = True
except ImportError:
    HAS_KEYRING = False


class SecretManager:
    SERVICE_NAME = "AIAudioTranslator"
    _lock = threading.RLock()
    _secret_cache: Dict[str, str] = {}
    _usable_keyring_cache: Optional[bool] = None
    _fallback_mtime_ns: Optional[int] = None

    @classmethod
    def clear_cache(cls) -> None:
        """Xóa cache secret trong tiến trình (dùng khi kiểm thử hoặc đổi profile)."""
        with cls._lock:
            cls._secret_cache.clear()
            cls._usable_keyring_cache = None
            cls._fallback_mtime_ns = None

    @classmethod
    def _fallback_file_mtime(cls, fallback_file: str) -> Optional[int]:
        try:
            return os.stat(fallback_file).st_mtime_ns if os.path.exists(fallback_file) else None
        except OSError:
            return None

    @classmethod
    def _get_fallback_file(cls) -> str:
        from src.core.paths import get_user_config_dir
        config_dir = get_user_config_dir()
        return str(config_dir / ".secrets.json")

    @classmethod
    def _is_usable_keyring(cls) -> bool:
        """Kiểm tra hệ thống có backend Keyring thực sự an toàn hay không (tránh PlaintextKeyring làm fallback chính)."""
        if not HAS_KEYRING:
            return False
        with cls._lock:
            if cls._usable_keyring_cache is not None:
                return cls._usable_keyring_cache
            try:
                kr = keyring.get_keyring()
                cls_name = type(kr).__name__
                if cls_name == "ChainerBackend" and hasattr(kr, "backends"):
                    usable = any(
                        type(b).__name__ not in ("PlaintextKeyring", "NullKeyring")
                        and getattr(b, "priority", 0) >= 1
                        for b in kr.backends
                    )
                else:
                    usable = cls_name not in ("PlaintextKeyring", "NullKeyring")
                cls._usable_keyring_cache = usable
                return usable
            except Exception:
                return False

    @classmethod
    def save_secret(cls, key_name: str, secret_val: str) -> bool:
        """Lưu khóa bí mật vào OS Keyring; chỉ dùng file user-dir chmod 600 nếu OS Keyring không khả dụng."""
        secret_val = (secret_val or "").strip()

        # 1. Ưu tiên lưu trực tiếp vào OS Keyring
        with cls._lock:
            cls._secret_cache[key_name] = secret_val

        if HAS_KEYRING:
            try:
                if secret_val:
                    keyring.set_password(cls.SERVICE_NAME, key_name, secret_val)
                else:
                    try:
                        keyring.delete_password(cls.SERVICE_NAME, key_name)
                    except Exception:
                        pass

                # Nếu OS Keyring hoạt động, xóa key khỏi file fallback plaintext nếu trước đây từng tồn tại
                if cls._is_usable_keyring():
                    cls._remove_from_fallback_file(key_name)
                    with cls._lock:
                        cls._fallback_mtime_ns = cls._fallback_file_mtime(cls._get_fallback_file())
                    return True
            except Exception as e:
                logger.debug(f"[SecretManager] Keyring không khả dụng ({e}), chuyển fallback user-dir.")

        # 2. Fallback an toàn tại thư mục cấu hình OS của user (chmod 600, ngoài app/)
        fallback_file = cls._get_fallback_file()
        data = {}
        if os.path.exists(fallback_file):
            try:
                with open(fallback_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = {}

        if secret_val:
            data[key_name] = secret_val
        else:
            data.pop(key_name, None)

        try:
            if not data:
                if os.path.exists(fallback_file):
                    os.remove(fallback_file)
                return True
            with open(fallback_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            try:
                os.chmod(fallback_file, 0o600)
            except Exception:
                pass
            with cls._lock:
                cls._fallback_mtime_ns = cls._fallback_file_mtime(fallback_file)
            return True
        except Exception as e:
            logger.error(f"[SecretManager] Không thể ghi fallback file: {e}")
            return False

    @classmethod
    def _remove_from_fallback_file(cls, key_name: str) -> None:
        fallback_file = cls._get_fallback_file()
        if not os.path.exists(fallback_file):
            return
        try:
            with open(fallback_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and key_name in data:
                data.pop(key_name, None)
                if not data:
                    os.remove(fallback_file)
                else:
                    with open(fallback_file, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2, ensure_ascii=False)
                    try:
                        os.chmod(fallback_file, 0o600)
                    except Exception:
                        pass
        except Exception:
            pass

    @classmethod
    def get_secret(cls, key_name: str) -> str:
        """Đọc khóa bí mật từ OS Keyring (hoặc fallback file user-dir) có cache RAM theo phiên."""
        fallback_file = cls._get_fallback_file()
        cur_mtime = cls._fallback_file_mtime(fallback_file)
        with cls._lock:
            if cur_mtime != cls._fallback_mtime_ns:
                cls._secret_cache.clear()
                cls._fallback_mtime_ns = cur_mtime
            if key_name in cls._secret_cache:
                return cls._secret_cache[key_name]

        val_out = ""
        # 1. Đọc từ OS Keyring
        if HAS_KEYRING:
            try:
                val = keyring.get_password(cls.SERVICE_NAME, key_name)
                if val:
                    val_out = val.strip()
            except Exception:
                pass

        # 2. Đọc từ file fallback user-dir (nếu có)
        if not val_out and os.path.exists(fallback_file):
            try:
                with open(fallback_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    val = data.get(key_name, "")
                    if val:
                        val_out = str(val).strip()
            except Exception:
                pass

        with cls._lock:
            cls._fallback_mtime_ns = cls._fallback_file_mtime(fallback_file)
            cls._secret_cache[key_name] = val_out
        return val_out

    @classmethod
    def delete_secret(cls, key_name: str) -> bool:
        return cls.save_secret(key_name, "")
