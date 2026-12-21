# Testing

## Automated suite

Install development dependencies and run from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover:

- Simulation source labels, time progression, internal consistency, battery
  transitions, warnings, and persistence.
- Adapter connect, poll, disconnect, and reconnect behavior.
- SQLite nullable-value round trips, migration preservation, duplicate
  protection, atomic alert persistence, connection-event storage, and
  configured retention deletion.
- API homepage, health, monitoring endpoints, history validation, and disabled
  simulation responses using FastAPI TestClient.
- Serial-device enumeration, error reporting, and scan-cache expiry. The test
  provider is mocked; no serial device is opened.

Test databases reside in temporary directories. The suite does not inspect or
modify the configured application database.

## Manual application check

Start the application:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/`, `http://127.0.0.1:8000/docs`, and
`http://127.0.0.1:8000/health`. Confirm the dashboard explicitly indicates
simulation mode. Browser charts require access to the Chart.js CDN.

No physical inverter is needed or used for these checks. Do not treat
simulation or mocked serial discovery as hardware compatibility testing.
