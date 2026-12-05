# SSD-Monitor

Read-only Windows 11 storage health, reliability, and event-correlation monitoring platform for internal and external SSDs (`C:`, `E:`, `F:`), powered by a **FastAPI** backend and **React + TypeScript + Vite** web UI.

## Key Principles

- **Strictly read-only**: Never writes to `E:` or `F:`, never modifies registry/partitions/filesystems, and never runs destructive repair tools.
- **Persistent hardware identity**: Tracks drives by non-zero serial number, USB PnP instance ID, or composite fingerprint—surviving `DiskNumber` and drive-letter changes.
- **Honest event correlation**: Separates confirmed device correlations from unmapped bus-level resets (`UASPStor` Event 129 on `RaidPort4`/`RaidPort9`).
- **NULL vs 0 SMART fidelity**: Missing SMART/temperature counters are stored as `NULL` and displayed as `N/A` (never `0`).
- **Browser-independent monitoring**: Background `MonitoringService` and `SchedulerService` run inside the FastAPI lifespan independently of open browser tabs.

## Quick Start

```powershell
# Start production web server (serves built frontend/dist on http://127.0.0.1:8000)
.\start_ssd_monitor.ps1

# Or start in dev mode (FastAPI on :8000 + Vite dev server on :5173)
.\start_ssd_monitor.ps1 -Dev

# Stop running SSD-Monitor processes
.\stop_ssd_monitor.ps1
```

## CLI Entry Points

```powershell
# Launch FastAPI + Uvicorn web server (default, 127.0.0.1:8000)
python main.py
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000

# Run background monitoring without HTTP server
python main.py --headless

# Run read-only hardware & event provider discovery check
python main.py --verify-discovery

# Generate immediate CSV and HTML health reports
python main.py --report-now
```

## Running Tests

```powershell
# Backend & core unit/integration tests
python -m pytest -v
python -m unittest discover -s tests -v

# Frontend typecheck, unit tests, and production build
cd frontend
npm run typecheck
npm test
npm run build
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Implementation](docs/IMPLEMENTATION.md)
- [Deployment & Operations](docs/DEPLOY.md)
- [Operational Runbook](docs/RUNBOOK.md)
- [Security & Threat Model](docs/SECURITY.md)
- [Health & Alerting](docs/ALERTS.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Test Results](docs/TEST_RESULTS.md)

## Branch Protection (`main`)

Recommended GitHub branch protection rules for `main`:

- **Require a pull request before merging** (at least 1 approving review, dismiss stale reviews on new commits).
- **Require status checks to pass before merging**:
  - Backend unit/integration tests (`python -m pytest -v` and `python -m unittest discover -s tests -v`)
  - Frontend typecheck, tests, and production build (`npm run typecheck`, `npm test`, `npm run build`)
- **Require conversation resolution before merging**.
- **Disallow force pushes** and **disallow branch deletions** on `main`.
