#!/usr/bin/env bash
# Post-installation script for AI Audio Translator .deb package
set -e

echo "[*] AI Audio Translator: Đang cấu hình sau khi cài đặt..."

# Cập nhật desktop database và icon cache
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi

# Cấp quyền thực thi cho file binary
chmod +x /opt/ai-audio-translator/ai-audio-translator || true

# Tạo symlink vào /usr/local/bin để người dùng có thể gõ lệnh ai-audio-translator
ln -sf /opt/ai-audio-translator/ai-audio-translator /usr/local/bin/ai-audio-translator || true

echo "[+] Cài đặt hoàn tất! Bạn có thể khởi động 'AI Audio Translator' từ Menu ứng dụng hoặc chạy lệnh 'ai-audio-translator'."
exit 0

