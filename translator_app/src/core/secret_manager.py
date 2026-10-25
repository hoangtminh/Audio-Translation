"""
src/core/secret_manager.py
Quản lý khóa bí mật an toàn (API Keys) cho ứng dụng Desktop AI Audio Translator.
Khoa Kỹ thuật Máy tính - SOICT / HUST

Tuân thủ kiến trúc bảo mật:
1. Sử dụng OS Keyring (GNOME Keyring, KWallet, Windows Credential Manager, macOS Keychain).
2. Fallback tự động sang file ẩn .secrets.json (chmod 600) tại thư mục cấu hình OS.
"""

import os
import json
import logging
from typing import Optional, Dict

logger = logging.getLogger("SecretManager")

try:
    import keyring
    HAS_KEYRING = True
except ImportError:
    HAS_KEYRING = False


class SecretManager:
    SERVICE_NAME = "AIAudioTranslator"

    @classmethod
    def _get_fallback_file(cls) -> str:
        from src.core.paths import get_user_config_dir
        config_dir = get_user_config_dir()
        return str(config_dir / ".secrets.json")

    @classmethod
    def save_secret(cls, key_name: str, secret_val: str) -> bool:
        """Lưu khóa bí mật vào OS Keyring hoặc file ẩn an toàn."""
        secret_val = (secret_val or "").strip()
        saved_keyring = False

        # 1. Thử lưu vào OS Keyring
        if HAS_KEYRING:
            try:
                if secret_val:
                    keyring.set_password(cls.SERVICE_NAME, key_name, secret_val)
                else:
                    try:
                        keyring.delete_password(cls.SERVICE_NAME, key_name)
                    except Exception:
                        pass
                saved_keyring = True
            except Exception as e:
                logger.debug(f"[SecretManager] Keyring không khả dụng ({e}), dùng fallback file.")

        # 2. Luôn đồng bộ vào file fallback an toàn (.secrets.json chmod 600)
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
            with open(fallback_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            try:
                os.chmod(fallback_file, 0o600)
            except Exception:
                pass
            return True
        except Exception as e:
            logger.error(f"[SecretManager] Không thể ghi fallback file: {e}")
            return saved_keyring

    @classmethod
    def get_secret(cls, key_name: str) -> str:
        """Đọc khóa bí mật: Ưu tiên Keyring -> Fallback File -> Biến môi trường."""
        # 1. Đọc từ OS Keyring
        if HAS_KEYRING:
            try:
                val = keyring.get_password(cls.SERVICE_NAME, key_name)
                if val:
                    return val.strip()
            except Exception:
                pass

        # 2. Đọc từ Fallback File
        fallback_file = cls._get_fallback_file()
        if os.path.exists(fallback_file):
            try:
                with open(fallback_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    val = data.get(key_name, "")
                    if val:
                        return str(val).strip()
            except Exception:
                pass

        # 3. Fallback biến môi trường nếu có
        env_map = {
            "azure_api_key": "AZURE_TRANSLATOR_KEY",
            "deepl_api_key": "DEEPL_API_KEY",
            "libre_api_key": "LIBRETRANSLATE_API_KEY",
            "hf_token": "HF_TOKEN"
        }
        env_var = env_map.get(key_name, "")
        if env_var:
            val = os.getenv(env_var, "")
            if val:
                return val.strip()

        return ""

    @classmethod
    def delete_secret(cls, key_name: str) -> bool:
        return cls.save_secret(key_name, "")

