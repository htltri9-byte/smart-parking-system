"""Giả lập 3 ESP32 (cổng vào, cổng ra, khu đỗ) để chạy backend khi chưa có phần cứng.

Chạy:  python sim_esp32.py --host localhost --interval 2
       python sim_esp32.py --slots-only --slots 3,4   # chỉ giả lập ô 3 và 4, không đụng gate/*

Gửi: trạng thái ô đỗ ngẫu nhiên, sự kiện xe qua cổng vào/ra. In ra lệnh nhận từ backend.
"""
import argparse
import json
import random
import threading
import time

import paho.mqtt.client as mqtt

from mqtt_auth import apply_credentials

PREFIX = "parking"
NUM_SLOTS = 4


def pub(client, topic, payload, retain=False):
    data = payload if isinstance(payload, str) else json.dumps(payload)
    client.publish(f"{PREFIX}/{topic}", data, qos=1, retain=retain)


def gate_cycle(client, gate: str, hold_s: float = 2.0):
    pub(client, f"gate/{gate}/event",
        {"type": "vehicle_detected", "distance_cm": round(random.uniform(15, 40), 1), "ts": time.time()})
    time.sleep(hold_s)
    pub(client, f"gate/{gate}/passed", {"type": "vehicle_passed", "ts": time.time()})


def parse_slots(text: str) -> list[int]:
    try:
        slots = sorted({int(part) for part in text.split(",") if part.strip()})
    except ValueError:
        raise SystemExit(f"--slots không hợp lệ: {text!r} (ví dụ: 3,4)")
    if not slots or any(not 1 <= s <= NUM_SLOTS for s in slots):
        raise SystemExit(f"--slots phải là các số từ 1 đến {NUM_SLOTS}, ví dụ: 3,4")
    return slots


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--interval", type=float, default=2.0, help="giây giữa các lần đổi trạng thái")
    ap.add_argument("--count", type=int, default=0, help="số vòng (0 = chạy mãi)")
    ap.add_argument("--slots-only", action="store_true",
                    help="chỉ giả lập khu đỗ: không publish gate/* và không báo online cho gate thật")
    ap.add_argument("--slots", default="1,2,3,4", help="các ô được giả lập, ví dụ: 3,4")
    args = ap.parse_args()
    slot_ids = parse_slots(args.slots)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sim-esp32")
    apply_credentials(client)

    def on_message(c, u, msg):
        print(f"[lệnh nhận] {msg.topic}: {msg.payload.decode()}")

    client.on_message = on_message
    client.connect(args.host, args.port, keepalive=30)
    client.subscribe(f"{PREFIX}/gate/+/cmd", qos=1)
    client.loop_start()

    devices = ("slots",) if args.slots_only else ("gate_in", "gate_out", "slots")
    for dev in devices:
        pub(client, f"device/{dev}/status", "online", retain=True)

    occupied = {slot_id: False for slot_id in slot_ids}
    n = 0
    try:
        while args.count == 0 or n < args.count:
            slot_id = random.choice(slot_ids)
            occupied[slot_id] = not occupied[slot_id]
            dist = round(random.uniform(3, 12), 1) if occupied[slot_id] else round(random.uniform(25, 60), 1)
            pub(client, f"slot/{slot_id}/state",
                {"slot": slot_id, "occupied": occupied[slot_id], "distance_cm": dist, "ts": time.time()})
            print(f"ô {slot_id}: {'có xe' if occupied[slot_id] else 'trống'}")
            if not args.slots_only and n % 3 == 0:
                gate = random.choice(["in", "out"])
                threading.Thread(target=gate_cycle, args=(client, gate), daemon=True).start()
                print(f"cổng {gate}: xe tới")
            n += 1
            time.sleep(args.interval)
        time.sleep(3)
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
