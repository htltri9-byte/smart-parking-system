# HƯỚNG DẪN LẮP ĐẶT, CÀI ĐẶT & KẾT NỐI THIẾT BỊ

Tài liệu dành cho người **lắp mô hình lần đầu**. Mọi chân GPIO, ngưỡng, góc servo và topic
dưới đây lấy trực tiếp từ code hiện tại (`firmware/*/include/config.h`, `firmware/*/src/main.cpp`,
`docs/CONTRACT.md`) — **không phải sơ đồ gợi ý**.

Đọc kèm: [CONTRACT.md](CONTRACT.md) (hợp đồng topic/API) và
[KE_HOACH_TRIEN_KHAI.md](KE_HOACH_TRIEN_KHAI.md) (checklist + bảng ghi số liệu).

Thứ tự làm **bắt buộc**: mục 3 (điện) → mục 4 (đấu dây) → mục 6 (phần mềm) → mục 7 (nạp firmware)
→ mục 8 (kiểm tra) → mục 9–10. Làm sai thứ tự rất dễ cháy board hoặc cháy cảm biến.

---

## 1. Vật tư (kiểm tra đủ rồi mới bắt đầu)

| # | Món | Số lượng | Ghi chú |
|---|---|---|---|
| 1 | ESP32 DevKit 30 chân | **2** | 1 board `gates` điều khiển **cả** cổng vào + cổng ra, 1 board `slots` cho khu đỗ |
| 2 | HC-SR04 | **6 có / cần 8** | 2 cổng vào + 2 cổng ra + 4 ô đỗ; hiện có 6 → 2 ô đỗ phải giả lập |
| 3 | Servo SG90 | 2 | 1 cho mỗi barrier |
| 4 | LCD I2C 16x2 (PCF8574, địa chỉ 0x27) | 2 | cổng vào + cổng ra |
| 5 | Adapter 5V **≥ 3A** (nên 5V/5A) + jack DC | 1 | cấp cho 2 board + 2 servo |
| 6 | Tụ hoá **470–1000 µF / 16V** | 1 | hàn ngay rail 5V của servo |
| 7 | Điện trở **1 kΩ** | 8 | cầu phân áp ECHO |
| 8 | Điện trở **2 kΩ** | 8 | cầu phân áp ECHO |
| 9 | Domino / rail 5V + GND | 2 thanh | mass chung + rail servo |
| 10 | Dây jumper đực-cái, cái-cái | 60+ | đủ dài tới vị trí cảm biến |
| 11 | USB camera (hoặc điện thoại IP Webcam) | 1 | chụp biển số |
| 12 | 2 cáp USB **data** | 2 | cáp sạc-only không nạp được firmware |
| 13 | Tua vít, kìm cắt, kìm mũi nhọn, mỏ hàn + thiếc | — | hàn tụ và 8 cầu phân áp |
| 14 | Đồng hồ vạn năng | 1 | đo V và thông mạch — **không bỏ qua** |
| 15 | Xe đồ chơi / vật có biển số in | 1 | biển in cỡ thật, rõ nét |

---

## 2. Bố trí mô hình (nhìn từ trên xuống)

```
   ┌──────────────────────────────────────────────────────┐
   │  [Ô 1]   [Ô 2]                CỔNG RA                 │
   │  [Ô 3]   [Ô 4]        gờ giảm tốc ▸ barrier ▸ cảm biến│
   │                        (HC-SR04)   (SG90)   (HC-SR04) │
   │                                                       │
   │  ─────────────── lối đi ───────────────               │
   │                                                       │
   │  CỔNG VÀO                                             │
   │  gờ giảm tốc ▸ barrier ▸ cảm biến                     │
   │  (HC-SR04) + CAMERA   (SG90)  (HC-SR04)               │
   └──────────────────────────────────────────────────────┘
```

Nguyên tắc đặt cảm biến (quan trọng hơn việc đấu dây):

- **Cảm biến "gờ giảm tốc"** (bump) đặt **trước** barrier ~20–30 cm, hướng vuông góc với
  chiều xe chạy. Xe dừng ở đây thì **biển số phải nằm trong khung hình camera**.
- **Cảm biến "sau barrier"** (passed) đặt **sau** barrier ~20–30 cm. Đây là cảm biến báo
  "xe đã qua" → backend đóng barrier.
