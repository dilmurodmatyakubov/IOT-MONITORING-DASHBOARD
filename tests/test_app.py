
import pytest

import app as app_module
from sensor_store import SensorStore


class DummyMQTTService:
    def get_status(self):
        return {
            "invalid_messages": 0,
            "last_error": None,
        }


@pytest.fixture
def app_state(monkeypatch):
    store = SensorStore()
    mqtt_service = DummyMQTTService()

    monkeypatch.setattr(app_module, "sensor_store", store)
    monkeypatch.setattr(app_module, "mqtt_service", mqtt_service)

    app_module.app.config.update(TESTING=True)

    with app_module.app.test_client() as client:
        yield client, store


def test_flask_dashboard_available(app_state):
    client, _ = app_state

    response = client.get("/")

    assert response.status_code == 200
    assert b"Arduino IoT Monitoring Dashboard" in response.data


def test_health_endpoint(app_state):
    client, _ = app_state

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json()["status"] == "ok"


def test_empty_sensor_data(app_state):
    client, _ = app_state

    response = client.get("/api/sensors")

    assert response.status_code == 200

    data = response.get_json()

    assert data["sensors"]["arduino/thermo"]["data"] is None
    assert data["sensors"]["arduino/distance"]["data"] is None
    assert data["mqtt"]["connected"] is False


def test_sensor_json_response(app_state):
    client, store = app_state

    store.update_sensor(
        "arduino/thermo",
        {
            "temperature": 22.40,
            "humidity": 39.82,
        },
    )

    response = client.get("/api/sensors")

    assert response.status_code == 200

    data = response.get_json()
    thermo = data["sensors"]["arduino/thermo"]["data"]

    assert thermo["temperature"] == 22.40
    assert thermo["humidity"] == 39.82


def test_single_sensor_endpoint(app_state):
    client, store = app_state

    store.update_sensor(
        "arduino/knob",
        {
            "value": 50,
            "pressed": False,
        },
    )

    response = client.get("/api/sensors/knob")

    assert response.status_code == 200
    assert response.get_json()["sensor"]["data"]["value"] == 50


def test_unsupported_sensor_endpoint(app_state):
    client, _ = app_state

    response = client.get("/api/sensors/unknown")

    assert response.status_code == 404
    assert response.get_json()["error"] == "Unsupported sensor topic"


def test_mqtt_status_endpoint(app_state):
    client, store = app_state

    store.set_connection_status(True)

    response = client.get("/api/status")

    assert response.status_code == 200

    data = response.get_json()

    assert data["mqtt"]["connected"] is True
    assert data["diagnostics"]["invalid_messages"] == 0
