# KẾ HOẠCH TRIỂN KHAI & CHECKLIST CHI TIẾT

Tài liệu này là danh sách việc cần làm từ **trạng thái hiện tại** đến **demo hoàn chỉnh**, kèm lệnh
kiểm chứng và kết quả mong đợi cho từng bước. Mọi topic/schema/API vẫn theo
[CONTRACT.md](CONTRACT.md); mục nào cần đổi hợp đồng đều được ghi rõ.

Cập nhật lần cuối: 18/12/2026.

---

## 0. Trạng thái hiện tại (đo từ repo, không phải phỏng đoán)

| Hạng mục | Trạng thái | Bằng chứng / ghi chú |
|---|---|---|
| Docker stack | ✅ đang chạy | `docker compose ps` → mosquitto, postgres, backend, alpr, forecast, portal đều `healthy` |
| Backend lõi (giai đoạn 1) | ✅ | `backend/app/main.py`, `mqtt_client.py`, `models.py` |
| Luồng cổng (giai đoạn 4) | 🟡 code xong, chưa test với camera + thiết bị thật | `backend/app/gate_flow.py`; capture-agent chưa bật khi kiểm tra |
| Web Portal (giai đoạn 5) | ✅ | `portal/site/`, nginx proxy `/api/` + `/ws`; đã kiểm trên trình duyệt 18/12/2026 (WebSocket, ô đỗ, lịch sử, tìm biển số, thống kê, biểu đồ dự báo) |
| ALPR (giai đoạn 3) | 🟡 chạy được với model thật, **chưa có ảnh biển thật của nhóm** | `PLATE_DETECTOR=yolo_onnx`, `models/yolov8n_edge.onnx` (SHA khớp); 15/15 ảnh mẫu đúng, 55 test đạt; p50 ~1 s (chưa đạt 500 ms); `ROI` chưa đặt |
| Firmware `gate_in` | 🟡 build OK, `config.h` đã điền thật | WiFi `Note13 Pro`, `MQTT_HOST 10.33.81.67` |
| Firmware `gate_out` | 🔴 build OK nhưng `config.h` còn placeholder | `YOUR_WIFI_SSID`, `192.168.1.5` |
| Firmware `slots` | 🔴 build OK nhưng `config.h` còn placeholder | như trên |
| capture-agent | 🟡 chạy được, **chưa có camera/ảnh** | `data/images/` rỗng, chưa có ảnh phiên nào |
| Dữ liệu CSDL | 🔴 rỗng | chưa có `sessions`, chưa có ảnh |
| Giai đoạn 6 (dự báo) | 🟡 chạy được với dữ liệu mô phỏng | `forecast/` (cổng 8003, Random Forest), `GET /api/stats`, `GET /api/forecast`, biểu đồ portal; 9 test đạt; MAE 0,284 ô (mô phỏng); đã thử nhánh CSDL với 229 phiên giả (rồi xoá), CSDL thật chưa đủ 200 phiên |
| Giai đoạn 7 (đo đạc) | 🟡 có công cụ, chưa đo trên phần cứng thật | `tools/bench_alpr.py` (15 ảnh mẫu), `tools/measure_latency.py`, `tools/measure_resources.py`; `results/alpr_bench.csv`, `results/alpr_summary.csv`, `results/docker_resources.csv`; `results/hw_measurements.csv` chưa có số |
| IntelliSense VS Code | 🟡 đã cấu hình | `.vscode/c_cpp_properties.json` (chưa commit), `compile_commands.json` đã sinh cho các board firmware |

**Chặn hiện tại:** chưa có adapter nguồn đủ dòng cho servo + 2 board → chưa cấp điện mô hình.
Thiếu camera/ảnh biển → chưa đo được ALPR và chưa tạo được phiên thật.

---

## 1. Vật tư cần có trước khi bắt đầu (kiểm tra & đánh dấu)