- Khoảng cách chuẩn để kích hoạt: **≤ 40 cm** (bật) và **≥ 55 cm** (tắt) — đúng như
  `DETECT_ON_CM` / `DETECT_OFF_CM` trong `config.h`.
- Cảm biến ô đỗ: gắn **trên cao, chúc xuống** ô đỗ. Ngưỡng trong code: **≤ 20 cm = có xe**,
  **≥ 30 cm = trống** (`OCCUPIED_CM` / `FREE_CM`).
- Camera đặt cao ngang biển số, cách vị trí xe dừng **50–80 cm**, tránh ngược sáng cửa sổ.

---

## 3. Điện — làm đúng trước khi cắm bất cứ thứ gì

### 3.1 Đo adapter khi chưa nối gì

- Cắm adapter, đo đầu ra: mong đợi **4.90–5.10 V**.
- **< 4.75 V hoặc > 5.25 V → dừng, đổi adapter.**
- Ghi số đo vào bảng mục 8 của file kế hoạch.

### 3.2 Rail nguồn

```
Adapter 5V ─┬─► ESP32 cổng vào  (chân VIN/5V)
            ├─► ESP32 cổng ra   (chân VIN/5V)
            ├─► ESP32 khu đỗ    (chân VIN/5V)
            └─► Rail servo 5V ──┬─► SG90 cổng vào
                                ├─► SG90 cổng ra
                                └─► tụ 470–1000 µF (giữa 5V và GND, đặt SÁT servo)

GND: adapter ─ 2 ESP32 ─ 2 servo ─ 6 HC-SR04 ─ 2 LCD  ►  TẤT CẢ CHUNG MỘT MASS
```

Ba điều tuyệt đối không làm:

1. **Không** lấy 5V cho servo từ chân `5V`/`VIN` của ESP32 (sụt áp → board reset liên tục).
2. **Không** cấp servo qua cáp USB (USB chỉ ~500 mA, servo kéo 700 mA khi khởi động).
3. **Không** để mass rời rạc — thiếu mass chung thì servo giật và MQTT rớt ngẫu nhiên.

Tụ hoá: **vạch sọc trắng = cực âm** → hàn về GND. Hàn ngược là nổ tụ.

### 3.3 Cầu phân áp cho mọi chân ECHO (bắt buộc, mỗi cảm biến 1 bộ)

HC-SR04 trả xung **5 V**, ESP32 chỉ chịu **3.3 V**. Không có cầu phân áp là hỏng chân GPIO.

```
HC-SR04 ECHO ──[ 1 kΩ ]──┬──► GPIO của ESP32
                          └──[ 2 kΩ ]── GND

Vout = 5 × 2 / (1 + 2) = 3.33 V   ✔ nằm trong giới hạn 3.3 V
```

- Mỗi cảm biến **một cầu riêng** → 8 cầu = 8×1 kΩ + 8×2 kΩ.
- Đo lại khi có vật trước cảm biến: **≈ 3.2–3.4 V**. Nếu thấy ~5 V thì đang đấu tắt → sửa ngay.
- Chân TRIG **không cần** cầu phân áp (ESP32 xuất 3.3 V, HC-SR04 nhận mức cao từ 2.0 V).

### 3.4 Kiểm tra trước khi cấp điện lần đầu

- [ ] Đo thông mạch GND adapter ↔ GND từng board: **~0 Ω**
- [ ] Không có chập 5V–GND (đo 5V với GND phải ra vài trăm Ω trở lên, không phải 0 Ω)
- [ ] Tụ đúng cực
- [ ] 4 cầu phân áp cho 2 cổng đã hàn xong, đo Vout ≈ 3.3 V (2 cầu còn lại để dành cho 2 ô đỗ)

---

## 4. Đấu dây từng board — bảng chân THẬT trong `config.h`

### 4.1 Board `gates` — 1 ESP32 cho **cả hai** cổng

Firmware: `firmware/gates/`. Một board phát bản tin cho **cả** `parking/gate/in/*` và
`parking/gate/out/*` (topic, payload y như CONTRACT, không đổi gì). Vì dùng chung một chip nên
**chân của hai cổng phải khác nhau** và hai LCD phải khác địa chỉ I2C.

