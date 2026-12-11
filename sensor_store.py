
from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock
from typing import Any


MQTT_TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
]


class SensorStore:
    """Thread-safe storage for Arduino sensor measurements."""

    def __init__(self, history_limit: int = 60) -> None:
        if history_limit < 1:
            raise ValueError("history_limit must be positive")

        self._lock = RLock()
        self._history_limit = history_limit
        self._connected = False
        self._connection_error = None
        self._last_message_at = None

        self._sensors = {
            topic: {
                "data": None,
                "updated_at": None,
                "history": [],
            }
            for topic in MQTT_TOPICS
        }

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    def set_connection_status(
        self,
        connected: bool,
        error: str | None = None,
    ) -> None:
        """Update MQTT connection status safely."""
        with self._lock:
            self._connected = connected
            self._connection_error = error

    def update_sensor(
        self,
        topic: str,
        payload: dict[str, Any],
    ) -> None:
        """Store the latest sensor payload and its history."""
        if topic not in self._sensors:
            raise ValueError(f"Unsupported MQTT topic: {topic}")

        if not isinstance(payload, dict):
            raise ValueError("Sensor payload must be a JSON object")

        timestamp = self._timestamp()
        safe_payload = deepcopy(payload)

        with self._lock:
            sensor = self._sensors[topic]

            sensor["data"] = safe_payload
            sensor["updated_at"] = timestamp

            sensor["history"].append({
                "timestamp": timestamp,
                "data": safe_payload,
            })

            if len(sensor["history"]) > self._history_limit:
                sensor["history"].pop(0)

            self._last_message_at = timestamp

    def get_sensor(self, topic: str) -> dict[str, Any]:
        """Return one sensor's latest data and history."""
        with self._lock:
            if topic not in self._sensors:
                raise ValueError(f"Unsupported MQTT topic: {topic}")

            return deepcopy(self._sensors[topic])

    def get_snapshot(self) -> dict[str, Any]:
        """Return a complete snapshot suitable for JSON APIs."""
        with self._lock:
            return {
                "mqtt": {
                    "connected": self._connected,
                    "error": self._connection_error,
                    "last_message_at": self._last_message_at,
                },
                "sensors": deepcopy(self._sensors),
            }

    def get_all_sensors(self) -> dict[str, Any]:
        """Return all sensor records."""
        with self._lock:
            return deepcopy(self._sensors)
