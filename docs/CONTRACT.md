# CONTRACT - hợp đồng giữa các module

Mọi module (firmware, backend, ALPR, portal) phải tuân theo file này.
Muốn đổi: sửa file này trước, báo cả nhóm.

## 1. Topic MQTT (tiền tố `parking/`)

Thời gian `ts` là Unix epoch (giây, số thực). Payload là JSON UTF-8.

| Topic | Bên gửi | Payload |
|---|---|---|
| `parking/gate/in/event` | ESP32 cổng vào | `{"type":"vehicle_detected","distance_cm":35.2,"ts":1730000000.0}` (cảm biến ở gờ giảm tốc) |
| `parking/gate/in/passed` | ESP32 cổng vào | `{"type":"vehicle_passed","ts":1730000003.0}` (cảm biến sau barrier) |
| `parking/gate/in/cmd` | Backend | `{"barrier":"open","lcd":["29B-12345","Con trong: 3"]}` (`barrier`: `open` hoặc `close`; `lcd`: tối đa 2 dòng, mỗi dòng tối đa 16 ký tự) |
| `parking/gate/out/event` | ESP32 cổng ra | Như `gate/in/event` |
| `parking/gate/out/passed` | ESP32 cổng ra | Như `gate/in/passed` |
| `parking/gate/out/cmd` | Backend | Như `gate/in/cmd` |
| `parking/gate/in/ack` | ESP32 cổng vào | `{"type":"barrier_opened","ts":1730000004.2}` — gửi **sau khi servo đã quay xong** tới góc mở/đóng. `type`: `barrier_opened` hoặc `barrier_closed`; bỏ `ts` nếu chưa đồng bộ NTP |
| `parking/gate/out/ack` | ESP32 cổng ra | Như `gate/in/ack` |
| `parking/slot/<n>/state` | ESP32 khu đỗ | `{"slot":1,"occupied":true,"distance_cm":8.4,"ts":1730000000.0}` (`n` từ 1 đến 4) |
| `parking/device/<id>/status` | ESP32 | `online` hoặc `offline` (retained, dùng last will) |

`<id>` gồm: `gate_in`, `gate_out`, `slots`.
Ghi chú: một board ESP32 duy nhất có thể đảm nhận **cả hai** cổng (`firmware/gates/`) và
phát bản tin cho cả `gate/in/*` lẫn `gate/out/*`, giữ trạng thái cho cả `gate_in` và
`gate_out`. Topic, payload và schema **không đổi** — chỉ khác là hai nhóm topic do cùng một
board phát; khi đó last will `offline` chỉ gắn được cho `device/gate_in/status`.

Ghi chú về `.../ack` (thêm ở giai đoạn 7, **không thay đổi topic cũ**):

- Đây là xác nhận **cơ khí**: ESP32 chỉ gửi sau khi servo đã quay xong tới góc đích,
  không gửi ngay lúc nhận lệnh. Nhờ vậy đo được độ trễ từ `cmd` đến lúc barrier mở xong.
- `ack` **không thay thế** `passed`: `passed` là cảm biến sau barrier báo xe đã đi qua,
  `ack` là phản hồi của chính barrier.
- Backend lưu bản tin vào `events`, ghép vào `gate_traces` và đẩy qua `WS /ws` dạng
  `{"type":"event","topic":"parking/gate/in/ack","payload":{...}}`. Portal dùng bản tin này
  để hiển thị trạng thái phản hồi cho lệnh điều khiển thủ công (`POST /api/gate/{gate}/barrier`).

## 2. Bảng CSDL (PostgreSQL)

- `slots(id PK, occupied bool, distance_cm float, updated_at timestamptz)`
- `events(id PK, ts timestamptz, topic text, payload jsonb)`
- `sessions(id PK, plate text, entry_time timestamptz, exit_time timestamptz null, status text, confidence float, entry_image text)`
  (`status`: `inside` hoặc `exited`)
- `plate_reads(id PK, session_id FK, plate_text text, confidence float, ms int, image_path text, created_at timestamptz)`
- `gate_traces(id PK, gate text, session_id FK null, t_event_recv timestamptz, t_capture_done timestamptz null, t_alpr_done timestamptz null, t_cmd_published timestamptz null, t_ack_recv timestamptz null, alpr_ms int null, ok bool, note text null)`
  (`gate`: `in` hoặc `out`; thêm ở giai đoạn 7)

Ghi chú về `gate_traces`:

- Mọi mốc thời gian là **đồng hồ của backend**. Khoảng giữa các chặng tính bằng
  `time.perf_counter()` (đơn điệu), rồi quy ra timestamp neo tại `t_event_recv` để lưu.
