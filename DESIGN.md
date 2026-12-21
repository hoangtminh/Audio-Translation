# AI Audio Translator — UI Design System (`DESIGN.md`)

Tài liệu đặc tả hệ thống thiết kế giao diện (Design System) cho ứng dụng desktop **AI Audio Translator** (`translator_app/`), xây dựng trên **PyQt6** và **PyQt6-Fluent-Widgets**.

---

## 1. Kiến trúc & Nguyên tắc Giao diện

1. **Chuẩn thư viện gốc (Library-First, Zero Custom Icons):**
   - Toàn bộ thành phần giao diện sử dụng trực tiếp các widget và icon dựng sẵn từ `PyQt6` và `qfluentwidgets` (`FluentWindow`, `CardWidget`, `SimpleCardWidget`, `InfoBadge`, `VerticalSeparator`, `PrimaryToolButton`, `ToolButton`, `TransparentToolButton`, `ComboBox`, `SwitchButton`, `SingleDirectionScrollArea`, `TextEdit`, `RoundMenu`, `SystemTrayMenu`, `ToolTipFilter`, `FluentIcon`).
   - **Không** tạo file `.svg`/`.png` icon mới ngoài 2 asset thương hiệu có sẵn (`translator_app/assets/icons/app_logo.png` và `tray_icon.png`); không vẽ icon bằng `QPainter`.
2. **Tái sử dụng logic điều khiển (Single Source of Truth):**
   - Cụm nút phiên dịch, ghi âm đầu vào, trạng thái micro, nhãn cảnh báo và đồng hồ `InfoBadge` dùng chung qua [`MediaControlsMixin`](translator_app/src/m1_ui/components/media_controls.py) cho cả `HeaderBar`, `FloatingMiniWindow` và `SettingsPanel`.
3. **Đồng bộ Dark / Light hai chiều:**
   - Cửa sổ chính (`QtAudioTranslatorApp`), cửa sổ thu gọn (`FloatingMiniWindow`) và mọi hộp thoại đều lấy màu từ [`THEME_PALETTE`](translator_app/src/m1_ui/styles.py) kết hợp [`apply_app_palette()`](translator_app/src/m1_ui/styles.py) và [`apply_fluent_theme_overrides()`](translator_app/src/m1_ui/styles.py).

---

## 2. Design Tokens (Màu sắc & Kiểu chữ)

### Bảng màu (`THEME_PALETTE` trong `translator_app/src/m1_ui/styles.py`)

| Token | Dark Theme (Mặc định) | Light Theme | Mục đích |
| :--- | :--- | :--- | :--- |
| `window_bg` | `#0b0f17` | `#eef4fb` | Nền cửa sổ chính & vùng cuộn hội thoại |
| `menubar_bg` | `#111622` | `#f8fbff` | Nền sidebar & ô điều khiển ComboBox / PushButton (Light) |
| `menubar_fg` | `#c9d1d9` | `#1e3a5f` | Chữ trên thanh điều hướng |
| `card_bg` | `#151b26` | `#ffffff` | Nền `CardWidget` / hộp thoại xác nhận |
| `card_inner_bg` | `#0d1118` | `#f3f7fc` | Nền `SimpleCardWidget` & thẻ con bên trong card |
| `border` | `#262c36` | `#cbd9ea` | Đường viền card, ngăn phân tách, khung hộp thoại |
| `text_primary` | `#f0f6fc` | `#1e3a5f` | Tiêu đề, văn bản hội thoại chính |
| `text_secondary` | `#8b949e` | `#5b7493` | Nhãn phụ (`CaptionLabel`), telemetry footer |
| `accent` | `#22d3ee` | `#0369a1` | Màu nhấn Fluent (`setThemeColor`), con trỏ sidebar đang chọn |
| `badge_bg` / `badge_fg` | `#212836` / `#c9d1d9` | `#dbeafe` / `#1e40af` | Nhãn ngôn ngữ & chip trạng thái |
| `scrollbar_*` | `#0b0f17` / `#2d3748` / `#475569` | `#eef3f9` / `#c2d2e4` / `#1e40af` | Thanh cuộn đồng bộ theme |

### Màu trạng thái & Ghi âm
- **Đang ghi âm (`recording`):** Đỏ (`#dc2626` Light / `#f87171` Dark), `InfoBadge` dùng `InfoLevel.ERROR`.
- **Tạm dừng ghi âm (`paused`):** Vàng cam (`#d97706` Light / `#fbbf24` Dark), `InfoBadge` dùng `InfoLevel.WARNING`.
- **Cảnh báo chậm / Lỗi (`set_alert`):** Dùng `get_alert_badge_qss()` (vàng hổ phách cho `warning`, đỏ cho `error`).

