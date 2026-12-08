# Tiến độ lắp đặt phần cứng (cập nhật liên tục)

Ghi lại **trạng thái thực tế** của từng thiết bị và hướng dẫn chi tiết các bước tiếp theo.
Cập nhật file này sau mỗi lần nối/test để không quên trạng thái.

> Quy tắc (AGENTS.md): chân GPIO để trong `firmware/gates/include/config.h`, không hardcode.
> Phần cứng (điện áp, nguồn servo) do người kiểm tra.

---

## 1. Trạng thái thiết bị hiện tại

Cập nhật lần cuối: Servo cổng vào đã nối & test OK (barrier quay 0°→90°, ack OK, rail 5.0 V ổn định). Tụ 470 µF + GND chung + bridge rail qua khe hở đã làm.

| Thiết bị | Đã nối? | Đã test? | Ghi chú |
|---|---|---|---|
| ESP32 board `gates` (COM3) | ✅ | ✅ | IP `10.33.81.107`, MQTT `10.33.81.67:1883`; `gate_in`+`gate_out` = **online**; ack `barrier_closed` OK |
| LCD cổng vào (PCF8574 @ `0x27`) | ✅ | ✅ | SDA 21 / SCL 22; đã hiện `Test LCD OK` |
| LCD cổng ra (`0x3F`) | ❌ | ❌ | `OUT_LCD_ENABLED 0`; cần module khác địa chỉ mới bật |
| Servo cổng vào (GPIO 13) | ✅ | ✅ | Rail bridge qua khe hở; barrier quay 0°→90°; ack `barrier_opened`/`barrier_closed` OK; rail 5.0 V ổn định |
| Servo cổng ra (GPIO 18) | ❌ | chỉ log | Chưa nối dây |
| HC-SR04 bump cổng vào (TRIG 25 / ECHO 26) | ❌ | ❌ | `SENSORS_ENABLED 0`; cần cầu phân áp 1k/2k |
| HC-SR04 passed cổng vào (TRIG 27 / ECHO 14) | ❌ | ❌ | chưa nối |
| HC-SR04 bump cổng ra (TRIG 32 / ECHO 33) | ❌ | ❌ | chưa nối |
| HC-SR04 passed cổng ra (TRIG 4 / ECHO 5) | ❌ | ❌ | chưa nối |
| Khu đỗ `slots` (4 ô) | ❌ | ❌ | thiếu board + 2 cảm biến; dùng `tools/sim_esp32.py` |
| Adapter 5 V 3 A | ✅ có | chưa đấu rail | Đo đầu jack trước khi dùng |
| Tụ 470 µF ×5 | ✅ 1 cái | ✅ | 1 cái gắn rail (gần ESP32) OK; còn 4 cái dự phòng |
| Trở 1k/2k (mỗi loại 50) | có | chưa dùng | làm cầu phân áp cho ECHO |

### Cấu hình đang dùng (`config.h`)
- `SENSORS_ENABLED 0` ← **tắt quét cảm biến** (chưa nối, tránh chân trôi gây event giả).
- `IN_LCD_ENABLED 1`, `OUT_LCD_ENABLED 0`.
- `I2C_SCAN_ON_BOOT 1`.
- Ngưỡng: `DETECT_ON_CM 40`, `DETECT_OFF_CM 55`, `PUBLISH_COOLDOWN_MS 2000`, `SAMPLE_MS 200`.

### Chân GPIO đã dùng (không đổi)
- Cổng vào: TRIG bump 25, ECHO bump 26, TRIG passed 27, ECHO passed 14, servo 13.
- Cổng ra: TRIG bump 32, ECHO bump 33, TRIG passed 4, ECHO passed 5, servo 18.
- I2C: SDA 21, SCL 22.
- **Tránh**: 6–11 (flash), 0/2/12/15 (strapping), 34–39 (chỉ input).

---

## 2. Việc đã làm (nhật ký)
1. Nạp firmware `firmware/gates` lên ESP32 (COM3, CP210x) — OK.
2. WiFi `Note13 Pro` + MQTT online, retained status `gate_in`/`gate_out`.
3. Test lệnh barrier qua MQTT (round-trip ack) — OK.
4. Test luồng backend: publish `gate/in/event` → capture + ALPR (323 ms) → mở barrier → ack → tự đóng 5 s — OK.
5. Xóa retained cmd cũ (tránh board tự mở barrier khi boot).
6. Thêm cờ `SENSORS_ENABLED` — tắt quét cảm biến khi chưa nối (hết flood do chân trôi).
7. Nối LCD cổng vào → `[i2c] tìm thấy: 0x27` → hiện chữ — OK.
8. Tạo `tools/test_gate_cmd.py` (gửi cmd không lỗi quoting PowerShell).
9. Rút toàn bộ → cắm lại: COM3 nhận board; bật hotspot `Note13 Pro` → laptop `10.33.81.67`, ping ESP32 `10.33.81.107` OK (198 ms).
10. `docker compose up -d mosquitto` → cả 2 device `online`; test cmd → LCD `Gate in / San sang` + ack `barrier_closed` OK.
11. **TẠM DỪNG (bận)**: đã `docker compose down`, tắt hết python. Chưa nối rail 5V/servo — quay lại làm Bước A/B. Nhớ tắt adapter trước khi rời đi.

