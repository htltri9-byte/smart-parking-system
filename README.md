# Smart Parking System

Hệ thống quản lý bãi xe thông minh: cảm biến ở gờ giảm tốc tự kích hoạt nhận diện biển số bằng AI chạy cục bộ, điều khiển barrier, theo dõi ô đỗ theo thời gian thực. Đồ án chuyên ngành Mạng máy tính.

**Đề tài:** Quản lý Bãi xe Thông minh & Điều phối Giao thông Nội bộ tích hợp Docker, Local AI OCR và Cảm biến Mạng.

## Tính năng

- Xe qua gờ giảm tốc thì ESP32 báo sự kiện qua MQTT, hệ thống tự chụp ảnh và đọc biển số (YOLOv8 + OCR, mục tiêu dưới 500 ms).
- Mở và đóng barrier bằng servo, hiển thị biển số và số ô trống lên LCD/LED.
- Theo dõi 2 ô đỗ bằng cảm biến siêu âm HC-SR04 (ô 3-4 giữ trong CSDL nhưng không hiển thị), đẩy trạng thái lên Web Portal qua WebSocket.
- Điều khiển barrier cổng vào từ Web Portal (2 nút Mở/Đóng, gửi lệnh MQTT, hiển thị phản hồi từ barrier).
- Điều phối nội bộ: gợi ý khu còn chỗ, dự báo mật độ bằng mô hình học máy.
- Toàn bộ dịch vụ đóng gói bằng Docker Compose (riêng `camera-service` chạy ngoài Docker).

## Kiến trúc

```mermaid
flowchart LR
    subgraph Board["Mô hình bãi xe"]
        GATES["1 board ESP32 gates: cổng vào + cổng ra"]
        SLT["ESP32 khu đỗ (slots)"]
    end
    CAM["USB camera"] --> CAP["camera-service (máy host, cổng 8002)"]
    GATES -- "MQTT: gate/in/*, gate/out/*" --> MQ[("Mosquitto")]
    SLT -- "MQTT: slot/<n>/state" --> MQ
    MQ -- "sự kiện, trạng thái" --> BE["FastAPI backend (cổng 8000)"]
    BE -- "MQTT: gate/<in|out>/cmd" --> MQ
    MQ --> BE
    BE --> DB[("PostgreSQL")]
    BE -- "GET /capture" --> CAP
    BE -- "POST /recognize" --> ALPR["ALPR: YOLOv8 + OCR (cổng 8001)"]
    BE -- WebSocket --> PORTAL["Web Portal (cổng 8080)"]
    BE --> FC["Dịch vụ dự báo (cổng 8003)"]
```

> Một board ESP32 `firmware/gates` làm **cả hai cổng**: nó phát bản tin cho cả `gate/in/*` lẫn `gate/out/*` và giữ trạng thái của cả `gate_in` và `gate_out` (xem `docs/CONTRACT.md`).
> `camera-service` **không chạy trong Docker**: truyền USB camera vào container trên Windows khá rắc rối. Nó mở API `GET /capture` trả ảnh JPEG trên cổng 8002, backend gọi vào đó.

### Luồng xe vào

```mermaid
sequenceDiagram
    participant G as ESP32 gates (cổng vào)
    participant M as Mosquitto
    participant B as Backend
    participant C as camera-service
    participant A as ALPR
    participant D as PostgreSQL
    G->>M: gate/in/event (xe tới gờ giảm tốc)
    M->>B: bản tin sự kiện
    B->>C: GET /capture
    C-->>B: ảnh JPEG
    B->>A: POST /recognize
    A-->>B: biển số, độ tin cậy
    alt Biển hợp lệ
        B->>D: tạo phiên (status=inside) + plate_reads
        B->>M: gate/in/cmd (open + nội dung LCD)
        M->>G: lệnh mở barrier
        G->>M: gate/in/passed (xe đã qua)
        M->>B: bản tin passed
        B->>M: gate/in/cmd (close)
        M->>G: lệnh đóng barrier
    else Không đọc được biển
        Note over B: không tạo phiên, không mở barrier
    end
```

### Luồng xe ra

