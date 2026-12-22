# ĐỒ ÁN: CÔNG CỤ DỊCH AUDIO THỜI GIAN THỰC (AI AUDIO TRANSLATOR)
> **Định hướng Project & Đồ án tốt nghiệp**: Ứng dụng đa phương tiện và AI/ML trong hệ thống Edge–Cloud  
> **Giảng viên hướng dẫn**: TS. Trần Hải Anh — Khoa Kỹ thuật Máy tính, Trường CNTT & TT, Đại học Bách khoa Hà Nội (SOICT / HUST)

---

## MỤC LỤC
1. [Tổng quan đề tài & Kịch bản sử dụng](#1-tổng-quan-đề-tài--kịch-bản-sử-dụng)
2. [Kiến trúc hệ thống thống nhất 8 Module (M1 – M8)](#2-kiến-trúc-hệ-thống-thống-nhất-8-module-m1--m8)
3. [Chi tiết kỹ thuật từng Module (M1 – M8)](#3-chi-tiết-kỹ-thuật-từng-module-m1--m8)
4. [Chốt nền tảng, môi trường & Thiết bị âm thanh](#4-chốt-nền-tảng-môi-trường--thiết-bị-âm-thanh)
5. [Ngăn xếp công nghệ (Technology Stack)](#5-ngăn-xếp-công-nghệ-technology-stack)
6. [Chỉ số đo đạc & Tiêu chí nghiệm thu](#6-chỉ-số-đo-đạc--tiêu-chí-nghiệm-thu)
7. [Bảng phân việc thành viên nhóm (Task Allocation)](#7-bảng-phân-việc-thành-viên-nhóm-task-allocation)
8. [Hướng dẫn cài đặt, tải Model AI & Khởi chạy ứng dụng](#8-hướng-dẫn-cài-đặt-tải-model-ai--khởi-chạy-ứng-dụng)
9. [Kịch bản Demo thực tế](#9-kịch-bản-demo-thực-tế)

---

## 1. TỔNG QUAN ĐỀ TÀI & KỊCH BẢN SỬ DỤNG

### 1.1. Bối cảnh & Bài toán
Trong các cuộc họp trực tuyến đa quốc gia (Discord, Google Meet, Microsoft Teams, Zoom), rào cản ngôn ngữ là một thách thức lớn. Các công cụ dịch phụ đề (subtitles) chỉ hỗ trợ dạng văn bản, không thể thay thế tiếng nói của người tham gia. 

Đề tài **Công cụ Dịch Audio** giải quyết bài toán: **Nói một ngôn ngữ, chuyển đổi và truyền trực tiếp giọng nói đã dịch sang ngôn ngữ đích thông qua thiết bị Microphone ảo của hệ điều hành** theo thời gian thực với độ trễ thấp trên kiến trúc Edge–Cloud.

```
+------------------+         +----------------------------+         +------------------------+
|   Người dùng     |  Tiếng  |   Công cụ Dịch Audio       |  Tiếng  |    Microphone ảo       |  Truyền qua Internet
|  nói vào Micro   |  Việt   |      (Python / AI)         |   Anh   |  (PipeWire / OS Sink)  | ---------------------> Ứng dụng Chat
|  "Chào bạn!"     | ------> |  ASR -> Translate -> TTS   | ------> |      "Hello!"          |                        (Discord/Meet)
+------------------+         +----------------------------+         +------------------------+
```

### 1.2. Kịch bản sử dụng chuẩn (End-to-End Workflow)
1. Người dùng chọn Microphone đầu vào (thiết bị thật) và Microphone ảo đầu ra (PipeWire Loopback).
2. Chọn cặp ngôn ngữ (Nguồn: Tiếng Việt `vi` -> Đích: Tiếng Anh `en`), chọn giọng đọc Neural phù hợp.
3. Bấm **Bắt đầu dịch** và nói câu thoại tự nhiên vào micro.
4. Hệ thống tự động phát hiện giọng nói (VAD), chuyển âm thanh thành text (ASR), dịch sang ngôn ngữ đích, tổng hợp giọng nói AI (TTS), chuẩn hóa tần số mẫu và phát đều đặn vào Microphone ảo.
5. Người nghe ở đầu dây bên kia của cuộc gọi hội thoại nghe được trực tiếp giọng nói tiếng Anh đã dịch mượt mà.

---

## 2. KIẾN TRÚC HỆ THỐNG THỐNG NHẤT 8 MODULE (M1 – M8)

Hệ thống được thiết kế theo kiến trúc 8 module chuẩn hóa theo tài liệu hướng dẫn của SOICT / HUST:

```mermaid
flowchart TD
    subgraph UI_CONTROL["TẦNG ĐIỀU PHỐI & GIAO DIỆN"]
        M1["M1: Giao diện / Điều phối (Pipeline Coordinator)\n- Quản lý phiên (session_id), hủy tác vụ cũ\n- Giám sát trạng thái, lỗi thiết bị\n- Đo độ trễ đầu cuối và phân vị P95"]
    end

    subgraph AUDIO_INPUT["TẦNG THU ÂM & PHÂN ĐOẠN"]
        MIC[("🎤 Microphone Thật\n(ALSA / USB / Headset)")] --> M2["M2: Thu âm (Audio Capture)\n- Đọc PCM 16kHz mono (30ms/frame)\n- Gắn timestamp, tính RMS đo volume"]
        M2 --> M3["M3: Tiền xử lý / VAD / Phân đoạn\n- VAD theo ngưỡng năng lượng động\n- Chuẩn hóa biên độ (Peak Normalization)\n- Xuất SpeechSegment có số thứ tự (segment_id)"]
    end

    subgraph AI_PIPELINE["TẦNG XỬ LÝ AI & NGÔN NGỮ"]
        M3 --> M4["M4: Nhận diện giọng nói (ASR)\n- faster-whisper (CTranslate2 int8 trên CPU/Edge)\n- Chuyển PCM nguồn -> Văn bản nguồn"]
        M4 --> M5["M5: Dịch văn bản (Translation)\n- deep-translator (GoogleTranslator)\n- Duy trì ngữ cảnh phiên thoại"]
        M5 --> M6["M6: Tổng hợp giọng nói (TTS)\n- Edge-TTS Microsoft Azure Neural Voices\n- Chuyển Văn bản đích -> Waveform đích"]
    end

    subgraph AUDIO_OUTPUT["TẦNG LẬP LỊCH & ĐÍCH ÂM THANH ẢO"]
        M6 --> M7["M7: Chuẩn hóa & Lập lịch phát (Scheduler)\n- Resampling (16k/24k -> 48kHz PipeWire)\n- Chuẩn hóa kênh (mono -> stereo), scale âm lượng\n- Sắp xếp hàng đợi phát tuần tự theo đúng segment_id"]
        M7 --> M8["M8: Kết nối Audio ảo (Virtual Audio Endpoint)\n- pw-loopback PipeWire Virtual Source\n- Ghi PCM đều đặn, phát hiện mất thiết bị"]
        M8 --> CHAT[("💬 Ứng dụng Hội thoại\n(Discord / Google Meet / Teams)")]
    end

    M1 -. Quản lý vòng đời / Cấu hình .-> M2
    M1 -. Quản lý vòng đời / Cấu hình .-> M3
    M1 -. Quản lý vòng đời / Cấu hình .-> M4
    M1 -. Quản lý vòng đời / Cấu hình .-> M5
    M1 -. Quản lý vòng đời / Cấu hình .-> M6
    M1 -. Quản lý vòng đời / Cấu hình .-> M7
    M1 -. Quản lý vòng đời / Cấu hình .-> M8

    classDef primary fill:#1f6feb,stroke:#388bfd,stroke-width:2px,color:#fff;
    classDef ai fill:#238636,stroke:#2ea043,stroke-width:2px,color:#fff;
    classDef audio fill:#0d1117,stroke:#30363d,stroke-width:1.5px,color:#f0f6fc;
    classDef device fill:#161b22,stroke:#d29922,stroke-width:2px,color:#f0f6fc;

    class M1 primary;
    class M4,M5,M6 ai;
    class M2,M3,M7,M8 audio;
    class MIC,CHAT device;
```

---

## 3. CHI TIẾT KỸ THUẬT TỪNG MODULE (M1 – M8)

| Mã | Module | Tệp mã nguồn | Chức năng kỹ thuật & Đầu ra |
| :---: | :--- | :--- | :--- |
| **M1** | **Giao diện & Điều phối** | [`app/core/coordinator.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/coordinator.py)<br>[`app/ui/qt_app.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/ui/qt_app.py) | • Quản lý phiên (`session_id`). Khi người dùng đổi cấu hình hoặc bấm Dừng, tự động hủy bỏ các tác vụ đang xử lý dở dang của phiên cũ.<br>• Phân phối dữ liệu luồng ngầm tới Main GUI bằng Qt Signal/Slot thread-safe.<br>• Thu thập timestamp, tính toán độ trễ E2E, thời gian chờ phân đoạn và phân vị P95. |
| **M2** | **Thu âm** | [`app/core/audio_capture.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/audio_capture.py) | • Thu tín hiệu từ micro theo khung PCM 30ms (480 samples @ 16kHz float32).<br>• Gắn timestamp cho từng frame, đẩy vào hàng đợi ring-buffer.<br>• Tính RMS năng lượng tín hiệu phát lên thanh đo âm lượng visualizer. Callback nhẹ, tuyệt đối không chạy tác vụ nặng. |
| **M3** | **Tiền xử lý / VAD** | [`app/core/vad.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/vad.py) | • Thuật toán phát hiện tiếng nói (VAD) theo năng lượng động và ngưỡng khoảng lặng (mặc định 24 frames ~ 720ms im lặng để chốt câu).<br>• Chuẩn hóa biên độ tín hiệu (Peak Normalization) an toàn.<br>• Gán nhãn `SpeechSegment` tuần tự với `segment_id` tăng dần, ghi nhận `segmentation_wait_time`. |
| **M4** | **ASR (Speech-to-Text)** | [`app/core/asr.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/asr.py) | • Mô hình `faster-whisper` (triển khai Whisper trên CTranslate2 với kiểu dữ liệu `int8` tối ưu cho CPU máy tính Edge).<br>• Chuyển đổi audio PCM tiếng nguồn sang text.<br>• Tích hợp adapter sinh câu thử nghiệm và cơ chế nạp `HF_TOKEN` giúp tải model ổn định. |
| **M5** | **Dịch văn bản** | [`app/core/translator.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/translator.py) | • Dịch chuỗi text nguồn sang text đích bằng adapter `deep-translator` (Google Translate).<br>• Lưu trữ lịch sử câu thoại để bảo toàn ngữ cảnh phiên thoại.<br>• Fallback sang corpus câu mẫu song ngữ khi mất kết nối Internet. |
| **M6** | **Tổng hợp giọng nói** | [`app/core/tts.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/tts.py) | • Tổng hợp giọng nói tự nhiên chất lượng cao bằng `Edge-TTS` (Microsoft Azure Neural voices: Jenny, Guy, HoaiMy, NamMinh...).<br>• Fallback sang `gTTS` hoặc bộ sinh sóng âm nội bộ khi offline.<br>• Xuất dữ liệu waveform float32 và sample rate tương ứng. |
| **M7** | **Chuẩn hóa & Lập lịch** | [`app/core/scheduler.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/scheduler.py) | • Bộ nội suy tuyến tính Resampler (đổi tần số mẫu từ 16kHz/24kHz sang 48kHz chuẩn PipeWire).<br>• Chuẩn hóa kênh mono thành stereo, scale âm lượng theo thanh trượt volume 0–100%.<br>• **Hàng đợi tái sắp xếp (Re-ordering FIFO buffer)**: Đảm bảo segment N phải phát trước segment N+1 ngay cả khi suy luận ASR/TTS trả về bất đồng bộ. |
| **M8** | **Kết nối Audio ảo** | [`app/core/virtual_audio.py`](file:///run/media/the-demo/28694041-ea32-445f-b234-79c9a521a9f6/Prj%203/app/core/virtual_audio.py) | • Tạo và kết nối tới PipeWire Virtual Source / Sink thông qua công cụ `pw-loopback`.<br>• Ghi PCM đều đặn vào playback endpoint của sink ảo để ứng dụng chat đọc được.<br>• Giám sát thiết bị và báo lỗi về M1 nếu mất kết nối driver âm thanh. |

---

## 4. CHỐT NỀN TẢNG, MÔI TRƯỜNG & THIẾT BỊ ÂM THANH

Căn cứ vào Slide 8 tài liệu hướng dẫn đề tài, hệ thống được chốt phương án triển khai phần cứng và định tuyến âm thanh như sau:

```
[Micro Thật]                                                      [Ứng dụng Chat: Discord/Meet]
(ALSA Capture)                                                     (PulseAudio/PipeWire Source)
      │                                                                         ▲
      ▼                                                                         │
┌──────────────┐         ┌──────────────────────────┐             ┌─────────────────────────────┐
│  M2 Capture  │ ──────> │ Pipeline AI (M3 -> M7)   │ ──────────> │ M8: PipeWire Virtual Device │
└──────────────┘         └──────────────────────────┘             │  pw-loopback Loopback Node  │
                                                                  │                             │
                                                                  │ • Playback Endpoint:        │
                                                                  │   Virtual_Translator_Sink   │
                                                                  │ • Recording Endpoint:       │
                                                                  │   Virtual_Translator_Source │
                                                                  └─────────────────────────────┘
```

### 4.1. Hệ điều hành mục tiêu
* **Hệ điều hành**: **Linux** (Ubuntu 24.04 LTS / Debian 12) trên kiến trúc `x86_64`.
* **Máy chủ âm thanh (Audio Server)**: **PipeWire** (tích hợp `pipewire-pulse` và công cụ định tuyến `pw-loopback`, `wpctl`).
* **Máy chủ hiển thị (Display Server)**: Hỗ trợ cả **Wayland** (với cờ dập log `qt.qpa.wayland.textinput=false`) và **X11**.

### 4.2. Thiết bị âm thanh vật lý & ảo
1. **Thiết bị thu âm đầu vào (Physical Microphone - M2)**:
   * Micro tích hợp (Internal Array Mic - ALSA Default).
   * Micro rời qua cổng USB / tai nghe Headset (USB Audio Device).
2. **Thiết bị âm thanh ảo đầu ra (Virtual Audio Device - M8)**:
   * Tạo bằng lệnh `pw-loopback` của PipeWire:
     * **Playback Endpoint (Đích phát của app)**: `Virtual_Translator_Sink` (`media.class=Audio/Sink`).
     * **Recording Endpoint (Đầu vào của ứng dụng chat)**: `Virtual_Translator_Source` (`media.class=Audio/Source/Virtual`).
3. **Ứng dụng hội thoại thử nghiệm**:
   * **Discord / Google Meet / Teams**: Người dùng vào cài đặt âm thanh (Voice Settings), chọn Microphone là `PipeWire Virtual Microphone`.

### 4.3. Biện pháp chống lặp âm (Anti-Acoustic Loopback)
* Ứng dụng chỉ ghi âm từ thiết bị thu âm thật (M2) và phát độc quyền vào Playback Endpoint của thiết bị ảo (M8).
* Tuyệt đối không phát âm thanh dịch ra loa ngoài (Speaker/Default Output) trong lúc mic đang thu để tránh tạo vòng lặp feedback vô tận (acoustic feedback loop).

---

## 5. NGĂN XẾP CÔNG NGHỆ (TECHNOLOGY STACK)

| Thành phần | Công nghệ / Thư viện | Phiên bản | Vai trò & Lý do lựa chọn |
| :--- | :--- | :---: | :--- |
| **Ngôn ngữ** | Python | `>= 3.10` | Ngôn ngữ chuẩn cho AI/ML và Multimedia trên Linux. |
| **Giao diện Desktop** | PySide6 (Qt 6) | `>= 6.6` | Giao diện desktop theo đúng định hướng đề tài SOICT. Hỗ trợ QPainter vẽ waveform tùy biến cao và Qt Signals thread-safe. |
| **Xử lý luồng Audio** | `sounddevice`, `soundfile` | `>= 0.4.6` | Giao tiếp PortAudio C-level độ trễ cực thấp, không gây nghẽn GIL. |
| **Toán học & Mảng** | `numpy` | `>= 1.24` | Xử lý mảng số học tín hiệu PCM, tính RMS, nội suy resample thời gian thực. |
| **Mô hình ASR** | `faster-whisper` | `>= 1.0.0` | Tối ưu hóa Whisper của OpenAI bằng CTranslate2, chạy nhanh gấp 4 lần Whisper gốc trên CPU/Edge, tiêu thụ ít RAM (int8). |
| **Dịch thuật** | `deep-translator` | `>= 1.11.4` | Adapter kết nối Google Translate API ổn định, hỗ trợ đa ngôn ngữ. |
| **Mô hình TTS** | `edge-tts` / `gTTS` | `>= 6.1.10` | Sử dụng giọng đọc Neural của Microsoft Azure độ tự nhiên vượt trội, hỗ trợ tiếng Việt (`vi-VN-HoaiMyNeural`, `vi-VN-NamMinhNeural`) và tiếng Anh (`en-US-JennyNeural`). |
| **Định tuyến âm thanh** | `PipeWire` (`pw-loopback`) | Native OS | Trình quản lý âm thanh thế hệ mới trên Linux, hỗ trợ loopback không cần cài thêm driver bên thứ ba như Windows. |

---

## 6. CHỈ SỐ ĐO ĐẠC & TIÊU CHÍ NGHIỆM THU

Theo yêu cầu tại Slide 9 & Slide 10 của đề tài, hệ thống tích hợp sẵn bộ công cụ đo đạc các chỉ số hiệu năng:

```
[Người nói dứt câu]                 [Bắt đầu phát ra Mic ảo]
        │                                      ▲
        ▼                                      │
  t_speech_end ──► [ M3 ] ──► [ M4 ] ──► [ M5 ] ──► [ M6 ] ──► [ M7 ] ──► t_playback_start
        │                                                              │
        └─────────────────── End-to-End Latency ───────────────────────┘
```

1. **Độ trễ đầu cuối (End-to-End Latency)**:
   * Được tính từ thời điểm **kết thúc đoạn nói nguồn (`t_speech_end`)** cho đến **âm thanh đích đầu tiên phát ra tại micro ảo (`t_playback_start`)**.
   * Công thức: $\text{Latency}_{E2E} = t_{\text{playback\_start}} - t_{\text{speech\_end}}$.
   * Mục tiêu: $\le 2.5\text{s}$ trên thiết bị Edge/CPU với mô hình `base`.
2. **Thời gian chờ phân đoạn (Segmentation Wait Time)**:
   * Thời gian từ lúc bắt đầu câu nói đến khi VAD xác định dứt câu: $\text{WaitTime} = t_{\text{speech\_end}} - t_{\text{speech\_start}}$.
3. **Phân vị độ trễ P95 (95th Percentile Latency)**:
   * Đo đạc trên tối thiểu 20 câu thoại liên tiếp, tính phân vị $95\%$ để đánh giá độ ổn định của pipeline khi mạng hoặc CPU biến động.
4. **Bảo toàn thứ tự câu thoại (Ordering Correctness)**:
   * Bất kể thời gian suy luận ASR/TTS giữa các câu ngắn/dài khác nhau, Module M7 đảm bảo câu $N$ luôn phát xong trước khi câu $N+1$ bắt đầu.
5. **Hủy phiên triệt để (Session Invalidation)**:
   * Khi bấm Dừng hoặc đổi ngôn ngữ, toàn bộ các tác vụ của phiên cũ đang chờ xử lý phải được loại bỏ ngay lập tức, không phát âm thanh dư thừa sang phiên mới.

---

## 7. BẢNG PHÂN VIỆC THÀNH VIÊN NHÓM (TASK ALLOCATION)

Căn cứ theo bảng phân công việc tại Slide 9 trong tài liệu của Thầy Trần Hải Anh, công việc được chia thành 4 nhóm rõ ràng:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          BẢNG PHÂN CÔNG CÔNG VIỆC DỰ ÁN                                │
├─────────────────────────┬──────────────────────┬───────────────────────────────────────┤
│ Nhóm phân việc          │ Module phụ trách     │ Nhiệm vụ & Kết quả bàn giao (Deliverables)│
├─────────────────────────┼──────────────────────┼───────────────────────────────────────┤
│ 1. Audio & Thiết bị     │ M2, M3, M7, M8       │ • Lập trình luồng thu âm sounddevice (M2)│
│                         │                      │ • Xây dựng thuật toán VAD & phân đoạn (M3)│
│                         │                      │ • Viết bộ Resampler & hàng đợi FIFO (M7)  │
│                         │                      │ • Cấu hình PipeWire pw-loopback (M8)    │
├─────────────────────────┼──────────────────────┼───────────────────────────────────────┤
│ 2. AI & Ngôn ngữ        │ M4, M5, M6           │ • Đóng gói mô hình faster-whisper (M4)  │
│                         │                      │ • Tích hợp adapter dịch thuật ngữ cảnh (M5)│
│                         │                      │ • Cấu hình Edge-TTS giọng đọc Neural (M6)│
│                         │                      │ • Xây dựng bộ corpus fallback kiểm thử  │
├─────────────────────────┼──────────────────────┼───────────────────────────────────────┤
│ 3. Giao diện & Tích hợp │ M1 (GUI & Engine)    │ • Lập trình giao diện PySide6 (preview) │
│                         │                      │ • Xây dựng PipelineCoordinator điều phối│
│                         │                      │ • Quản lý phiên session_id, hủy phiên cũ│
│                         │                      │ • Cơ chế Qt Signal/Slot thread-safe    │
├─────────────────────────┼──────────────────────┼───────────────────────────────────────┤
│ 4. Đo đạc & Kiểm thử    │ Toàn bộ Pipeline     │ • Lập kịch bản đo đạc timestamp từng bước│
│                         │                      │ • Tính toán độ trễ E2E, P95, độ ổn định │
│                         │                      │ • Kiểm thử kết nối Discord / Google Meet│
│                         │                      │ • Viết báo cáo và chuẩn bị slide demo   │
└─────────────────────────┴──────────────────────┴───────────────────────────────────────┘
```

---

## 8. HƯỚNG DẪN CÀI ĐẶT, TẢI MODEL AI & KHỞI CHẠY ỨNG DỤNG

### 8.1. Yêu cầu hệ thống
* Hệ điều hành: **Linux** (Ubuntu 22.04 / 24.04 hoặc tương đương, dùng **PipeWire** + `wireplumber`).
* Đã cài đặt sẵn: `python3` (`>= 3.10`), `python3-venv`, `pipewire`, `pipewire-bin` (`pw-record`, `pw-play`, `pw-loopback`, `pw-dump`, `pw-metadata`), `wpctl`, `alsa-utils`.

### 8.2. Bước 1: Cài đặt môi trường Python & Thư viện
Mở Terminal tại thư mục gốc dự án:

```bash
# Tạo & kích hoạt môi trường ảo
python3 -m venv .venv
source .venv/bin/activate

# Cách 1 (Khuyên dùng - cài tối giản, các gói AI phụ sẽ tự cài theo ngôn ngữ chọn):
pip install -r translator_app/requirements-core.txt

# Cách 2 (Cài toàn bộ thư viện cho tất cả engine offline):
pip install -r translator_app/requirements.txt
```

### 8.3. Bước 2: Tải các Model AI cần thiết (Bắt buộc sau khi clone từ GitHub)
Toàn bộ trọng số model AI được loại trừ khỏi Git qua [`.gitignore`](.gitignore) để giữ repository gọn nhẹ. Bạn cần tải model trước khi chạy offline (chỉ tải một lần):

#### Cách 1: Tải tự động bằng CLI (Khuyên dùng)
Sử dụng công cụ [`translator_app/scripts/download_models.py`](translator_app/scripts/download_models.py):

```bash
# 1. Xem danh sách ngôn ngữ & trạng thái model hiện có
python translator_app/scripts/download_models.py --list

# 2. Tải bộ mặc định tối thiểu (Silero VAD + Tiếng Việt + Tiếng Anh + Dấu câu 88 ngôn ngữ)
python translator_app/scripts/download_models.py --langs vi,en --with-libs

# 3. (Tùy chọn) Tải thêm các ngôn ngữ khác (vd: Nhật, Trung, Hàn, Pháp, Đức...)
python translator_app/scripts/download_models.py --langs ja,zh,ko,fr,de --with-libs

# 4. (Tùy chọn) Tải cặp dịch Argos bất kỳ (tự động bắc cầu qua 'en' nếu cần)
python translator_app/scripts/download_models.py --pair vi:ja --with-libs

# 5. (Tùy chọn) Tải riêng các gói dùng chung / đa ngữ nâng cao
python translator_app/scripts/download_models.py --packs asr_sensevoice,asr_whisper_base,mt_nllb_200,tts_kokoro_base --with-libs
```

> Ngoài ra, sau khi mở app (`python translator_app/main.py`), bạn có thể mở mục **Gói ngôn ngữ & Mô hình AI** trên thanh sidebar bên trái để tải hoặc gỡ từng gói trực quan.

#### Cách 2: Danh sách chi tiết các Model cần tải (khi tải thủ công)
Đặt đúng cấu trúc vào thư mục `translator_app/assets/models/` (khi chạy từ mã nguồn) hoặc `~/.local/share/AIAudioTranslator/models/` (khi dùng bản đóng gói):

| Nhóm | Pack ID | Tên Model | Ngôn ngữ hỗ trợ | Dung lượng | Đường dẫn lưu trữ | Nguồn tải chính thức |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **M3 VAD** *(Bắt buộc)* | `vad_silero` | Silero VAD ONNX (`silero_vad.onnx`) | Tất cả | ~2.3 MB | `vad/silero_vad.onnx` | [`snakers4/silero-vad`](https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx) |
| **M4 ASR** *(Mặc định)* | `asr_zipformer_vi` | Sherpa Zipformer Tiếng Việt (30M int8) | `vi` | ~33 MB | `asr/sherpa_zipformer_vi/` | [`k2-fsa/sherpa-onnx` release](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09.tar.bz2) |
| **M4 ASR** *(Mặc định)* | `asr_zipformer_en` | Sherpa Zipformer Tiếng Anh (Small int8) | `en` | ~118 MB | `asr/sherpa_zipformer_en/` | [`k2-fsa/sherpa-onnx` release](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-small-en-2023-06-26.tar.bz2) |
| **M4.5 Dấu câu** *(Khuyên dùng)* | `punct_multi_truecase_small` | Multilingual Punctuation & Truecasing Small (140M INT8) | 88 ngôn ngữ (`vi, en, ja, zh, ko, fr, de, es, ru...`) | ~289 MB | `punctuation/multilingual_truecase_small/` | Hugging Face: `Horizon-Labs/multilingual-punctuation-truecase-small` |
| **M5 MT** *(Mặc định)* | `mt_argos_vi` | Argos Translate (`en ↔ vi`) | `vi ↔ en` | ~150 MB | `translation/argos/` | Cài qua `download_models.py --langs vi,en --with-libs` hoặc Argos Index |
| **M6 TTS** *(Mặc định)* | `tts_piper_vi_vais` | Piper Tiếng Việt (`vi_VN-vais1000-medium`) | `vi` | ~60.3 MB | `tts/vi_VN-vais1000-medium.onnx` (+ `.onnx.json`) | Hugging Face: [`rhasspy/piper-voices` (`vi_VN/vais1000/medium`)](https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN/vais1000/medium) |
| **M6 TTS** *(Mặc định)* | `tts_piper_en_lessac` | Piper Tiếng Anh (`en_US-lessac-medium`) | `en` | ~38.2 MB | `tts/en_US-lessac-medium.onnx` (+ `.onnx.json`) | Hugging Face: [`rhasspy/piper-voices` (`en_US/lessac/medium`)](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium) |
| **M4 ASR** *(Mở rộng)* | `asr_sensevoice` | Sherpa SenseVoice Small INT8 | `zh, ja, ko, yue, en` | ~230 MB | `asr/sherpa_sensevoice/` | [`k2-fsa/sherpa-onnx` release](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17.tar.bz2) |
| **M4 ASR** *(Mở rộng)* | `asr_whisper_base` / `asr_whisper_tiny` | Faster-Whisper Base / Tiny INT8 | ~100 ngôn ngữ (`fr, de, es, ru...`) | ~142 MB / ~75 MB | `asr/whisper-base-int8/` (hoặc `whisper-tiny-int8/`) | Tự tải qua `faster-whisper` / `--packs asr_whisper_base` |
| **M4.5 Dấu câu** *(Tùy chọn)* | `punct_multi_truecase_base` | Multilingual Punctuation & Truecasing Base (307M INT8) | 88 ngôn ngữ | ~644 MB | `punctuation/multilingual_truecase_base/` | Hugging Face: `Horizon-Labs/multilingual-punctuation-truecase-base` |
| **M5 MT** *(Mở rộng)* | `mt_argos_<lang>` | Argos Translate (`en ↔ <lang>`, 49 ngôn ngữ) | `ja, zh, ko, fr, de, es, ru...` | ~150 MB / ngôn ngữ | `translation/argos/` | Cài qua `download_models.py --langs <lang> --with-libs` |
| **M5 MT** *(Mở rộng)* | `mt_nllb_200` | NLLB-200 Distilled 600M INT8 | 200+ ngôn ngữ (dịch thẳng không bắc cầu) | ~601 MB | `mt/nllb-200-distilled-600M-int8/` | Hugging Face: `mijuanlo/nllb-200-distilled-600M-ct2-int8` |
| **M6 TTS** *(Mở rộng)* | `tts_kokoro_base` | Kokoro-82M v1.0 (`kokoro-v1.0.onnx` + `voices-v1.0.bin`) | `en, ja, zh, fr, es, it, pt, hi` | ~338 MB | `tts/kokoro-v1.0.onnx` & `tts/voices-v1.0.bin` | [`thewh1teagle/kokoro-onnx` (`model-files-v1.0`)](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) |
| **M6 TTS** *(Phụ)* | `tts_piper_vi_25h` | Piper Tiếng Việt (`vi_VN-25hours_single-low`) | `vi` | ~60.1 MB | `tts/vi_VN-25hours_single-low.onnx` (+ `.onnx.json`) | Hugging Face: [`rhasspy/piper-voices` (`vi_VN/25hours_single/low`)](https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN/25hours_single/low) |

> **Lưu ý:**
> - Các model/API Cloud (**Edge-TTS**, **Google Cloud TTS**, **ElevenLabs**, **DeepL**, **Google Translate GTX**, **Gemini Summary**) không cần tải tệp model offline (chỉ cần kết nối Internet hoặc API key trong **Cấu hình API Đám Mây**).
> - Khi dùng bản tối thiểu mặc định cho cặp **Việt ↔ Anh** (gồm `vad_silero`, `asr_zipformer_vi`, `asr_zipformer_en`, `punct_multi_truecase_small`, `mt_argos_vi`, `tts_piper_vi_vais`, `tts_piper_en_lessac`), tổng dung lượng cần tải khoảng **~690 MB**.

### 8.4. Bước 3: Khởi chạy ứng dụng Desktop
Ứng dụng tự động cấu hình thiết bị Microphone ảo (`Virtual_Translator_Sink` / `Virtual_Translator_Source`) và bộ khử vọng PipeWire WebRTC AEC khi khởi chạy. Nếu muốn tạo thủ công trên PipeWire:

```bash
pw-loopback \
  --capture-props="node.name=Virtual_Translator_Sink media.class=Audio/Sink node.description='PipeWire Virtual Mic Sink'" \
  --playback-props="node.name=Virtual_Translator_Source media.class=Audio/Source/Virtual node.description='PipeWire Virtual Microphone'"
```

Khởi chạy giao diện chính bằng 1 trong các cách sau:

* **Cách 1: Chạy bằng script từ thư mục gốc (Khuyên dùng)**
  ```bash
  chmod +x run.sh translator_app/run_desktop.sh
  ./run.sh
  ```
* **Cách 2: Chạy trực tiếp bằng Python**
  ```bash
  python translator_app/main.py
  # Có thể truyền ngôn ngữ mặc định: python translator_app/main.py --src vi --tgt en
  ```

---

## 9. KỊCH BẢN DEMO THỰC TẾ

### Các bước tiến hành nghiệm thu:
1. **Thiết lập ứng dụng cuộc gọi (Discord / Google Meet)**:
   * Vào **Settings -> Audio/Voice Settings**.
   * Tại mục **Input Device (Microphone)**: Chọn **`PipeWire Virtual Microphone`**.
   * Tại mục **Output Device**: Chọn Tai nghe / Loa thông thường.
2. **Cấu hình trên ứng dụng AI Audio Translator**:
   * Tại màn hình **Cấu hình (Setup)**:
     * *Thiết bị thu (M2)*: Chọn Microphone thật của máy tính.
     * *Đích phát (M8)*: Chọn PipeWire Virtual Mic Sink.
     * *Cặp ngôn ngữ*: Chọn **Nói: Tiếng Việt (vi)** và **Dịch: English (en)**.
     * *Giọng đọc (M6)*: Chọn **Jenny Multilingual** (Giọng nữ tự nhiên).
     * *Âm lượng*: Đặt $80\%$.
   * Bấm **Vào dịch ➜**.
3. **Thực hiện bài kiểm thử nói**:
   * Bấm nút **▶ Bắt đầu thu & Dịch**.
   * Nói vào micro: *"Chào bạn, hôm nay buổi họp của chúng ta thế nào?"*
4. **Quan sát kết quả**:
   * Biểu đồ sóng âm dao động mạnh, nhãn hiển thị `VAD: SPEECH DETECTED`.
   * Thẻ văn bản gốc hiển thị: *"Chào bạn, hôm nay buổi họp của chúng ta thế nào?"*.
   * Thẻ bản dịch hiển thị: *"Hello, how is our meeting going today?"*.
   * Bảng đo hiệu năng ghi nhận độ trễ (ví dụ: `Độ trễ: 1.82s | Chờ phân đoạn: 2.10s | P95: 1.95s`).
   * Người ở đầu bên kia cuộc gọi trên Discord/Meet nghe rõ âm thanh tiếng Anh được phát ra từ micro ảo.
5. **Thử nghiệm các trường hợp kiểm thử biên (Edge Cases)**:
   * Bấm **🔇 Tắt Mic** -> Nói thử -> Kiểm tra xem micro có bị ngắt hoàn toàn không.
   * Đang nói, bấm **Dừng dịch** -> Kiểm tra xem phiên cũ có bị hủy tức thì không.
   * Bấm **⇄ Đảo chiều ngôn ngữ** (English -> Tiếng Việt) -> Nói tiếng Anh và nghe tiếng Việt phát ra.