**Cổng vào** — gửi `gate/in/*`, trạng thái `parking/device/gate_in/status`:

| Thiết bị | Chân thiết bị | Nối tới ESP32 | Ghi chú |
|---|---|---|---|
| HC-SR04 "gờ giảm tốc" | VCC | **5V rail** | không lấy 3.3V |
| | GND | GND chung | |
| | TRIG | **GPIO 25** | `IN_PIN_TRIG_BUMP` |
| | ECHO | **GPIO 26** | qua cầu 1k/2k, `IN_PIN_ECHO_BUMP` |
| HC-SR04 "sau barrier" | VCC / GND | 5V / GND chung | |
| | TRIG | **GPIO 27** | `IN_PIN_TRIG_PASSED` |
| | ECHO | **GPIO 14** | qua cầu 1k/2k, `IN_PIN_ECHO_PASSED` |
| Servo SG90 | dây nâu/đen | GND chung | |
| | dây đỏ | **5V rail servo** | qua tụ riêng |
| | dây cam | **GPIO 13** | `IN_PIN_SERVO` |
| LCD I2C 16x2 | VCC | **5V** | module I2C chịu 5V |
| | GND | GND chung | |
| | SDA | **GPIO 21** | `PIN_I2C_SDA` |
| | SCL | **GPIO 22** | `PIN_I2C_SCL` |
| | địa chỉ | **0x27** | `IN_LCD_I2C_ADDR` |

**Cổng ra** — gửi `gate/out/*`, trạng thái `parking/device/gate_out/status`:

| Thiết bị | Chân thiết bị | Nối tới ESP32 | Ghi chú |
|---|---|---|---|
| HC-SR04 "gờ giảm tốc" | VCC / GND | 5V / GND chung | |
| | TRIG | **GPIO 32** | `OUT_PIN_TRIG_BUMP` |
| | ECHO | **GPIO 33** | qua cầu 1k/2k, `OUT_PIN_ECHO_BUMP` |
| HC-SR04 "sau barrier" | VCC / GND | 5V / GND chung | |
| | TRIG | **GPIO 4** | `OUT_PIN_TRIG_PASSED` |
| | ECHO | **GPIO 5** | qua cầu 1k/2k, `OUT_PIN_ECHO_PASSED` |
| Servo SG90 | dây nâu/đen | GND chung | |
| | dây đỏ | **5V rail servo** | qua tụ riêng |
| | dây cam | **GPIO 18** | `OUT_PIN_SERVO` |
| LCD I2C 16x2 (tuỳ chọn) | SDA / SCL | chung **GPIO 21 / 22** | cùng bus với LCD cổng vào |
| | địa chỉ | **0x3F** | `OUT_LCD_I2C_ADDR`, `OUT_LCD_ENABLED` |

> **Hai LCD trên cùng bus I2C phải khác địa chỉ.** Nếu cả hai module đều là `0x27` thì để
> `OUT_LCD_ENABLED 0` trong `config.h` (LCD cổng ra tắt, log vẫn in ra Serial), hoặc đổi jumper
> A0/A1/A2 trên module nếu module cho phép. Lúc khởi động log in `[i2c] tìm thấy: 0x27 ...` để
> biết địa chỉ thật của từng module.
>
> **Nguồn servo:** 2 servo dùng chung rail 5V. Adapter 5V/2A thì tránh để hai barrier mở/đóng
> cùng lúc; adapter 5V/3A trở lên thì thoải mái.
>
> **Last will:** chỉ có 1 kết nối MQTT nên `offline` tự động chỉ gắn được cho
> `device/gate_in/status`; `device/gate_out/status` sẽ còn `online` cũ trên broker cho tới lần
> khởi động sau.

### 4.2 ESP32 khu đỗ (`slots`)

| Ô | TRIG | ECHO | Ghi chú |
|---|---|---|---|
| 1 | **GPIO 25** | **GPIO 34** | 34 là chân input-only |
| 2 | **GPIO 26** | **GPIO 35** | 35 là chân input-only |
| 3 | **GPIO 27** | **GPIO 32** | |
| 4 | **GPIO 14** | **GPIO 33** | |

