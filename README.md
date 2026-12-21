# Inverex Smart Inverter Monitor

A local FastAPI and SQLite application for exploring inverter, battery, solar,
grid, and load monitoring workflows. It includes a responsive dashboard,
historical charts, alerts, serial-device enumeration, and a deterministic
simulation service.

> **Safety and compatibility:** This release runs in simulation mode by
> default. The known Inverex model and its protocol have not been verified.
> The application never opens a serial port or sends a command to an inverter.
> Disabling simulation does not enable hardware mode.

## Features

- Dark responsive dashboard with automatically refreshed metric cards and
  Chart.js history visualizations.
- Internally consistent simulated solar, battery, grid, load, temperature, and
  warning readings. Every sample is marked `source: "simulation"` and
  `simulated: true`.
- FastAPI endpoints with Pydantic response validation and interactive Swagger
  documentation.
- SQLite persistence for timestamped readings and alert state, using UTC,
  unique reading timestamps, a versioned schema, and adapter connection
  transition events.
- Optional, explicitly configured database retention; it is disabled by
  default.
- PySerial COM-port listing, cached briefly to avoid repeatedly scanning
  devices during dashboard refreshes. Listing does not open a port.
- A simulated adapter boundary for future protocol-specific implementations.

## Screenshots

No screenshots are committed yet. Add reviewed dashboard screenshots here when
available; do not include personal data or real inverter telemetry without
permission.

## Architecture

```mermaid
flowchart LR
  Browser[Dashboard HTML CSS JavaScript] -->|HTTP JSON| API[FastAPI routes]
  API --> Adapter[Inverter adapter interface]
  Adapter --> Sim[Simulation service]
  Sim --> Repo[SQLite repository]
  API --> Ports[PySerial port enumeration]
  Repo --> DB[(SQLite database)]
```

The only implemented runtime adapter is the simulator. The serial enumeration
module is separate and does not provide a protocol driver.

```text
app/
  api/routes.py               HTTP API and validation
  communication/adapters.py  Adapter protocol and simulated adapter
  communication/serial_ports.py  Safe COM-port enumeration
  core/config.py              Environment-backed settings
  core/runtime.py             Shared repository and adapter instances
  database/repository.py      SQLite initialization, migration, readings, alerts, and connection events
  models/schemas.py           Validated reading and API models
  services/simulation.py      Sample readings and alerts
  static/                     Dashboard CSS and JavaScript
  templates/index.html        Dashboard structure
  main.py                     FastAPI lifespan, background tasks, health endpoint
tests/                        API, adapter, repository, serial, simulation tests
docs/                         Audit and testing documentation
```

## Technology stack

- Python 3.10+
- FastAPI, Pydantic Settings, Uvicorn
- SQLite (Python standard library)
- PySerial (serial-device enumeration only)
- HTML, CSS, JavaScript, and Chart.js (loaded from jsDelivr)
- pytest and FastAPI TestClient for development tests

Pymodbus is intentionally not installed because Modbus RTU support has not been
confirmed for the unknown inverter model.

## Installation and startup

Run from the workspace root in Windows PowerShell. The virtual environment is
created only when it does not already exist.

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the dashboard at <http://127.0.0.1:8000/>. API documentation is at
<http://127.0.0.1:8000/docs>; health is at <http://127.0.0.1:8000/health>.
Binding to `127.0.0.1` keeps the development server local to the computer.

For development auto-reload, add `--reload` to the Uvicorn command.

## Environment configuration

Copy `.env.example` to `.env`. `.env` is excluded from Git; do not put
credentials or personal information in it.

