# Tiến độ lắp đặt phần cứng (cập nhật liên tục)

Ghi lại **trạng thái thực tế** của từng thiết bị và hướng dẫn chi tiết các bước tiếp theo.
Cập nhật file này sau mỗi lần nối/test để không quên trạng thái.

> Quy tắc (AGENTS.md): chân GPIO để trong `firmware/gates/include/config.h`, không hardcode.
> Phần cứng (điện áp, nguồn servo) do người kiểm tra.

---

## 1. Trạng thái thiết bị hiện tại

Cập nhật lần cuối: HC-SR04 "gờ giảm tốc" cổng vào (TRIG 25 / ECHO 26 qua cầu 1k/2k) đã nối và **detect OK** (người dùng xác nhận). Servo cổng vào + LCD cổng vào OK trước đó. Adapter 5 V/3 A đấu rail, đo 5.25–5.26 V.

| Thiết bị | Đã nối? | Đã test? | Ghi chú |
|---|---|---|---|
| ESP32 board `gates` (COM3) | ✅ | ✅ | IP `10.33.81.107`, MQTT `10.33.81.67:1883`; `gate_in`+`gate_out` = **online**; ack `barrier_closed` OK |
| LCD cổng vào (PCF8574 @ `0x27`) | ✅ | ✅ | SDA 21 / SCL 22; đã hiện `Test LCD OK` |
| LCD cổng ra (`0x3F`) | ❌ | ❌ | `OUT_LCD_ENABLED 0`; cần module khác địa chỉ mới bật |
| Servo cổng vào (GPIO 13) | ✅ | ✅ | Rail bridge qua khe hở; barrier quay 0°→90°; ack `barrier_opened`/`barrier_closed` OK; rail 5.0 V ổn định |
| Servo cổng ra (GPIO 18) | ❌ | chỉ log | Chưa nối dây |
| HC-SR04 bump cổng vào (TRIG 25 / ECHO 26) | ✅ | ✅ | Cầu phân áp 1k/2k ở ECHO; `SENSORS_ENABLED 1`; đưa tay < 40 cm → detect OK |
| HC-SR04 passed cổng vào (TRIG 27 / ECHO 14) | ❌ | ❌ | **bước kế tiếp** — cần cầu phân áp thứ 2 |
| HC-SR04 bump cổng ra (TRIG 32 / ECHO 33) | ❌ | ❌ | chưa nối |
| HC-SR04 passed cổng ra (TRIG 4 / ECHO 5) | ❌ | ❌ | chưa nối |
| Khu đỗ `slots` (4 ô) | ❌ | ❌ | **đã có board ESP32 riêng** (không cần mua thêm); chỉ có 2/4 cảm biến → 2 ô chạy thật, 2 ô để `tools/sim_esp32.py` |
| Adapter 5 V 3 A | ✅ | ✅ | Đã đấu rail + GND chung; đo 5.25–5.26 V (chấp nhận) |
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
11. **TẠM DỪNG (bận)**: đã `docker compose down`, tắt hết python. Nhớ tắt adapter trước khi rời đi.
12. Đấu rail 5 V + tụ 470 µF + GND chung (Bước A) — OK.
13. Nối servo cổng vào GPIO 13 (Bước B) — OK, barrier 0°→90°, ack OK.
14. Nối HC-SR04 bump cổng vào 25/26 + cầu phân áp 1k/2k → **detect OK**; `SENSORS_ENABLED 1`.
15. **Còn trôi 4 chân**: ECHO passed vào (14), TRIG+ECHO cổng ra (32/33, 4/5). Chân TRIG do firmware lái (OUTPUT) nên vô hại; chỉ 3 chân ECHO trôi (14, 33, 5) có thể sinh bản tin rác → xem ghi chú ở mục 3.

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

### Bước C — HC-SR04 bump cổng vào (25/26) — ✅ ĐÃ XONG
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

