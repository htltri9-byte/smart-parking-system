# firmware/gates — 1 ESP32 điều khiển CẢ cổng vào + cổng ra

Board gộp: một ESP32 phát bản tin cho **cả** `parking/gate/in/*` và `parking/gate/out/*`,
giữ trạng thái cho **cả** `parking/device/gate_in/status` và `parking/device/gate_out/status`.
Topic, payload và schema **không đổi** — xem `docs/CONTRACT.md`.

## Cách chạy

```bash
py -3.12 -m platformio run -d firmware/gates                # build
py -3.12 -m platformio run -d firmware/gates -t upload      # nạp board
py -3.12 -m platformio device monitor -d firmware/gates      # xem log 115200
```

Trước khi build: sao chép `include/config.example.h` → `include/config.h` rồi điền
WiFi/MQTT (file `config.h` đã được `.gitignore` bỏ qua).

## Sơ đồ chân (đã ghi trong `include/config.h`)

| Cổng | TRIG gờ | ECHO gờ | TRIG sau | ECHO sau | Servo | LCD |
|---|---|---|---|---|---|---|
| vào | GPIO 25 | GPIO 26 | GPIO 27 | GPIO 14 | GPIO 13 | 0x27 (SDA 21/SCL 22) |
| ra | GPIO 32 | GPIO 33 | GPIO 4 | GPIO 5 | GPIO 18 | 0x3F (tuỳ chọn, `OUT_LCD_ENABLED`) |

- Mọi ECHO **phải qua cầu phân áp 1k/2k** (HC-SR04 trả 5 V).
- Hai LCD dùng chung bus I2C nên **phải khác địa chỉ**; nếu cả hai module đều `0x27` thì để
  `OUT_LCD_ENABLED 0`. Lúc khởi động log in `[i2c] tìm thấy: ...` để biết địa chỉ thật.
- 2 servo dùng chung rail 5V; adapter 5V/2A thì tránh mở/đóng cả hai barrier cùng lúc.
- Last will `offline` chỉ gắn được cho `device/gate_in/status` (chỉ 1 kết nối MQTT).

## Cách test

```bash
# Nghe toàn bộ bản tin của cả 2 cổng
docker compose exec mosquitto mosquitto_sub -h localhost -u tools -P "$MQTT_PASSWORD" -t 'parking/#' -v

# Giả lập backend mở barrier cổng ra
docker compose exec mosquitto mosquitto_pub -h localhost -u tools -P "$MQTT_PASSWORD" \
  -t 'parking/gate/out/cmd' -m '{"barrier":"open","lcd":["29B-12345","Con trong: 3"]}'
```

Kỳ vọng trong log Serial: `[cmd:out]`, `[servo:out] barrier open (0 deg, ...)`, rồi
`[ack:out] barrier_opened` sau khi servo quay xong.

## Khác với `gate_in` / `gate_out` rời

- Chân GPIO của cổng ra **khác** cổng vào (một board dùng chung bộ chân).
- Chỉ 1 kết nối MQTT nên trạng thái `gate_out` không tự chuyển `offline` khi board mất điện.
- Board `slots` vẫn cần ESP32 riêng (chưa có); hiện chạy `tools/sim_esp32.py`.