- [ ] Adapter 5V **≥ 3A** (khuyến nghị 5V/4A) + jack DC hoặc đầu kẹp
- [ ] Dây nguồn 5V riêng cho 2 servo (không lấy từ chân 5V của ESP32)
- [ ] Tụ hoá **470–1000 µF / 16V** hàn song song ngay tại rail 5V của servo
- [ ] Điện trở **1kΩ + 2kΩ** cho mỗi chân ECHO 5V→3.3V (mỗi HC-SR04 một cặp)
- [ ] Đồng hồ vạn năng (đo V, đo thông mạch)
- [ ] USB camera (hoặc điện thoại chạy IP Webcam) + cáp
- [ ] 2 board ESP32 + 2 cáp USB data (1 board `gates` gộp cổng vào + cổng ra, 1 board `slots`)
- [ ] 2 servo SG90, 2 LCD I2C 16x2 (0x27 và 0x3F), 6 HC-SR04 (4 cho 2 cổng + 2 cho khu đỗ;
      thiếu 2 nếu muốn đủ 4 ô thật)
- [ ] Domino/kẹp mass chung, dây jumper đủ dài
- [ ] Thẻ ghi biển số mẫu (hoặc ảnh biển in ra) để test ALPR

---

## 2. Phần A — Điện & an toàn (làm trước mọi thứ khác)

### A1. Đo adapter khi chưa nối gì
- [ ] Cắm adapter, đo đầu ra bằng đồng hồ: mong đợi **4.90–5.10 V**
- [ ] Ghi số đo: `______ V`
- [ ] Nếu < 4.75 V hoặc > 5.25 V → **dừng**, đổi adapter

### A2. Bố trí rail nguồn
```
Adapter 5V ─┬─► ESP32 #1 VIN/5V   (cổng vào)
            ├─► ESP32 #2 VIN/5V   (cổng ra)
            └─► Rail servo 5V ──► SG90 cổng vào, SG90 cổng ra
                        └── tụ 470–1000µF giữa 5V và GND, đặt gần servo
GND: adapter ─ ESP32 (x2) ─ servo ─ HC-SR04 ─ LCD  ─► TẤT CẢ CHUNG MỘT MASS
```
- [ ] Mass chung đã nối (đo thông mạch GND adapter ↔ GND từng board: ~0 Ω)
- [ ] Tụ đã hàn đúng cực (vạch sọc = âm)
- [ ] **Không** cấp servo bằng chân 5V của ESP32 và **không** cấp servo qua cáp USB

### A3. Cầu phân áp cho ECHO (bắt buộc)
HC-SR04 trả xung 5V; ESP32 chỉ chịu 3.3V.
```
ECHO ──[ 1kΩ ]──┬──► GPIO ESP32
                └──[ 2kΩ ]── GND
Vout = 5 × 2/(1+2) = 3.33 V
```
- [ ] Mỗi cảm biến có cầu phân áp riêng (6 cảm biến hiện có: 4 cho 2 cổng, 2 để dành cho `slots`)
- [ ] Đo lại Vout khi có vật trước cảm biến: mong đợi **≈ 3.2–3.4 V**
- [ ] Chân ECHO của `slots` nên là chân input-only: 34, 35, 32, 33

### A4. Đối chiếu sơ đồ chân với `config.h` (bắt buộc — đây là chỗ dễ sai nhất)

| Board | `config.h` đang khai | README gốc gợi ý | Việc cần làm |
|---|---|---|---|
| `gates` (gộp 2 cổng) | cổng vào: TRIG 25/27, ECHO 26/14, servo **13**, LCD 0x27; cổng ra: TRIG 32/4, ECHO 33/5, servo **18**, LCD 0x3F | — | 1 board phát cả `gate/in/*` + `gate/out/*`; hai LCD phải khác địa chỉ I2C |
| `slots` (chưa có board) | TRIG 25/26/27/14, ECHO 34/35/32/33 | như trên | chờ board ESP32 thứ 3; hiện chạy `tools/sim_esp32.py` |

