"""Gửi thử lệnh cmd tới một cổng để kiểm tra LCD + barrier.

Chạy: python tools/test_gate_cmd.py
     python tools/test_gate_cmd.py --dir out --lcd "Xe ra" "Con trong: 2"

Không phụ thuộc quoting của shell (PowerShell/bash) vì JSON được dựng trong Python.
"""
import argparse
import json

import paho.mqtt.client as mqtt

from mqtt_auth import apply_credentials

HOST = "localhost"
PORT = 1883


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="in", choices=["in", "out"], help="cổng in/out")
    ap.add_argument("--barrier", default="close", choices=["open", "close"])
    ap.add_argument("--lcd", nargs=2, metavar=("DONG1", "DONG2"),
                    default=["Test LCD OK", "Dong 2"])
    args = ap.parse_args()

    topic = f"parking/gate/{args.dir}/cmd"
    payload = {"barrier": args.barrier, "lcd": args.lcd}
    body = json.dumps(payload, ensure_ascii=False)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    apply_credentials(client)
    client.connect(HOST, PORT, keepalive=10)
    client.loop_start()  # cần chạy loop nền để nhận PUBACK của qos=1
    info = client.publish(topic, body, qos=1)
    info.wait_for_publish(timeout=5)
    client.loop_stop()
    client.disconnect()

    print(f"đã gửi {topic}: {body}")


if __name__ == "__main__":
    main()
