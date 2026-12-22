# portal - Web Portal (giai đoạn 5)

Trang tĩnh (HTML/CSS/JS, không cần build) hiển thị trạng thái bãi xe theo thời gian thực.
Đọc REST `/api/slots`, `/api/sessions` và nhận cập nhật qua WebSocket `/ws` của backend.
Toàn bộ gọi qua nginx proxy cùng origin nên không cần cấu hình CORS.

## Tính năng

- Lưới ô đỗ realtime (cập nhật khi backend đẩy `slot_update`).
- Thống kê: số ô trống, số xe đang gửi, số phiên đang hiển thị.
- Bảng lịch sử phiên (50 phiên gần nhất).
- Tìm biển số ngay trên trình duyệt (lọc phía client, không thêm endpoint).
- Tự kết nối lại khi mất WebSocket.
- Hai nút **Mở barrier** / **Đóng barrier** cho cổng vào: gọi `POST /api/gate/in/barrier`,
  hiển thị trạng thái: đang gửi → đã gửi, chờ barrier phản hồi → barrier báo đã mở/đã đóng
  (ack qua WebSocket) → hoặc báo lỗi nếu backend/MQTT lỗi, quá 8 giây không có ack.

## Chạy

Cùng Docker Compose từ thư mục gốc:

```bash
docker compose up -d --build
```

Mở **http://localhost:8080**.

Yêu cầu backend + broker + db đã chạy (`docker compose ps`). Nginx proxy `/api/` và `/ws`
sang service `backend:8000`.

Chạy riêng không Docker (chỉ cần backend ở cổng 8000): mở `portal/site/index.html` sẽ
trỏ `/api` và `/ws` về chính origin của file — không dùng được; khi phát triển nên chạy
qua nginx. Nếu thật sự cần chạy tĩnh, sửa `API_BASE`/`WS_URL` trong `portal/site/app.js`.

## Test

1. Mở http://localhost:8080 — chấm kết nối chuyển xanh "Đã kết nối".
2. Đẩy trạng thái ô đỗ bằng simulator (thư mục gốc):

   ```bash
   py tools/sim_esp32.py --host localhost --interval 2
   ```

   Trên portal, thẻ ô 1..4 đổi "Có xe"/"Trống" mà không cần tải lại trang.

3. Tạo phiên để thấy lịch sử (nếu camera-service đang chạy):

   ```bash
   docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" \
     -t 'parking/gate/in/event' -m '{"type":"vehicle_detected","distance_cm":30}'
   ```

   Bảng phiên tự cập nhật; gõ vào ô "Tìm biển số…" để lọc.

4. Kiểm tra proxy:

   ```bash
   curl http://localhost:8080/api/health
   curl http://localhost:8080/api/slots
   ```

5. Nút điều khiển barrier (cổng vào):
   - Mở http://localhost:8080, bấm **Mở barrier**. Dòng trạng thái đổi "Đang gửi lệnh mở…"
     → "Đã gửi lệnh mở — chờ barrier phản hồi…".
   - Không có ESP32: chạy `mosquitto_sub -t 'parking/gate/#' -v` để thấy lệnh `parking/gate/in/cmd`
     với `{"barrier":"open"}`; sau 8 giây portal báo "Không nhận được phản hồi từ barrier…".
   - Có ESP32 thật: barrier quay mở, board gửi `parking/gate/in/ack` (`barrier_opened`), portal
     báo "Barrier báo đã mở lúc …". Bấm **Đóng barrier** tương tự với `barrier_closed`.
   - Không có thiết bị thật để giả lập ack:
     `mosquitto_pub -t 'parking/gate/in/ack' -m '{"type":"barrier_opened"}'`.
   - **Chưa kiểm tra** với servo/ESP32 thật trong lần sửa này.

## Ghi chú

- Tìm biển số lọc phía client trên dữ liệu `/api/sessions` (không cần API riêng).
- Điều khiển barrier chỉ có nút cho cổng vào; API backend vẫn nhận `in`/`out`. Backend không
  lưu lịch sử lệnh thủ công; trạng thái trên portal chỉ là phản hồi MQTT/WebSocket gần nhất.
- `GET /api/stats` (giai đoạn 6): thẻ "Giờ cao điểm hôm nay" lấy từ API này.
- `GET /api/forecast?hours=6` (giai đoạn 6): khối "Dự báo mức chiếm dụng" vẽ 6 cột bằng HTML/CSS (không thêm thư viện);
  ghi rõ nguồn "Dữ liệu mô phỏng" hay "Dữ liệu thật (CSDL)"; tải lại khi mở WebSocket và khi có sự kiện cổng (gộp 3 s).
  Nếu API lỗi, khối báo "Chưa có dự báo." và không làm lỗi các phần khác.
- Portal là static; muốn thêm trang chỉ cần thêm file trong `portal/site/`.