| Variable | Default | Valid values / purpose |
| --- | --- | --- |
| `APP_NAME` | `Inverex Inverter Monitor` | API title |
| `APP_ENV` | `development` | Environment label |
| `SIMULATION_MODE` | `true` | Start or pause simulated readings |
| `SIMULATION_INTERVAL_SECONDS` | `5` | Greater than 0 and at most 60 |
| `DATABASE_PATH` | `data/inverex_monitor.db` | SQLite path; relative paths resolve from project root |
| `DATA_RETENTION_DAYS` | empty | Unset disables deletion; set 1–3650 to prune older readings and alerts hourly |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` |

When `SIMULATION_MODE=false`, current-reading endpoints return HTTP 503 and the
dashboard reports monitoring paused. Hardware communication is still disabled.
Retention is off unless `DATA_RETENTION_DAYS` is explicitly configured.

## API

| Endpoint | Description |
| --- | --- |
| `GET /` | Dashboard |
| `GET /health` | App health, environment, simulation, and hardware-disabled state |
| `GET /api/inverter/status` | Current status, mode, health, and alert count |
| `GET /api/inverter/readings` | Latest normalized reading; unsupported values may be `null` |
| `GET /api/inverter/history?hours=24&limit=500` | UTC history; hours 1–168, limit 1–2000 |
| `GET /api/inverter/components` | Battery, solar, grid, inverter, and load summaries |
| `GET /api/inverter/alerts` | Recent alerts and total active-alert count |
| `GET /api/system/connection` | Operating mode, serial-device list, and scan diagnostics |

Swagger and the generated OpenAPI schema are available at `/docs` and
`/openapi.json`. Database request errors return HTTP 503 with a generic message;
details are logged by the application.

## Simulation

The simulator advances its internal sample by one minute at each configured
update interval. Values evolve consistently between samples and are persisted
with their timestamps. Solar generation follows a daylight curve; battery
state responds to surplus generation and load; scheduled sample warnings and
grid interruptions exercise dashboard states. These values are illustrative
and are not calibrated for any specific Inverex model, battery chemistry, or
electrical installation.

## Hardware integration requirements

Hardware integration is **not implemented or tested**. The serial endpoint
uses PySerial only to enumerate detected devices. It never opens a COM port,
probes an inverter, or writes data.

Before any hardware adapter is designed or enabled:

1. Identify the exact inverter model and obtain its manufacturer documentation.
2. Verify supported protocol, RS485 pinout, electrical isolation/grounding,
   and documented serial settings.
3. Confirm a documented read-only register map or vendor read-only protocol.
4. Validate wiring and adapter compatibility safely before connection.
5. Add a protocol-specific adapter and tests based on those verified facts.

Do not guess baud rate, parity, register addresses, commands, pinouts, or
Modbus compatibility. No physical inverter testing has been performed.

## Testing

Install development dependencies and run the complete suite:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

The automated tests use temporary SQLite databases and mocked serial
enumeration; they do not require or communicate with physical inverter
hardware. See [docs/testing.md](docs/testing.md) for coverage and manual checks.

## Troubleshooting

- **Port 8000 is in use:** Stop the Uvicorn instance in its own terminal, or
  choose a different local port. Do not terminate an unidentified process.
- **PowerShell blocks activation:** Activation is unnecessary; use the
  `.venv\Scripts\python.exe` commands above.
- **Import/dependency errors:** Install `requirements.txt` and run
  `python -m pip check` using the virtual-environment interpreter.
- **Database unavailable or locked:** Check the configured directory is
  writable and that no process is holding the database file.
- **Current readings return HTTP 503:** Check `SIMULATION_MODE` in `.env`.
  With simulation disabled, no adapter is configured to provide readings.
- **No serial device appears:** Check Windows Device Manager and the adapter
  driver. Enumeration does not validate wiring or inverter compatibility.
- **Charts are blank:** The page loads Chart.js from jsDelivr, so verify browser
  network access and inspect the browser console.
- **Data looks stale:** Verify the server and `/health`; readings are marked
  stale after three configured refresh intervals.

## Known limitations

- No verified Inverex model or communication protocol is available; hardware
  telemetry and physical hardware testing remain outstanding.
- Dashboard charts need an Internet connection for Chart.js CDN loading.
- No screenshot assets are included yet.
- This local development application is not packaged or deployed as a
  production internet-facing service.

## License

MIT. See [LICENSE](LICENSE).
