# Tiến độ lắp đặt phần cứng (cập nhật liên tục)

Ghi lại **trạng thái thực tế** của từng thiết bị và hướng dẫn chi tiết các bước tiếp theo.
Cập nhật file này sau mỗi lần nối/test để không quên trạng thái.

> Quy tắc (AGENTS.md): chân GPIO để trong `firmware/gates/include/config.h`, không hardcode.
> Phần cứng (điện áp, nguồn servo) do người kiểm tra.

---

## 1. Trạng thái thiết bị hiện tại

Cập nhật lần cuối: **servo cổng ra (GPIO 18)** đã nối dây (đỏ 5 V, nâu/đen GND, cam 18) và đã gắn **tụ 470 µF thứ 2** sát servo — **chưa test quay**. Việc kế tiếp: đo rail rồi chạy 2 lệnh `--dir out` (D1), sau đó nối bump cổng ra (D3).

Trước đó: HC-SR04 passed cổng vào (27/14) xong (`parking/gate/in/passed` → barrier đóng ngay), bump cổng vào (25/26) OK, servo + LCD cổng vào OK, rail 5.25–5.26 V.

> **IP mạng đã đổi**: laptop `10.248.13.67`, ESP32 `10.248.13.107` (trước là `10.33.81.x`). `MQTT_HOST` trong cả 2 `config.h` đã sửa thành `10.248.13.67`; board `gates` đã nạp lại, board `slots` **chưa** nạp lại.

| Thiết bị | Đã nối? | Đã test? | Ghi chú |
|---|---|---|---|
| ESP32 board `gates` (COM3) | ✅ | ✅ | IP `10.248.13.107`, MQTT `10.248.13.67:1883`; `gate_in`+`gate_out` = **online**; ack `barrier_closed` OK |
| LCD cổng vào (PCF8574 @ `0x27`) | ✅ | ✅ | SDA 21 / SCL 22; đã hiện `Test LCD OK` |
| LCD cổng ra (`0x3F`) | ❌ | ❌ | `OUT_LCD_ENABLED 0`; cần module khác địa chỉ mới bật |
| Servo cổng vào (GPIO 13) | ✅ | ✅ | Rail bridge qua khe hở; barrier quay 0°→90°; ack `barrier_opened`/`barrier_closed` OK; rail 5.0 V ổn định |
| Servo cổng ra (GPIO 18) | ✅ | ❌ | Đã nối dây + tụ thứ 2 sát servo; **chưa chạy lệnh test** |
| HC-SR04 bump cổng vào (TRIG 25 / ECHO 26) | ✅ | ✅ | Cầu phân áp 1k/2k ở ECHO; `SENSORS_ENABLED 1`; đưa tay < 40 cm → detect OK |
| HC-SR04 passed cổng vào (TRIG 27 / ECHO 14) | ✅ | ✅ | Cầu phân áp thứ 2; điểm giữa ~3.3 V; `parking/gate/in/passed` OK → barrier đóng ngay |
| HC-SR04 bump cổng ra (TRIG 32 / ECHO 33) | ❌ | ❌ | **bước kế tiếp, sau khi test servo cổng ra** |
| HC-SR04 passed cổng ra (TRIG 4 / ECHO 5) | ❌ | ❌ | chưa nối |
| Khu đỗ `slots` (4 ô) | ❌ | ❌ | **đã có board ESP32 riêng** (không cần mua thêm); chỉ có 2/4 cảm biến → 2 ô chạy thật, 2 ô để `tools/sim_esp32.py` |
| Adapter 5 V 3 A | ✅ | ✅ | Đã đấu rail + GND chung; đo 5.25–5.26 V (chấp nhận) |
| Tụ 470 µF ×5 | ✅ 2 cái | ✅ | #1 gần ESP32, #2 sát servo cổng ra (bù sụt áp trên dây dài); còn 3 cái dự phòng |
| Trở 1k/2k (mỗi loại 50) | có | đang dùng | đã dùng 2 bộ (bump vào 26, passed vào 14); còn 2 bộ cho cổng ra |

