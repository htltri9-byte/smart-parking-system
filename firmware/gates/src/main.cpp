/*
 * gates - MỘT ESP32 điều khiển CẢ cổng vào và cổng ra của bãi xe thông minh.
 *
 * Tuân theo docs/CONTRACT.md (KHÔNG đổi tên topic - board này chỉ gộp phần cứng):
 *   gửi   parking/gate/in/event    {"type":"vehicle_detected","distance_cm":35.2,"ts":...}
 *   gửi   parking/gate/in/passed   {"type":"vehicle_passed","ts":...}
 *   nhận  parking/gate/in/cmd      {"barrier":"open|close","lcd":["dong 1","dong 2"]}
 *   gửi   parking/gate/in/ack      {"type":"barrier_opened|barrier_closed","ts":...}
 *   ... và y hệt cho gate/out/*
 *   gửi   parking/device/gate_in/status   "online" (retained)
 *   gửi   parking/device/gate_out/status  "online" (retained)
 *
 * Khác biệt so với gate_in/gate_out rời:
 *   - Chân GPIO của cổng ra phải khác cổng vào (một board dùng chung bộ chân).
 *   - Hai LCD dùng chung bus I2C nên phải khác địa chỉ (0x27 / 0x3F).
 *   - Chỉ có MỘT kết nối MQTT, nên last-will "offline" chỉ gắn được cho
 *     device/gate_in/status; khi board mất điện, trạng thái gate_out sẽ còn
 *     "online" cũ trên broker cho tới lần khởi động sau.
 *
 * Chạy:  pio run -t upload && pio device monitor
 * Test:  docker compose exec mosquitto mosquitto_sub -h localhost -t 'parking/#' -v
 */
#include <ArduinoJson.h>
#include <ESP32Servo.h>
#include <LiquidCrystal_I2C.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <Wire.h>
#include <time.h>

#include "config.h"

// ---- đối tượng dùng chung ----
WiFiClient net;
PubSubClient mqtt(net);

#if IN_LCD_ENABLED
LiquidCrystal_I2C lcdIn(IN_LCD_I2C_ADDR, 16, 2);
#endif
#if OUT_LCD_ENABLED
LiquidCrystal_I2C lcdOut(OUT_LCD_I2C_ADDR, 16, 2);
#endif

String topicStatusIn;
String topicStatusOut;
String activeSsid; // SSID thực sự được chọn sau khi quét mạng

// ---- trạng thái ----
struct Sensor {
  int trig;
  int echo;
  bool present; // đang có vật trước cảm biến
  unsigned long lastPublishMs;
  float onCm;  // phát hiện vật khi distance <= onCm
  float offCm; // xoá trạng thái khi distance >= offCm
};

#ifndef OUT_DETECT_ON_CM
#define OUT_DETECT_ON_CM DETECT_ON_CM
#endif
#ifndef OUT_DETECT_OFF_CM
#define OUT_DETECT_OFF_CM DETECT_OFF_CM
#endif

struct Barrier {
  bool open;   // barrier đã ở góc đích
  bool moving; // servo đang quay
  bool targetOpen;
  bool ackPending; // còn phải gửi ack khi quay xong
  unsigned long moveStartedMs;
  unsigned long moveDurationMs;
};

struct Gate {
  const char *name; // "in" | "out"
  Sensor bump;      // cảm biến trước barrier -> gửi .../event
  Sensor passed;    // cảm biến sau barrier  -> gửi .../passed
  Barrier barrier;
  Servo servo;
  int servoPin;
  LiquidCrystal_I2C *lcd; // nullptr = không có LCD
  String topicEvent;
  String topicPassed;
  String topicCmd;
  String topicAck;
};

Gate gateIn;
Gate gateOut;
Gate *const allGates[2] = {&gateIn, &gateOut};

bool ntpSynced = false;
unsigned long lastSampleMs = 0;
unsigned long lastNetAttemptMs = 0;
unsigned long lastScanMs = 0;
unsigned long lastNtpCheckMs = 0;

