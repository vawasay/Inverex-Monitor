import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Generator

from app.models.schemas import ConnectionEvent, InverterReadings, SystemAlert

READING_COLUMNS = (
    "timestamp",
    "source",
    "solar_generation_w",
    "pv_voltage_v",
    "pv_current_a",
    "daily_solar_energy_kwh",
    "battery_voltage_v",
    "battery_current_a",
    "battery_temperature_c",
    "battery_soc_pct",
    "battery_power_w",
    "battery_charge_state",
    "grid_available",
    "grid_voltage_v",
    "grid_frequency_hz",
    "grid_power_w",
    "output_voltage_v",
    "output_frequency_hz",
    "load_power_w",
    "load_percent",
    "estimated_load_energy_kwh",
    "inverter_temperature_c",
    "operating_mode",
    "inverter_health",
)
OPTIONAL_READING_COLUMNS = set(READING_COLUMNS) - {"timestamp", "source"}
READINGS_TABLE_COLUMNS = """
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    source TEXT NOT NULL,
    solar_generation_w REAL,
    pv_voltage_v REAL,
    pv_current_a REAL,
    daily_solar_energy_kwh REAL,
    battery_voltage_v REAL,
    battery_current_a REAL,
    battery_temperature_c REAL,
    battery_soc_pct REAL,
    battery_power_w REAL,
    battery_charge_state TEXT,
    grid_available INTEGER,
    grid_voltage_v REAL,
    grid_frequency_hz REAL,
    grid_power_w REAL,
    output_voltage_v REAL,
    output_frequency_hz REAL,
    load_power_w REAL,
    load_percent REAL,
    estimated_load_energy_kwh REAL,
    inverter_temperature_c REAL,
    operating_mode TEXT,
    inverter_health TEXT
"""


