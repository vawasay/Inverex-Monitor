import asyncio

from app.communication.adapters import SimulatedInverterAdapter
from app.core import runtime
from app.database.repository import SQLiteRepository
from app.main import app, lifespan
from app.services.simulation import SimulationService


def test_application_lifespan_connects_and_disconnects_simulation(
    tmp_path, monkeypatch
) -> None:
    repository = SQLiteRepository(tmp_path / "lifespan.db")
    adapter = SimulatedInverterAdapter(SimulationService(repository))
    monkeypatch.setattr("app.main.repository", repository)
    monkeypatch.setattr("app.main.adapter", adapter)
    monkeypatch.setattr(runtime.settings, "simulation_mode", True)
    monkeypatch.setattr(runtime.settings, "simulation_interval_seconds", 60.0)
    monkeypatch.setattr(runtime.settings, "data_retention_days", None)

    async def run_lifespan() -> None:
        async with lifespan(app):
            assert adapter.connected
            assert len(repository.get_history(hours=24)) == 1
        assert not adapter.connected
        latest_event = repository.get_latest_connection_event()
        assert latest_event is not None
        assert latest_event.mode == "simulation"
        assert not latest_event.connected

    asyncio.run(run_lifespan())
