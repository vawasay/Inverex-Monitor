# Changelog

Notable project changes are recorded here.

## 0.1.0 - 2026-12-21

### Added

- Responsive monitoring dashboard with simulated live readings and charts.
- FastAPI endpoints for status, readings, history, alerts, components, and
  serial-device discovery.
- SQLite persistence, versioned nullable-telemetry migration, and opt-in
  retention, including adapter connection-event storage.
- Adapter interface with a simulation-only implementation.
- API, adapter, repository, serial-discovery, and simulation tests.
- MIT license and GitHub contribution/testing documentation.

### Safety

- Hardware communication remains disabled; no Inverex protocol or physical
  connection is claimed or assumed.