```mermaid
sequenceDiagram
    participant G as ESP32 gates (cổng ra)
    participant M as Mosquitto
    participant B as Backend
    participant C as camera-service
    participant A as ALPR
    participant D as PostgreSQL
    G->>M: gate/out/event (xe tới gờ giảm tốc)
    M->>B: bản tin sự kiện
    B->>C: GET /capture
    C-->>B: ảnh JPEG
    B->>A: POST /recognize
    A-->>B: biển số, độ tin cậy
    alt Biển hợp lệ
        B->>D: tìm phiên inside theo biển, ghi exit_time, status=exited + plate_reads
        B->>M: gate/out/cmd (open + nội dung LCD)
        M->>G: lệnh mở barrier
        G->>M: gate/out/passed (xe đã qua)
        M->>B: bản tin passed
        B->>M: gate/out/cmd (close)
        M->>G: lệnh đóng barrier
    else Không đọc được biển
        Note over B: không đóng phiên, không mở barrier
    end
```

> Nếu không có bản tin `passed`, backend tự gửi lệnh đóng sau `GATE_OPEN_SECONDS`.

## Mô hình

Bố cục tấm nền (nhìn từ trên xuống): khu đỗ 4 ô, cổng vào có gờ giảm tốc, camera, barrier và cảm biến xác nhận, cổng ra, hộp điều khiển ESP32 ở giữa.

![Bố cục mô hình](docs/images/board-layout.svg)

> Khi mô hình làm xong, thêm ảnh chụp thật vào `docs/images/` và chèn vào đây.

### Trạng thái lắp đặt hiện tại

Cập nhật chi tiết trong [docs/TIEN_DO_LAP_DAT.md](docs/TIEN_DO_LAP_DAT.md).

- **Board `gates` (1 ESP32):** đã nạp firmware `firmware/gates`, MQTT `online` cho cả `gate_in` và `gate_out`.
- **Cổng vào:** servo barrier ✅, LCD `0x27` ✅, HC-SR04 gờ giảm tốc ✅ (đã test phát hiện).
- **Cổng ra:** servo barrier ✅; LCD `0x3F` bỏ qua (`OUT_LCD_ENABLED 0`); HC-SR04 bump + pass ✅.
- **Khu đỗ `slots`:** board đã nạp firmware, MQTT online; chỉ dùng 2 ô (ô 3-4 giữ trong CSDL nhưng không hiển thị); 2 cảm biến HC-SR04 cho 2 ô đã đấu (ô 3-4 không dùng cảm biến).
- **Còn lại:** LCD cổng ra (bỏ qua); test ALPR với ảnh biển thật; đo độ trễ/tài nguyên trên phần cứng; diễn tập demo.

## Công nghệ

| Lớp | Công nghệ |
|---|---|
| Thiết bị | ESP32, HC-SR04, servo SG90, LCD I2C, USB camera |
| Truyền thông | MQTT (Mosquitto), WebSocket, REST |
| Backend | FastAPI, SQLAlchemy, PostgreSQL |
| AI cục bộ | YOLOv8n (cắt biển số), EasyOCR hoặc PaddleOCR; Random Forest (scikit-learn) dự báo mật độ |
| Triển khai | Docker Compose |

## Cấu trúc repo

```
├── AGENTS.md            quy tắc cho AI agent
├── docs/                CONTRACT.md (topic MQTT, CSDL, API), GIT_WORKFLOW.md
├── docker-compose.yml   Mosquitto + PostgreSQL + backend + ALPR + forecast + portal
├── .env.example         mẫu cấu hình (bản thật .env không được commit)
├── backend/             FastAPI: MQTT, REST, WebSocket, PostgreSQL
├── alpr/                YOLOv8 + OCR, API nhận ảnh (cổng 8001)
├── camera-service/       chụp ảnh từ USB camera, chạy trên máy host (cổng 8002)
├── forecast/            AI dự báo mật độ: Random Forest, API (cổng 8003)
├── portal/              Web Portal
├── firmware/            ESP32: gates (gộp cổng vào+ra), slots (PlatformIO)
└── tools/               script giả lập, đo đạc
```