- **Không** dùng `ts` của ESP32 để tính độ trễ (đồng hồ NTP của board lệch laptop);
  `ts` đó chỉ được ghi vào `note` dưới dạng `esp32_ts=... (tham khảo, không dùng để tính)`.
- `alpr_ms` là thời gian service ALPR tự báo (tham khảo). Các chặng đo bằng đồng hồ
  backend được tính khi đọc: `capture_ms`, `alpr_ms`, `decide_ms`, `barrier_ms`, `total_ms`.
- Ghi vết chạy **bất đồng bộ** trong luồng riêng, không làm chậm luồng cổng.
- `t_ack_recv` lấy từ topic `parking/gate/<in|out>/ack`, ghép với lượt gần nhất của
  cùng cổng. `ok = true` khi đã publish lệnh mở **và** đã nhận ack.

## 3. API

### Backend (cổng 8000)
- `GET /api/health` trả `{"status":"ok","mqtt_connected":true,"db_connected":true}`
  - `db_connected`: kết quả `SELECT 1` trên CSDL. Mất kết nối DB → HTTP **503** với
    `{"status":"error","mqtt_connected":...,"db_connected":false}` (healthcheck của Docker dựa vào đây).
  - `mqtt_connected` chỉ để báo trạng thái, không làm endpoint trả lỗi.
- `GET /api/slots` trả danh sách `[{"id":1,"occupied":true,"distance_cm":8.4,"updated_at":"..."}]`
- `GET /api/events?limit=50` trả các sự kiện gần nhất
- `GET /api/sessions?limit=50` trả các phiên gửi xe gần nhất
- `GET /api/plates/suggest?q=...&limit=8` trả danh sách biển số đã có trong CSDL khớp tiền tố `q` (không phân biệt hoa thường), tối đa `limit` phần tử; `q` ngắn hơn 2 ký tự hoặc không khớp thì trả `[]`. Dùng để gợi ý khi nhập biển thủ công.
- `WS /ws` đẩy JSON: `{"type":"slot_update","slot":{...}}`, `{"type":"event","topic":"...","payload":{...}}`
  (bản tin `parking/gate/<in|out>/ack` cũng được đẩy dạng `event` như mọi bản tin MQTT khác).
- `GET /api/traces?limit=100` trả các lượt gần nhất, mỗi dòng kèm chặng tính sẵn:
  ```json
  {"id":1,"gate":"in","session_id":3,"t_event_recv":"...","t_capture_done":"...",
   "t_alpr_done":"...","t_cmd_published":"...","t_ack_recv":"...","ok":true,
   "note":"esp32_ts=1730000000.0 (tham khảo, không dùng để tính)","alpr_service_ms":320,
   "capture_ms":180.2,"alpr_ms":322.5,"decide_ms":41.0,"barrier_ms":305.7,"total_ms":849.4}
  ```
  - `capture_ms` = `t_capture_done - t_event_recv`
  - `alpr_ms` = `t_alpr_done - t_capture_done` (chặng ALPR, khác `alpr_service_ms` do service tự báo)
  - `decide_ms` = `t_cmd_published - t_alpr_done` (xử lý phiên + publish lệnh)
  - `barrier_ms` = `t_ack_recv - t_cmd_published` (**null** nếu chưa có ack)
  - `total_ms` = từ `t_event_recv` tới `t_ack_recv` (chưa có ack thì tới `t_cmd_published`)
  - Mốc nào thiếu thì chặng liên quan trả `null`.
- `GET /api/traces.csv?limit=100` tải CSV (UTF-8 kèm BOM), cột:
  `id,gate,session_id,t_event_recv,t_capture_done,t_alpr_done,t_cmd_published,t_ack_recv,ok,note,alpr_service_ms,capture_ms,alpr_ms,decide_ms,barrier_ms,total_ms`
  (`ok` ghi `1`/`0`; chặng thiếu mốc để trống)

- `GET /api/stats` (giai đoạn 6) trả thống kê hôm nay (ngày theo giờ UTC của máy chủ):
  ```json
  {"date":"2026-12-17","entries_today":3,"exits_today":2,"inside":1,"slots_total":4,
   "slots_occupied":1,"occupancy_pct":25.0,"peak_hour":8,"peak_hour_entries":3,
   "data_source":"database"}
  ```
  - `entries_today`: số phiên có `entry_time` trong ngày; `exits_today`: số phiên có `exit_time` trong ngày;
    `inside`: số phiên đang `status="inside"` (mọi ngày).
  - `occupancy_pct` = `slots_occupied / slots_total * 100`, làm tròn 1 chữ số; `slots_total` = 0 thì `occupancy_pct` = `0.0`.
  - `peak_hour`: giờ (0–23) có nhiều `entry_time` trong ngày nhất; `null` khi chưa có phiên vào hôm nay.
  - CSDL rỗng vẫn trả HTTP 200 với các số 0 và `peak_hour: null`.
