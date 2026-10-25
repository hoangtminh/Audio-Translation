#!/usr/bin/env bash
# Script tiện ích chạy nhanh ứng dụng từ thư mục gốc
cd "$(dirname "$0")/translator_app"
exec ./run_desktop.sh "$@"

