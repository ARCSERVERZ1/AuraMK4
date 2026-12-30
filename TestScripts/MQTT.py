
import json
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

BROKER = "n5179195.ala.asia-southeast1.emqxsl.com"
PORT = 8883

USERNAME = "AuraMQTT"
PASSWORD = "IamIronman"

COMMAND_TOPIC = "aura/get-telemetry"
RESPONSE_TOPIC = "aura/comm1/response"


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connected to EMQX Cloud")
        client.subscribe(COMMAND_TOPIC, qos=1)
        print("Listening:", COMMAND_TOPIC)
    else:
        print("Connection failed:", reason_code)


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))

        instance_id = data.get("instance_id")
        command = data.get("command", "")

        print("\nReceived:", command)

        # Temporary test response
        reply = {
            "instance_id": instance_id,
            "status": "SUCCESS",
            "response": f"Love you: {command}",
            "replied_at": datetime.now(timezone.utc).isoformat()
        }

        client.publish(
            RESPONSE_TOPIC,
            json.dumps(reply),
            qos=1,
            retain=False
        )

        print("Reply published:", reply["response"])

    except Exception as error:
        print("Processing error:", error)


client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id=f"aura_pc_{uuid.uuid4().hex[:8]}",
    protocol=mqtt.MQTTv311
)

client.username_pw_set(USERNAME, PASSWORD)
client.tls_set()

client.on_connect = on_connect
client.on_message = on_message

print("Starting Jarvis MQTT listener...")
client.connect(BROKER, PORT, 60)
client.loop_forever()
