import pytest

from app.communication.adapters import SimulatedInverterAdapter
from app.database.repository import SQLiteRepository
from app.services.simulation import SimulationService


def test_simulated_adapter_connection_polling_and_reconnect(tmp_path) -> None:
    repository = SQLiteRepository(tmp_path / "adapter.db")
    repository.initialize()
    adapter = SimulatedInverterAdapter(SimulationService(repository))

    with pytest.raises(RuntimeError, match="not connected"):
        adapter.latest_reading()

    initial = adapter.connect()
    assert adapter.connected
    assert initial.simulated

    updated = adapter.poll()
    assert updated.timestamp > initial.timestamp
    assert adapter.latest_reading().timestamp == updated.timestamp

    adapter.disconnect()
    assert not adapter.connected
    with pytest.raises(RuntimeError, match="not connected"):
        adapter.poll()

    reconnected = adapter.connect()
    assert adapter.connected
    assert reconnected.timestamp == updated.timestamp