- [ ] Đã chốt sơ đồ chân thật, ghi vào bảng: TRIG `____` ECHO `____` servo `____` LCD `____`
- [ ] Đã sửa `#define PIN_*` trong `config.h` tương ứng (không sửa `main.cpp`)
- [ ] Nếu đổi chân so với CONTRACT/README gốc: cập nhật phần "Gợi ý sơ đồ chân" trong `README.md`

> Lưu ý: GPIO 14 có xung ngắn khi boot; nếu servo/driver kêu giật lúc cấp điện, đổi servo sang
> chân khác (ví dụ 18) và cập nhật `config.h`.

### A5. Đo khi đã tải
- [ ] Cấp điện, đo rail 5V **khi servo đang quay**: mong đợi ≥ 4.75 V
- [ ] Nếu tụt dưới 4.5 V khi servo chạy → adapter yếu, thêm tụ hoặc đổi adapter
- [ ] ESP32 không reset khi servo quay (theo dõi log serial, không thấy dòng `=== gate_in ===` lặp lại)

---

## 3. Phần B — Cấu hình & nạp firmware

### B1. Lấy IP LAN của máy chạy Docker
```powershell
ipconfig            # tìm IPv4 của card WiFi/Ethernet đang dùng
```
- [ ] IP hiện tại: `____________`
- [ ] Điện thoại và laptop **cùng một WiFi 2.4 GHz**
- [ ] Adapter WiFi của laptop không bật "AP isolation" (nếu bật, ESP32 không vào được)

### B2. Sửa `config.h` cho từng board
`firmware/gate_out/include/config.h` và `firmware/slots/include/config.h` **vẫn là placeholder**:

- [ ] `WIFI_SSID` / `WIFI_PASSWORD` (chỉ 2.4 GHz)
- [ ] `MQTT_HOST` = IP ở B1 (không dùng `mosquitto`)
- [ ] `DEVICE_ID` giữ nguyên `gate_out` / `slots` (theo CONTRACT)
- [ ] Chân GPIO theo bảng A4
- [ ] `gate_in/include/config.h`: kiểm tra lại IP còn đúng không (đổi mạng là phải sửa)

### B3. Build & nạp
```powershell
cd firmware\gate_out
py -3.12 -m platformio run              # build
py -3.12 -m platformio run -t upload    # nạp
py -3.12 -m platformio device monitor   # baud 115200
```
- [ ] `gate_in` nạp OK, log đúng (xem B4)
- [ ] `gate_out` nạp OK
- [ ] `slots` nạp OK
- [ ] Sau khi sửa `config.h`, sinh lại IntelliSense: `py -3.12 -m platformio run -t compiledb`
      (file `compile_commands.json` không commit — đã gitignore)

### B4. Log mong đợi trên serial

`gate_in`:
```
=== gate_in: ESP32 cổng vào ===
[wifi] IP: 192.168.x.y
[ntp] đã đồng bộ
[mqtt] đã kết nối, đang nghe parking/gate/in/cmd
[servo] barrier close
```
`gate_out`: tương tự, dòng cuối `đang nghe parking/gate/out/cmd`, device id `gate_out`.
`slots`: `đang kết nối`, `đã kết nối, publish trạng thái 4 ô`, rồi `[slot] 1 occupied=0 distance=...cm`.

- [ ] Board `gates` và `slots` đều có IP (3 thiết bị: `gate_in`, `gate_out`, `slots`)
- [ ] Cả 3 thiết bị báo online (2 board)
- [ ] `docker compose exec mosquitto mosquitto_sub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/device/#' -v` thấy 3 dòng `online`

---

## 4. Phần C — Test cơ cấu từng board (chưa cần backend)

### C1. Servo / barrier
```bash
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/gate/in/cmd' \
  -m '{"barrier":"open","lcd":["29B-12345","Con trong: 3"]}'
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/gate/in/cmd' \
  -m '{"barrier":"close"}'
```
- [ ] Servo quay đúng chiều, barrier mở hết (không kêu rè rè ở góc giới hạn)
- [ ] Chỉnh `BARRIER_OPEN_DEG` / `BARRIER_CLOSED_DEG` nếu chưa chuẩn, nạp lại
- [ ] `gate_out` test tương tự với `parking/gate/out/cmd`

