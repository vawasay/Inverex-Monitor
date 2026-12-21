from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReadingSource = Literal["simulation", "hardware"]

def _normalize_timestamp(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone.")
    return value.astimezone(timezone.utc)


class SystemAlert(BaseModel):
    id: int | None = None
    timestamp: datetime
    severity: Literal["info", "warning", "critical"]
    code: str
    message: str
    source: ReadingSource = "simulation"
    active: bool = True

    @field_validator("timestamp")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return _normalize_timestamp(value)


class InverterReadings(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    timestamp: datetime
    source: ReadingSource = "simulation"
    simulated: bool = True
    solar_generation_w: float | None = Field(ge=0)
    pv_voltage_v: float | None = Field(ge=0)
    pv_current_a: float | None = Field(ge=0)
    daily_solar_energy_kwh: float | None = Field(ge=0)
    battery_voltage_v: float | None = Field(gt=0)
    battery_current_a: float | None
    battery_temperature_c: float | None = Field(ge=0)
    battery_soc_pct: float | None = Field(ge=0, le=100)
    battery_power_w: float | None
    battery_charge_state: Literal["charging", "discharging", "idle"] | None
    grid_available: bool | None
    grid_voltage_v: float | None = Field(gt=0)
    grid_frequency_hz: float | None = Field(gt=0)
    grid_power_w: float | None = Field(ge=0)
    output_voltage_v: float | None = Field(gt=0)
    output_frequency_hz: float | None = Field(gt=0)
    load_power_w: float | None = Field(ge=0)
    load_percent: float | None = Field(ge=0, le=100)
    estimated_load_energy_kwh: float | None = Field(ge=0)
    inverter_temperature_c: float | None = Field(ge=0)
    operating_mode: str | None
    inverter_health: Literal["healthy", "warning"] | None
    active_alerts: list[SystemAlert] = Field(default_factory=list)

    @model_validator(mode="after")
    def source_matches_simulation_flag(self) -> "InverterReadings":
        if self.simulated != (self.source == "simulation"):
            raise ValueError("The simulated flag must match the reading source.")
        return self

    @field_validator("timestamp")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return _normalize_timestamp(value)


class InverterStatus(BaseModel):
    timestamp: datetime
    status: Literal["online", "warning", "unavailable"]
    source: ReadingSource = "simulation"
    simulated: bool = True
    operating_mode: str | None
    inverter_health: Literal["healthy", "warning"] | None
    active_alert_count: int = Field(ge=0)

    @model_validator(mode="after")
    def source_matches_simulation_flag(self) -> "InverterStatus":
        if self.simulated != (self.source == "simulation"):
            raise ValueError("The simulated flag must match the status source.")
        return self


class ComponentInfo(BaseModel):
    key: str
    name: str
    status: str
    metrics: dict[str, str | int | float | bool | None]


class HistoryResponse(BaseModel):
    period_hours: int
    count: int
    readings: list[InverterReadings]


class AlertsResponse(BaseModel):
    active_count: int
    alerts: list[SystemAlert]


class SerialPortInfo(BaseModel):
    device: str
    description: str
    hardware_id: str | None = None


class ConnectionEvent(BaseModel):
    id: int | None = None
    timestamp: datetime
    mode: Literal["simulation", "hardware", "disabled"]
    connected: bool
    message: str

    @field_validator("timestamp")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return _normalize_timestamp(value)


class ConnectionStatus(BaseModel):
    mode: Literal["simulation", "hardware", "disabled"]
    connected: bool
    simulation_mode: bool
    refresh_interval_seconds: float
    hardware_communication_enabled: Literal[False] = False
    serial_ports: list[SerialPortInfo]
    serial_scan_error: str | None = None
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    environment: str
    simulation_mode: bool
    hardware_communication_enabled: Literal[False] = False
