# Implementation Details

## Module Inventory

### Foundation (`utils/` & `core/database.py`)
- `utils/powershell.py`: `run_powershell(script, timeout=15, parse_json=False) -> PSResult` executes PowerShell with `-NoProfile -NonInteractive -ExecutionPolicy Bypass`, `CREATE_NO_WINDOW`, UTF-8 output, and safe timeout handling.
- `utils/logger.py`: `setup_logging(log_dir)` configures rotating file handlers in `logs/application.log`, `logs/monitoring.log`, and `logs/error.log` (with `log_essential_error` always active).
- `utils/helpers.py`: UTC/local time conversion, byte formatting, safe numeric parsers, and `SingleInstanceLock` (Windows named mutex with localhost socket fallback).
- `utils/device_mapping.py`: `is_valid_serial`, `normalize_drive_letter`, `resolve_hardware_uid`, and `map_disk_to_volumes`.
- `core/database.py`: `DatabaseManager` using SQLite WAL mode (`PRAGMA journal_mode=WAL`), `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `threading.RLock`.

### Monitoring Workers (`core/`)
- `core/device_manager.py`: Read-only discovery via `Get-Disk`, `Get-PhysicalDisk`, `Get-Partition`, `Get-Volume`, `Win32_DiskDrive`, `Get-PnpDevice`, and `Win32_PnPSignedDriver`.
- `core/disk_monitor.py`: Per-disk isolated polling of operational status, health status, and target drive availability (`C:`, `E:`, `F:`).
- `core/event_monitor.py`: Probes registered Windows Event Log providers before querying (skipping missing `StorPort`/`Kernel-PnP` on Windows 11), tracks per-provider `RecordId` watermarks in `event_watermarks`, and runs `EventCorrelationEngine`.
- `core/usb_monitor.py`: Tracks USB arrival, removal, unexpected disappearance, re-enumeration, and `UASPStor` reset correlation.
- `core/smart_monitor.py`: Queries `Get-StorageReliabilityCounter` and `MSStorageDriver_FailurePredictData`, preserving `NULL` vs `0` and applying exponential backoff on unsupported USB bridges.
- `core/filesystem_monitor.py`: Read-only volume health and capacity polling via `Get-Volume`.

### Analysis, Alerts, Reports & Services (`core/` & `services/`)
- `core/health_analyzer.py`: 5-dimension `HealthAnalyzer` producing `DriveHealthReport`.
- `core/alert_manager.py`: `AlertManager` deduplicating alerts by `alert_key` with `first_seen`, `last_seen`, `total_count`, `time_window`, and `ACTIVE` / `ACKNOWLEDGED` / `RESOLVED` lifecycle.
- `core/report_generator.py`: `ReportGenerator` writing daily CSVs (`reports/daily/`) and self-contained Dark/Clean HTML reports (`reports/health/`), explicitly refusing writes to `E:` or `F:`.
- `services/monitoring_service.py`: Coordinates all 7 worker loops and pushes updates to `ui_queue`.
- `services/notification_service.py`: Windows toast notifications via PowerShell WinRT with silent fallback.
- `services/scheduler.py`: Daily maintenance/report scheduling and opt-in Windows Task Scheduler integration (`schtasks.exe`).

### UI & Entrypoint (`ui/` & `main.py`)
- `ui/dashboard.py`, `ui/drive_details.py`, `ui/event_history.py`, `ui/alerts.py`, `ui/settings.py`: Dark Technical Cockpit Tkinter/ttk interface (`#09090B` / `#18181B` / `#27272A`, `Segoe UI` + `Consolas`, zero emojis).
- `main.py`: CLI entrypoint supporting `--ui` (default), `--headless`, `--verify-discovery`, and `--report-now`, guarded by `SingleInstanceLock`.

---

## Database Schema Summary

| Table | Purpose | Key Constraints |
|---|---|---|
| `devices` | Persistent physical drive inventory | `hardware_uid PRIMARY KEY` |
| `volumes` | Logical partitions/volumes | `volume_uid PRIMARY KEY`, FK `hardware_uid` |
| `monitoring_snapshots` | Periodic availability/capacity/status | Indexed by `timestamp_utc`, `hardware_uid` |
| `windows_events` | Correlated & unmapped Windows events | `UNIQUE(provider, record_id)` |
| `usb_history` | USB arrival, removal, re-enumeration | Indexed by `timestamp_utc` |
| `smart_snapshots` | SMART & reliability counters (`NULL` preserved) | FK `hardware_uid` |
| `alerts` | Deduplicated grouped alerts | `alert_key UNIQUE` |
| `application_errors` | Isolated worker/application errors | Indexed by `timestamp_utc` |
| `config_history` | Configuration audit log | Auto-increment `id` |
| `event_watermarks` | Per-provider `last_record_id` | `provider PRIMARY KEY` |
