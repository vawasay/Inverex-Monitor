import pytest
from pydantic import ValidationError

from app.database.repository import SQLiteRepository
from app.models.schemas import InverterReadings
from app.services.simulation import SimulationService


def test_reading_source_must_match_simulated_flag(tmp_path) -> None:
    repository = SQLiteRepository(tmp_path / "schema.db")
    repository.initialize()
    reading = SimulationService(repository).start()
    payload = reading.model_dump()
    payload["source"] = "hardware"

    with pytest.raises(ValidationError, match="simulated flag"):
        InverterReadings.model_validate(payload)


def test_reading_validates_supported_metric_ranges(tmp_path) -> None:
    repository = SQLiteRepository(tmp_path / "range.db")
    repository.initialize()
    reading = SimulationService(repository).start()
    payload = reading.model_dump()
    payload["battery_soc_pct"] = 101

    with pytest.raises(ValidationError):
        InverterReadings.model_validate(payload)