> ⚠️ Hiện `SENSORS_ENABLED 1` nhưng mới nối 1/8 cảm biến. Ba chân ECHO còn trôi là
> **GPIO 14** (passed vào), **GPIO 33** và **GPIO 5** (cổng ra). Chân TRIG (27, 32, 4) do
> firmware lái OUTPUT nên không trôi. Vì vậy có thể thấy bản tin rác
> `parking/gate/out/passed` hoặc `.../in/passed`.
> **Không cần thêm linh kiện nào** (vật tư giữ nguyên như `HUONG_DAN_LAP_DAT.md` mục 1: chỉ
> 1k/2k). Cách xử lý, chọn 1:
> 1. **Mặc định:** cứ để nguyên, nối tiếp cảm biến theo Bước C2 → D4. `readDistanceCm()` đã
>    lọc `duration == 0` và `distance > 400` nên chân trôi hiếm khi sinh bản tin; nếu thấy bản
>    tin rác thì đó là dấu hiệu chân ECHO đang nối thiếu/đấu sai — kiểm tra lại dây.
> 2. **Khi muốn nối dần từng cảm biến mà không cần quan tâm chân trôi:** thêm cờ
>    `IN_PASSED_ENABLED`, `OUT_BUMP_ENABLED`, `OUT_PASSED_ENABLED` trong `config.h` và bọc
>    từng `pollSensor()` bằng `#if` — sửa `main.cpp` (~8 dòng), không thêm linh kiện.
> 3. **Tạm thời:** đặt `SENSORS_ENABLED 0` trong lúc đang đấu dây, nối xong cả 4 cảm biến của
>    một cổng thì bật lại `1` để test.

### Bước C2 — HC-SR04 passed cổng vào (TRIG 27 / ECHO 14)
1. **Rút adapter** (vẫn giữ USB).
2. VCC → rail +5 V, GND → rail GND.
3. TRIG → GPIO **27** (nối thẳng).
4. ECHO → cầu phân áp **thứ 2**:
   ```
   ECHO ──[1kΩ]──┬── GPIO 14
                 │
               [2kΩ]
                 │
                GND
   ```
5. Cắm adapter, đo điểm giữa: **≈ 3.2–3.4 V** khi có vật trước cảm biến (không được ~5 V).
6. Test: build + upload, đưa tay cách cảm biến passed < 40 cm → Serial `[gate:in] ...` /
   `parking/gate/in/passed`. Bỏ tay ra ≥ 55 cm rồi đưa lại → có bản tin mới (cooldown 2 s).

### Bước D — Cổng ra (làm đúng thứ tự D1 → D4)

**D1 — Servo cổng ra (GPIO 18)**: đỏ → rail +5 V, nâu/đen → GND, cam → GPIO **18**.
Đo rail khi servo quay (không tụt dưới ~4.8 V). Test:
```
python tools/test_gate_cmd.py --dir out --barrier open
python tools/test_gate_cmd.py --dir out --barrier close
```
Mong đợi Serial `[servo:out] barrier open (0 deg, ...)` → `[ack:out] barrier_opened`.

**D2 — LCD cổng ra (tuỳ chọn)**: cắm vào bus I2C chung (SDA 21 / SCL 22), xem log `[i2c]`.
- Có `0x3F` → đặt `OUT_LCD_ENABLED 1` rồi build lại.
- Chỉ có `0x27` (trùng địa chỉ) → **giữ `OUT_LCD_ENABLED 0`**, bỏ qua bước này; muốn dùng thì
  đổi jumper A0/A1/A2 trên module hoặc mua module địa chỉ khác.

**D3 — HC-SR04 bump cổng ra**: VCC 5 V, GND, TRIG **32**, ECHO **33** qua cầu phân áp thứ 3.

**D4 — HC-SR04 passed cổng ra**: VCC 5 V, GND, TRIG **4**, ECHO **5** qua cầu phân áp thứ 4.

Sau D4, cả 4 chân ECHO (26, 14, 33, 5) đều có cầu phân áp 1k/2k → không còn chân nào trôi.
Test cuối: đưa tay lần lượt qua 4 cảm biến, mỗi lần chỉ đúng 1 bản tin `event`/`passed` của
đúng cổng đó.

### Bước E — Khu đỗ `slots`
- Đã có board ESP32 riêng, nhưng mới có **2/4 cảm biến** → 2 ô chạy thật, 2 ô còn lại dùng giả lập:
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
docker compose exec -T mosquitto mosquitto_sub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/#' -v
# preflight
python tools/preflight.py
```