---

## 3. Bước tiếp theo (chi tiết)

### Bước A — Đấu rail nguồn 5 V (làm trước khi nối servo)
1. Tắt adapter, đo đầu jack: **+5 V** và **GND**, kiểm tra không chập (+–∞).
2. Breadboard: **+5 V → rail đỏ**, **GND → rail xanh**.
3. Tụ 470 µF #1: chân dài (+) → rail đỏ, chân ngắn (−) → rail xanh, đặt gần ESP32.
4. Đo lại rail: đỏ = 5.0 V, xanh = 0 V.
5. **Nối GND adapter với GND ESP32** (chung mass) — bắt buộc để PWM servo có chuẩn.

### Bước B — Nối servo cổng vào (GPIO 13)
| Dây servo | Nối |
|---|---|
| Đỏ (VCC) | rail **+5 V** |
| Nâu/Đen (GND) | rail **GND** |
| Cam/Vàng (signal) | GPIO **13** |
- Tụ 470 µF #2 gần servo (+ vào 5 V, − vào GND).
- Test:
  ```
  python tools/test_gate_cmd.py --barrier open
  python tools/test_gate_cmd.py --barrier close
  ```
- Mong đợi: cần barrier quay mở rồi đóng; Serial `[servo:in] barrier open ... xong`.

### Bước C — Nối 1 cảm biến HC-SR04 (bump cổng vào)
- VCC → rail +5 V, GND → rail GND.
- TRIG → GPIO **25** (nối thẳng, 3.3 V đủ trigger).
- ECHO → **qua cầu phân áp** (5 V → 3.3 V):
  ```
  ECHO ──[1kΩ]──┬── GPIO 26
                │
              [2kΩ]
                │
               GND
  ```
- Đo: điểm giữa phải ~3.3 V (KHÔNG để 5 V vào GPIO).
- Bật trong `config.h`: `SENSORS_ENABLED 1` (khi đã nối đủ cảm biến muốn dùng), build + upload:
  ```
  py -3.12 -m platformio run -d firmware/gates -t upload
  ```
- Test: đưa tay < 40 cm trước cảm biến → Serial `[gate:in] ...` + backend log `ALPR cổng in` + barrier mở.

> ⚠️ Nếu chỉ nối 1 cảm biến mà bật `SENSORS_ENABLED 1` toàn bộ → các chân cảm biến **chưa nối** sẽ trôi và gây event giả (flood). Khi đó cần bật riêng từng cảm biến (sẽ thêm cờ per-sensor).

### Bước D — Lặp lại cho cổng ra
- Servo GPIO **18**, bump TRIG **32** / ECHO **33** (qua phân áp), passed TRIG **4** / ECHO **5**.

### Bước E — Khu đỗ `slots`
- Chưa có board (thiếu 1 ESP32 + 2 HC-SR04) → chạy giả lập:
  ```
  python tools/sim_esp32.py --host localhost --interval 2
  ```
- ⚠️ Sim cũng publish `gate/in|out/event` → **va chạm board thật**; chỉ chạy khi board tắt, hoặc thêm cờ `--slots-only`.
- Sau đó `python tools/preflight.py` kỳ vọng 5/5 PASS.

### Bước F — ALPR + commit
- Đặt `ROI` trong `.env`, `docker compose up -d alpr`, đo p95 < 500 ms.
- Commit: docs + `firmware/gates` + `config.example.h` + `tools/test_gate_cmd.py` (không commit `config.h`).

---

## 0. Quy tắc an toàn (luôn áp dụng)
- **Rút adapter trước khi đấu dây** — chỉ cắm lại sau khi kiểm tra bằng mắt.
- **USB giữ nguyên** — không rút khi đang test (chỉ rút khi rời đi).
- **Đo rail** sau mỗi lần cấp điện / nối thêm thiết bị.
- **GND chung** giữa ESP32 và rail adapter — bắt buộc.
- **Đúng cực tính** jack DC (+/−) — đo bằng đồng hồ trước.
- **Không để 2 que đồng hồ chạm nhau** khi đo.
- **Rút adapter → rút USB** theo thứ tự khi rời đi.

## 4. Lệnh hay dùng
```
# build + upload
py -3.12 -m platformio run -d firmware/gates -t upload
# serial
py -3.12 -m platformio device monitor -d firmware/gates -b 115200
# gửi cmd test
python tools/test_gate_cmd.py --dir in --barrier close --lcd "Dong 1" "Dong 2"
# xem MQTT
docker compose exec -T mosquitto mosquitto_sub -h localhost -t 'parking/#' -v
# preflight
python tools/preflight.py
```
