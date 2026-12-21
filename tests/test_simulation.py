import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from app.api.routes import inverter_alerts
from app.database.repository import SQLiteRepository
from app.models.schemas import SystemAlert
from app.services.simulation import SimulationService


class SimulationServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = SQLiteRepository(
            Path(self.temporary_directory.name) / "test-monitor.db"
        )
        self.repository.initialize()
        self.simulator = SimulationService(self.repository)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_readings_are_simulated_consistent_and_persisted(self) -> None:
        first = self.simulator.start()
        self.assertTrue(first.simulated)
        self.assertEqual(first.source, "simulation")
        self.assertEqual(first.timestamp.utcoffset(), timedelta(0))
        self.assertFalse(self.repository.insert_reading(first))
        self.assertEqual(len(self.repository.get_history(hours=24)), 1)
        self.assertIsNotNone(first.solar_generation_w)
        solar_generation = first.solar_generation_w
        assert solar_generation is not None
        self.assertGreater(solar_generation, 0)
        self.assertIsNotNone(first.pv_voltage_v)
        self.assertIsNotNone(first.pv_current_a)
        pv_voltage = first.pv_voltage_v
        pv_current = first.pv_current_a
        assert pv_voltage is not None and pv_current is not None
        self.assertAlmostEqual(
            pv_current,
            solar_generation / pv_voltage,
            places=2,
        )
        self.assertIsNotNone(first.battery_power_w)
        battery_power = first.battery_power_w
        assert battery_power is not None
        self.assertGreater(battery_power, 0)
        self.assertEqual(first.battery_charge_state, "charging")

        updated = first
        for _ in range(55):
            updated = self.simulator.tick()

        self.assertGreater(updated.timestamp, first.timestamp)
        self.assertTrue(
            any(alert.code == "SIM_PV_SHADING" for alert in updated.active_alerts)
        )
        self.assertEqual(len(self.repository.get_history(hours=24)), 56)
        self.assertEqual(self.repository.active_alert_count(), 1)

    def test_alert_and_reading_persistence_roll_back_together(self) -> None:
        reading = self.simulator.start().model_copy(
            update={
                "timestamp": datetime.now(timezone.utc) + timedelta(seconds=1),
                "active_alerts": [
                    SystemAlert(
                        timestamp=datetime.now(timezone.utc),
                        severity="warning",
                        code="SIM_TEST_ALERT",
                        message="Test alert",
                    )
                ],
            }
        )
        connection = sqlite3.connect(self.repository.database_path)
        try:
            with connection:
                connection.execute(
                    """
                    CREATE TRIGGER reject_test_alert
                    BEFORE INSERT ON system_alerts
                    BEGIN
                        SELECT RAISE(ABORT, 'test alert persistence failure');
                    END
                    """
                )
        finally:
            connection.close()

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.insert_reading(reading)

        self.assertEqual(len(self.repository.get_history(hours=24)), 1)
        self.assertEqual(self.repository.active_alert_count(), 0)

    def test_alert_timestamps_must_be_aware_and_are_normalized_to_utc(self) -> None:
        with self.assertRaises(ValidationError):
            SystemAlert(
                timestamp=datetime(2025, 1, 1),
                severity="warning",
                code="SIM_TEST_ALERT",
                message="Test alert",
            )

        alert = SystemAlert(
            timestamp=datetime(
                2025, 1, 1, 5, tzinfo=timezone(timedelta(hours=5))
            ),
            severity="warning",
            code="SIM_TEST_ALERT",
            message="Test alert",
        )
        self.assertEqual(alert.timestamp, datetime(2025, 1, 1, tzinfo=timezone.utc))

    def test_alert_endpoint_count_includes_alerts_beyond_recent_list(self) -> None:
        reading = self.simulator.start()
        timestamp = reading.timestamp + timedelta(seconds=1)
        alerts = [
            SystemAlert(
                timestamp=timestamp,
                severity="warning",
                code=f"SIM_TEST_{index:03d}",
                message="Test alert",
            )
            for index in range(101)
        ]
        self.repository.insert_reading(
            reading.model_copy(
                update={"timestamp": timestamp, "active_alerts": alerts}
            )
        )

        with patch("app.api.routes.repository", self.repository):
            response = inverter_alerts()

        self.assertEqual(len(response.alerts), 100)
        self.assertEqual(response.active_count, 101)

    def test_grid_interruption_is_recorded_as_a_simulated_alert(self) -> None:
        reading = self.simulator.start()
        for _ in range(100):
            reading = self.simulator.tick()

        self.assertFalse(reading.grid_available)
        self.assertIsNone(reading.grid_voltage_v)
        self.assertTrue(
            any(
                alert.code == "SIM_GRID_INTERRUPTION"
                for alert in reading.active_alerts
            )
        )

    def test_battery_can_transition_from_charging_to_discharging(self) -> None:
        reading = self.simulator.start()
        self.assertEqual(reading.battery_charge_state, "charging")

        for _ in range(390):
            reading = self.simulator.tick()

        self.assertEqual(reading.battery_charge_state, "discharging")
        self.assertIsNotNone(reading.battery_power_w)
        battery_power = reading.battery_power_w
        assert battery_power is not None
        self.assertLess(battery_power, 0)

    def test_battery_stops_charging_at_simulated_capacity(self) -> None:
        reading = self.simulator.start()
        for _ in range(600):
            if (
                reading.battery_soc_pct is not None
                and reading.battery_soc_pct >= 99.8
                and reading.battery_power_w == 0.0
            ):
                break
            reading = self.simulator.tick()

        self.assertIsNotNone(reading.battery_soc_pct)
        battery_soc = reading.battery_soc_pct
        assert battery_soc is not None
        self.assertGreaterEqual(battery_soc, 99.8)
        self.assertEqual(reading.battery_charge_state, "idle")
        self.assertEqual(reading.battery_power_w, 0.0)


if __name__ == "__main__":
    unittest.main()