- `GET /api/forecast?hours=6` (giai đoạn 6): backend gọi service forecast rồi trả nguyên JSON:
  ```json
  {"generated_at":"2026-12-17T13:00:00+00:00","hours":6,"slots_total":4,"data_source":"simulated",
   "items":[{"time":"2026-12-17T14:00:00+00:00","hour":14,"weekday":3,
             "predicted_occupied":2.8,"predicted_free":1.2,"occupancy_pct":70.0}]}
  ```
  - `hours` từ 1 đến 24 (mặc định 6); ngoài khoảng → HTTP 422.
  - `weekday`: 0 = thứ hai … 6 = chủ nhật. `predicted_occupied` + `predicted_free` = `slots_total`;
    `predicted_free` không âm. `items` bắt đầu từ giờ tròn kế tiếp, mỗi giờ một phần tử.
  - `data_source`: `simulated` (dữ liệu mô phỏng) hoặc `database` (đủ phiên thật trong CSDL).
  - Service forecast lỗi/không tải được model → HTTP **503** `{"status":"error","detail":"..."}`.
- `POST /api/gate/{gate}/barrier` (điều khiển barrier thủ công từ portal, thêm 22/12/2026):
  - `gate`: `in` hoặc `out`; giá trị khác → HTTP **422**.
  - Body JSON: `{"action":"open"}` hoặc `{"action":"close"}`; thiếu/sai → HTTP **422**.
  - Backend publish MQTT `parking/gate/<gate>/cmd` với payload `{"barrier":"<action>"}` (đúng
    topic và payload ở mục 1; **không** gửi trường `lcd`, firmware giữ nguyên nội dung LCD hiện tại).
  - Trả HTTP **202**:
    ```json
    {"status":"published","gate":"in","action":"open","topic":"parking/gate/in/cmd",
     "published_at":"2026-12-22T08:00:00+00:00"}
    ```
  - MQTT chưa kết nối hoặc publish lỗi → HTTP **503** `{"detail":"..."}` (cùng dạng lỗi với
    các endpoint khác của backend).
  - Lệnh thủ công chỉ publish MQTT: **không** đặt hẹn giờ tự đóng mới và không hủy hẹn giờ
    tự đóng của lượt xe đang chạy (nếu có). Barrier đóng khi bấm `close`, khi cảm biến `passed`
    báo, hoặc theo hẹn giờ tự đóng của lượt xe đang chạy.
  - Trạng thái phản hồi: ESP32 gửi `parking/gate/<gate>/ack` như mục 1; backend đẩy bản tin này
    qua `WS /ws` (dạng `event`, không thêm kiểu bản tin WebSocket mới). Portal (hiện chỉ gắn với
    cổng vào) chờ `ack` khớp lệnh vừa gửi tối đa 8 giây, quá thời gian thì báo không nhận được
    phản hồi; `ack` đến muộn hơn, hoặc đến khi không có lệnh chờ, vẫn cập nhật dòng trạng thái
    thành báo cáo gần nhất của barrier. Backend không lưu trạng thái lệnh thủ công (bản tin
    `cmd`/`ack` vẫn nằm trong `events` như mọi bản tin MQTT) và chưa có endpoint đọc lại trạng
    thái barrier.
- `POST /api/gate/{gate}/manual` (nhập biển thủ công khi camera/ALPR không đọc được, thêm 22/12/2026):
  - `gate`: `in` hoặc `out`; giá trị khác → HTTP **422**.
  - Body JSON: `{"plate":"51F-5555"}` (chuỗi thô cũng được; backend chuẩn hoá bằng cùng quy tắc
    với ALPR: `XXy-NNNNN`, ô tô 4–5 số, xe máy 5 số). Sai quy tắc → HTTP **422**.
  - Cổng vào: kiểm tra còn ô trống; nếu bãi đầy → publish LCD bãi đầy và trả HTTP **409**,
    không tạo phiên. Nếu còn ô trống: tạo phiên `status="inside"` (confidence null, ảnh null),
    ghi `plate_reads` (biển nhập tay), publish `parking/gate/in/cmd` với `{"barrier":"open","lcd":[...]}`
    và đặt hẹn giờ tự đóng như lượt tự động.
  - Cổng ra: tìm phiên `inside` mới nhất theo biển; không có → HTTP **404**, không mở barrier.
    Có phiên: đóng phiên (`status="exited"`, `exit_time`), ghi `plate_reads`, publish
    `parking/gate/out/cmd` với `{"barrier":"open","lcd":[...]}` và đặt hẹn giờ tự đóng.
  - MQTT chưa kết nối hoặc publish lỗi → HTTP **503**; lỗi ghi CSDL → HTTP **500**.
  - Trả HTTP **202**:
    ```json
    {"status":"published","gate":"in","action":"entry","plate":"51F-5555","session_id":123,
     "lcd":["51F-5555","Con trong: 2"],"topic":"parking/gate/in/cmd",
     "published_at":"2026-12-22T08:00:00+00:00"}
    ```
    (`action`: `entry` với cổng vào, `exit` với cổng ra). Portal hiển thị 2 ô nhập (số tỉnh + chữ
    series; 4–5 số), ghép thành `ô1-ô2` rồi gọi endpoint này và chờ `ack` mở barrier tối đa 8 giây.

