import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.communication.adapters import SimulatedInverterAdapter
from app.core import runtime
from app.database.repository import SQLiteRepository
from app.main import app
from app.services.simulation import SimulationService


@pytest.fixture
def client(tmp_path, monkeypatch):
    repository = SQLiteRepository(tmp_path / "api.db")
    repository.initialize()
    adapter = SimulatedInverterAdapter(SimulationService(repository))
    adapter.connect()

    monkeypatch.setattr(routes, "repository", repository)
    monkeypatch.setattr(routes, "adapter", adapter)
    monkeypatch.setattr(routes, "detect_serial_ports", lambda: ([], None))
    monkeypatch.setattr(runtime.settings, "simulation_mode", True)
    monkeypatch.setattr(runtime.settings, "simulation_interval_seconds", 5.0)
    test_client = TestClient(app)
    yield test_client
    adapter.disconnect()


def test_dashboard_health_and_monitoring_endpoints(client) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/static/dashboard.js").status_code == 200

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["hardware_communication_enabled"] is False

    status = client.get("/api/inverter/status")
    assert status.status_code == 200
    assert status.json()["source"] == "simulation"
    assert status.json()["simulated"] is True

    readings = client.get("/api/inverter/readings")
    assert readings.status_code == 200
    assert readings.json()["simulated"] is True
    assert readings.json()["battery_voltage_v"] > 0

    history = client.get("/api/inverter/history?hours=24&limit=10")
    assert history.status_code == 200
    assert history.json()["count"] == 1

    components = client.get("/api/inverter/components")
    assert components.status_code == 200
    assert {item["key"] for item in components.json()} == {
        "battery",
        "solar",
        "grid",
        "inverter",
        "load",
    }

    alerts = client.get("/api/inverter/alerts")
    assert alerts.status_code == 200
    assert alerts.json()["active_count"] == 0

    connection = client.get("/api/system/connection")
    assert connection.status_code == 200
    assert connection.json()["mode"] == "simulation"
    assert connection.json()["connected"] is True
    assert connection.json()["serial_ports"] == []


def test_api_validates_history_parameters_and_disabled_mode(client, monkeypatch) -> None:
    assert client.get("/api/inverter/history?hours=0").status_code == 422
    monkeypatch.setattr(routes.settings, "simulation_mode", False)
    response = client.get("/api/inverter/readings")
    assert response.status_code == 503
    assert "hardware communication is not configured" in response.json()["detail"]


def test_api_reports_unexpected_simulation_disconnect(client) -> None:
    routes.adapter.disconnect()

    connection = client.get("/api/system/connection")
    readings = client.get("/api/inverter/readings")

    assert connection.json()["connected"] is False
    assert "adapter is disconnected" in connection.json()["message"]
    assert readings.status_code == 503
    assert readings.json()["detail"] == "The simulation adapter is not connected."
