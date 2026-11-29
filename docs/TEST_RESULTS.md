# Test Results & Verification Report

## Summary

All backend, core, and frontend test suites, live read-only discovery checks, and report generation checks passed with exit code `0` after removing the obsolete Tkinter `ui/` layer and migrating `main.py` to the pure FastAPI + React/Vite web entry point.

| Check | Command | Result |
|---|---|---|
| Full Pytest Suite (Backend API + Core + Integration) | `python -m pytest -v` | **34 passed in 23.49s** |
| Core & Integration Unittest Suite | `python -m unittest discover -s tests -v` | **28 tests ran, 28 passed (OK)** in `0.336s` |
| Frontend Typecheck | `cd frontend && npm run typecheck` | **Exit 0** (0 errors) |
| Frontend Vitest Suite | `cd frontend && npm test` | **Test Files 1 passed (1), Tests 3 passed (3)** |
| Frontend Production Build | `cd frontend && npm run build` | **Exit 0** (`✓ 4582 modules transformed`, `✓ built in 6.20s`) |
| Live Hardware & Provider Discovery | `python main.py --verify-discovery` | **Exit 0** — 3 devices (`C:`, `E:`, `F:`), 5 volumes, 8 valid providers |
| Immediate Report Generation | `python main.py --report-now` | **Exit 0** — CSV + HTML reports generated in `reports/` |

---

## Event Provider Investigation Findings

On this Windows 11 host:
- Querying `Get-WinEvent -FilterHashtable @{ProviderName='StorPort'}` or `ProviderName='Kernel-PnP'` fails with **exit code 1** because those exact provider names are **not registered**.
- `EventMonitor.discover_valid_providers()` probes candidate providers via `Get-WinEvent -ListProvider` and skips unregistered providers safely.
- **Registered providers observed on this host (8):**
  - `disk`
  - `UASPStor`
  - `Microsoft-Windows-StorPort`
  - `Ntfs`
  - `Microsoft-Windows-Ntfs`
  - `storahci`
  - `stornvme`
  - `Microsoft-Windows-Kernel-PnP`

---

## Live Hardware Discovery Results (`python main.py --verify-discovery`)

- **Disk 0 (`C:` — `Windows`, NTFS)**:
  - Model: `SAMSUNG MZVL81T0HFLB-00BH1`
  - Bus: `NVMe`
  - Hardware UID: `SERIAL:0025_38F3_51C3_1859.` (`HIGH` confidence)
- **Disk 1 (`E:` — `Games SSD`, NTFS)**:
  - Model: `Cablet USB 3.1`
  - Bus: `USB` (VID `0BDA`, PID `9201`)
  - Hardware UID: `PNP:SCSI\DISK&VEN_CABLET&PROD_USB_3.1\7&1978EEA1&1&000000` (`MEDIUM` confidence)
- **Disk 2 (`F:` — `Hard Disk -  Movies`, NTFS)**:
  - Model: `cablet USB 3.0`
  - Bus: `USB` (VID `152D`, PID `0578`)
  - Hardware UID: `SERIAL:FD2025072800BD` (`HIGH` confidence)
- **Total volumes discovered**: `5` (`C:`, `E:`, `F:`, plus `SYSTEM` FAT32 and an unlettered NTFS recovery volume).

---

## FastAPI Endpoint & Web Migration Verification (`tests/test_backend_api.py`)

- `/api/v1/system/health`, `/api/v1/system/workers`, `/api/v1/system/discovery`
- `/api/v1/drives`, `/api/v1/drives/{hardware_uid}`, `/api/v1/volumes`, `/api/v1/health`
- `/api/v1/telemetry/smart/{hardware_uid}`, `/api/v1/telemetry/capacity/{hardware_uid}`, `/api/v1/telemetry/usb`
- `/api/v1/events` (pagination, filtering by `drive_letter`, `provider`, `event_id`, `severity`, `date_from`/`date_to`, sorting)
- `/api/v1/alerts`, `POST /api/v1/alerts/{alert_key}/acknowledge`, `POST /api/v1/alerts/{alert_key}/resolve` (including `404` for unknown `alert_key`)
- `/api/v1/reports`, `POST /api/v1/reports/generate`, `GET /api/v1/reports/download/{filename}` (including path-traversal rejection)
- `GET`/`PUT /api/v1/settings` (rejects `essential_error_logging=False` and `E:`/`F:` paths with `422`)
- Static `frontend/dist` SPA serving (`GET /`, `GET /alerts`, `GET /assets/app.js`, and `404` JSON on `/api/v1/does-not-exist`)
- Lifespan monitoring worker continuity (`start_services=True` starts 7 workers)

---

## Milestone 2 – Architecture Hardening & Web Validation (2026-11-29)

### Test Suites
- **Backend & Hardening (`python -m pytest -v`)**: **39 passed in 57.52s** (includes `tests/test_hardening.py`: duplicate `SingleInstanceLock`, `UNMAPPED` + `sort_by`/`sort_dir`/`search` event queries, settings cross-field & `E:`/`F:` path rejection, graceful worker/scheduler shutdown, and `stop_ssd_monitor.ps1` refusing to kill unrelated Python processes).
- **Frontend (`frontend/`)**:
  - `npm run typecheck` (`tsc --noEmit`): exit code `0`
  - `npm test` (`vitest run`): **4 passed** (`16.62s`) in `src/test/App.test.tsx` (covering all 5 views, loading/empty/error states, Event Explorer search/sort/numeric validation, and `SettingsUpdateResponse` unwrapping)
  - `npm run build` (`tsc -b && vite build`): `✓ built in 10.26s` (`dist/index.html`, `dist/assets/*.css`, `dist/assets/*.js`)

### Known Limitations
- **Browser Screenshots**: Chrome DevTools remote debugging (`DevToolsActivePort`) is not enabled on this host, so automated Chrome screenshots could not be captured by the browser automation agent. Production static serving (`http://127.0.0.1:8000/`) and all `/api/v1/*` endpoints were verified live against the running server.

### Final Regression & Chrome Verification (2026-11-29)
- **Backend & Regression (`python -m pytest -v`)**: **41 passed in 49.70s** (includes `test_overview_temperature_consistency_and_auditable_ntfs98_resolution` verifying Overview/Diagnostics temperature parity and idempotent auditable resolution of benign NTFS Event 98 alerts).
- **Frontend (`frontend/`)**: `npm run typecheck` (exit 0), `npm test` (**4 passed** in `9.71s`), `npm run build` (`✓ built in 7.51s`).
- **Live Chrome Verification (`1440x900` & `768x900`)**:
  - Temperatures match across Overview and Drive Diagnostics (`C: 43°C`, `E: 39°C`, `F: 31°C`).
  - All 3 historical benign `Microsoft-Windows-Ntfs Event 98` alerts safely moved to `RESOLVED` with `[AUTO-RESOLVED: Benign NTFS Event 98 volume healthy report]`; `8` genuine alerts remain `ACTIVE`.
  - Zero application console or network errors; 8 screenshots saved in `docs/screenshots/` and indexed in `docs/screenshots/README.md`.