// ---- thời gian ----
// ts là Unix epoch (giây, số thực). Chưa đồng bộ NTP thì bỏ ts, backend tự gán.
double epochTs() { return (double)time(nullptr); }

void setupTime() {
  configTime(0, 0, NTP_SERVER_1, NTP_SERVER_2); // UTC
  for (int i = 0; i < 50; ++i) {
    if (time(nullptr) > 1600000000L) {
      ntpSynced = true;
      return;
    }
    delay(200);
  }
  Serial.println("[ntp] chưa đồng bộ được, sẽ thử lại khi chạy");
}

void checkNtp() {
  if (!ntpSynced && time(nullptr) > 1600000000L) {
    ntpSynced = true;
    Serial.println("[ntp] đã đồng bộ");
  }
}

// ---- cảm biến siêu âm ----
float readDistanceCm(int trig, int echo) {
  digitalWrite(trig, LOW);
  delayMicroseconds(2);
  digitalWrite(trig, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig, LOW);
  long duration = pulseIn(echo, HIGH, 25000UL); // timeout 25 ms
  if (duration == 0) {
    return -1.0f; // không đọc được
  }
  return duration / 58.0f;
}

// ---- MQTT ----
bool publishJson(const String &topic, JsonDocument &doc) {
  String out;
  serializeJson(doc, out);
  bool ok = mqtt.publish(topic.c_str(), out.c_str());
  if (!ok) {
    Serial.printf("[mqtt] gửi thất bại %s\n", topic.c_str());
  }
  return ok;
}

void publishEvent(Gate &g, float distanceCm) {
  JsonDocument doc;
  doc["type"] = "vehicle_detected";
  doc["distance_cm"] = roundf(distanceCm * 10.0f) / 10.0f;
  if (ntpSynced) {
    doc["ts"] = epochTs();
  }
  publishJson(g.topicEvent, doc);
}

void publishPassed(Gate &g) {
  JsonDocument doc;
  doc["type"] = "vehicle_passed";
  if (ntpSynced) {
    doc["ts"] = epochTs();
  }
  publishJson(g.topicPassed, doc);
}

void showOnLcd(Gate &g, const String &line1, const String &line2) {
  if (g.lcd == nullptr) {
    return; // board không gắn LCD cho cổng này
  }
  g.lcd->clear();
  g.lcd->setCursor(0, 0);
  g.lcd->print(line1.substring(0, 16)); // hợp đồng: tối đa 16 ký tự/dòng
  g.lcd->setCursor(0, 1);
  g.lcd->print(line2.substring(0, 16));
}

// ---- barrier servo: quay không chặn vòng lặp, gửi ack khi servo quay xong ----
#ifndef SERVO_DEG_PER_SEC
#define SERVO_DEG_PER_SEC 600.0f
#endif
#ifndef SERVO_SETTLE_MS
#define SERVO_SETTLE_MS 150UL
#endif

int barrierAngle(bool open) { return open ? BARRIER_OPEN_DEG : BARRIER_CLOSED_DEG; }

unsigned long servoDurationMs(int fromDeg, int toDeg) {
  float speed = SERVO_DEG_PER_SEC > 0 ? SERVO_DEG_PER_SEC : 600.0f;
  int delta = toDeg > fromDeg ? toDeg - fromDeg : fromDeg - toDeg;
  return (unsigned long)(delta * 1000.0f / speed) + SERVO_SETTLE_MS;
}

void publishAck(Gate &g, const char *type) {
  JsonDocument doc;
  doc["type"] = type;
  if (ntpSynced) {
    doc["ts"] = epochTs();
  }
  publishJson(g.topicAck, doc);
  Serial.printf("[ack:%s] %s\n", g.name, type);
}