- 4 chân ECHO đều **phải qua cầu phân áp** 1k/2k.
- Board `slots` **không có servo, không có LCD** (chỉ 4 HC-SR04).
- Cảm biến đọc **lần lượt (round-robin) 200 ms/ô** trong code → không cần xử lý nhiễu chéo
  bằng tay, nhưng vẫn nên đặt 4 cảm biến cách nhau ≥ 15 cm để tránh sóng dội.

### 4.3 Chân cần tránh (nếu bạn phải đổi chân)

| Chân | Vấn đề |
|---|---|
| GPIO 6–11 | nối flash SPI — dùng là board chết ngay |
| GPIO 0, 2, 12, 15 | ảnh hưởng chế độ boot / có xung lúc khởi động |
| GPIO 34–39 | **chỉ input**, không xuất được, không có pull-up nội |
| GPIO 14 | có xung ngắn lúc boot — dùng làm ECHO thì vô hại, nhưng **không nên** làm chân servo |

---

## 5. Lắp cơ khí

1. **Barrier:** gắn cánh barrier vào **horn chữ thập** của SG90, siết vít nhỏ đi kèm servo.
   Chỉnh sao cho `BARRIER_OPEN_DEG = 0` là cánh **nằm ngang (mở)**, `BARRIER_CLOSED_DEG = 90`
   là cánh **dựng đứng (chắn)**. Nếu ngược chiều, sửa 2 số này trong `config.h` (đừng tháo servo).
2. **Không** để cánh barrier tì vào đế khi đóng — servo sẽ rè rè và nóng.
3. **LCD:** bắt 4 vít, dán/xỏ qua mặt trước hộp. Đặt **biến trở tương phản** (vít xanh trên
   module I2C) ở giữa để dễ chỉnh sau.
4. **Camera:** cố định bằng keo nóng/giá đỡ, **không** để tự do — rung là mất nét biển số.
5. **Hộp điều khiển:** để 2 board + domino ở giữa mô hình; khoan lỗ cho cáp USB (vì cáp USB
   vừa cấp nguồn vừa để nạp/log).

---

## 6. Cài phần mềm trên laptop (Windows)

### 6.1 Docker + backend + ALPR + portal

Docker Desktop **phải đang chạy** (biểu tượng cá voi xanh, dòng "Engine running"). Nếu chưa:

```powershell
# mở Docker Desktop bằng Start menu, chờ tới khi "Engine running"
```

Sau đó, tại thư mục gốc repo:

```bash
cp .env.example .env      # chỉ làm nếu chưa có .env
# Mở .env, đặt POSTGRES_PASSWORD, và DATABASE_URL phải dùng ĐÚNG mật khẩu đó
docker compose up -d --build
docker compose ps
```

Kỳ vọng `docker compose ps`: **mosquitto, postgres, backend, alpr, portal** đều `healthy`
(postgres `healthy` sau ~10 s, alpr `healthy` sau ~60 s vì phải nạp model OCR).

Kiểm tra:

```bash
curl http://localhost:8000/api/health      # {"status":"ok","mqtt_connected":true,"db_connected":true}
curl http://localhost:8001/health          # {"status":"ok","ready":true}
curl http://localhost:8080/api/health      # qua nginx
```

Portal: <http://localhost:8080> · Swagger: <http://localhost:8000/docs>

### 6.2 PlatformIO (nạp firmware)

```bash
py -3.12 -m pip install --upgrade platformio
py -3.12 -m platformio --version      # đã có 6.2.0 trên máy này
```

Driver USB: nếu cắm board mà không thấy cổng COM, cài **CP210x** (Silicon Labs) hoặc **CH340**
tuỳ chip trên board. Kiểm tra cổng:

```bash
py -3.12 -m platformio device list
```

### 6.3 camera-service (chạy ngoài Docker, trên máy host)

