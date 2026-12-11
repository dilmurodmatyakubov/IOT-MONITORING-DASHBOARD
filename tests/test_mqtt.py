
from types import SimpleNamespace

import mqtt_service
from sensor_store import SensorStore, MQTT_TOPICS


class FakeMQTTClient:
    def __init__(self, *args, **kwargs):
        self.subscriptions = []
        self.reconnect_delays = None

    def reconnect_delay_set(self, min_delay, max_delay):
        self.reconnect_delays = (min_delay, max_delay)

    def subscribe(self, topic):
        self.subscriptions.append(topic)
        return mqtt_service.mqtt.MQTT_ERR_SUCCESS, len(self.subscriptions)


def create_service(monkeypatch):
    clients = []

    def fake_client_factory(*args, **kwargs):
        client = FakeMQTTClient(*args, **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(
        mqtt_service.mqtt,
        "Client",
        fake_client_factory,
    )

    store = SensorStore()
    service = mqtt_service.MQTTService(store)

    return service, store, clients[0]


def make_message(topic, payload):
    return SimpleNamespace(
        topic=topic,
        payload=payload,
    )


def test_valid_thermo_message(monkeypatch):
    service, store, _ = create_service(monkeypatch)

    message = make_message(
        "arduino/thermo",
        b'{"temperature":22.4,"humidity":39.8}',
    )

    service._on_message(None, None, message)

    sensor = store.get_sensor("arduino/thermo")

    assert sensor["data"]["temperature"] == 22.4
    assert sensor["data"]["humidity"] == 39.8
    assert len(sensor["history"]) == 1


def test_malformed_json_is_ignored(monkeypatch):
    service, store, _ = create_service(monkeypatch)

    message = make_message(
        "arduino/thermo",
        b'{"temperature":22.4',
    )

    service._on_message(None, None, message)

    assert store.get_sensor("arduino/thermo")["data"] is None
    assert service.invalid_messages == 1
    assert service.get_status()["last_error"] is not None


def test_non_object_json_is_ignored(monkeypatch):
    service, store, _ = create_service(monkeypatch)

    message = make_message(
        "arduino/thermo",
        b'[22.4, 39.8]',
    )

    service._on_message(None, None, message)

    assert store.get_sensor("arduino/thermo")["data"] is None
    assert service.invalid_messages == 1


def test_unsupported_topic_is_ignored(monkeypatch):
    service, store, _ = create_service(monkeypatch)

    message = make_message(
        "arduino/unknown",
        b'{"value":10}',
    )

    service._on_message(None, None, message)

    assert service.invalid_messages == 0
    assert store.get_all_sensors().keys() == set(MQTT_TOPICS)


def test_subscribes_to_all_arduino_topics(monkeypatch):
    service, store, client = create_service(monkeypatch)

    service._on_connect(
        client,
        None,
        {},
        0,
        None,
    )

    assert set(client.subscriptions) == set(MQTT_TOPICS)
    assert len(client.subscriptions) == 5
    assert store.get_snapshot()["mqtt"]["connected"] is True


def test_mqtt_disconnect_updates_status(monkeypatch):
    service, store, _ = create_service(monkeypatch)

    store.set_connection_status(True)

    service._on_disconnect(
        None,
        None,
        {},
        1,
        None,
    )

    assert store.get_snapshot()["mqtt"]["connected"] is False


def test_connection_error_updates_status(monkeypatch):
    service, store, client = create_service(monkeypatch)

    service._on_connect(
        client,
        None,
        {},
        5,
        None,
    )

    snapshot = store.get_snapshot()

    assert snapshot["mqtt"]["connected"] is False
    assert snapshot["mqtt"]["error"] is not None
    assert client.subscriptions == []
