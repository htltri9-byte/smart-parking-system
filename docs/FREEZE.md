# FREEZE - đóng băng tính năng (từ tag v1.0-freeze)

Từ khi gắn tag `v1.0-freeze`, dự án chỉ nhận **sửa lỗi**, **sửa tài liệu** và **công cụ đo trong `tools/`**.
Số đo cho báo cáo phải lấy trên đúng bản đã gắn tag.
Ngoại lệ đã được nhóm đồng ý (18/12/2026): làm **giai đoạn 6 — dự báo mật độ** (`forecast/`,
`GET /api/stats`, `GET /api/forecast`, biểu đồ trên portal). Hai API đã ghi vào `docs/CONTRACT.md` trước khi code.

## 1. Được sửa / không được sửa

| Được sửa | Không được sửa |
|---|---|
| Sửa lỗi làm sai hành vi hiện có (có ghi lý do trong commit) | Thêm tính năng mới |
| Sửa tài liệu cho khớp code (README, docs/, README module) | Đổi topic MQTT, payload (docs/CONTRACT.md) |
| Thêm/sửa script đo trong `tools/` (không đổi luồng chạy thật) | Đổi schema CSDL, API (`/api/*`, `/ws`, `/recognize`, `/health`) |
| Thêm file số đo trong `results/` | Đổi sơ đồ chân, ngưỡng cảm biến trong `config.h`/`config.example.h` (trừ khi có lỗi) |
| | Nâng cấp phiên bản thư viện / image / platform |

Mỗi lần sửa sau đóng băng: tạo nhánh từ tag, ghi rõ "fix sau đóng băng" trong commit, chạy lại kiểm tra liên quan.
Không đổi tên topic, schema hay API khi chưa hỏi nhóm và cập nhật `docs/CONTRACT.md` trước.

## 2. Phiên bản đã ghim

Image Docker (ghim bằng digest của bản đang chạy):

| Dịch vụ | Image | Phiên bản thực tế |
|---|---|---|
| mosquitto | `eclipse-mosquitto:2.0@sha256:6a332cc7...` | Mosquitto 2.0.23 |
| postgres | `postgres:16@sha256:1beaa308...` | PostgreSQL 16.15 |
| portal | `nginx:alpine@sha256:25a0ee12...` | nginx 1.31.11 |
| backend, alpr, forecast | `python:3.12.16-slim` (trong Dockerfile) | Python 3.12.16 |

Thư viện Python (`==`):

- `backend/requirements.txt`: fastapi 0.168.1, uvicorn 0.58.0, SQLAlchemy 2.1.10, psycopg[binary] 3.3.10, paho-mqtt 2.2.0.
- `alpr/requirements.txt`: fastapi 0.165.2, uvicorn 0.56.0, python-multipart 0.0.34, opencv-python-headless 5.1.0.95,
  numpy 2.5.5, rapidocr-onnxruntime 1.4.4, onnxruntime 1.32.0.
- `tools/requirements.txt`: paho-mqtt 2.2.0, websockets 17.4, requests 2.34.2.
- `alpr/requirements-dev.txt` (chạy test, không nằm trong image): pytest 9.2.0, onnx 1.23.2.
- `forecast/requirements.txt`: fastapi 0.168.1, uvicorn 0.58.0, scikit-learn 1.10.0, numpy 2.5.5, joblib 1.6.0,
  psycopg[binary] 3.3.10.
- `forecast/requirements-dev.txt` (chạy test, không nằm trong image): pytest 9.2.0, httpx 0.28.1.
Model dự báo: `models/forecast_rf.joblib` (không commit, gitignore `*.joblib`); sinh lại bằng `forecast/train.py`
hoặc tự huấn luyện khi service forecast khởi động.

Firmware (`firmware/*/platformio.ini`): platform `espressif32@6.13.0`, `PubSubClient@2.8`, `ArduinoJson@7.4.3`.
Model ALPR: `models/yolov8n_edge.onnx` (12.117.766 byte, không commit; lấy bằng `tools/yolo/download_weights.py`).
Đã tải ngày 17/12/2026, SHA-256 khớp; `.env` đặt `PLATE_DETECTOR=yolo_onnx` (17/12/2026).

## 3. Lỗi đã biết / chưa làm (ghi cho báo cáo)