### C2. LCD
- [ ] Hiện đúng 2 dòng, không bị cắt ký tự (tối đa 16 ký tự/dòng)
- [ ] Nếu màn hình trắng/xanh không chữ: chỉnh biến trở tương phản trên module I2C
- [ ] Nếu không thấy gì: quét địa chỉ I2C (0x27 / 0x3F), sửa `LCD_I2C_ADDR`

### C3. Cảm biến cổng vào
- [ ] Đưa tay/vật cách cảm biến gờ giảm tốc < 40 cm → log `[mqtt]` publish `gate/in/event`
- [ ] Bỏ vật ra > 55 cm rồi đưa lại **trong vòng 2 s** → không gửi trùng (`PUBLISH_COOLDOWN_MS`)
- [ ] Vật sau barrier: thấy → rút ra → có `gate/in/passed`
- [ ] `mosquitto_sub -t 'parking/gate/#' -v` thấy đúng JSON có `ts`

### C4. Cảm biến khu đỗ
- [ ] Đưa vật vào ô 1 (< 20 cm) → `parking/slot/1/state` có `occupied:true`
- [ ] Rút ra (> 30 cm) → `occupied:false`
- [ ] Làm lần lượt ô 2, 3, 4 (đọc round-robin 200 ms/ô)
- [ ] Không có nhiễu chéo: đặt vật ở ô 2 mà ô 3 không nhảy theo

### C5. Last will & mất kết nối
- [ ] Rút nguồn 1 board → sau ~30–60 s broker phát `parking/device/<id>/status offline` (retained)
- [ ] Cắm lại → `online`
- [ ] Tắt WiFi router 10 s rồi bật → board tự vào lại mạng và MQTT (không cần reset)

---

## 5. Phần D — Luồng thật end-to-end

### D1. Chuẩn bị camera & capture-agent
```powershell
cd capture-agent
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:CAMERA_SOURCE = "0"          # hoặc "http://IP-DIEN-THOAI:8080/video"
python app.py
```
- [ ] `http://localhost:8002/health` → `camera_ok: true`, `frame_age_s` < 0.2
- [ ] `http://localhost:8002/capture` thấy ảnh
- [ ] Camera nhìn **thẳng vào vị trí biển số** khi xe dừng ở gờ giảm tốc
- [ ] Mở firewall cổng 8002 (PowerShell **admin**):
      `netsh advfirewall firewall add rule name="SmartParking capture 8002" dir=in action=allow protocol=TCP localport=8002`
- [ ] Từ trong container gọi được:
      `docker compose exec backend python -c "import urllib.request; print(len(urllib.request.urlopen('http://host.docker.internal:8002/capture').read()))"`
      → in ra số byte > 10000

### D2. Đặt ROI cho ALPR (tăng tốc + tăng độ chính xác)
ROI là tỉ lệ 0–1 theo `(x1,y1,x2,y2)`, ví dụ `0.10,0.55,0.90,0.95`.
- [ ] Chụp 1 ảnh thật, đo vùng biển bằng Paint/Photoshop → đổi ra tỉ lệ
- [ ] Thêm vào `.env`: `ROI=0.10,0.55,0.90,0.95` (giá trị thật của bạn)
- [ ] `docker compose up -d alpr` rồi xem log: `ALPR khởi động: ... roi=0.1,0.55,0.9,0.95`
- [ ] Test: `curl -F image=@anh.jpg "http://localhost:8001/recognize?debug=true"` → `plate` đúng

### D3. Test luồng với bản tin giả (không cần xe)
```bash
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" \
  -t 'parking/gate/in/event' -m '{"type":"vehicle_detected","distance_cm":30}'
docker compose logs -f backend
```
Log mong đợi:
```
ALPR cổng in: plate=29B-12345 valid=True conf=0.9x ms=3xx
Tạo phiên vào cho 29B-12345, còn 4 ô trống
```
- [ ] Có dòng `ALPR cổng in: ...`
- [ ] Có dòng `Tạo phiên vào ...`
- [ ] `curl http://localhost:8000/api/sessions` có phiên `status: inside`
- [ ] `ls data/images` có file `.jpg` mới
- [ ] LCD cổng vào hiện biển + "Con trong: N"
- [ ] Barrier mở, sau **5 s** (`GATE_OPEN_SECONDS`) tự đóng

