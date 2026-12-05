# Improvement PRP — SSD-Monitor (13-Layer Hardening & QA Remediation)

**Target**: `c:\Users\Praveen\Downloads\Python Scripts\SSD-Monitor`  
**Audit Reference**: `docs/AUDIT-13.md`  
**QA Reference**: `test-report/black-box-qa-report.md`

---

## 1. Scope & Applicability
- **In Scope**: `L01` Frontend, `L02` API, `L03` Database, `L05` Local Lifecycle, `L06` Local Compute, `L07` CI/CD, `L08` Security, `L10` Cache Headers, `L11` Internal Concurrency, `L12` Observability, `L13` Availability & Recovery.
- **N/A (Preserved as N/A)**: Cloud hosting/containers, Redis/Arq, multi-tenant auth/RLS, LLM gateway/evals/quotas.
- **Hard Constraints**: Keep all data, logs, DB, and reports strictly on `C:`; never write to `E:` or `F:`; preserve `NULL`/unavailable metrics as `N/A` or `UNKNOWN` (never coerce to `0` or `"HEALTHY"`).

---

## 2. Owned-Path Tasks & WIRING Targets

### Phase 1 — Lifecycle, Security & Concurrency
- **Lifecycle (`start_ssd_monitor.ps1`, `stop_ssd_monitor.ps1`, `install_shortcut.ps1`)**:
  - `stop_ssd_monitor.ps1`: Query `Get-NetTCPConnection -LocalPort $BackendPort -State Listen` across all addresses; resolve process tree; report explicit elevation error if `CommandLine` is inaccessible; verify port release and exit non-zero if still listening.
  - `start_ssd_monitor.ps1`: Record listening `backend_pid` + `launcher_pid` in `data/ssd_monitor.pid` after health check passes.
  - `install_shortcut.ps1`: Validate target script exists; surface startup failures cleanly.
- **Security (`services/notification_service.py`, `backend/app.py`, `main.py`)**:
  - `services/notification_service.py`: Replace `@" ... "@` expandable here-string with single-quoted `@' ... '@` (and strip `@'`/`"@`) to prevent `$()`/backtick PowerShell injection.
  - `backend/app.py`: Add `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`; set `allow_credentials=False` in CORS.
  - `main.py`: Require `--allow-remote` if `--host` is non-loopback.
- **Concurrency (`core/alert_manager.py`, `services/monitoring_service.py`, `core/report_generator.py`, `backend/routes/reports.py`, `backend/routes/system.py`)**:
  - `core/alert_manager.py`: Add `threading.RLock()` guarding `_alerts`, plus public `exists(alert_key)` / `acknowledge()` / `resolve()` methods.
  - `services/monitoring_service.py`: Add `_run_once_lock` / `_refresh_lock` for single-flight `run_once()`, snapshot `_devices`/`_volumes` inside `_state_lock`, enforce min/max bounds in `update_intervals()`.
  - `core/report_generator.py` / `backend/routes/reports.py`: Add `threading.Lock()` + atomic temp-file write for CSV/HTML generation.
  - `backend/routes/system.py`: Coalesce `/discovery` and `/refresh` calls.

### Phase 2 — Database, API Contracts & Observability
- **Database & Retention (`core/database.py`, `services/scheduler.py`, `core/event_monitor.py`)**:
  - `core/database.py`: Remove 2 duplicate `resolve_benign_ntfs98_alerts` definitions and dead variable at line 565; add `hardware_uid` indexes on `windows_events`, `usb_history`, `volumes`; add `get_alert_by_key()` and `get_alert_counts()`; escape SQLite `LIKE` wildcards in `get_events_paginated()`; run `PRAGMA integrity_check` on destination in `backup_database()`.
  - `services/scheduler.py`: Call `db.prune_old_records(retention_days)` and prune `backups/` keeping latest 30 backups in `run_daily_maintenance()`.
  - `core/event_monitor.py`: Batch provider queries into a single PowerShell call per `poll()` tick.
- **API & Cache (`backend/routes/*.py`, `backend/schemas.py`, `backend/app.py`)**:
  - `backend/routes/drives.py`: Default missing health evaluation to `overall_status="UNKNOWN"`, `headline_reason="Awaiting health evaluation"`.
  - `backend/routes/{events,alerts,drives,telemetry}.py` + `backend/schemas.py`: Add `max_length` caps on free-text query/path/config strings and `Literal` on alert `status`.
  - `backend/app.py`: Add `Cache-Control: public, max-age=31536000, immutable` on `/assets/*`, `no-cache` on `index.html`, and `private, no-store` on `/api/`.
- **Observability (`utils/logger.py`, `backend/app.py`, `backend/routes/system.py`, `services/tray_service.py`)**:
  - `utils/logger.py`: Add sensitive-key redaction `logging.Filter` and `request_id` context support.
  - `backend/app.py`: Add `X-Request-ID` middleware (reads/generates UUID, binds contextvar, returns `X-Request-ID` header) and offload `db.log_app_error` with fallback file logging.
  - `backend/routes/system.py`: Add `GET /api/v1/system/ready` returning HTTP `503` when DB integrity fails or core workers are stopped; add `is_elevated` to `SystemHealthResponse`.
  - `services/tray_service.py`: Log exceptions instead of silent `pass`.

### Phase 3 — Frontend QA Fixes, CI/CD & Docs
- **Frontend (`frontend/src/**`, `frontend/package.json`)**:
  - Fix QA **D-01**: Remove `opacity: 0` from route-level `.animate-fade-up` in `index.css` / views and use clean hash navigation in `App.tsx`.
  - Fix QA **D-03 / U-03 / U-05**: Validate `dateFrom > dateTo` before querying in `EventExplorerView.tsx`; clarify local vs UTC labels; add `aria-selected` on event rows.
  - Fix QA **D-04 / U-07**: Reorder `SettingsReportsView.tsx` (Monitoring configuration above Exported reports), add `aria-pressed` on pace buttons, add inline threshold constraints & cross-field validation.
  - Fix QA **U-04**: Add Undo toast (`role="status"`) in `AlertsView.tsx`.
  - Add React `ErrorBoundary` in `frontend/src/main.tsx`, `AbortController` + `document.hidden` polling pause in `App.tsx`.
  - Add ESLint config + `"lint": "eslint src"` in `frontend/package.json`.
- **CI/CD & Docs (`.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `requirements-dev.txt`, `.gitignore`, `.env.example`, `docs/*.md`)**:
  - Add `requirements-dev.txt` (`ruff`, `mypy`, `pytest-cov`), `.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `.env.example`, and `.gitignore` updates (`test-report/`, `.coverage`).
  - Write `docs/RUNBOOK.md` (with scratch restore drill), `docs/SECURITY.md`, `docs/ALERTS.md`, `docs/DEPLOY.md`, and final `docs/LAYER-SCORECARD.md`.

---

## 3. Validation Gates
- **Gate 1 (After Phase 1)**: `python -m pytest tests/test_hardening.py tests/test_alert_manager.py -v` + lifecycle script syntax/unit checks.
- **Gate 2 (After Phase 2)**: `python -m pytest -v` (all backend tests) + `GET /api/v1/system/ready` & `/health` checks.
- **Gate 3 (After Phase 3)**: `cd frontend; npm run lint; npm run typecheck; npm test; npm run build` + `ruff check` + `mypy`.
- **Final Gate**: Full `pytest`, `frontend` build/test, `start_ssd_monitor.ps1` -> `stop_ssd_monitor.ps1` live smoke test, scratch DB restore drill, and `browser-qa` across `1440x900`, `768x900`, `375x812` against production `dist/`.