## Chạy nhanh

1. `cp .env.example .env` rồi điền `POSTGRES_PASSWORD` và **đồng bộ cùng giá trị trong `DATABASE_URL`**.
2. `docker compose up --build`
3. Mở http://localhost:8000/api/health (mong đợi `mqtt_connected: true`) và http://localhost:8000/docs
4. Giả lập thiết bị khi chưa có phần cứng (script dùng tài khoản `tools`):
   ```bash
   pip install -r tools/requirements.txt
   MQTT_USERNAME=tools MQTT_PASSWORD=<mật khẩu tools> python tools/sim_esp32.py --host localhost --interval 2
   ```
5. Kiểm tra `GET /api/slots` đổi trạng thái theo simulator.

Mosquitto đã bật xác thực và phân quyền topic (`mosquitto/config/mosquitto.conf`, `mosquitto/config/acl`).
Trước lần chạy đầu, tạo `mosquitto/config/passwd` (không commit) và điền mật khẩu vào `.env` — xem
[docs/HUONG_DAN_LAP_DAT.md](docs/HUONG_DAN_LAP_DAT.md) mục 7.5.
Giới hạn còn lại: mật khẩu MQTT đi dạng rõ trên cổng 1883 (chưa có TLS); API cổng 8000 chưa có đăng nhập.

Firmware ESP32 (nạp qua PlatformIO):

```bash
cd firmware/gates      # 1 board điều khiển cả cổng vào + ra
# sửa include/config.h: WiFi + MQTT_HOST = IP LAN của máy chạy docker compose
pio run -t upload && pio device monitor
```

## Hợp đồng giữa các module

Mọi module phải khớp [docs/CONTRACT.md](docs/CONTRACT.md) — muốn đổi topic/schema/API thì sửa file đó trước, báo cả nhóm và cập nhật trong cùng commit.

**Topic MQTT** (tiền tố `parking/`):

| Topic | Hướng | Nội dung |
|---|---|---|
| `gate/in/event` | ESP32 → | `{"type":"vehicle_detected","distance_cm":35.2,"ts":...}` (cảm biến ở gờ giảm tốc) |
| `gate/in/passed` | ESP32 → | `{"type":"vehicle_passed","ts":...}` (cảm biến sau barrier) |
| `gate/in/cmd` | ← Backend | `{"barrier":"open"\|"close","lcd":["dòng 1","dòng 2"]}` |
| `gate/out/*` | hai chiều | Như cổng vào |
| `slot/<n>/state` | ESP32 → | `{"slot":1,"occupied":true,"distance_cm":8.4,"ts":...}` (`n` = 1..4) |
| `device/<id>/status` | ESP32 → | `online`/`offline` (retained, dùng last will; `id` = `gate_in`\|`gate_out`\|`slots`) |

**CSDL:** `slots`, `events` (jsonb), `sessions`, `plate_reads`.

**API:**

| Dịch vụ | Cổng | Endpoint |
|---|---|---|
| Backend | 8000 | `GET /api/health`, `/api/slots`, `/api/events`, `/api/sessions`, `/api/stats`, `/api/forecast`, `POST /api/gate/{gate}/barrier`, `WS /ws` |
| ALPR | 8001 | `POST /recognize` → `{"plate":"29B-12345","confidence":0.91,"ms":320}` |
| Camera service | 8002 | `GET /capture` → ảnh JPEG (chạy ngoài Docker) |
| Forecast | 8003 | `GET /health`, `GET /forecast?hours=6` (chỉ backend gọi; xem `forecast/README.md`) |

`GET /api/stats` và `GET /api/forecast` (giai đoạn 6) đã có theo `docs/CONTRACT.md`. Dự báo hiện dùng
**dữ liệu mô phỏng** vì CSDL chưa đủ phiên thật (≥ 200 phiên thì tự huấn luyện từ CSDL).

