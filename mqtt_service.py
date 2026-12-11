
import json
import logging
from threading import Lock
from typing import Any

import paho.mqtt.client as mqtt

from sensor_store import SensorStore, MQTT_TOPICS


logger = logging.getLogger(__name__)


class MQTTService:
    """MQTT client for receiving Arduino sensor measurements."""

    def __init__(
        self,
        store: SensorStore,
        broker: str = "192.168.232.253",
        port: int = 1883,
        topics: list[str] | None = None,
    ) -> None:
        self.store = store
        self.broker = broker
        self.port = port
        self.topics = tuple(topics or MQTT_TOPICS)

        self._lock = Lock()
        self._started = False
        self.invalid_messages = 0
        self.last_error: str | None = None

        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="iot-monitoring-dashboard",
        )

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        # Retry automatically after temporary connection interruptions.
        self.client.reconnect_delay_set(
            min_delay=1,
            max_delay=30,
        )

    def start(self) -> None:
        """Start MQTT connection and network loop."""
        with self._lock:
            if self._started:
                return
            self._started = True

        try:
            self.client.connect_async(
                self.broker,
                self.port,
                keepalive=60,
            )
            self.client.loop_start()

            logger.info(
                "Starting MQTT connection to %s:%s",
                self.broker,
                self.port,
            )

        except Exception as exc:
            with self._lock:
                self._started = False

            self.store.set_connection_status(
                False,
                str(exc),
            )
            raise

    def stop(self) -> None:
        """Stop the MQTT client cleanly."""
        with self._lock:
            if not self._started:
                return
            self._started = False

        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()
            self.store.set_connection_status(False)

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        """Subscribe to all sensor topics after connection."""
        if reason_code != 0:
            error = f"MQTT connection rejected: {reason_code}"
            self.store.set_connection_status(False, error)
            logger.error(error)
            return

        self.store.set_connection_status(True)
        logger.info("Connected to MQTT broker")

        for topic in self.topics:
            result, message_id = client.subscribe(topic)

            if result != mqtt.MQTT_ERR_SUCCESS:
                logger.error("Subscription failed: %s", topic)
            else:
                logger.info("Subscribed to %s", topic)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        """Update connection status after disconnection."""
        connected = False

        error = None
        if reason_code != 0:
            error = f"MQTT disconnected: {reason_code}"

        self.store.set_connection_status(
            connected,
            error,
        )

        logger.warning("MQTT connection closed: %s", reason_code)

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        """Decode and safely store an incoming sensor message."""
        if message.topic not in self.topics:
            logger.warning("Unsupported MQTT topic: %s", message.topic)
            return

        try:
            raw_payload = message.payload.decode("utf-8")
            payload = json.loads(raw_payload)

            if not isinstance(payload, dict):
                raise ValueError("Payload must be a JSON object")

            self.store.update_sensor(
                message.topic,
                payload,
            )

            logger.debug(
                "Sensor data received from %s",
                message.topic,
            )

        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValueError,
            TypeError,
        ) as exc:
            with self._lock:
                self.invalid_messages += 1
                self.last_error = str(exc)

            logger.warning(
                "Invalid MQTT message on %s: %s",
                message.topic,
                exc,
            )

    def get_status(self) -> dict[str, Any]:
        """Return MQTT connection and message diagnostics."""
        with self._lock:
            return {
                "invalid_messages": self.invalid_messages,
                "last_error": self.last_error,
            }