void moveBarrier(Gate &g, bool open, bool announce) {
  int fromDeg = barrierAngle(g.barrier.moving ? g.barrier.targetOpen : g.barrier.open);
  int toDeg = barrierAngle(open);
  g.barrier.targetOpen = open;
  g.barrier.moving = true;
  g.barrier.ackPending = announce;
  g.barrier.moveStartedMs = millis();
  g.barrier.moveDurationMs = servoDurationMs(fromDeg, toDeg);
  g.servo.write(toDeg);
  Serial.printf("[servo:%s] barrier %s (%d deg, ~%lu ms)\n", g.name, open ? "open" : "close",
                toDeg, g.barrier.moveDurationMs);
}

void serviceBarrier(Gate &g, unsigned long now) {
  if (g.barrier.moving && now - g.barrier.moveStartedMs >= g.barrier.moveDurationMs) {
    g.barrier.moving = false;
    g.barrier.open = g.barrier.targetOpen;
    Serial.printf("[servo:%s] barrier %s xong\n", g.name, g.barrier.open ? "open" : "close");
  }
  if (g.barrier.ackPending && !g.barrier.moving && mqtt.connected()) {
    // Mất MQTT đúng lúc quay xong thì giữ ackPending, gửi lại khi kết nối lại.
    g.barrier.ackPending = false;
    publishAck(g, g.barrier.open ? "barrier_opened" : "barrier_closed");
  }
}

// Xử lý parking/gate/<in|out>/cmd: {"barrier":"open","lcd":["29B-12345","Con trong: 3"]}
void handleCmd(Gate &g, const byte *payload, unsigned int length) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) {
    Serial.printf("[cmd:%s] JSON không hợp lệ, bỏ qua\n", g.name);
    return;
  }

  const char *cmdBarrier = doc["barrier"];
  if (cmdBarrier != nullptr) {
    if (strcmp(cmdBarrier, "open") == 0) {
      moveBarrier(g, true, true);
    } else if (strcmp(cmdBarrier, "close") == 0) {
      moveBarrier(g, false, true);
    }
  }

  JsonArray lines = doc["lcd"].as<JsonArray>();
  if (!lines.isNull()) {
    String l1, l2;
    if (lines.size() > 0) {
      l1 = lines[0].as<String>();
    }
    if (lines.size() > 1) {
      l2 = lines[1].as<String>();
    }
    showOnLcd(g, l1, l2);
    Serial.printf("[lcd:%s] '%s' | '%s'\n", g.name, l1.c_str(), l2.c_str());
  }
}

void onMqttMessage(char *topic, byte *payload, unsigned int length) {
  for (Gate *g : allGates) {
    if (g->topicCmd.equals(topic)) {
      handleCmd(*g, payload, length);
      return;
    }
  }
}

void setupMqtt() {
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
  mqtt.setKeepAlive(30);
}

void connectMqtt() {
  if (mqtt.connected()) {
    return;
  }
  Serial.printf("[mqtt] kết nối %s:%d ...\n", MQTT_HOST, MQTT_PORT);
  // Last will chỉ gắn được cho MỘT topic: dùng trạng thái cổng vào.
  if (mqtt.connect(DEVICE_ID, MQTT_USER, MQTT_PASS, topicStatusIn.c_str(), 0, true, "offline")) {
    mqtt.publish(topicStatusIn.c_str(), "online", true);
    mqtt.publish(topicStatusOut.c_str(), "online", true);
    for (Gate *g : allGates) {
      mqtt.subscribe(g->topicCmd.c_str());
      Serial.println("[mqtt] nghe " + g->topicCmd);
    }
  } else {
    Serial.printf("[mqtt] lỗi rc=%d, thử lại sau 5s\n", mqtt.state());
  }
}

String resolveWifiSsid(); // định nghĩa ở phần WiFi bên dưới

