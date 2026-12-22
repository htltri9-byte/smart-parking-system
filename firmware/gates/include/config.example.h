#pragma once
// Cấu hình board GỘP 2 cổng (gates) - 1 ESP32 điều khiển cổng vào + cổng ra.
// Sao chép file này thành config.h rồi điền giá trị thật (config.h đã được .gitignore bỏ qua).
// Sơ đồ chân, điện áp và nguồn servo do người kiểm tra duyệt trước khi lắp model.

// ---- WiFi (chỉ 2.4 GHz) ----
#define WIFI_SSID "YOUR_WIFI_SSID"
#define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"

// ---- MQTT ----
// MQTT_HOST phải là IP LAN của máy chạy `docker compose up -d` (xem bằng ipconfig).
// KHÔNG dùng "mosquitto": tên service chỉ phân giải được bên trong mạng Docker.
#define MQTT_HOST "192.168.1.5"
#define MQTT_PORT 1883
#define MQTT_PREFIX "parking"
// client_id của kết nối MQTT (chỉ 1 kết nối cho cả 2 cổng)
#define DEVICE_ID "gates"
// Theo docs/CONTRACT.md - board này publish trạng thái cho CẢ 2 thiết bị:
#define DEVICE_ID_IN "gate_in"
#define DEVICE_ID_OUT "gate_out"
// Tài khoản MQTT của board (broker đã bật xác thực; tạo bằng mosquitto_passwd user gates)
#define MQTT_USER "gates"
#define MQTT_PASS "YOUR_MQTT_PASSWORD"

// ---- Cảm biến ----
// 0 = tắt quét cảm biến (khi chưa nối HC-SR04, tránh chân trôi gây event giả)
// 1 = bật quét cảm biến và gửi event/passed lên MQTT
#define SENSORS_ENABLED 0

// ---- Ngưỡng có/không có xe (hysteresis, cm) ----
#define DETECT_ON_CM 40.0f
#define DETECT_OFF_CM 55.0f
// Ngưỡng riêng cho cổng ra (cm) - đặt ngắn hơn nếu cổng ra hay bắt nhầm vật khác.
#define OUT_DETECT_ON_CM 15.0f
#define OUT_DETECT_OFF_CM 35.0f
// Thời gian giữa hai lần gửi của cùng cảm biến (ms)
#define PUBLISH_COOLDOWN_MS 2000UL
// Thời gian lấy mẫu cảm biến (ms)
#define SAMPLE_MS 200UL

// ================= CỔNG VÀO (gate/in) =================
// Cảm biến 1: tại gờ giảm tốc, trước barrier -> gate/in/event
// Cảm biến 2: sau barrier -> gate/in/passed
#define IN_PIN_TRIG_BUMP 25
#define IN_PIN_ECHO_BUMP 26
#define IN_PIN_TRIG_PASSED 27
#define IN_PIN_ECHO_PASSED 14
#define IN_PIN_SERVO 13
#define IN_LCD_I2C_ADDR 0x27
#define IN_LCD_ENABLED 1

// ================= CỔNG RA (gate/out) =================
// Chân phải KHÁC cổng vào (một board dùng chung 1 bộ chân).
#define OUT_PIN_TRIG_BUMP 32
#define OUT_PIN_ECHO_BUMP 33
#define OUT_PIN_TRIG_PASSED 4
#define OUT_PIN_ECHO_PASSED 5
#define OUT_PIN_SERVO 18
// Hai LCD dùng chung 1 bus I2C nên PHẢI khác địa chỉ (0x27 và 0x3F).
// Nếu module thứ hai vẫn là 0x27: để OUT_LCD_ENABLED 0 (LCD cổng ra tắt,
// log vẫn in ra Serial) hoặc đổi jumper A0/A1/A2 trên module nếu làm được.
#define OUT_LCD_I2C_ADDR 0x3F
#define OUT_LCD_ENABLED 0

// ---- Barrier (servo SG90), dùng chung cho 2 cổng ----
#define BARRIER_OPEN_DEG 0    // góc khi mở, chỉnh theo model
#define BARRIER_CLOSED_DEG 90 // góc khi đóng, chỉnh theo model
#define SERVO_MIN_US 500
#define SERVO_MAX_US 2400

// ---- LCD I2C 16x2 (bus chung cho cả 2 LCD) ----
#define PIN_I2C_SDA 21
#define PIN_I2C_SCL 22
// In danh sách địa chỉ I2C tìm thấy lúc khởi động (dò LCD) - tắt khi đã chạy ổn
#define I2C_SCAN_ON_BOOT 1

// ---- NTP (để có ts đúng theo hợp đồng) ----
#define NTP_SERVER_1 "pool.ntp.org"
#define NTP_SERVER_2 "time.google.com"
