import json
import time
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

BROKER = "n5179195.ala.asia-southeast1.emqxsl.com"
PORT = 8883
USERNAME = "AuraMQTT"
PASSWORD = "IamIronman"
TOPIC = "aura/get-telemetry"
# TOPIC = "aura/get-notification"

FIELDS = (
    "target_user",
    "request_send",
    "last_request_user",
    "last_request_send",
    "last_request_status",
    "last_http_code",
    "last_updated_at",
)

subscribed = False
got_message = False
should_write = False
existing_data = None


def is_empty(value):
    return value is None or (isinstance(value, str) and not value.strip())


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        client.subscribe(TOPIC, qos=1)


def on_subscribe(client, userdata, mid, reason_code_list, properties):
    global subscribed
    if not any(rc.is_failure for rc in reason_code_list):
        subscribed = True


def on_message(client, userdata, msg):
    global got_message, should_write, existing_data
    if got_message:
        return
    got_message = True

    raw = msg.payload.decode("utf-8").strip()
    if not raw:
        should_write = True
        return

    data = json.loads(raw)
    existing_data = data
    if isinstance(data, dict) and all(is_empty(data.get(k)) for k in FIELDS):
        should_write = True


client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id=f"aura_pc_{uuid.uuid4().hex[:8]}",
    protocol=mqtt.MQTTv311,
)
client.username_pw_set(USERNAME, PASSWORD)
client.tls_set()
client.on_connect = on_connect
client.on_subscribe = on_subscribe
client.on_message = on_message

client.connect(BROKER, PORT, 60)
client.loop_start()

deadline = time.time() + 10
while not subscribed and time.time() < deadline:
    time.sleep(0.1)

if not subscribed:
    client.loop_stop()
    client.disconnect()
    raise RuntimeError("Failed to subscribe to aura/get-telemetry")

time.sleep(1)

entry = {
"target_user": "Avinash ",
"request_send": datetime.now(timezone.utc).isoformat(),
"last_updated_at": datetime.now(timezone.utc).isoformat(),
}

# entry ={
# "target_user": "Avinash",
# "target-notification": "Kanipoisthunda??",
# }

info = client.publish(TOPIC, json.dumps(entry), qos=1, retain=True)
info.wait_for_publish(timeout=5)
print("Written:", entry)

client.loop_stop()
client.disconnect()