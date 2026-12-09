
import json
import paho.mqtt.client as mqtt

BROKER = "192.168.232.253"
PORT = 1883

TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
]


def on_connect(client, userdata, flags, reason_code, properties):
    print("Connected to MQTT broker:", reason_code)

    if reason_code == 0:
        for topic in TOPICS:
            client.subscribe(topic)
            print("Subscribed:", topic)
    else:
        print("MQTT connection failed:", reason_code)


def on_message(client, userdata, message):
    payload = message.payload.decode("utf-8", errors="replace")

    print("\n" + "=" * 55)
    print("TOPIC:", message.topic)
    print("RAW PAYLOAD:", payload)

    try:
        data = json.loads(payload)
        print("DATA TYPE:", type(data).__name__)
        print("PARSED DATA:", data)
    except json.JSONDecodeError:
        print("DATA TYPE: Plain text")


client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id="iot-topic-inspector"
)

client.on_connect = on_connect
client.on_message = on_message

try:
    print(f"Connecting to {BROKER}:{PORT} ...")
    client.connect(BROKER, PORT, 60)
    client.loop_forever()

except KeyboardInterrupt:
    print("\nInspection stopped by user.")

except Exception as error:
    print("MQTT error:", error)

finally:
    client.disconnect()