Gửi `passed` để đóng ngay thay vì chờ:
```bash
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" \
  -t 'parking/gate/in/passed' -m '{"type":"vehicle_passed"}'
```
- [ ] Log `Cổng in: xe đã qua, đóng barrier`, servo đóng ngay

### D4. Test luồng cổng ra
```bash
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" \
  -t 'parking/gate/out/event' -m '{"type":"vehicle_detected","distance_cm":30}'
```
- [ ] Log `Đóng phiên <id> của <biển>`, LCD `Tam biet`
- [ ] `GET /api/sessions` → phiên chuyển `exited`, có `exit_time`
- [ ] Nếu biển chưa từng vào: LCD `Khong co phien`, vẫn mở barrier (đúng thiết kế)

### D5. Đẩy xe thật qua mô hình
- [ ] Xe đồ chơi/vật có gắn biển in cỡ thật đi vào gờ giảm tốc
- [ ] Cả chuỗi chạy < 2 s từ lúc cảm biến báo đến khi barrier mở
- [ ] Xe qua barrier → cảm biến sau barrier báo `passed` → barrier đóng
- [ ] Đặt xe vào ô đỗ → portal đổi ô đó sang "Có xe" **không cần F5**
- [ ] Cho xe ra → portal cập nhật lịch sử phiên

### D6. Portal
- [ ] http://localhost:8080, chấm "Đã kết nối" màu xanh
- [ ] `curl http://localhost:8080/api/health` → `mqtt_connected: true`
- [ ] Ô đỗ realtime đổi khi che/rút cảm biến
- [ ] Ô "Tìm biển số…" lọc đúng
- [ ] Tắt/mở backend 5 s → portal tự nối lại WebSocket

### D7. Thu mẫu & đo ALPR (giai đoạn 3 + 7)
```powershell
python tools/collect_samples.py                  # Enter: chụp + nhập biển thật, q: thoát
python tools/bench_alpr.py --dir data/samples --csv ket-qua-alpr.csv
```
- [ ] ≥ 30 ảnh, đủ điều kiện: đủ sáng / ngược sáng / biển bẩn / xe máy 2 dòng / nghiêng
- [ ] `labels.csv` có cột `filename,plate,note` (để trống `plate` nếu ảnh không có biển)
- [ ] `ket-qua-alpr.csv` có tỉ lệ đúng và p50/p95
- [ ] Ghi số liệu vào mục 8 bên dưới

---

## 6. Phần E — Sự cố thường gặp & cách xử lý

| Triệu chứng | Nguyên nhân hay gặp | Cách xử lý |
|---|---|---|
| Serial `[wifi] chưa kết nối được` | dùng WiFi 5 GHz; sai mật khẩu; AP isolation | đổi sang 2.4 GHz, kiểm tra lại `WIFI_SSID` |
| `[mqtt] lỗi rc=-2` | `MQTT_HOST` sai / mosquitto không chạy | `ipconfig` lại, `docker compose ps` |
| `rc=-4` | sai user/pass (broker đang cho anonymous) | để trống user/pass, kiểm tra `mosquitto.conf` |
| ESP32 reset liên tục khi servo quay | nguồn yếu, thiếu tụ, không chung mass | rail servo riêng + tụ 470–1000 µF + mass chung |
| Servo giật/nhảy lung tung | thiếu mass chung; chân PWM trùng chức năng | nối mass, đổi chân servo trong `config.h` |
| HC-SR04 luôn trả -1 | đấu ngược TRIG/ECHO, thiếu cầu phân áp, thiếu 5V | đảo dây kiểm tra, đo Vout ≈ 3.3 V |
| HC-SR04 đọc sai kiểu 2 cm | nhiễu chéo giữa cảm biến | kiểm tra round-robin đang bật; tăng `SAMPLE_MS` |
| LCD không hiện chữ | sai địa chỉ I2C / tương phản / dây SDA-SCL | quét I2C 0x27/0x3F, chỉnh biến trở |
| Backend log `Không lấy được ảnh` | capture-agent tắt / firewall 8002 | chạy agent, mở rule firewall, test D1 |
| `Gọi ALPR lỗi: timed out` | `ROI` quá rộng, ảnh lớn | đặt `ROI`, giảm `CAMERA_WIDTH` |
| `plate: null` liên tục | ROI sai chỗ, thiếu sáng, biển nhỏ | chụp thử `?debug=true` xem `raw`, chỉnh ROI/ánh sáng |
| Phiên không được tạo | `valid=false` hoặc biển không khớp mẫu VN | xem `raw`; đảm bảo biển in đúng chuẩn |
| Barrier mở nhưng không đóng | `passed` không bắn | kiểm tra cảm biến sau barrier; dự phòng 5 s vẫn phải đóng |
| Portal không cập nhật | WebSocket qua nginx | `curl localhost:8080/api/health`; xem log `docker compose logs portal` |

