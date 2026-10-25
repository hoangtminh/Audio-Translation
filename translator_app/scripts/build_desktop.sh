#!/usr/bin/env bash
# Script biên dịch ứng dụng Desktop PySide6 thành thư mục nhị phân độc lập (--onedir)
# SOICT / HUST - AI Audio Translator
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

echo "=========================================================="
echo "  BIÊN DỊCH ỨNG DỤNG DESKTOP PYINSTALLER (--onedir)"
echo "  Dự án AI Audio Translator - SOICT / HUST"
echo "=========================================================="

# Kiểm tra PyInstaller
if ! command -v pyinstaller >/dev/null 2>&1; then
    if [ -f ".venv/bin/pyinstaller" ]; then
        PYINSTALLER_BIN=".venv/bin/pyinstaller"
    else
        echo "[!] Không tìm thấy lệnh pyinstaller. Đang cài đặt..."
        pip install pyinstaller
        PYINSTALLER_BIN="pyinstaller"
    fi
else
    PYINSTALLER_BIN="pyinstaller"
fi

echo "[*] Đang làm sạch thư mục build cũ..."
rm -rf build dist

echo "[*] Đang thực thi đóng gói bằng PyInstaller với build_app.spec..."
$PYINSTALLER_BIN build_app.spec --clean -y

echo "=========================================================="
if [ -f "dist/ai-audio-translator/ai-audio-translator" ]; then
    echo "[✓] BIÊN DỊCH THÀNH CÔNG!"
    echo "[*] Đường dẫn thực thi: dist/ai-audio-translator/ai-audio-translator"
    echo "[*] Bạn có thể chạy thử ngay:"
    echo "    ./dist/ai-audio-translator/ai-audio-translator"
else
    echo "[!] Có lỗi trong quá trình đóng gói. Vui lòng kiểm tra lại log ở trên."
    exit 1
fi
echo "=========================================================="