### Forecast (cổng 8003), giai đoạn 6
- Chỉ `backend` gọi (mạng `net_ai`); forecast đọc bảng `sessions` trong `net_data` khi huấn luyện bằng dữ liệu thật.
- `GET /health` trả `{"status":"ok","ready":true,"model_loaded":true,"data_source":"simulated"}`;
  trong lúc khởi động (chưa nạp model) trả HTTP **503** `{"status":"error","ready":false,...}`.
- `GET /forecast?hours=6` trả JSON như mô tả ở `GET /api/forecast` phía backend (cùng schema).

### ALPR (cổng 8001), giai đoạn 3
- `GET /health` trả `{"status":"ok","ready":true,"detector":"roi","yolo_loaded":false}`
  khi pipeline đã nạp model xong; trong lúc warmup trả HTTP **503** với
  `{"status":"error","ready":false,"detector":...,"yolo_loaded":...}` (healthcheck Docker).
  - `detector`: `roi` (cắt ROI cố định), `yolo_onnx` (YOLOv8n ONNX, tự lùi về ROI khi không
    thấy biển), hoặc `roi_fallback_vi_thieu_model` (bật `yolo_onnx` nhưng không nạp được model;
    dịch vụ vẫn chạy bằng ROI, log có dòng ERROR).
  - `yolo_loaded`: `true` khi model ONNX đã nạp thành công, ngược lại `false`.
  - Hai trường này chỉ để báo trạng thái, không đổi mã HTTP và không ảnh hưởng các trường cũ.
- `POST /recognize` (multipart, trường `image`) trả
  `{"plate":"29B-12345","confidence":0.91,"valid":true,"ms":320}`
  - `plate`: biển đã chuẩn hoá dạng `XXy-NNNNN`, hoặc **`null`** khi không đọc được biển hợp lệ.
  - `valid`: `true` khi `plate` khớp mẫu biển Việt Nam (ô tô hoặc xe máy), ngược lại `false`.
  - `confidence`: 0–1 (độ tin cậy OCR của lần đọc dùng để ra kết quả; `0.0` nếu không có).
  - `ms`: thời gian xử lý (mili giây, số nguyên).
  - Không đọc được biển **vẫn trả HTTP 200** với `plate: null, valid: false`; chỉ trả `400`
    khi body không phải ảnh (không giải mã được).
  - Thêm `?debug=true` để nhận thêm trường `raw` (chữ OCR thô) và `detector_used` — dùng khi gỡ lỗi,
    không dùng trong luồng thật. `detector_used` chỉ nhận ba giá trị:
    - `yolo`: YOLO ONNX tìm thấy biển và vùng cắt đó được dùng;
    - `roi_fallback`: YOLO không thấy biển nên request đó dùng ROI cố định;
    - `roi`: dịch vụ chạy `PLATE_DETECTOR=roi` thuần.
    Giá trị phản ánh lần dò cuối cùng trong request (request có thể dò bản gốc rồi bản CLAHE).
    Khi `PLATE_DETECTOR=yolo_onnx` mà **chưa đặt `ROI`**, vùng do `roi_fallback` cắt
    (toàn khung) **không** được coi là biển số: request trả `plate: null, valid: false`
    để tránh đọc chữ trên biển hiệu thành biển giả. Đã đặt `ROI` thì nhánh dự phòng
    cắt đúng vùng camera nên kết quả vẫn được dùng bình thường. `PLATE_DETECTOR=roi`
    không bị ảnh hưởng.
    Chế độ không debug giữ nguyên đầu ra cũ: `plate`, `confidence`, `valid`, `ms`.

### Camera service (cổng 8002, chạy trên máy host), giai đoạn 4
- `GET /capture` trả ảnh JPEG chụp từ USB camera