void maintainNetwork(unsigned long now) {
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastNetAttemptMs >= 10000UL) {
      lastNetAttemptMs = now;
      Serial.println("[wifi] mất kết nối, thử lại");
      // Hotspot có thể đã bật lại với hậu tố khác (66 -> 67): quét lại định kỳ.
      if (activeSsid.length() == 0 || now - lastScanMs >= 30000UL) {
        lastScanMs = now;
        activeSsid = resolveWifiSsid();
        Serial.printf("[wifi] quét lại, dùng SSID: %s\n", activeSsid.c_str());
      }
      WiFi.disconnect();
      WiFi.begin(activeSsid.c_str(), WIFI_PASSWORD);
    }
    return;
  }
  if (now - lastNetAttemptMs >= 5000UL) {
    lastNetAttemptMs = now;
    connectMqtt();
  }
}

// ---- quét cảm biến, gửi bản tin khi có vật xuất hiện ----
void pollSensor(Gate &g, Sensor &s, bool isBumpSensor) {
  float distance = readDistanceCm(s.trig, s.echo);
  if (distance <= 0.0f || distance > 400.0f) {
    return; // lỗi phản hồi, giữ nguyên trạng thái
  }

  if (!s.present && distance <= s.onCm) {
    s.present = true;
    unsigned long now = millis();
    if (now - s.lastPublishMs >= PUBLISH_COOLDOWN_MS) {
      s.lastPublishMs = now;
      if (isBumpSensor) {
        publishEvent(g, distance);
      } else {
        publishPassed(g);
      }
    }
  } else if (s.present && distance >= s.offCm) {
    s.present = false; // xe đã khuất, sẵn sàng cho lượt kế tiếp
  }
}

// ---- I2C: dò địa chỉ để biết LCD đang ở 0x27 hay 0x3F ----
void i2cScan() {
#if I2C_SCAN_ON_BOOT
  Serial.print("[i2c] tìm thấy:");
  int found = 0;
  for (uint8_t addr = 0x08; addr < 0x78; ++addr) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf(" 0x%02X", addr);
      ++found;
    }
  }
  if (found == 0) {
    Serial.print(" (không có thiết bị - kiểm tra SDA/SCL và nguồn LCD)");
  }
  Serial.println();
#endif
}

// ---- WiFi ----
// Hotspot điện thoại tự thêm 2 số vào cuối tên (vd "Note13 Pro 67").
// Quét mạng: ưu tiên tên trùng khít WIFI_SSID, sau đó tên bắt đầu bằng WIFI_SSID.
String resolveWifiSsid() {
  String prefix = String(WIFI_SSID);
  int count = WiFi.scanNetworks();
  String exact;
  String prefixed;
  for (int i = 0; i < count; ++i) {
    String name = WiFi.SSID(i);
    if (name == prefix) {
      exact = name;
      break;
    }
    if (prefixed.length() == 0 && name.startsWith(prefix)) {
      prefixed = name;
    }
  }
  WiFi.scanDelete();
  if (exact.length() > 0) {
    Serial.printf("[wifi] thấy SSID %s\n", exact.c_str());
    return exact;
  }
  if (prefixed.length() > 0) {
    Serial.printf("[wifi] thấy SSID %s (khớp tiền tố)\n", prefixed.c_str());
    return prefixed;
  }
  Serial.printf("[wifi] không thấy mạng nào khớp \"%s\", thử nguyên tên\n", prefix.c_str());
  return prefix;
}

