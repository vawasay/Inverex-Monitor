from fastapi import APIRouter, HTTPException, Query

from app.communication.serial_ports import detect_serial_ports
from app.core.config import settings
from app.core.runtime import adapter, repository
from app.models.schemas import (
    AlertsResponse,
    ComponentInfo,
    ConnectionStatus,
    HistoryResponse,
    InverterReadings,
    InverterStatus,
)

router = APIRouter()


def _current_reading() -> InverterReadings:
    if not settings.simulation_mode:
        raise HTTPException(
            status_code=503,
            detail="Simulation is disabled and hardware communication is not configured.",
        )
    try:
        return adapter.latest_reading()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="The simulation adapter is not connected.",
        ) from exc


@router.get("/api/inverter/status", response_model=InverterStatus, tags=["inverter"])
def inverter_status() -> InverterStatus:
    reading = _current_reading()
    return InverterStatus(
        timestamp=reading.timestamp,
        status=(
            "warning"
            if reading.inverter_health == "warning"
            else "online"
            if reading.inverter_health == "healthy"
            else "unavailable"
        ),
        source=reading.source,
        simulated=reading.simulated,
        operating_mode=reading.operating_mode,
        inverter_health=reading.inverter_health,
        active_alert_count=len(reading.active_alerts),
    )


@router.get(
    "/api/inverter/readings", response_model=InverterReadings, tags=["inverter"]
)
def inverter_readings() -> InverterReadings:
    return _current_reading()


@router.get(
    "/api/inverter/history", response_model=HistoryResponse, tags=["inverter"]
)
def inverter_history(
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=500, ge=1, le=2000),
) -> HistoryResponse:
    readings = repository.get_history(hours=hours, limit=limit)
    return HistoryResponse(period_hours=hours, count=len(readings), readings=readings)


@router.get(
    "/api/inverter/components",
    response_model=list[ComponentInfo],
    tags=["inverter"],
)
def inverter_components() -> list[ComponentInfo]:
    reading = _current_reading()
    return [
        ComponentInfo(
            key="battery",
            name="Battery",
            status=reading.battery_charge_state or "unavailable",
            metrics={
                "State of charge": reading.battery_soc_pct,
                "Voltage": reading.battery_voltage_v,
                "Current": reading.battery_current_a,
                "Temperature": reading.battery_temperature_c,
                "Power": reading.battery_power_w,
            },
        ),
        ComponentInfo(
            key="solar",
            name="Solar array",
            status=(
                "unavailable"
                if reading.solar_generation_w is None
                else "generating"
                if reading.solar_generation_w > 5
                else "standby"
            ),
            metrics={
                "PV voltage": reading.pv_voltage_v,
                "PV current": reading.pv_current_a,
                "Generation": reading.solar_generation_w,
                "Today": reading.daily_solar_energy_kwh,
            },
        ),
        ComponentInfo(
            key="grid",
            name="Utility grid",
            status=(
                "unavailable"
                if reading.grid_available is None
                else "available"
                if reading.grid_available
                else "offline"
            ),
            metrics={
                "Voltage": reading.grid_voltage_v,
                "Frequency": reading.grid_frequency_hz,
                "Power": reading.grid_power_w,
            },
        ),
        ComponentInfo(
            key="inverter",
            name="Inverter",
            status=reading.inverter_health or "unavailable",
            metrics={
                "Output voltage": reading.output_voltage_v,
                "Output frequency": reading.output_frequency_hz,
                "Temperature": reading.inverter_temperature_c,
                "Mode": reading.operating_mode,
            },
        ),
        ComponentInfo(
            key="load",
            name="Load",
            status="unavailable" if reading.load_power_w is None else "active",
            metrics={
                "Power": reading.load_power_w,
                "Load": reading.load_percent,
                "Estimated energy": reading.estimated_load_energy_kwh,
            },
        ),
    ]


@router.get(
    "/api/inverter/alerts", response_model=AlertsResponse, tags=["inverter"]
)
def inverter_alerts() -> AlertsResponse:
    alerts = repository.get_alerts()
    return AlertsResponse(
        active_count=repository.active_alert_count(),
        alerts=alerts,
    )


@router.get(
    "/api/system/connection",
    response_model=ConnectionStatus,
    tags=["system"],
)
def system_connection() -> ConnectionStatus:
    ports, scan_error = detect_serial_ports()
    return ConnectionStatus(
        mode="simulation" if settings.simulation_mode else "disabled",
        connected=adapter.connected,
        simulation_mode=settings.simulation_mode,
        refresh_interval_seconds=settings.simulation_interval_seconds,
        serial_ports=ports,
        serial_scan_error=scan_error,
        message=(
            "Displaying simulated readings. Serial devices are listed only; "
            "hardware communication is disabled."
            if settings.simulation_mode and adapter.connected
            else "Simulation is configured but its adapter is disconnected."
            if settings.simulation_mode
            else "Simulation is disabled. Hardware communication is not configured."
        ),
    )