```powershell
cd camera-service
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Kiểm tra: <http://localhost:8002/health> phải có `"camera_ok": true`.
Nếu PowerShell chặn script: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Chưa có camera? Dùng file video:

```powershell
$env:CAMERA_SOURCE = "D:\video\baixe.mp4"; python app.py
```

### 6.4 Công cụ đo & kiểm tra

```bash
py -3.12 -m pip install -r tools/requirements.txt
```

---

## 7. Cấu hình firmware rồi nạp

### 7.1 Lấy IP LAN của laptop

```powershell
ipconfig        # dòng "IPv4 Address" của card WiFi đang dùng, ví dụ 10.33.81.67
```

Ba điều kiện bắt buộc:

- Điện thoại/laptop/ESP32 **cùng một WiFi 2.4 GHz** (ESP32 không vào được WiFi 5 GHz).
- Router **không bật AP isolation / client isolation** (bật thì ESP32 không gọi được laptop).
- `MQTT_HOST` là **IP LAN**, không phải `mosquitto` (tên đó chỉ tồn tại trong mạng Docker).

> IP đổi mỗi lần đổi mạng → **phải sửa lại `config.h` và nạp lại**. Hoặc đặt DHCP reservation
> cho laptop trong router để IP cố định.

### 7.2 Sửa `config.h` cho từng board

File: `firmware/<board>/include/config.h`

| Board | Trạng thái hiện tại | Việc phải làm |
|---|---|---|
| `gate_in` | đã điền thật (`Note13 Pro`, `10.33.81.67`) | kiểm tra IP còn đúng mạng hôm nay không |
| `gate_out` | **placeholder** `YOUR_WIFI_SSID`, `192.168.1.5` | điền WiFi + IP thật |
| `slots` | **placeholder** như trên | điền WiFi + IP thật |

Chỉ sửa 3 nhóm: `WIFI_SSID`/`WIFI_PASSWORD`, `MQTT_HOST`, và `PIN_*` nếu bạn đấu chân khác.
**Giữ nguyên** `DEVICE_ID` (`gate_in` / `gate_out` / `slots`) — backend dựa vào đó để biết
thiết bị nào online.

### 7.3 Nạp

Cắm **một board** vào laptop, rồi:

```bash
cd firmware/gate_in
py -3.12 -m platformio run -t upload          # build + nạp
py -3.12 -m platformio device monitor          # log 115200, Ctrl+C để thoát
```

Nếu có nhiều cổng COM, chỉ định rõ: `-t upload --upload-port COM5`.

Lặp lại cho `gate_out` và `slots`. **Rút board trước khi cắm board khác** để không nạp nhầm.

Sau khi sửa `config.h`, sinh lại IntelliSense (không bắt buộc để nạp):

```bash
py -3.12 -m platformio run -t compiledb
```

### 7.4 Log mong đợi

`gate_in`:

```
=== gate_in: ESP32 cổng vào ===
[wifi] IP: 10.90.32.xx
[ntp] đã đồng bộ
[mqtt] đã kết nối, đang nghe parking/gate/in/cmd
[servo] barrier close (90 deg, ~300 ms)
[servo] barrier close xong
```

`slots`: `[slot] 1 occupied=0 distance=123.4cm` … cho cả 4 ô.

**Nếu log không có `[mqtt] đã kết nối`** → lỗi mạng, xem mục 11.

### 7.5 Tài khoản MQTT và file passwd (broker đã bật xác thực)

`mosquitto/config/mosquitto.conf` đặt `allow_anonymous false`, `password_file` và `acl_file`.
Mỗi thành phần có một tài khoản riêng: `backend`, `gates`, `slots`, `tools`, `health` (quyền xem `mosquitto/config/acl`).
File `mosquitto/config/passwd` **không commit** (đã có trong `.gitignore`) — mỗi máy tự tạo một lần, ở thư mục gốc repo:

```bash
# lệnh hỏi mật khẩu; -c chỉ dùng cho tài khoản đầu tiên (có -c sẽ ghi đè file)
docker run --rm -it -v "$PWD/mosquitto/config:/mosquitto/config" eclipse-mosquitto:2.0 \
  mosquitto_passwd -c /mosquitto/config/passwd backend
# lặp lại cho gates, slots, tools, health nhưng BỎ -c
docker run --rm -it -v "$PWD/mosquitto/config:/mosquitto/config" eclipse-mosquitto:2.0 \
  mosquitto_passwd /mosquitto/config/passwd gates