1. **Dự báo mật độ (giai đoạn 6) dùng dữ liệu mô phỏng**: service `forecast/` (cổng 8003, Random Forest,
   scikit-learn 1.10.0) và `GET /api/stats`, `GET /api/forecast` + biểu đồ portal đã chạy (18/12/2026).
   CSDL hiện < 200 phiên nên model huấn luyện từ dữ liệu **mô phỏng** 56 ngày
   (MAE 0,284 ô / RMSE 0,36 ô trên tập test mô phỏng, `results/forecast_metrics.csv`); đây không phải
   số đo bãi xe thật. Khi bảng `sessions` có ≥ `FORECAST_MIN_REAL_SESSIONS` (mặc định 200) phiên thì
   service tự huấn luyện lại từ dữ liệu thật lúc khởi động (`data_source = "database"`). Nhánh này
   chưa chạy end-to-end với ≥ 200 phiên thật. Chỉ dự báo 1–24 giờ tới theo giờ + thứ; chưa dùng
   thời tiết/ngày lễ/sự kiện. Trên portal, `data_source` được ghi rõ để không nhầm là số thật.
2. **Ack barrier là thời gian ước lượng**: firmware gửi `barrier_opened/closed` sau khi chờ đủ thời gian servo
   ước tính, không phải đo cảm biến cơ khí. Muốn số đo cơ khí thật phải quay video slow-motion.
3. **Bảo mật**: MQTT đã bật tài khoản + ACL, nhưng mật khẩu vẫn đi dạng rõ trên cổng 1883 (chưa có TLS).
   Backend cổng 8000 (chỉ mở `127.0.0.1`) và portal cổng 8080 chưa có đăng nhập.
4. **ALPR trên biển thật của nhóm chưa kiểm**: bộ ảnh mẫu 15 ảnh (lấy từ Wikimedia) đọc đúng 15/15
   với `PLATE_DETECTOR=yolo_onnx` + model thật (17/12/2026, `detector_used=yolo` 15/15).
   Thời gian trên laptop này: p50 1010–1025 ms, p95 1790–1937 ms, **0/15 ảnh dưới 500 ms**
   (bản ghi cũ 556/938 ms là từ máy khác). Nguyên nhân chính là suy luận YOLO ONNX trên CPU.
   Chưa đặt `ROI` cho camera thật; khi `yolo_onnx` không đặt `ROI`, vùng ROI dự phòng (toàn khung)
   bị bỏ qua để tránh đọc biển giả. Mặc định trong `.env.example` vẫn là `roi`.
5. **Board slots chỉ có 2 cảm biến**: hai chân ECHO còn lại để hở có thể sinh số rác — kéo xuống GND qua
   điện trở trước khi chạy chung với simulator.
6. **camera-service không nằm trong Docker Compose**: chạy trên máy host ở cổng 8002; `preflight.py`
   báo FAIL mục này nếu chưa bật.
7. **Mạng bãi xe (VLAN/VLSM) chỉ là mô phỏng**: xem `docs/NETWORK.md`; thiết bị thật đang chung một LAN.
8. **Windows**: file `mosquitto/config/passwd` phải thuộc uid 1883 (tạo bằng `mosquitto_passwd` với `-u 1883:1883`);
   trên Linux thêm `extra_hosts: host.docker.internal:host-gateway` cho `backend` nếu cần gọi camera-service.
9. **`tools/test_gate_cmd.py`** in "đã gửi" cả khi broker từ chối kết nối (paho không báo lỗi ngay);
   kiểm tra thật bằng cách xem cổng/barrier có phản hồi không.
10. **Dữ liệu đo cơ khí còn trống**: `results/hw_measurements.csv` mới có dòng tiêu đề; số đo phần cứng
    (điện áp, sai số HC-SR04, thời gian barrier từ video...) phải người cầm mạch đo rồi điền.
    `tools/summarize_hw.py` tổng hợp thành `results/hw_summary.csv`.
11. **Tài nguyên Docker (đo 17/12/2026, `results/docker_resources.csv`)**: lúc nghỉ 5 container dùng
    tổng ~248 MiB RAM, ~0,45% CPU; khi ALPR chạy liên tục (bench 15 ảnh) ALPR lên tới
    ~1.223% CPU (≈12 lõi) và RAM đỉnh 287 MiB (tổng ~392 MiB). Chưa đặt `mem_limit`/`cpus` cho
    container; chưa đo trên máy yếu hơn. Cách đo: `tools/measure_resources.py`.