void setupWifi() {
  WiFi.mode(WIFI_STA);
  Serial.printf("[wifi] tìm mạng bắt đầu bằng \"%s\"...\n", WIFI_SSID);
  activeSsid = resolveWifiSsid();
  Serial.printf("[wifi] kết nối %s", activeSsid.c_str());
  WiFi.begin(activeSsid.c_str(), WIFI_PASSWORD);
  for (int i = 0; i < 75 && WiFi.status() != WL_CONNECTED; ++i) {
    delay(200);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("[wifi] IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("[wifi] chưa kết nối được, sẽ thử lại khi chạy");
  }
}

// ---- khởi tạo một cổng ----
void initGate(Gate &g, const char *name, int trigBump, int echoBump, int trigPassed,
              int echoPassed, int servoPin, LiquidCrystal_I2C *lcd) {
  g.name = name;
  g.bump = Sensor{trigBump, echoBump, false, 0, DETECT_ON_CM, DETECT_OFF_CM};
  g.passed = Sensor{trigPassed, echoPassed, false, 0, DETECT_ON_CM, DETECT_OFF_CM};
  g.barrier = Barrier{false, false, false, false, 0, 0};
  g.servoPin = servoPin;
  g.lcd = lcd;

  const String dir = String("gate/") + name;
  g.topicEvent = String(MQTT_PREFIX) + "/" + dir + "/event";
  g.topicPassed = String(MQTT_PREFIX) + "/" + dir + "/passed";
  g.topicCmd = String(MQTT_PREFIX) + "/" + dir + "/cmd";
  g.topicAck = String(MQTT_PREFIX) + "/" + dir + "/ack";

  pinMode(g.bump.trig, OUTPUT);
  pinMode(g.bump.echo, INPUT);
  pinMode(g.passed.trig, OUTPUT);
  pinMode(g.passed.echo, INPUT);
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== gates: 1 ESP32 cho cổng vào + cổng ra ===");

  topicStatusIn = String(MQTT_PREFIX) + "/device/" + DEVICE_ID_IN + "/status";
  topicStatusOut = String(MQTT_PREFIX) + "/device/" + DEVICE_ID_OUT + "/status";

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  i2cScan();

  LiquidCrystal_I2C *lcdInPtr = nullptr;
  LiquidCrystal_I2C *lcdOutPtr = nullptr;
#if IN_LCD_ENABLED
  lcdIn.init();
  lcdIn.backlight();
  lcdInPtr = &lcdIn;
#endif
#if OUT_LCD_ENABLED
  lcdOut.init();
  lcdOut.backlight();
  lcdOutPtr = &lcdOut;
#endif

  initGate(gateIn, "in", IN_PIN_TRIG_BUMP, IN_PIN_ECHO_BUMP, IN_PIN_TRIG_PASSED,
           IN_PIN_ECHO_PASSED, IN_PIN_SERVO, lcdInPtr);
  initGate(gateOut, "out", OUT_PIN_TRIG_BUMP, OUT_PIN_ECHO_BUMP, OUT_PIN_TRIG_PASSED,
           OUT_PIN_ECHO_PASSED, OUT_PIN_SERVO, lcdOutPtr);
  // Cổng ra dùng ngưỡng riêng (ngắn hơn) để tránh bắt vật ở xa.
  gateOut.bump.onCm = OUT_DETECT_ON_CM;
  gateOut.bump.offCm = OUT_DETECT_OFF_CM;
  gateOut.passed.onCm = OUT_DETECT_ON_CM;
  gateOut.passed.offCm = OUT_DETECT_OFF_CM;

  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  for (Gate *g : allGates) {
    g->servo.setPeriodHertz(50);
    g->servo.attach(g->servoPin, SERVO_MIN_US, SERVO_MAX_US);
    moveBarrier(*g, false, false); // khởi động: barrier đóng, không gửi ack
  }

  showOnLcd(gateIn, "gate in ready", "cho xe...");
  showOnLcd(gateOut, "gate out ready", "cho xe...");

  setupWifi();
  setupTime();
  setupMqtt();
  connectMqtt();
}

void loop() {
  unsigned long now = millis();

  maintainNetwork(now);
  if (mqtt.connected()) {
    mqtt.loop();
  }
  for (Gate *g : allGates) {
    serviceBarrier(*g, now);
  }

  if (now - lastSampleMs >= SAMPLE_MS) {
    lastSampleMs = now;
    if (WiFi.status() == WL_CONNECTED && mqtt.connected()) {
#if SENSORS_ENABLED
      for (Gate *g : allGates) {
        pollSensor(*g, g->bump, true);
        pollSensor(*g, g->passed, false);
      }
#endif
    }
  }

  if (now - lastNtpCheckMs >= 30000UL) {
    lastNtpCheckMs = now;
    checkNtp();
  }
}
