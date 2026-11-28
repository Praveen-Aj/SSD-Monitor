# Implementation Details

## Module Inventory

### Foundation (`utils/` & `core/database.py`)
- `utils/powershell.py`: `run_powershell(script, timeout=15, parse_json=False) -> PSResult` executes PowerShell with `-NoProfile -NonInteractive -ExecutionPolicy Bypass`, `CREATE_NO_WINDOW`, UTF-8 output, and safe timeout handling.
- `utils/logger.py`: `setup_logging(log_dir)` configures rotating file handlers in `logs/application.log`, `logs/monitoring.log`, and `logs/error.log` (with `log_essential_error` always active).
- `utils/helpers.py`: UTC/local time conversion, byte formatting, safe numeric parsers, and `SingleInstanceLock`.
- `utils/device_mapping.py`: `is_valid_serial`, `normalize_drive_letter`, `resolve_hardware_uid`, and `map_disk_to_volumes`.
- `core/database.py`: `DatabaseManager` using SQLite WAL mode (`PRAGMA journal_mode=WAL`), `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, `threading.RLock`, versioned `schema_migrations`, and paginated/history query helpers (`get_events_paginated`, `get_smart_history`, `get_snapshot_history`, `get_usb_history`).

### Monitoring Workers (`core/` & `services/`)
- `core/device_manager.py`: Read-only discovery via `Get-Disk`, `Get-PhysicalDisk`, `Get-Partition`, `Get-Volume`, `Win32_DiskDrive`, `Get-PnpDevice`, and `Win32_PnPSignedDriver`.
- `core/disk_monitor.py`: Per-disk isolated polling of operational status, health status, and target drive availability (`C:`, `E:`, `F:`).
- `core/event_monitor.py`: Probes registered Windows Event Log providers before querying (skipping missing `StorPort`/`Kernel-PnP` on Windows 11), tracks per-provider `RecordId` watermarks in `event_watermarks`, and runs `EventCorrelationEngine`.
- `core/usb_monitor.py`: Tracks USB arrival, removal, unexpected disappearance, re-enumeration, and `UASPStor` reset correlation.
- `core/smart_monitor.py`: Queries `Get-StorageReliabilityCounter` and `MSStorageDriver_FailurePredictData`, preserving `NULL` vs `0` and applying exponential backoff on unsupported USB bridges.
- `core/filesystem_monitor.py`: Read-only volume health and capacity polling via `Get-Volume`.
- `services/monitoring_service.py`: Coordinates all 7 worker loops, exposes `get_worker_status()`, and deduplicates repeated consecutive worker error logs.
- `services/notification_service.py`: Windows toast notifications via PowerShell WinRT with silent fallback.
- `services/scheduler.py`: Daily maintenance/report scheduling and opt-in Windows Task Scheduler integration (`schtasks.exe`).

### FastAPI Backend (`backend/` & `main.py`)
- `backend/app.py`: `create_app()` with `lifespan` (starting/stopping `MonitoringService` and `SchedulerService`), localhost CORS, request/error logging middleware, and static SPA serving of `frontend/dist`.
- `backend/schemas.py`: Pydantic v2 request/response models with strict validation (refuses `E:`/`F:` paths and `essential_error_logging=False`).
- `backend/routes/system.py`: `/api/v1/system/health`, `/api/v1/system/workers`, `/api/v1/system/discovery`, `/api/v1/system/refresh`.
- `backend/routes/drives.py`: `/api/v1/drives`, `/api/v1/drives/{hardware_uid}`, `/api/v1/volumes`, `/api/v1/health`.
- `backend/routes/telemetry.py`: `/api/v1/telemetry/smart/{hardware_uid}`, `/api/v1/telemetry/capacity/{hardware_uid}`, `/api/v1/telemetry/usb`.
- `backend/routes/events.py`: `/api/v1/events` (paginated, filterable, sortable).
- `backend/routes/alerts.py`: `/api/v1/alerts`, `POST /api/v1/alerts/{alert_key}/acknowledge`, `POST /api/v1/alerts/{alert_key}/resolve`.
- `backend/routes/reports.py`: `/api/v1/reports`, `POST /api/v1/reports/generate`, `GET /api/v1/reports/download/{filename}` (path-traversal guarded).
- `backend/routes/settings.py`: `GET`/`PUT /api/v1/settings` with `config_history` audit logging and live interval updates.
- `main.py`: Pure web/headless CLI entry point (`--web` default, `--headless`, `--verify-discovery`, `--report-now`) with `SingleInstanceLock` and zero `tkinter` imports.

### React + TypeScript + Vite Frontend (`frontend/`)
- `frontend/src/api/client.ts` & `frontend/src/types/api.ts`: Typed API client and interfaces.
- `frontend/src/components/`: `FloatingNav`, `BezelCard`, `HapticButton`, `StatePrimitives`, `TelemetryChart`.
- `frontend/src/views/`: `OverviewView`, `DriveDiagnosticsView`, `EventExplorerView`, `AlertsView`, `SettingsReportsView`.
- Pure-JS Tailwind CSS v3 (`tailwindcss@^3.4.17`) + WASM Rollup/esbuild (`@rollup/wasm-node`, `esbuild-wasm`) for Windows Application Control compatibility.
