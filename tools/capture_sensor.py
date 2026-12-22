import os, time, json, csv
from datetime import datetime
import paho.mqtt.client as mqtt

OUT = "results/sensor_capture.csv"
os.makedirs("results", exist_ok=True)
with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["time", "topic", "distance_cm", "occupied", "raw"])

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="capture-sensor")
client.username_pw_set(os.getenv("MQTT_USERNAME", "tools"), os.getenv("MQTT_PASSWORD", "change_me"))

def on_message(c, u, msg):
    try:
        data = json.loads(msg.payload.decode())
    except Exception:
        data = {}
    dist = data.get("distance_cm", data.get("distance", ""))
    occ = data.get("occupied", "")
    ts = datetime.now().strftime("%H:%M:%S")
    with open(OUT, "a", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow([ts, msg.topic, dist, occ, msg.payload.decode(errors="replace")])
    print(f"{ts} {msg.topic} distance_cm={dist} occupied={occ}", flush=True)

client.on_message = on_message
client.connect("localhost", 1883, 15)
client.subscribe("parking/slot/+/state", 1)
client.subscribe("parking/gate/+/event", 1)
client.loop_start()
print("Listening 90s... place object at 5/10/15 cm, 10 readings each.", flush=True)
time.sleep(90)
client.loop_stop()
client.disconnect()
print("Done. File:", OUT, flush=True)
