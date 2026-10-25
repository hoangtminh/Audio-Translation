# AI Audio Translator Desktop Application

Thư mục đóng gói hoàn chỉnh cho ứng dụng Desktop **AI Audio Translator** (SOICT / HUST).

---

## 📁 Cấu Trúc Thư Mục

```text
translator_app/
├── main.py                     # Điểm khởi chạy ứng dụng (freeze_support, High-DPI, X11/Wayland)
├── build_app.spec              # Cấu hình PyInstaller (--onedir) đóng gói độc lập
├── requirements.txt            # Danh sách thư viện Python cần thiết
├── run_desktop.sh              # Script khởi chạy nhanh
│
├── assets/                     # Toàn bộ tài nguyên tĩnh & Model nhúng sẵn
│   ├── icons/                  # app_logo.png, tray_icon.png
│   ├── fonts/                  # Roboto-Regular.ttf, Roboto-Medium.ttf, Roboto-Bold.ttf
│   ├── styles/                 # dark_custom.qss, light_custom.qss
│   └── models/                 # Mô hình AI offline
│       ├── vad/                # silero_vad.onnx
│       └── asr/                # whisper-base-int8 (model.bin, config.json, tokenizer.json...)
│
├── src/                        # Mã nguồn ứng dụng (Kiến trúc 4 tầng chuẩn công nghiệp)
│   ├── core/                   # paths.py (sys._MEIPASS), config.py, events.py
│   ├── m1_ui/                  # Giao diện chính, Controller, Signals, Components, Dialogs
│   ├── m2_capture/             # Thu âm microphone (PipeWire / ALSA)
│   ├── m3_vad/                 # Voice Activity Detection & phân đoạn
│   ├── m4_asr/                 # Nhận diện giọng nói Faster-Whisper offline
│   ├── m5_mt/                  # Dịch văn bản thời gian thực
│   ├── m6_tts/                 # Tổng hợp giọng nói Edge-TTS / gTTS
│   ├── m7_scheduler/           # Chuẩn hóa tần số 48kHz & lập lịch phát
│   └── m8_virtual_mic/         # Phát âm thanh vào Microphone ảo PipeWire loopback
│
├── packaging/                  # Cấu hình cài đặt Linux
│   └── linux/
│       ├── ai-audio-translator.desktop  # Desktop Shortcut Menu
│       └── postinst.sh                  # Script phân quyền sau cài đặt
│
└── scripts/                    # Bộ công cụ tự động hóa
    ├── download_models.py      # Chuẩn bị model offline
    ├── build_desktop.sh        # Tự động chạy PyInstaller xuất thư mục nhị phân dist/
    └── build_linux_deb.sh      # Tự động xuất gói cài đặt Debian .deb
```

---

## 🚀 Hướng Dẫn Sử Dụng

### 1. Khởi Chạy Trực Tiếp
```bash
chmod +x run_desktop.sh
./run_desktop.sh
# Hoặc: python3 main.py
```

### 2. Biên Dịch Ra App Độc Lập (PyInstaller)
```bash
chmod +x scripts/build_desktop.sh
./scripts/build_desktop.sh
```
File thực thi nằm tại: `dist/ai-audio-translator/ai-audio-translator`.

### 3. Đóng Gói File Cài Đặt Linux (.deb)
```bash
chmod +x scripts/build_linux_deb.sh
./scripts/build_linux_deb.sh
```
File gói cài đặt nằm tại: `dist/ai-audio-translator_1.0.0_amd64.deb`.
Cài đặt vào hệ thống bằng lệnh:
```bash
sudo dpkg -i dist/ai-audio-translator_1.0.0_amd64.deb
```