```

File `passwd` phải đọc được bằng user uid 1883 (Mosquitto chạy dưới user đó):

- Linux: `sudo chown 1883:1883 mosquitto/config/passwd && chmod 600 mosquitto/config/passwd`.
- Windows (Docker Desktop): file tạo bằng root sẽ là `0600 root:root` và Mosquitto báo `Unable to open pwfile`.
  Tạo lại bằng lệnh trên nhưng thêm `-u 1883:1883` sau `docker run --rm -it` (file sẽ thuộc 1883 và Mosquitto đọc được).

Sau đó điền mật khẩu đã chọn:

- `.env`: `MQTT_USERNAME=backend`, `MQTT_PASSWORD=...` (backend) và `MQTT_HEALTH_PASSWORD=...` (healthcheck).
- `config.h` của board: `MQTT_USER` / `MQTT_PASS` (`gates` cho board gates, `slots` cho board khu đỗ).
- Script trong `tools/`: đặt `MQTT_USERNAME=tools` và `MQTT_PASSWORD=...` trong shell trước khi chạy.

> Giới hạn: mật khẩu MQTT vẫn đi dạng rõ trên cổng 1883 (chưa có TLS) và API cổng 8000 chưa có đăng nhập.

---

## 8. Kiểm tra kết nối (chưa cần backend đúng)

Mở một terminal, theo dõi toàn bộ topic (`MQTT_PASSWORD` là mật khẩu tài khoản `tools`):

```bash
docker compose exec mosquitto mosquitto_sub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/#' -v
```

Cắm điện 2 board (3 thiết bị), kỳ vọng thấy **3 dòng** retained:

```
parking/device/gate_in/status  online
parking/device/gate_out/status online
parking/device/slots/status    online
```

Thử từng cơ cấu (chưa cần xe):

```bash
# mở barrier cổng vào + hiện LCD
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/gate/in/cmd' \
  -m '{"barrier":"open","lcd":["29B-12345","Con trong: 3"]}'

# đóng barrier
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/gate/in/cmd' \
  -m '{"barrier":"close"}'
```

Board phải in `[servo] barrier open (0 deg, ~300 ms)` rồi `[ack] barrier_opened` **sau khi**
servo quay xong (ack mới thêm ở bản này — dùng để đo độ trễ cơ khí).

Kiểm tra cảm biến: đưa tay cách cảm biến gờ giảm tốc < 40 cm → thấy
`parking/gate/in/event {"type":"vehicle_detected","distance_cm":...}`. Bỏ tay ra, đưa lại trong
2 giây → **không** gửi trùng (`PUBLISH_COOLDOWN_MS = 2000`).

Kiểm tra last will: rút nguồn 1 board → sau ~30–60 s thấy `.../status offline` (retained).
Cắm lại → `online`.

---

## 9. Camera + ALPR

```bash
# kiểm tra camera-service
curl http://localhost:8002/health

