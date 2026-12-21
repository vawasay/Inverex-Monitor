from types import SimpleNamespace
from unittest.mock import patch

from app.communication import serial_ports


def test_serial_port_detection_lists_devices_without_opening_them() -> None:
    port = SimpleNamespace(
        device="COM7",
        description="USB Serial Device",
        hwid="USB VID:PID=1234:5678",
    )
    with (
        patch.object(serial_ports, "_cached_at", None),
        patch.object(serial_ports, "_cached_result", None),
        patch(
            "app.communication.serial_ports.list_ports.comports",
            return_value=[port],
        ),
    ):
        ports, error = serial_ports.detect_serial_ports()

    assert error is None
    assert [item.model_dump() for item in ports] == [
        {
            "device": "COM7",
            "description": "USB Serial Device",
            "hardware_id": "USB VID:PID=1234:5678",
        }
    ]


def test_serial_port_detection_reports_enumeration_errors() -> None:
    with (
        patch.object(serial_ports, "_cached_at", None),
        patch.object(serial_ports, "_cached_result", None),
        patch(
            "app.communication.serial_ports.list_ports.comports",
            side_effect=OSError("enumeration failed"),
        ),
    ):
        ports, error = serial_ports.detect_serial_ports()

    assert ports == []
    assert error == "enumeration failed"


def test_serial_port_scan_cache_expires() -> None:
    port = SimpleNamespace(device="COM3", description="Adapter", hwid="USB")
    with (
        patch.object(serial_ports, "_cached_at", None),
        patch.object(serial_ports, "_cached_result", None),
        patch("app.communication.serial_ports.time.monotonic", side_effect=[0, 10, 31]),
        patch(
            "app.communication.serial_ports.list_ports.comports",
            return_value=[port],
        ) as enumerate_ports,
    ):
        first = serial_ports.detect_serial_ports()
        cached = serial_ports.detect_serial_ports()
        refreshed = serial_ports.detect_serial_ports()

    assert first[0][0].device == cached[0][0].device == refreshed[0][0].device
    assert enumerate_ports.call_count == 2