### Kiểu chữ (`init_app_fonts()`)
- Font chính: **`Roboto`** (nạp từ `translator_app/assets/fonts/*.ttf`), kèm danh sách fallback đa hệ chữ (`Noto Sans`, `Noto Sans Devanagari`, `Noto Looped Thai`, `Noto Naskh Arabic`, `FreeSans`, `DejaVu Sans`).
- Cỡ chữ chuẩn: cửa sổ `9pt`; tiêu đề mục/label điều khiển `11px`; nội dung hội thoại `13px`; `InfoBadge` đồng hồ ghi âm dùng font `monospace` `11px` Bold để tránh xê dịch nút khi số giây thay đổi.

---

## 3. Bố cục Cửa sổ & Khoảng cách (Layout Architecture)

### Cửa sổ chính (`QtAudioTranslatorApp` — mặc định `980x660`, tối thiểu `860x560`)
```text
┌───────────────────────────────────────────────────────────────────────────┐
│ [15px] [Logo 18x18]  AI Audio Translator - SOICT / HUST       [_] [□] [×] │ <- FluentTitleBar (h=48px, full-width)
├─────┬─────────────────────────────────────────────────────────────────────┤
│ 48  │  SettingsPanel (SimpleCardWidget M2 trái | Lưới 3x2 Ngôn ngữ & AI)   │
│ px  ├─────────────────────────────────────────────────────────────────────┤
│     │  HeaderBar (CardWidget: Trạng thái | Cảnh báo | Timer | Bộ nút)      │
│ S   ├──────────────────────────────────┬──────────────────────────────────┤
│ i   │  TranscriptPanel (ASR Nguồn)     │  TranscriptPanel (Dịch Đích)     │
│ d   │  [Đồng bộ cuộn & khớp chiều cao] │  [Nghe lại TTS + Sao chép]       │
│ e   ├──────────────────────────────────┴──────────────────────────────────┤
│ b   │  SummaryPanel (CardWidget thu gọn mặc định: Tóm tắt Gemini AI)       │
│ a   ├─────────────────────────────────────────────────────────────────────┤
│ r   │  TelemetryFooter (CaptionLabel: ASR ➔ Dịch ➔ TTS | P90)              │
└─────┴─────────────────────────────────────────────────────────────────────┘
```

- **TitleBar (`h = 48px`):** Phủ toàn bộ chiều ngang từ `x = 0` đến `width()`. Logo `iconLabel` (`18x18`) đặt tại `(15, 15)` sao cho khoảng cách mép trái = mép trên = mép dưới = `15px`; `titleLabel` có `padding-left: 8px`.
- **Left Sidebar (`navigationInterface`):** Bắt đầu ngay dưới `titleBar` (`hBoxLayout.setContentsMargins(0, title_h, 0, 0)`), cố định `48px` ở chế độ `COMPACT` icon-only (ẩn nút Back & nút Expand). Gồm 7 mục:
  - Trên: Phiên dịch (`FIF.CHAT`), Làm mới PipeWire (`FIF.SYNC`), Gói ngôn ngữ & AI (`FIF.LANGUAGE`), Cấu hình API Đám Mây (`FIF.CLOUD`), Cài đặt ứng dụng (`FIF.SETTING`).
  - Dưới: Đổi giao diện Sáng/Tối (`FIF.BRUSH`), Hướng dẫn sử dụng (`FIF.HELP`).

### Cửa sổ thu gọn nổi (`FloatingMiniWindow` — mặc định `440x224`, `WindowStaysOnTopHint`, không viền)
- Khung ngoài `CardWidget#miniContainerCard` (bo góc `12px`), bên trong gồm:
  1. **Hàng đầu:** Trạng thái + `InfoBadge` ghi âm compact (`● MM:SS` / `⏸ MM:SS`) + nút Thu xuống taskbar (`FIF.REMOVE`), Mở rộng (`FIF.BACK_TO_WINDOW`), Thoát (`FIF.CLOSE`).
  2. **Khung giữa (`SimpleCardWidget#miniTransBox`):** Hiển thị tối đa 1–2 câu dịch gần nhất (bao gồm câu đang nhận diện/dịch trực tiếp), kèm nút Nghe lại TTS (`FIF.VOLUME`) và Sao chép (`FIF.COPY`).
  3. **Hàng đáy:** Cụm nút điều khiển đồng bộ 2 chiều với `HeaderBar` + nhãn cảnh báo `lbl_alert` ở bên phải.
- Kéo thả toàn vùng trống và nhãn chữ hoạt động trên cả Wayland (`startSystemMove`) và X11 (fallback `mouseMoveEvent`).

---

## 4. Bộ Component, Icon & Trạng thái Nút Điều khiển

### Ánh xạ Icon Chuẩn (`qfluentwidgets.FluentIcon`)