### Cấu hình đang dùng (`config.h`)
- `SENSORS_ENABLED 1` (đã nối 2 cảm biến cổng vào; chỉ còn 2 chân ECHO **33, 5** trôi).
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
16. Nối HC-SR04 passed cổng vào 27/14 + cầu phân áp 1k/2k (Bước C2) → điểm giữa ~3.3 V, `parking/gate/in/passed` OK. Barrier đóng ngay khi vật qua cảm biến passed (không cần chờ `GATE_OPEN_SECONDS` 5 s). **Hết trôi GPIO 14**, còn 33 và 5.
17. Đổi mạng: laptop sang `10.248.13.67`, ESP32 `10.248.13.107` → báo `[mqtt] lỗi rc=-2` với IP cũ. Sửa `MQTT_HOST` ở cả `firmware/gates` và `firmware/slots`, nạp lại `gates` → `gate_in`+`gate_out` online lại. Lưu ý: IP hotspot đổi mỗi lần bật/tắt.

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
- Test: đưa tay < 40 cm trước cảm biến → MQTT `parking/gate/in/event` + backend log `ALPR cổng in` + barrier mở.
  (Cảm biến không in gì ra Serial; chỉ xem được qua MQTT.)

> ⚠️ Hiện `SENSORS_ENABLED 1` và đã nối 2/8 cảm biến. Hai chân ECHO còn trôi là
> **GPIO 33** và **GPIO 5** (cổng ra). Chân TRIG (32, 4) do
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

### Bước C2 — HC-SR04 passed cổng vào (TRIG 27 / ECHO 14) — ✅ ĐÃ XONG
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

### Bước D — Cổng ra (làm đúng thứ tự D1 → D4) — **đang ở D1, còn bước test**

**D1 — Servo cổng ra (GPIO 18)** — đã nối dây, còn đo + test:
1. ~~Rút adapter (giữ USB).~~ ✅
2. ~~Đỏ → rail +5 V, nâu/đen → GND, cam → GPIO **18**.~~ ✅
3. ~~Tụ 470 µF **thứ 2** sát servo cổng ra (+ vào 5 V, − vào GND).~~ ✅
   (Lý do: tụ gần nguồn không cấp được đỉnh dòng cho servo ở xa — dây dài có điện trở/độ tự cảm.
   Nếu dây ngắn < 15 cm thì 1 tụ có thể đủ; cách đúng là đo rail lúc servo quay rồi mới quyết định.)
4. Cắm adapter, đo rail: **4.9–5.25 V**. Đo lại đúng lúc servo quay: không tụt dưới ~4.8 V — **làm bước này**.
5. Không cần sửa code (`OUT_PIN_SERVO 18` đã có trong `config.h`).
6. Test:
```
python tools/test_gate_cmd.py --dir out --barrier open
python tools/test_gate_cmd.py --dir out --barrier close
```
Mong đợi Serial `[servo:out] barrier open (0 deg, ...)` → `[ack:out] barrier_opened`; MQTT có
`parking/gate/out/cmd` rồi `parking/gate/out/ack`. Nếu board reset (`=== gates: ... ===` lặp lại)
thì nguồn yếu: kiểm tra mass chung và cực tụ.

**D2 — LCD cổng ra (tuỳ chọn)**: cắm vào bus I2C chung (SDA 21 / SCL 22), xem log `[i2c]`.
- Có `0x3F` → đặt `OUT_LCD_ENABLED 1` rồi build lại.
- Chỉ có `0x27` (trùng địa chỉ) → **giữ `OUT_LCD_ENABLED 0`**, bỏ qua bước này; muốn dùng thì
  đổi jumper A0/A1/A2 trên module hoặc mua module địa chỉ khác.

**D3 — HC-SR04 bump cổng ra (TRIG 32 / ECHO 33)** — bước kế tiếp sau khi test D1:
1. **Rút adapter** (giữ USB).
2. VCC → rail +5 V, GND → rail GND.
3. TRIG → GPIO **32** (nối thẳng).
4. ECHO → cầu phân áp **thứ 3** (giống 2 cầu trước):
   ```
   ECHO ──[1kΩ]──┬── GPIO 33
                 │
               [2kΩ]
                 │
                GND
   ```
