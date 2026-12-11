
from flask import Flask, jsonify, render_template
from flask_socketio import SocketIO, emit

from sensor_store import SensorStore
from mqtt_service import MQTTService


# Flask application
app = Flask(__name__)
app.config["SECRET_KEY"] = "iot-dashboard-local"

# SocketIO provides real-time browser updates.
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading",
)

# Shared application services.
sensor_store = SensorStore(history_limit=60)
mqtt_service = MQTTService(sensor_store)


@app.route("/")
def index():
    """Render the IoT monitoring dashboard."""
    return render_template("index.html")


@app.route("/api/health")
def health():
    """Check whether the Flask application is available."""
    return jsonify({
        "status": "ok",
        "application": "IoT Monitoring Dashboard",
    }), 200


@app.route("/api/sensors")
def get_sensors():
    """Return the latest data from all Arduino sensors."""
    snapshot = sensor_store.get_snapshot()

    return jsonify({
        "sensors": snapshot["sensors"],
        "mqtt": snapshot["mqtt"],
    }), 200


@app.route("/api/status")
def get_status():
    """Return MQTT connection and diagnostic information."""
    snapshot = sensor_store.get_snapshot()

    return jsonify({
        "mqtt": snapshot["mqtt"],
        "diagnostics": mqtt_service.get_status(),
    }), 200


@app.route("/api/sensors/<path:topic>")
def get_sensor(topic):
    """Return data for a specific Arduino topic."""
    full_topic = f"arduino/{topic}"

    try:
        sensor = sensor_store.get_sensor(full_topic)
    except ValueError:
        return jsonify({
            "error": "Unsupported sensor topic",
        }), 404

    return jsonify({
        "topic": full_topic,
        "sensor": sensor,
    }), 200


@socketio.on("connect")
def handle_connect(auth=None):
    """Send the current sensor snapshot to a new browser client."""
    emit("sensor_update", sensor_store.get_snapshot())


def broadcast_sensor_updates():
    """Broadcast sensor snapshots to connected browsers."""
    while True:
        socketio.emit(
            "sensor_update",
            sensor_store.get_snapshot(),
        )
        socketio.sleep(1)


def start_services():
    """Start MQTT reception and real-time broadcasting."""
    mqtt_service.start()
    socketio.start_background_task(broadcast_sensor_updates)


if __name__ == "__main__":
    start_services()

    print("IoT Monitoring Dashboard starting...")
    print("Dashboard: http://localhost:5000")

    socketio.run(
        app,
        host="0.0.0.0",
        port=5000,
        debug=False,
        use_reloader=False,
    )
