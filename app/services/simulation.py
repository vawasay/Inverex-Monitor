import math
import random
import threading
from datetime import datetime, timedelta, timezone

from app.database.repository import SQLiteRepository
from app.models.schemas import InverterReadings, SystemAlert


class SimulationService:
    """Produces internally consistent demo readings without touching hardware."""

    def __init__(self, repository: SQLiteRepository) -> None:
        self._repository = repository
        self._lock = threading.RLock()
        self._random = random.Random(20261221)
        self._tick_count = 0
        self._simulation_time = datetime.now().astimezone().replace(
            hour=11, minute=30, second=0, microsecond=0
        )
        self._battery_soc = 76.0
        self._daily_solar_kwh = 3.1
        self._daily_load_kwh = 4.4
        self._reading: InverterReadings | None = None

    def start(self) -> InverterReadings:
        with self._lock:
            if self._reading is None:
                self._reading = self._make_reading()
            return self._reading.model_copy(deep=True)

    def tick(self) -> InverterReadings:
        with self._lock:
            self._tick_count += 1
            previous_day = self._simulation_time.date()
            self._simulation_time += timedelta(minutes=1)
            if self._simulation_time.date() != previous_day:
                self._daily_solar_kwh = 0.0
                self._daily_load_kwh = 0.0
            self._reading = self._make_reading()
            return self._reading.model_copy(deep=True)

    def current(self) -> InverterReadings:
        with self._lock:
            if self._reading is None:
                raise RuntimeError("The simulation service has not started.")
            return self._reading.model_copy(deep=True)

    def _make_reading(self) -> InverterReadings:
        timestamp = datetime.now(timezone.utc)
        minute_of_day = self._simulation_time.hour * 60 + self._simulation_time.minute
        daylight = (
            max(0.0, math.sin(math.pi * (minute_of_day - 360) / 720))
            if 360 <= minute_of_day <= 1080
            else 0.0
        )
        warning_phase = self._tick_count % 90
        sample_warning = 12 <= warning_phase <= 14 or 55 <= warning_phase <= 57
        cloud_factor = (
            0.46
            if sample_warning
            else 0.82 + 0.13 * math.sin(self._tick_count / 5)
        )
        solar_power = max(
            0.0,
            2600 * daylight * cloud_factor + self._random.uniform(-35, 35),
        )
        solar_power = round(solar_power, 1)
        pv_voltage = round(300 + self._random.uniform(-5, 5), 1) if solar_power > 5 else 0.0
        pv_current = round(solar_power / pv_voltage, 2) if pv_voltage else 0.0

        outage_phase = self._tick_count % 240
        grid_available = not 100 <= outage_phase <= 106
        load_power = round(
            1050
            + 240 * math.sin(self._tick_count / 7)
            + self._random.uniform(-95, 95),
            1,
        )
        battery_priority = (
            16 * 60 <= minute_of_day < 20 * 60 or not grid_available
        )
        surplus = solar_power - load_power
        battery_power = 0.0
        if surplus > 0:
            charge_limit = max(0.0, (99.9 - self._battery_soc) * 3000)
            battery_power = (
                min(surplus * 0.84, 1800.0, charge_limit)
                if charge_limit > 30
                else 0.0
            )
            grid_power = 0.0
        elif battery_priority:
            discharge_limit = max(0.0, (self._battery_soc - 10.0) * 3000)
            battery_power = (
                -min(abs(surplus) * 0.92, 1400.0, discharge_limit)
                if discharge_limit > 30
                else 0.0
            )
            grid_power = (
                max(0.0, abs(surplus) - abs(battery_power))
                if grid_available
                else 0.0
            )
        else:
            grid_power = max(0.0, -surplus) if grid_available else 0.0

        self._battery_soc = min(
            99.9,
            max(
                10.0,
                self._battery_soc
                + battery_power * 60 / (5000 * 3600) * 100,
            ),
        )
        self._daily_solar_kwh += solar_power * 60 / 3_600_000
        self._daily_load_kwh += load_power * 60 / 3_600_000

        battery_voltage = round(
            48.0 + self._battery_soc * 0.05 + (0.25 if battery_power > 30 else 0),
            2,
        )
        battery_current = round(battery_power / battery_voltage, 2)
        battery_state = (
            "charging"
            if battery_power > 30
            else "discharging"
            if battery_power < -30
            else "idle"
        )
        inverter_temperature = round(
            35 + load_power / 5000 * 20 + self._random.uniform(-0.7, 0.7), 1
        )
        battery_temperature = round(
            24 + abs(battery_current) * 0.12 + self._random.uniform(-0.3, 0.3),
            1,
        )
        alerts: list[SystemAlert] = []
        if not grid_available:
            alerts.append(
                SystemAlert(
                    timestamp=timestamp,
                    severity="warning",
                    code="SIM_GRID_INTERRUPTION",
                    message="Simulated grid interruption; inverter is using battery and solar.",
                )
            )
        if sample_warning:
            alerts.append(
                SystemAlert(
                    timestamp=timestamp,
                    severity="warning",
                    code="SIM_PV_SHADING",
                    message="Demo advisory: temporary PV shading is being simulated.",
                )
            )
        if self._battery_soc <= 20:
            alerts.append(
                SystemAlert(
                    timestamp=timestamp,
                    severity="warning",
                    code="SIM_BATTERY_LOW",
                    message="Simulated battery state of charge is low.",
                )
            )
        if inverter_temperature >= 60:
            alerts.append(
                SystemAlert(
                    timestamp=timestamp,
                    severity="warning",
                    code="SIM_TEMPERATURE_HIGH",
                    message="Simulated inverter temperature is elevated.",
                )
            )

        operating_mode = (
            "Solar + Battery Charging"
            if battery_power > 30
            else "Battery + Solar"
            if battery_power < -30 and solar_power > 5
            else "Battery"
            if battery_power < -30
            else "Grid + Solar"
            if grid_power > 30 and solar_power > 5
            else "Grid"
            if grid_power > 30
            else "Solar"
            if solar_power > 5
            else "Unavailable"
            if not grid_available
            else "Grid"
        )
        reading = InverterReadings(
            timestamp=timestamp,
            source="simulation",
            simulated=True,
            solar_generation_w=solar_power,
            pv_voltage_v=pv_voltage,
            pv_current_a=pv_current,
            daily_solar_energy_kwh=round(self._daily_solar_kwh, 2),
            battery_voltage_v=battery_voltage,
            battery_current_a=battery_current,
            battery_temperature_c=battery_temperature,
            battery_soc_pct=round(self._battery_soc, 1),
            battery_power_w=round(battery_power, 1),
            battery_charge_state=battery_state,
            grid_available=grid_available,
            grid_voltage_v=round(230 + self._random.uniform(-2.5, 2.5), 1)
            if grid_available
            else None,
            grid_frequency_hz=round(50 + self._random.uniform(-0.08, 0.08), 2)
            if grid_available
            else None,
            grid_power_w=round(grid_power, 1),
            output_voltage_v=round(230 + self._random.uniform(-1.5, 1.5), 1),
            output_frequency_hz=round(50 + self._random.uniform(-0.04, 0.04), 2),
            load_power_w=load_power,
            load_percent=round(load_power / 5000 * 100, 1),
            estimated_load_energy_kwh=round(self._daily_load_kwh, 2),
            inverter_temperature_c=inverter_temperature,
            operating_mode=operating_mode,
            inverter_health="warning" if alerts else "healthy",
            active_alerts=alerts,
        )
        self._repository.insert_reading(reading)
        return reading