5. Cắm adapter, đo điểm giữa: **3.2–3.4 V**, không được ~5 V.
   Gợi ý hàng breadboard (giống cầu bump cổng vào): ECHO + chân 1 của trở 1k chung 1 hàng;
   điểm giữa (chân 2 trở 1k + chân 1 trở 2k + dây GPIO 33) chung 1 hàng cách đó 4 hàng;
   chân 2 trở 2k + dây GND chung 1 hàng cách điểm giữa 4 hàng.
6. Không sửa code (`OUT_PIN_TRIG_BUMP 32` / `OUT_PIN_ECHO_BUMP 33` đã có), không cần nạp lại.
7. Test: đưa tay cách cảm biến < 40 cm → **MQTT** `parking/gate/out/event`.
   (Firmware **không** in bản tin cảm biến ra Serial — chỉ in lỗi gửi `[mqtt] gửi thất bại`.
   Vì vậy phải xem bằng `mosquitto_sub`, không nhìn Serial mà đoán.)
   Lưu ý: `event` cổng **ra** là lệnh mở barrier cổng ra nếu backend đang chạy; muốn chỉ xem cảm biến
   thì tắt backend hoặc chấp nhận barrier tự mở.
   ```
   docker compose exec -T mosquitto mosquitto_sub -h localhost -t 'parking/gate/out/#' -v
   ```
   Mong đợi: 1 bản tin mỗi lượt (cooldown 2 s). Bỏ tay ra ≥ 55 cm rồi đưa lại → có bản tin mới.

**D4 — HC-SR04 passed cổng ra (TRIG 4 / ECHO 5)** — cầu phân áp thứ 4, làm y như D3:

Dùng 3 hàng trống mới, ví dụ **42, 46, 50** (D3 đã dùng 30/34/38). Tất cả cắm ở nửa trái (cột a–e).

| Hàng | Cắm gì |
|---|---|
| 42 | dây ECHO (cột c) + chân 1 trở **1 kΩ** (cột a) |
| 46 | chân 2 trở 1 kΩ (cột a) + chân 1 trở **2 kΩ** (cột b) + dây tới **GPIO 5** (cột d) |
| 50 | chân 2 trở 2 kΩ (cột b) + dây GND (cột e) |

1. **Rút adapter** (giữ USB).
2. VCC → rail +5 V, GND → rail GND.
3. TRIG → GPIO **4** (nối thẳng, không trở).
4. ECHO → hàng **42** (đầu cầu phân áp).
5. Kiểm tra **khi chưa cấp điện**, thang 20 kΩ: hàng 42–46 ≈ **1.0**; hàng 46–50 ≈ **2.0**; hàng 42–50 ≈ **3.0**.
6. Cắm adapter. Đo thanh đỏ 4.9–5.25 V. Đo hàng **46** (que đen ở GND): **3.2–3.4 V**.
   - ~5 V → trở 1 kΩ hở hoặc que đang chạm hàng 42.
   - 0 V → trở 2 kΩ hở hoặc mất GND.
   - **Tuyệt đối không để 5 V vào GPIO 5.**
7. Không sửa code (`OUT_PIN_TRIG_PASSED 4` / `OUT_PIN_ECHO_PASSED 5` đã có), không nạp lại.
8. Test: tắt backend trước (`docker compose stop backend`), mở
   `docker compose exec -T mosquitto mosquitto_sub -h localhost -t 'parking/gate/out/#' -v`,
   đưa tay qua cảm biến → `parking/gate/out/passed`.
9. Test thật (bật lại backend `docker compose start backend`): `--dir out --barrier open` → đưa tay
   qua passed → barrier **đóng ngay**, không đợi 5 s.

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
docker compose exec -T mosquitto mosquitto_sub -h localhost -t 'parking/#' -v
# preflight
python tools/preflight.py
```

> **Mỗi lần đổi mạng/hotspot**: chạy `ipconfig`, nếu IP laptop đổi thì sửa `MQTT_HOST` trong
> `firmware/gates/include/config.h` **và** `firmware/slots/include/config.h`, rồi nạp lại board.
> Lần gần nhất: laptop `10.248.13.67`, board `10.248.13.107`.
