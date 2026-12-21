import logging
import threading
import time

from serial import SerialException
from serial.tools import list_ports

from app.models.schemas import SerialPortInfo

logger = logging.getLogger(__name__)
_CACHE_TTL_SECONDS = 30.0
_cache_lock = threading.Lock()
_cached_at: float | None = None
_cached_result: tuple[list[SerialPortInfo], str | None] | None = None


def detect_serial_ports() -> tuple[list[SerialPortInfo], str | None]:
    """Enumerate serial devices only; this deliberately never opens a port."""
    global _cached_at, _cached_result
    with _cache_lock:
        now = time.monotonic()
        if (
            _cached_result is not None
            and _cached_at is not None
            and now - _cached_at < _CACHE_TTL_SECONDS
        ):
            ports, error = _cached_result
            return [port.model_copy() for port in ports], error
        try:
            ports = [
                SerialPortInfo(
                    device=port.device,
                    description=port.description,
                    hardware_id=port.hwid,
                )
                for port in list_ports.comports()
            ]
            result = (ports, None)
        except (OSError, SerialException) as exc:
            logger.exception("Unable to enumerate serial ports")
            result = ([], str(exc))
        _cached_at = now
        _cached_result = result
        return [port.model_copy() for port in result[0]], result[1]