> **Sơ đồ chân ESP32 đang dùng** (board gộp `firmware/gates`, chân thật trong `include/config.h`): cổng vào — HC-SR04 gờ TRIG 25/ECHO 26, sau barrier TRIG 27/ECHO 14, servo 13, LCD `0x27`; cổng ra — TRIG 32/ECHO 33, TRIG 4/ECHO 5, servo 18, LCD `0x3F` (chưa bật). Mọi ECHO **qua cầu phân áp 1k/2k**; I2C SDA 21, SCL 22. Board `slots` dùng chân riêng, hiện giả lập bằng `tools/sim_esp32.py`.

## Quy tắc làm việc với AI agent

Chi tiết trong [AGENTS.md](AGENTS.md). Tóm tắt:

1. **Viết hợp đồng trước, code sau** — chốt topic MQTT, schema CSDL, API trong `docs/CONTRACT.md`, mọi lần nhờ AI đều đính kèm file này.
2. **Mỗi phiên làm một module nhỏ** — chạy thử rồi commit, không nhờ AI viết lại cả dự án.
3. **Mô phỏng trước, phần cứng sau** — `tools/sim_esp32.py` để backend chạy được khi hàng chưa về.
4. **Người kiểm tra những gì AI không thể kiểm tra** — sơ đồ chân, điện áp, nguồn servo. AI không nhìn thấy mạch của bạn.
5. **Đọc diff trước khi chấp nhận** — không để mật khẩu trong code (dùng `.env`).
6. Chỉ sửa module được giao, không refactor file khác; cấu hình để trong `.env` hoặc `config.h`.

## Lộ trình

| Giai đoạn | Tuần | Việc | Tiêu chí hoàn thành | Trạng thái |
|---|---|---|---|---|
| 0. Khung dự án | 3 | Cấu trúc repo, AGENTS.md, CONTRACT.md, docker-compose | `docker compose up` chạy Mosquitto + PostgreSQL | ✅ |
| 1. Backend lõi | 3 | FastAPI nhận MQTT, lưu CSDL, REST + WebSocket, simulator | Simulator gửi bản tin → dòng mới trong CSDL và qua WebSocket | ✅ |
| 2. Firmware | 3–4 | 2 sketch ESP32: `gates` (cổng vào + ra gộp 1 board) và `slots` | Gửi đúng topic lên broker thật, nhận lệnh mở barrier | ✅ `gates` đã nạp & chạy: MQTT `online` cả 2 cổng, servo + LCD cổng vào + HC-SR04 OK (DETECT_ON 15 cm), servo + HC-SR04 cổng ra OK (DETECT_OFF 40 cm); LCD cổng ra bỏ qua; board `slots` nạp & online, 2 cảm biến HC-SR04 đã đấu |
| 3. Dịch vụ ALPR | 4–5 | API nhận ảnh, YOLOv8n cắt biển, OCR, kiểm tra biển Việt Nam | Chạy trên thư mục ảnh mẫu, có script đo thời gian | ✅ YOLO auto-detect biển thật (30F-1234), valid=true, confidence 0.91–0.99, detector_used=yolo; 30 lượt live: p50 ~1398 ms, p95 ~1492 ms, tất cả valid=True |
| 4. Luồng cổng | 5–6 | Backend điều phối: nhận `vehicle_detected` → `/capture` → ALPR → mở barrier (chỉ khi đọc được biển) → ghi phiên | Chạy trọn luồng với giả lập, rồi thiết bị thật | ✅ code đã xong; chạy trọn luồng với camera + gates board ✅ (30 lượt, tất cả valid=True); slots board online |
| 5. Web Portal | 6–7 | Lưới ô đỗ thời gian thực, lịch sử, tìm biển số, thống kê | Portal hiển thị đúng trạng thái realtime | ✅ đã kiểm trên trình duyệt (18/12/2026): kết nối WebSocket, lưới ô đỗ, lịch sử phiên, tìm biển số, thẻ "Giờ cao điểm hôm nay" và biểu đồ dự báo 6 giờ |
| 6. AI dự báo | 8 | Dữ liệu mô phỏng, Random Forest, API dự báo, hiện lên portal | Dự báo trả về và hiển thị được | ✅ service `forecast` chạy, huấn luyện từ 443 phiên thật, 29 mẫu giờ, MAE=0.197, data_source=database, `GET /api/stats`, `/api/forecast` và biểu đồ portal OK, 9 test đạt |
| 7. Đo đạc | 9 | Đo độ trễ cảm biến→barrier, độ chính xác ALPR, xuất CSV | Có CSV số liệu | ✅ ALPR: 30 lượt, p50 ~1398 ms, p95 ~1492 ms, tất cả valid=True; tổng latency cảm biến→barrier ~1.3–1.5 s; sim: p50 1272 ms, p95 1380 ms (8 lượt) |
| 8. Hoàn thiện | 10 | Healthcheck, restart policy, README, kịch bản demo | Demo chạy trọn | 🟡 healthcheck + `restart: unless-stopped` cho cả 6 dịch vụ, xác thực Mosquitto, README/tài liệu và `docs/DEMO_SCRIPT.md` đã có; chưa diễn tập demo trọn với thiết bị thật |