---

## 7. Phần F — Kế hoạch các giai đoạn còn lại

### Giai đoạn 3 — ALPR: đóng (cần ảnh thật)
- [ ] Thu ≥ 30 mẫu (D7)
- [ ] Đạt **tỉ lệ đúng ≥ 85 %** trên biển rõ, p95 **< 500 ms**
- [ ] Ghi bảng số liệu mục 8
- [ ] (Tuỳ chọn) bật `PLATE_DETECTOR=yolo`: cần `ultralytics` + trọng số, thêm `YOLO_WEIGHTS` vào `.env`
- [ ] Cập nhật `alpr/README.md` với ROI thật đã dùng

### Giai đoạn 7 — Đo độ trễ cảm biến → barrier
Cách đo: đặt điện thoại quay màn hình 60 fps hoặc dùng timestamp MQTT.
```bash
docker compose exec mosquitto mosquitto_sub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/gate/in/#' -F '%I %t %p' -v
```
Lấy `ts` của `event` và thời điểm barrier bắt đầu quay (từ video) → hiệu là độ trễ.
- [ ] Đo ≥ 10 lần, ghi min/median/max
- [ ] Xuất CSV: `docs/so-lieu-do-dac.csv` (cột: lần, loại, ms, ghi chú)
- [ ] Đưa bảng vào báo cáo

### Giai đoạn 6 — Dự báo mật độ ✅ (18/12/2026, dùng dữ liệu mô phỏng)
- [x] **Bước 0 (bắt buộc):** thêm `GET /api/stats`, `GET /api/forecast` vào `docs/CONTRACT.md`, báo cả nhóm
- [x] `forecast/` sinh dữ liệu mô phỏng theo giờ (dựa trên `events`/`sessions` thật nếu có)
- [x] Huấn luyện Random Forest, lưu model + metrics (`results/forecast_metrics.csv`: MAE 0,284 ô / RMSE 0,36 ô)
- [x] Backend expose 2 endpoint trên (đúng schema đã chốt)
- [x] Portal hiện biểu đồ dự báo (đã kiểm trên trình duyệt, kể cả khi tắt forecast → "Chưa có dự báo.")
- [x] Test: gọi endpoint trả đúng số giờ tới, không lỗi khi CSDL rỗng (9 test `forecast`, `hours=0/25` → 422, forecast tắt → 503)
- [x] Chạy end-to-end nhánh dữ liệu thật bằng 229 phiên **giả** tạo tạm trong PostgreSQL (18/12/2026): restart forecast → `data_source = "database"`, portal hiện `1h` / `4 lượt vào hôm nay`; đã xoá sạch phiên giả → về `simulated`. Còn thiếu: chạy với ≥ 200 phiên thật của bãi xe

