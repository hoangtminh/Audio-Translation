#!/usr/bin/env bash
# Script khởi chạy nhanh ứng dụng Desktop AI Audio Translator
# SOICT / HUST
set -e

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

echo "=========================================================="
echo "  KHỞI CHẠY ỨNG DỤNG DESKTOP AI AUDIO TRANSLATOR"
echo "  Khoa Kỹ thuật Máy tính - ĐHBK Hà Nội (SOICT / HUST)"
echo "=========================================================="

# Tự động kích hoạt virtual environment nếu có
if [ -d "../.venv" ]; then
    source ../.venv/bin/activate
elif [ -d ".venv" ]; then
    source .venv/bin/activate
fi

export QT_LOGGING_RULES="qt.qpa.wayland.textinput=false"
python3 main.py "$@"

