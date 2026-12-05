# Deployment & Operations Guide

## Environment Variables

Create a local `.env` file (excluded from Git via `.gitignore`) based on the matrix below:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `SSD_MONITOR_START_SERVICES` | `1` | Controls whether `MonitoringService` and `SchedulerService` start inside the FastAPI lifespan. Set to `0`, `false`, or `no` for API-only or isolated test runs. |
| `SSD_MONITOR_ENV` | `production` | Environment identifier (`production`, `development`, `test`) for operational tracking and deployment checks. |

Example `.env`:

```ini
SSD_MONITOR_START_SERVICES=1
SSD_MONITOR_ENV=production
```

---

## Build Steps

1. **Install Python dependencies** (inside your virtual environment):
   ```powershell
   pip install -r requirements.txt
   ```
2. **Build the React + TypeScript + Vite frontend** into `frontend/dist/`:
   ```powershell
   cd frontend
   npm ci
   npm run typecheck
   npm run build
   cd ..
   ```
   When `frontend/dist/` exists, `backend/app.py` automatically serves hashed static assets from `/assets` with immutable cache headers and serves `index.html` for client-side SPA routes.

---

## Start, Stop, and Shortcut Scripts

| Script | Purpose | Usage |
| :--- | :--- | :--- |
| `start_ssd_monitor.ps1` | Starts FastAPI on `127.0.0.1:8000`, checks for port conflicts, writes `data/ssd_monitor.pid`, and polls `/api/v1/system/health` before reporting success. | `.\start_ssd_monitor.ps1` (prod)<br>`.\start_ssd_monitor.ps1 -Dev` (FastAPI + Vite `:5173`)<br>`.\start_ssd_monitor.ps1 -App` (opens app window) |
| `stop_ssd_monitor.ps1` | Verifies process `CommandLine` before terminating SSD-Monitor backend/frontend processes and cleans up `data/ssd_monitor.pid`. | `.\stop_ssd_monitor.ps1` |
| `install_shortcut.ps1` | Creates Windows Start Menu and Desktop shortcuts launching `start_ssd_monitor.ps1 -App`. | `.\install_shortcut.ps1`<br>`.\install_shortcut.ps1 -StartMenuOnly` |

---

## Post-Deploy Smoke Test

After starting the production build, verify both health and readiness endpoints return HTTP `200`:

```powershell
# 1. Health summary (DB integrity, schema version, target drives)
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/system/health

# 2. Readiness probe (returns 200 when DB + all workers are ready; 503 otherwise)
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/v1/system/ready -UseBasicParsing | Select-Object StatusCode, Content
```

---

## Rollback Procedure

1. **Stop the running service**:
   ```powershell
   .\stop_ssd_monitor.ps1
   ```
2. **Revert application code / frontend build** to the previous known-good commit and rebuild `frontend/dist/`:
   ```powershell
   git checkout <previous-tag-or-commit>
   cd frontend; npm run build; cd ..
   ```
3. **Restore SQLite database** (only if a schema migration or data issue occurred) using the restore playbook in [docs/RUNBOOK.md](RUNBOOK.md).
4. **Restart and run smoke tests**:
   ```powershell
   .\start_ssd_monitor.ps1
   Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/system/ready
   ```
