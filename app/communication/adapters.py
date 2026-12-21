from threading import RLock
from typing import Protocol

from app.models.schemas import InverterReadings
from app.services.simulation import SimulationService


class InverterAdapter(Protocol):
    @property
    def connected(self) -> bool: ...

    def connect(self) -> InverterReadings: ...

    def latest_reading(self) -> InverterReadings: ...

    def poll(self) -> InverterReadings: ...

    def disconnect(self) -> None: ...


class SimulatedInverterAdapter:
    """Adapter boundary for the simulator; it never accesses a serial device."""

    def __init__(self, simulation: SimulationService) -> None:
        self._simulation = simulation
        self._connected = False
        self._lock = RLock()

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    def connect(self) -> InverterReadings:
        with self._lock:
            reading = self._simulation.start()
            self._connected = True
            return reading

    def latest_reading(self) -> InverterReadings:
        with self._lock:
            if not self._connected:
                raise RuntimeError("The simulated adapter is not connected.")
            return self._simulation.current()

    def poll(self) -> InverterReadings:
        with self._lock:
            if not self._connected:
                raise RuntimeError("The simulated adapter is not connected.")
            return self._simulation.tick()

    def disconnect(self) -> None:
        with self._lock:
            self._connected = False