### Giai đoạn 8 — Hoàn thiện 🟡
- [x] `restart: unless-stopped` đã có cho mọi service
- [x] Healthcheck cho backend/ALPR/forecast (postgres đã có)
- [x] Bật xác thực Mosquitto trước khi demo thật
- [x] Cập nhật bảng "Lộ trình" trong `README.md`
- [x] Sửa câu lỗi thời trong `firmware/gate_in/README.md` ("giai đoạn 4 chưa làm" — đã làm rồi)
- [ ] Ảnh chụp mô hình thật vào `docs/images/`, chèn vào README (chưa có ảnh thật)
- [x] Kịch bản demo 3 phút: vào → ô đỗ → ra → portal (`docs/DEMO_SCRIPT.md`); chưa diễn tập với thiết bị thật
- [ ] Commit `.vscode/c_cpp_properties.json` + `.gitignore` (hoặc bỏ hẳn `.vscode/` khỏi repo — cần quyết định)

---

## 8. Bảng ghi số liệu (điền trong lúc test)

**Điện áp**

| Điểm đo | Không tải | Có servo quay | Đạt? |
|---|---|---|---|
| Rail 5V adapter | | | ≥ 4.75 V |
| Vout ECHO (cầu phân áp) | | | 3.2–3.4 V |

**ALPR** (từ `bench_alpr.py`)

| Chỉ số | Giá trị | Mục tiêu |
|---|---|---|
| Số ảnh | | ≥ 30 |
| Tỉ lệ đúng | | ≥ 85 % |
| p50 (ms) | | — |
| p95 (ms) | | < 500 |

**Độ trễ end-to-end**

| Lần | event → barrier mở (ms) | Ghi chú |
|---|---|---|
| 1 | | |
| 2 | | |
| 3 | | |

---

## 9. Checklist tổng (in ra và tick)

**Điện**
- [ ] A1 đo adapter
- [ ] A2 rail servo riêng + tụ + mass chung
- [ ] A3 cầu phân áp đủ 8 ECHO
- [ ] A4 chốt sơ đồ chân & sửa `config.h`
- [ ] A5 đo khi tải, không reset

**Firmware**
- [ ] B1 lấy IP LAN
- [ ] B2 điền `config.h` cho `gate_out`, `slots` (và kiểm `gate_in`)
- [ ] B3 nạp 2 board (`gates`, `slots`)
- [ ] B4 log serial đúng
- [ ] C1 servo, C2 LCD, C3 cảm biến cổng, C4 cảm biến ô đỗ, C5 last will

**Hệ thống**
- [ ] D1 capture-agent + firewall
- [ ] D2 ROI
- [ ] D3 luồng vào (giả lập)
- [ ] D4 luồng ra (giả lập)
- [ ] D5 xe thật
- [ ] D6 portal
- [ ] D7 thu mẫu + bench

**Báo cáo**
- [ ] Mục 8 đã điền đủ
- [ ] Ảnh/log lưu vào `docs/images/`
- [ ] README + CONTRACT cập nhật
- [ ] Commit & push, mở PR

---

## 10. Thứ tự thực hiện đề xuất (1 buổi là làm được A + B)

| Buổi | Việc | Kết quả kiểm chứng |
|---|---|---|
| 1 | A1–A5 (điện, chân, đo) | Đo được 5V ổn định khi servo quay, không reset |
| 2 | B1–B4 (cấu hình, nạp 2 board) | 3 dòng `online` trên `parking/device/#` |
| 3 | C1–C5 (cơ cấu) | Servo/LCD/cảm biến đúng, last will đúng |
| 4 | D1–D4 (camera, ROI, luồng giả lập) | Có phiên `inside` rồi `exited`, có ảnh trong `data/images` |
| 5 | D5–D6 (xe thật + portal) | Demo trọn luồng, portal realtime |
| 6 | D7 (thu mẫu + bench) | `ket-qua-alpr.csv` có p95 < 500 ms |
| 7 | Giai đoạn 6 (dự báo) | `/api/forecast` trả số, portal có biểu đồ |
| 8 | Giai đoạn 7–8 (đo đạc, hoàn thiện, demo) | CSV số liệu + kịch bản demo chạy trơn |
