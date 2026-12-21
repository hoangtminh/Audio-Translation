#!/usr/bin/env bash
# Script đóng gói ứng dụng Desktop thành bộ cài đặt Linux .deb hoàn chỉnh
# SOICT / HUST - AI Audio Translator
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

APP_NAME="ai-audio-translator"
VERSION="1.0.0"
ARCH="amd64"
PKG_DIR="dist/${APP_NAME}_${VERSION}_${ARCH}"

echo "=========================================================="
echo "  ĐÓNG GÓI BỘ CÀI ĐẶT LINUX DEBIAN (.deb)"
echo "  Ứng dụng: ${APP_NAME} v${VERSION} (${ARCH})"
echo "=========================================================="

# 1. Kiểm tra xem đã có thư mục biên dịch PyInstaller chưa
if [ ! -f "dist/${APP_NAME}/${APP_NAME}" ]; then
    echo "[*] Chưa có bản build dist/${APP_NAME}. Đang chạy biên dịch trước..."
    bash scripts/build_desktop.sh
fi

echo "[*] Đang chuẩn bị cấu trúc cây thư mục Debian..."
rm -rf "$PKG_DIR"
mkdir -p "${PKG_DIR}/DEBIAN"
mkdir -p "${PKG_DIR}/opt/${APP_NAME}"
mkdir -p "${PKG_DIR}/usr/share/applications"
mkdir -p "${PKG_DIR}/usr/share/icons/hicolor/256x256/apps"

# 2. Tạo file control của gói deb
cat <<EOF > "${PKG_DIR}/DEBIAN/control"
Package: ${APP_NAME}
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: ${ARCH}
Maintainer: SOICT-HUST <multimedia-ai@hust.edu.vn>
Description: AI Audio Translator Desktop Application
 Real-time Speech Translation to PipeWire Virtual Microphone.
 Built with PyQt6, PyQt6-Fluent-Widgets and Sherpa-ONNX / Faster-Whisper.
EOF

# 3. Sao chép postinst
if [ -f "packaging/linux/postinst.sh" ]; then
    cp "packaging/linux/postinst.sh" "${PKG_DIR}/DEBIAN/postinst"
    chmod 755 "${PKG_DIR}/DEBIAN/postinst"
fi

# 4. Sao chép nội dung ứng dụng vào /opt
echo "[*] Đang sao chép mã nhị phân ứng dụng vào /opt/${APP_NAME}..."
cp -r "dist/${APP_NAME}/"* "${PKG_DIR}/opt/${APP_NAME}/"

# 5. Cài đặt desktop shortcut và icon
if [ -f "packaging/linux/ai-audio-translator.desktop" ]; then
    cp "packaging/linux/ai-audio-translator.desktop" "${PKG_DIR}/usr/share/applications/"
    chmod 644 "${PKG_DIR}/usr/share/applications/ai-audio-translator.desktop"
fi

if [ -f "assets/icons/app_logo.png" ]; then
    cp "assets/icons/app_logo.png" "${PKG_DIR}/usr/share/icons/hicolor/256x256/apps/${APP_NAME}.png"
fi

# 6. Đóng gói bằng dpkg-deb
echo "[*] Đang đóng gói file .deb bằng dpkg-deb..."
dpkg-deb --build "$PKG_DIR"

DEB_FILE="dist/${APP_NAME}_${VERSION}_${ARCH}.deb"
if [ -f "$DEB_FILE" ]; then
    echo "=========================================================="
    echo "[✓] ĐÃ TẠO GÓI CÀI ĐẶT THÀNH CÔNG: ${DEB_FILE}"
    echo "[*] Để cài đặt trên Ubuntu/Debian, hãy chạy lệnh:"
    echo "    sudo dpkg -i ${DEB_FILE}"
    echo "=========================================================="
else
    echo "[!] Đóng gói thất bại."
    exit 1
fi