<details>
<summary><b>Prompt mẫu cho 3 module quan trọng</b> (mỗi prompt đều bắt đầu bằng "Đọc AGENTS.md và docs/CONTRACT.md.")</summary>

**Giai đoạn 1 — backend lõi**

> Viết backend/ bằng FastAPI: 1) Subscribe `parking/#` qua paho-mqtt, ghi mọi bản tin vào bảng `events`. 2) Cập nhật `slots` khi nhận `slot/<n>/state`, đẩy `slot_update` qua WebSocket `/ws`. 3) REST: `GET /api/slots`, `GET /api/sessions`. 4) SQLAlchemy + PostgreSQL, cấu hình qua `.env`. Kèm `tools/sim_esp32.py` giả lập 4 ô đổi trạng thái ngẫu nhiên. Tiêu chí: chạy simulator thì `GET /api/slots` đổi theo. Chỉ sửa `backend/` và `tools/`.

**Giai đoạn 2 — firmware cổng vào**

> Viết `firmware/gate_in` (PlatformIO, ESP32 Arduino): hai HC-SR04 — A ở gờ giảm tốc (kích hoạt), B sau barrier (xác nhận), lọc trung vị 5 mẫu. A thấy xe dưới 40 cm liên tục 300 ms → publish `gate/in/event`, chờ 5 s mới kích hoạt lại. B thấy xe rồi hết thấy → publish `gate/in/passed`. Nhận `gate/in/cmd`: điều khiển servo, hiện 2 dòng LCD I2C. Tự kết nối lại WiFi/MQTT, last will cho `device/gate_in/status`. Chân GPIO và thông số ở `config.h`. Không dùng `delay()` chặn vòng lặp.

**Giai đoạn 3 — dịch vụ ALPR**

> Viết `alpr/` (FastAPI, Dockerfile): `POST /recognize` nhận ảnh, YOLOv8n tìm vùng biển, cắt, OCR bằng EasyOCR (có cờ đổi PaddleOCR). Hậu xử lý: chuẩn hóa hoa, sửa nhầm 0/O, 8/B, 1/I, regex biển Việt Nam, biển 2 dòng. Trả `plate`, `confidence`, `ms`; nạp model một lần khi khởi động. Kèm `tools/bench_alpr.py` in tỉ lệ đúng và p50/p95. Mục tiêu dưới 500 ms trên CPU.

</details>

## Tài liệu

- [Hợp đồng MQTT, CSDL, API](docs/CONTRACT.md)
- [Kế hoạch triển khai & checklist chi tiết](docs/KE_HOACH_TRIEN_KHAI.md)
- [Hướng dẫn lắp đặt, cài đặt & kết nối thiết bị](docs/HUONG_DAN_LAP_DAT.md)
- [Quy trình làm việc với Git](docs/GIT_WORKFLOW.md)
- [Script giả lập và đo đạc](tools/README.md)
- [README backend](backend/README.md) · [README firmware gate_in](firmware/gate_in/README.md)

## Nhóm thực hiện

Võ Quốc Trí, Nguyễn Văn Trưởng. Giảng viên hướng dẫn: Lê Anh Huy. Trường Đại học Công nghệ TP.HCM (HUTECH).