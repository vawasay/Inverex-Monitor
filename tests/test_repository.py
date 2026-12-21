import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.database.repository import OPTIONAL_READING_COLUMNS, READING_COLUMNS, SQLiteRepository
from app.models.schemas import ConnectionEvent
from app.services.simulation import SimulationService


def test_nullable_telemetry_round_trips_without_becoming_zero(tmp_path) -> None:
    repository = SQLiteRepository(tmp_path / "nullable.db")
    repository.initialize()
    simulation = SimulationService(repository)
    reading = simulation.start().model_copy(
        update={
            "timestamp": datetime.now(timezone.utc) + timedelta(seconds=1),
            **{column: None for column in OPTIONAL_READING_COLUMNS},
        }
    )

    assert repository.insert_reading(reading)
    stored = repository.get_history(hours=24)[-1]
    for column in OPTIONAL_READING_COLUMNS:
        assert getattr(stored, column) is None


def test_migration_preserves_existing_rows_and_allows_unknown_metrics(
    tmp_path,
) -> None:
    repository = SQLiteRepository(tmp_path / "legacy.db")
    repository.initialize()
    reading = SimulationService(repository).start()

    legacy_schema = """
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL,
        source TEXT NOT NULL,
        solar_generation_w REAL NOT NULL,
        pv_voltage_v REAL,
        pv_current_a REAL,
        daily_solar_energy_kwh REAL NOT NULL,
        battery_voltage_v REAL NOT NULL,
        battery_current_a REAL NOT NULL,
        battery_temperature_c REAL NOT NULL,
        battery_soc_pct REAL NOT NULL,
        battery_power_w REAL NOT NULL,
        battery_charge_state TEXT NOT NULL,
        grid_available INTEGER NOT NULL,
        grid_voltage_v REAL,
        grid_frequency_hz REAL,
        grid_power_w REAL NOT NULL,
        output_voltage_v REAL NOT NULL,
        output_frequency_hz REAL NOT NULL,
        load_power_w REAL NOT NULL,
        load_percent REAL NOT NULL,
        estimated_load_energy_kwh REAL NOT NULL,
        inverter_temperature_c REAL NOT NULL,
        operating_mode TEXT NOT NULL,
        inverter_health TEXT NOT NULL
    """
    columns = ", ".join(READING_COLUMNS)
    with sqlite3.connect(repository.database_path) as connection:
        connection.execute("DROP INDEX idx_readings_timestamp_unique")
        connection.execute("ALTER TABLE readings RENAME TO readings_backup")
        connection.execute(f"CREATE TABLE readings ({legacy_schema})")
        connection.execute(
            f"""
            INSERT INTO readings (id, {columns})
            SELECT id, {columns} FROM readings_backup
            """
        )
        connection.execute("DROP TABLE readings_backup")
        connection.execute("CREATE INDEX idx_readings_timestamp ON readings(timestamp)")
        connection.execute("PRAGMA user_version = 1")

    repository.initialize()

    migrated = repository.get_history(hours=24)[0]
    assert migrated.timestamp == reading.timestamp
    assert migrated.source == "simulation"
    with sqlite3.connect(repository.database_path) as connection:
        nullability = {
            row[1]: row[3]
            for row in connection.execute("PRAGMA table_info(readings)")
        }
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    assert all(nullability[column] == 0 for column in OPTIONAL_READING_COLUMNS)
    assert version == 3
    assert repository.insert_reading(
        migrated.model_copy(
            update={
                "timestamp": datetime.now(timezone.utc) + timedelta(seconds=1),
                "battery_voltage_v": None,
                "grid_available": None,
            }
        )
    )


def test_retention_deletes_only_rows_older_than_aware_cutoff(tmp_path) -> None:
    repository = SQLiteRepository(tmp_path / "retention.db")
    repository.initialize()
    base = SimulationService(repository).start()
    now = datetime.now(timezone.utc)
    old = base.model_copy(update={"timestamp": now - timedelta(days=3)})
    recent = base.model_copy(update={"timestamp": now - timedelta(days=1)})
    assert repository.insert_reading(old)
    assert repository.insert_reading(recent)
    repository.record_connection_event(
        ConnectionEvent(
            timestamp=now - timedelta(days=3),
            mode="simulation",
            connected=True,
            message="Old simulated connection",
        )
    )
    repository.record_connection_event(
        ConnectionEvent(
            timestamp=now - timedelta(days=1),
            mode="simulation",
            connected=False,
            message="Recent simulated disconnection",
        )
    )

    deleted_readings, deleted_alerts, deleted_events = repository.delete_before(
        now - timedelta(days=2)
    )

    assert (deleted_readings, deleted_alerts, deleted_events) == (1, 0, 1)
    latest_event = repository.get_latest_connection_event()
    assert latest_event is not None
    assert latest_event.message == "Recent simulated disconnection"
    history = repository.get_history(hours=24 * 7)
    assert [item.timestamp for item in history] == [
        recent.timestamp,
        base.timestamp,
    ]
    with pytest.raises(ValueError, match="timezone"):
        repository.delete_before(datetime(2025, 1, 1))
