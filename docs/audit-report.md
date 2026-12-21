# Engineering Audit Report

## Scope and safety boundary

The project was reviewed for backend/API behavior, dashboard rendering,
simulation, persistence, serial enumeration, configuration, testing, and
release documentation. The exact Inverex model and protocol are unknown, and no
physical inverter was available. No serial port was opened and no inverter
commands were sent.

## Findings addressed

- Nullable telemetry is represented as `null` rather than fabricated zeroes.
- SQLite initialization uses a schema version and migrates legacy non-null
  telemetry columns while preserving existing row IDs and readings. Schema
  version 3 also stores application adapter connection transitions.
- Optional, disabled-by-default retention allows a configured database age
  limit without deleting existing data by default.
- Battery charge/discharge output is limited by simulated state of charge, so
  the dashboard no longer shows charging above its modeled capacity.
- A protocol-neutral adapter boundary is explicit; only a simulator adapter is
  implemented.
- Serial enumeration reports failures and caches scans briefly; it still only
  lists devices.
- Dashboard values, states, and progress indicators handle missing telemetry.
- Automated coverage is extended to API routes, adapter lifecycle, migration,
  retention, and serial enumeration behavior.
- MIT license, contributor guidance, changelog, testing instructions, and
  release limitations are documented.

## Verification results

- Automated tests: **22 passed** with pytest in both the workspace and a clean
  temporary virtual environment installed from `requirements-dev.txt`.
- Dependency consistency: `pip check` reported no broken requirements.
- Python syntax/bytecode compilation: `compileall` completed successfully.
- Pylance workspace diagnostics: no diagnostics.
- Live FastAPI check: ran an isolated simulation instance at
  `127.0.0.1:8001`; homepage, health, all monitoring APIs, Swagger, OpenAPI,
  CSS, and JavaScript returned HTTP 200. Simulation timestamps advanced and
  status reported `source=simulation`, `simulated=true`, and hardware disabled.
- Port 8000 was already occupied by an existing Uvicorn process for this
  workspace. It was left untouched; the updated code was run and browser-tested
  on port 8001 with an isolated temporary database.
- Browser check: four charts rendered; no browser console or page errors during
  the final reload. Mobile navigation opened and closed, navigated to a section,
  and produced no horizontal overflow at a 390px viewport.
- Database check: isolated live SQLite database passed `integrity_check`, used
  schema version 3, persisted a connected simulation event, contained unique
  reading timestamps, and contained only simulation-sourced readings.
- Migration check: a temporary copy of the existing local database preserved
  all 491 readings and ID bounds through migration; integrity was `ok`, schema
  version became 3, and the connection-events table was created. The source
  database was not changed by this migration check.
- Performance smoke sample from the clean virtual environment: 40 sequential
  localhost reading requests averaged 4.84 ms (p95 4.95 ms; max 68.14 ms). The
  validation process used about 61 MiB working set. This is a local smoke
  sample, not a load or endurance benchmark.
- JavaScript CLI syntax check was not available because Node.js is not
  installed; browser execution and chart rendering were verified instead.
- Physical inverter compatibility: **not tested**; protocol remains
  unverified. No serial port was opened and no inverter commands were sent.

## Remaining limitations

- Hardware integration requires the exact model and verified manufacturer
  protocol/wiring documentation.
- Chart.js is loaded from a CDN, so charts require browser network access.
- The application has not been deployed or load-tested as an internet-facing
  production service.
- No dashboard screenshot has been committed.