| Chức năng | Icon `idle` | Icon `recording` | Icon `paused` | Loại nút Fluent |
| :--- | :--- | :--- | :--- | :--- |
| **Bắt đầu / Dừng dịch** (`btn_start`) | `FIF.PLAY` | `FIF.POWER_BUTTON` | `FIF.PLAY` | `PrimaryToolButton` |
| **Ghi âm đầu vào** (`btn_record`) | `FIF.ALBUM` (Đỏ) | `FIF.PAUSE_BOLD` (Đỏ) | `FIF.PLAY_SOLID` (Vàng cam) | `ToolButton` |
| **Dừng hẳn ghi âm** (`btn_record_stop`) | *(Ẩn)* | `FIF.POWER_BUTTON` (Đỏ) | `FIF.POWER_BUTTON` (Đỏ) | `ToolButton` |
| **Tắt / Bật Micro** (`btn_mute`) | `FIF.MICROPHONE` | — | `FIF.MUTE` (khi tắt) | `ToolButton` |
| **Lưu nhật ký** (`btn_save`) | `FIF.SAVE` | `FIF.SAVE` | `FIF.SAVE` | `ToolButton` |
| **Xóa hội thoại** (`btn_clear`) | `FIF.DELETE` | `FIF.DELETE` | `FIF.DELETE` | `ToolButton` |

> **Lưu ý kiến trúc:** Các thuộc tính tương thích ngược trên `SettingsPanel` (`btn_start`, `btn_record`, `btn_record_stop`, `btn_mute`, `btn_save`, `btn_clear`, `btn_theme`) được đánh dấu `_hidden_stub = True` và luôn giữ ẩn, không nằm trong layout để không hiển thị đè lên giao diện.

### Luồng Ghi âm Độc lập (`AudioRecorder` + `btn_record` / `btn_record_stop`)
1. Hoạt động **độc lập** với luồng dịch/TTS (kể cả khi chỉ mở Mic hoặc Loa mà chưa bấm Start dịch).
2. Chỉ thu luồng âm thanh đầu vào từ M2 (`_handle_capture_frame`), không trộn âm thanh phát ra từ M8 TTS.
3. Trạng thái chuyển đổi: `idle` ➔ bấm `btn_record` lần 1 (`recording`, hiện `InfoBadge` + `btn_record_stop`) ➔ bấm lại `btn_record` (`paused` ↔ `recording`) ➔ bấm `btn_record_stop` hoặc chuột phải chọn dừng (`QFileDialog` lưu file `.wav`, hoặc tự xóa file tạm nếu hủy).

---

## 5. Tiêu chuẩn Tooltip & Hỗ trợ Tương tác

- Hàm [`install_fluent_tooltips()`](translator_app/src/m1_ui/styles.py) được áp dụng trên `QtAudioTranslatorApp`, `FloatingMiniWindow` và tất cả hộp thoại (`AppSettingsDialog`, `ExitConfirmDialog`, `CloudConfigDialog`, `GuideDialog`, `LanguageManagerDialog`):
  - Bật `Qt.WidgetAttribute.WA_AlwaysShowToolTips` để tooltip luôn hiển thị khi rê chuột ngay cả khi cửa sổ không active (đặc biệt quan trọng cho `FloatingMiniWindow` khi đang họp trên Zoom/Meet).
  - Gắn `ToolTipFilter` (`showDelay = 250ms`) với vị trí thông minh tránh che nút: `ToolTipPosition.RIGHT` cho các icon Sidebar, `ToolTipPosition.BOTTOM` cho nút `TitleBar` và vùng `SettingsPanel` ở đỉnh cửa sổ, `ToolTipPosition.TOP` cho các thành phần còn lại.
  - Mọi nhãn có tooltip cập nhật động (`lbl_record_timer`, `lbl_alert`, `btn_record_stop`, `TelemetryFooter`) được đánh dấu `_dynamic_tooltip = True` hoặc hỗ trợ sẵn để tooltip luôn cập nhật theo ngữ cảnh.

---

## 6. Danh mục Hộp thoại (`translator_app/src/m1_ui/dialogs/`)

| Hộp thoại | Thành phần Fluent sử dụng | Chức năng |
| :--- | :--- | :--- |
| `LanguageManagerDialog` | `CardWidget`, `SimpleCardWidget`, `InfoBadge`, `VerticalSeparator`, `SingleDirectionScrollArea`, `ProgressBar` | Quản lý cài/gỡ model & gói ngôn ngữ theo 4 tab (ASR, MT, TTS, Đã cài đặt) |
| `CloudConfigDialog` | `PasswordLineEdit`, `LineEdit`, `PrimaryPushButton`, `PushButton`, `QTabWidget` | Lưu & kiểm tra khóa API DeepL, Google Cloud SA JSON, ElevenLabs, Gemini vào OS Keyring |
| `AppSettingsDialog` | `CardWidget`, `SwitchButton`, `ComboBox`, `PrimaryPushButton`, `PushButton` | Bật/tắt hỏi xác nhận thoát, Full-Duplex AEC, tự động tóm tắt & chu kỳ 30–45s |
| `ExitConfirmDialog` | `SubtitleLabel`, `CheckBox`, `PrimaryPushButton`, `PushButton` | Hộp thoại xác nhận thoát từ cửa sổ nhỏ (`fixedWidth = 390`) |
| `GuideDialog` | `CardWidget`, `SimpleCardWidget`, `InfoBadge`, `SingleDirectionScrollArea`, `PrimaryPushButton` | Hướng dẫn nhanh 4 bước + thanh phím tắt |