class SQLiteRepository:
    def __init__(self, database_path: Path | str) -> None:
        path = Path(database_path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        self.database_path = path

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
            if schema_version > 3:
                raise RuntimeError(
                    f"Database schema version {schema_version} is newer than supported version 3."
                )
            connection.execute(
                f"""
                CREATE TABLE IF NOT EXISTS readings (
                    {READINGS_TABLE_COLUMNS}
                );
                """
            )
            self._migrate_nullable_readings(connection)
            connection.execute("DROP INDEX IF EXISTS idx_readings_timestamp")
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_readings_timestamp_unique
                    ON readings(timestamp)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS system_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    code TEXT NOT NULL,
                    message TEXT NOT NULL,
                    source TEXT NOT NULL,
                    active INTEGER NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_alerts_timestamp
                    ON system_alerts(timestamp)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_alerts_active
                    ON system_alerts(active)
                """
            )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_one_active_code
                    ON system_alerts(code) WHERE active = 1
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS connection_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    connected INTEGER NOT NULL,
                    message TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_connection_events_timestamp
                    ON connection_events(timestamp, id)
                """
            )
            connection.execute("PRAGMA user_version = 3")

    def insert_reading(self, reading: InverterReadings) -> bool:
        values = (
            reading.timestamp.isoformat(),
            reading.source,
            reading.solar_generation_w,
            reading.pv_voltage_v,
            reading.pv_current_a,
            reading.daily_solar_energy_kwh,
            reading.battery_voltage_v,
            reading.battery_current_a,
            reading.battery_temperature_c,
            reading.battery_soc_pct,
            reading.battery_power_w,
            reading.battery_charge_state,
            None
            if reading.grid_available is None
            else int(reading.grid_available),
            reading.grid_voltage_v,
            reading.grid_frequency_hz,
            reading.grid_power_w,
            reading.output_voltage_v,
            reading.output_frequency_hz,
            reading.load_power_w,
            reading.load_percent,
            reading.estimated_load_energy_kwh,
            reading.inverter_temperature_c,
            reading.operating_mode,
            reading.inverter_health,
        )
        columns = ", ".join(READING_COLUMNS)
        placeholders = ", ".join("?" for _ in values)
        with self._connect() as connection:
            cursor = connection.execute(
                f"""
                INSERT INTO readings ({columns})
                VALUES ({placeholders})
                ON CONFLICT(timestamp) DO NOTHING
                """,
                values,
            )
            if cursor.rowcount == 0:
                return False
            self._sync_active_alerts(connection, reading.active_alerts)
        return True

    def get_history(self, hours: int, limit: int = 1000) -> list[InverterReadings]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM (
                    SELECT * FROM readings
                    WHERE timestamp >= ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                ) ORDER BY timestamp ASC
                """,
                (cutoff, limit),
            ).fetchall()
        return [self._reading_from_row(row) for row in rows]

    def get_alerts(self, limit: int = 100) -> list[SystemAlert]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM system_alerts
                ORDER BY timestamp DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            SystemAlert(
                id=row["id"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                severity=row["severity"],
                code=row["code"],
                message=row["message"],
                source=row["source"],
                active=bool(row["active"]),
            )
            for row in rows
        ]

    def record_connection_event(self, event: ConnectionEvent) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO connection_events (timestamp, mode, connected, message)
                VALUES (?, ?, ?, ?)
                """,
                (
                    event.timestamp.isoformat(),
                    event.mode,
                    int(event.connected),
                    event.message,
                ),
            )

    def get_latest_connection_event(self) -> ConnectionEvent | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM connection_events
                ORDER BY timestamp DESC, id DESC
                LIMIT 1
                """
            ).fetchone()
        if row is None:
            return None
        return ConnectionEvent(
            id=row["id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            mode=row["mode"],
            connected=bool(row["connected"]),
            message=row["message"],
        )

    def delete_before(self, cutoff: datetime) -> tuple[int, int, int]:
        if cutoff.utcoffset() is None:
            raise ValueError("Retention cutoff must include a timezone.")
        cutoff_value = cutoff.astimezone(timezone.utc).isoformat()
        with self._connect() as connection:
            readings = connection.execute(
                "DELETE FROM readings WHERE timestamp < ?",
                (cutoff_value,),
            )
            alerts = connection.execute(
                "DELETE FROM system_alerts WHERE timestamp < ?",
                (cutoff_value,),
            )
            events = connection.execute(
                "DELETE FROM connection_events WHERE timestamp < ?",
                (cutoff_value,),
            )
            return readings.rowcount, alerts.rowcount, events.rowcount

    def active_alert_count(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM system_alerts WHERE active = 1"
            ).fetchone()
        return int(row["count"])

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(self.database_path, timeout=5)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout = 5000")
            yield connection
            connection.commit()
        except sqlite3.Error:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _migrate_nullable_readings(connection: sqlite3.Connection) -> None:
        columns = connection.execute("PRAGMA table_info(readings)").fetchall()
        if not any(
            column["name"] in OPTIONAL_READING_COLUMNS and column["notnull"]
            for column in columns
        ):
            return

        connection.execute("BEGIN IMMEDIATE")
        connection.execute(f"CREATE TABLE readings_migrated ({READINGS_TABLE_COLUMNS})")
        column_list = ", ".join(READING_COLUMNS)
        connection.execute(
            f"""
            INSERT INTO readings_migrated (id, {column_list})
            SELECT id, {column_list} FROM readings
            """
        )
        connection.execute("DROP TABLE readings")
        connection.execute("ALTER TABLE readings_migrated RENAME TO readings")

    @staticmethod
    def _sync_active_alerts(
        connection: sqlite3.Connection, alerts: list[SystemAlert]
    ) -> None:
        current_codes = {alert.code for alert in alerts}
        active_rows = connection.execute(
            "SELECT id, code FROM system_alerts WHERE active = 1"
        ).fetchall()
        for row in active_rows:
            if row["code"] not in current_codes:
                connection.execute(
                    "UPDATE system_alerts SET active = 0 WHERE id = ?",
                    (row["id"],),
                )

        for alert in alerts:
            existing = connection.execute(
                """
                SELECT id FROM system_alerts
                WHERE code = ? AND active = 1
                """,
                (alert.code,),
            ).fetchone()
            if existing is None:
                connection.execute(
                    """
                    INSERT INTO system_alerts (
                        timestamp, severity, code, message, source, active
                    ) VALUES (?, ?, ?, ?, ?, 1)
                    ON CONFLICT(code) WHERE active = 1 DO NOTHING
                    """,
                    (
                        alert.timestamp.isoformat(),
                        alert.severity,
                        alert.code,
                        alert.message,
                        alert.source,
                    ),
                )

    @staticmethod
    def _reading_from_row(row: sqlite3.Row) -> InverterReadings:
        return InverterReadings(
            timestamp=datetime.fromisoformat(row["timestamp"]),
            source=row["source"],
            simulated=row["source"] == "simulation",
            solar_generation_w=row["solar_generation_w"],
            pv_voltage_v=row["pv_voltage_v"],
            pv_current_a=row["pv_current_a"],
            daily_solar_energy_kwh=row["daily_solar_energy_kwh"],
            battery_voltage_v=row["battery_voltage_v"],
            battery_current_a=row["battery_current_a"],
            battery_temperature_c=row["battery_temperature_c"],
            battery_soc_pct=row["battery_soc_pct"],
            battery_power_w=row["battery_power_w"],
            battery_charge_state=row["battery_charge_state"],
            grid_available=(
                None
                if row["grid_available"] is None
                else bool(row["grid_available"])
            ),
            grid_voltage_v=row["grid_voltage_v"],
            grid_frequency_hz=row["grid_frequency_hz"],
            grid_power_w=row["grid_power_w"],
            output_voltage_v=row["output_voltage_v"],
            output_frequency_hz=row["output_frequency_hz"],
            load_power_w=row["load_power_w"],
            load_percent=row["load_percent"],
            estimated_load_energy_kwh=row["estimated_load_energy_kwh"],
            inverter_temperature_c=row["inverter_temperature_c"],
            operating_mode=row["operating_mode"],
            inverter_health=row["inverter_health"],
        )
