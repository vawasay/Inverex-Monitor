# Contributing

Thanks for helping improve the Inverex Smart Inverter Monitor.

## Before contributing

- Keep all generated data clearly identified as simulation.
- Do not add guessed inverter protocols, serial settings, commands, or register
  addresses. Hardware support requires verified manufacturer documentation.
- Do not send configuration or control commands to an inverter.
- Keep `.env`, database files, virtual environments, and personal telemetry out
  of commits.
- Prefer focused changes that preserve existing behavior and document related
  configuration or API changes.

## Development setup

From the project root in PowerShell:

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

## Validation

Before submitting a change, run:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Tests should use temporary databases and mocked hardware discovery. Do not
require a physical inverter for the standard test suite.

## Pull requests

Describe the user-visible behavior, list validation performed, and call out
known limitations. For hardware-related changes, include references to the
verified manufacturer documentation and explicitly state what was and was not
tested on physical equipment.
