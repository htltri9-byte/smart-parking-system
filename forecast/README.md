# Forecast — dự báo mức chiếm dụng bãi xe (giai đoạn 6)

Service FastAPI nhỏ (cổng 8003) dự báo **số ô có xe / còn trống cho 1–24 giờ tới** bằng
**Random Forest** (scikit-learn). Backend gọi service này qua mạng `net_ai` và mở ra ngoài
hai endpoint `GET /api/stats`, `GET /api/forecast` (schema ở `docs/CONTRACT.md`).

## Cách hoạt động

- Mỗi mẫu huấn luyện là một giờ: đặc trưng `(hour, weekday, is_weekend)`, nhãn là số ô chiếm dụng.
- **Nguồn dữ liệu (ưu tiên dữ liệu thật):**
  1. Nếu có `DATABASE_URL` và bảng `sessions` có **≥ `FORECAST_MIN_REAL_SESSIONS` (mặc định 200) phiên**:
     dựng chuỗi giờ từ `entry_time`/`exit_time` trong 56 ngày gần nhất rồi huấn luyện
     (`data_source = "database"`).
  2. Nếu không: nạp model đã lưu ở `FORECAST_MODEL` (nếu có và `slots_total` khớp). Riêng model đã lưu
     mà huấn luyện từ CSDL (`source = "database"`) thì bị bỏ qua khi CSDL không còn đủ phiên
     (ví dụ sau khi xoá dữ liệu thử) — service huấn luyện lại từ mô phỏng để `data_source` không sai.
  3. Nếu không có model: sinh **dữ liệu mô phỏng** 56 ngày (hồ sơ theo giờ: đông 7–9h và 17–19h,
     cuối tuần vắng hơn, nhiễu cố định theo seed) rồi huấn luyện (`data_source = "simulated"`).
- Model chia tập test theo thời gian (20% mẫu cuối) để tính MAE/RMSE, sau đó huấn luyện lại
  trên toàn bộ dữ liệu để dự báo.
- Model chỉ được huấn luyện lại khi container khởi động lại (`docker compose restart forecast`);
  khi đang chạy, service không tự cập nhật model.

## API

| Endpoint | Ý nghĩa |
|---|---|
| `GET /health` | `{"status":"ok","ready":true,"model_loaded":true,"data_source":"simulated"}`; 503 khi đang nạp model |
| `GET /forecast?hours=6` | `hours` 1–24; trả `generated_at`, `hours`, `slots_total`, `data_source`, `items[]` (`time`, `hour`, `weekday`, `predicted_occupied`, `predicted_free`, `occupancy_pct`) |

## Huấn luyện bằng dòng lệnh

Chạy trong container (không cần bật service):

```bash
docker compose run --rm --no-deps \
  -v "D:/BAITAP/smart-parking-system/results:/results" \
  -v "D:/BAITAP/smart-parking-system/models:/models" \
  forecast python train.py --source sim --model /models/forecast_rf.joblib --metrics /results/forecast_metrics.csv
```

- `--source auto` (mặc định): dùng CSDL thật nếu đủ phiên, không thì mô phỏng.
- `--source db`: bắt buộc dùng CSDL thật (`--database-url` hoặc biến `DATABASE_URL`); báo lỗi nếu chưa đủ phiên.
- `--source sim`: luôn dùng dữ liệu mô phỏng.
- Kết quả hiện tại (18/12/2026, mô phỏng): 1345 mẫu (1076 train / 269 test), **MAE 0,284 ô, RMSE 0,36 ô**
  (`results/forecast_metrics.csv`). Đây là số trên dữ liệu mô phỏng, không phải số đo bãi xe thật.

## Kiểm thử

```bash
docker compose run --rm --no-deps \
  -v "D:/BAITAP/smart-parking-system/forecast/tests:/tests:ro" forecast \
  sh -c "pip install -q pytest==9.2.0 httpx==0.28.1 && cd /app && python -m pytest /tests -q"
```

Kết quả 18/12/2026: **9 passed** (2 warning: cache read-only và cảnh báo httpx của TestClient).

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `FORECAST_PORT` | 8003 | cổng service (compose map `127.0.0.1:8003`) |
| `SLOTS_TOTAL` | 4 | tổng số ô (compose lấy từ `NUM_SLOTS`) |
| `FORECAST_MIN_REAL_SESSIONS` | 200 | ngưỡng số phiên thật để huấn luyện từ CSDL |
| `DATABASE_URL` | (trống) | lấy từ `.env`; trống thì luôn dùng mô phỏng/model đã lưu |
| `FORECAST_MODEL` | `/app/model/forecast_rf.joblib` | nơi lưu/nạp model trong container |
| `FORECAST_SIM_DAYS` | 56 | số ngày dữ liệu mô phỏng/độ dài chuỗi giờ từ CSDL |
| `FORECAST_SEED` | 42 | seed cố định cho dữ liệu mô phỏng và Random Forest |

## Giới hạn (CHƯA KIỂM TRA / chưa làm)

- Dữ liệu huấn luyện thường là **mô phỏng** vì CSDL chưa có đủ 200 phiên thật.
- Nhánh dữ liệu thật đã thử end-to-end (18/12/2026) bằng **229 phiên giả** tạo tạm trong PostgreSQL:
  khởi động lại forecast → `data_source = "database"`, 164 mẫu giờ, MAE 0,001 (rất thấp vì dữ liệu giả
  lặp theo khuôn, không phải số liệu thật); portal hiện thẻ giờ cao điểm `1h` / `4 lượt vào hôm nay`.
  Đã xoá sạch phiên giả và khởi động lại → về `simulated`. Vì vậy **chưa có số đo trên dữ liệu bãi xe thật**.
- Chưa dùng thời tiết, ngày lễ, sự kiện; chưa dự báo quá 1 ngày (chỉ 1–24 giờ tới).
- Chưa đo tài nguyên riêng của container forecast.