# kiểm tra container gọi được camera-service (bắt buộc trước khi test luồng thật)
docker compose exec backend python -c "import urllib.request; print(len(urllib.request.urlopen('http://host.docker.internal:8002/capture').read()))"
```

Số byte in ra phải **> 10000**. Nếu timeout → mở firewall (PowerShell **admin**):

```powershell
netsh advfirewall firewall add rule name="SmartParking capture 8002" dir=in action=allow protocol=TCP localport=8002
```

Chỉnh ROI (vùng biển số) để ALPR nhanh và đúng hơn: chụp 1 ảnh thật, đo vùng biển theo tỉ lệ
0–1, ví dụ `ROI=0.10,0.55,0.90,0.95`, thêm vào `.env` rồi `docker compose up -d alpr`.

Thử trực tiếp:

```bash
curl -F image=@anh-bien.jpg "http://localhost:8001/recognize?debug=true"
```

Kỳ vọng `{"plate":"29B-12345","confidence":0.9x,"valid":true,"ms":3xx,"raw":"..."}`.
Nếu `plate: null` → xem `raw`, chỉnh ROI/ánh sáng/khoảng cách.

---

## 10. Chạy thử end-to-end

1. Đủ 5 container `healthy` + camera-service `camera_ok: true`.
2. `python tools/preflight.py` → phải **PASS 5/5** (containers, camera-service, 3 thiết bị online,
   DB, một chu trình cổng thật qua MQTT). Đây là bước kiểm tra tổng trước khi demo.
3. Đưa vật vào cảm biến gờ giảm tốc cổng vào → theo dõi `docker compose logs -f backend`:

```
ALPR cổng in: plate=29B-12345 valid=True conf=0.9x ms=3xx
Tạo phiên vào cho 29B-12345, còn 4 ô trống
```

4. Barrier mở → LCD hiện biển + số ô trống → portal <http://localhost:8080> có phiên mới.
5. Đưa vật qua barrier → `passed` → barrier đóng ngay (nếu không, tự đóng sau 5 s —
   `GATE_OPEN_SECONDS`).
6. Đặt vật vào ô đỗ → portal đổi "Có xe" **không cần F5**.
7. Làm lượt cổng ra → phiên chuyển `exited`, LCD hiện "Tam biet".
8. Đo số liệu: `python tools/export_latency.py` (bảng p50/p95 từng chặng) — cần vài lượt
   có ack servo mới có cột `barrier_ms`.

Giả lập khi chưa có phần cứng:

```bash
py -3.12 -m platformio device list      # (nếu cần)
py -3.12 tools/sim_esp32.py --host localhost --interval 2
py -3.12 tools/sim_gate_cycles.py --turns 5 --gap 8
```

---

## 11. Sự cố thường gặp

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `docker compose` báo không kết nối Docker API | Docker Desktop chưa chạy | mở Docker Desktop, chờ "Engine running" |
| Board không thấy cổng COM | thiếu driver, cáp sạc-only | cài CP210x/CH340, đổi cáp data |
| `[wifi] chưa kết nối được` | WiFi 5 GHz, sai mật khẩu, AP isolation | đổi 2.4 GHz, kiểm tra `WIFI_SSID` |
| `[mqtt] lỗi rc=-2` | `MQTT_HOST` sai / mosquitto chưa chạy | `ipconfig` lại, `docker compose ps` |
| `[mqtt] lỗi rc=-4` | sai user/pass | broker đang cho anonymous → để trống user/pass |
| ESP32 reset liên tục khi servo quay | nguồn yếu, thiếu tụ, thiếu mass chung | rail servo riêng + tụ + mass chung |
| Servo giật lung tung | thiếu mass chung | nối mass, kiểm tra lại GND |
| HC-SR04 luôn trả −1 | ngược TRIG/ECHO, thiếu cầu phân áp, thiếu 5V | đảo dây, đo Vout ≈ 3.3 V |
| HC-SR04 đọc 2 cm vô lý | nhiễu chéo giữa 2 cảm biến | tăng khoảng cách, tăng `SAMPLE_MS` |
| LCD trắng/xanh không chữ | tương phản sai / sai địa chỉ I2C | chỉnh biến trở, thử `0x3F` |
| LCD hiện ký tự lạ | sai dây SDA/SCL | SDA 21, SCL 22 |
| Barrier quay ngược | góc mở/đóng ngược | đổi `BARRIER_OPEN_DEG`/`BARRIER_CLOSED_DEG` |
| Backend log `Không lấy được ảnh` | camera-service tắt / firewall 8002 | chạy camera-service, mở rule, test mục 9 |
| `plate: null` liên tục | ROI sai, thiếu sáng, biển nhỏ | chụp `?debug=true` xem `raw`, chỉnh ROI |
| Portal không cập nhật | WebSocket qua nginx | `curl localhost:8080/api/health`, xem log portal |
| `preflight.py` FAIL mục devices | board chưa online / sai `MQTT_HOST` | xem mục 8, kiểm tra retained status |

---

## 12. Thứ tự làm đề xuất

| Buổi | Việc | Xong khi |
|---|---|---|
| 1 | Điện: A1–A5 (mục 3) | Đo 5 V ổn định khi servo quay, board không reset |
| 2 | Đấu dây + nạp 2 board (mục 4, 7) | 3 dòng `online` trên `parking/device/#` |
| 3 | Test cơ cấu (mục 8) | Servo, LCD, 6 cảm biến, last will đều đúng |
| 4 | Phần mềm + camera (mục 6, 9) | `preflight.py` PASS 5/5 |
| 5 | Luồng thật (mục 10) | Có phiên `inside` → `exited`, có ảnh trong `data/images` |
| 6 | Đo số liệu | `results/latency_summary.csv` có p50/p95 |

Checklist chi tiết và bảng ghi số liệu: [KE_HOACH_TRIEN_KHAI.md](KE_HOACH_TRIEN_KHAI.md).
Kịch bản demo: [DEMO_SCRIPT.md](DEMO_SCRIPT.md).
