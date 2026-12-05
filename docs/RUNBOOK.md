# Operational Runbook

## Recovery Objectives

| Metric | Target | Mechanism |
| :--- | :--- | :--- |
| **RPO (Recovery Point Objective)** | **24 hours** | Daily automated SQLite online backup via `SchedulerService.run_daily_maintenance()` calling `DatabaseManager.backup_database()` into `backups/ssd_monitor_backup_<YYYYMMDDTHHMMSSZ>.db` (retaining up to 30 snapshots). |
| **RTO (Recovery Time Objective)** | **< 5 minutes** | Local process stop (`.\stop_ssd_monitor.ps1`), SQLite `.backup()` restore to `data/ssd_monitor.db`, `PRAGMA integrity_check`, and restart (`.\start_ssd_monitor.ps1`). |

---

## SQLite Backup, Integrity Check, and Restore Playbook

### 1. Create an On-Demand Consistent Backup

```powershell
python -c "from core.database import DatabaseManager; db = DatabaseManager('data/ssd_monitor.db'); print(db.backup_database('backups'))"
```

`DatabaseManager.backup_database()` uses SQLite's online `.backup()` API and automatically runs `PRAGMA integrity_check;` on the destination file before returning.

### 2. Verify Active Database Integrity

```powershell
python -c "from core.database import DatabaseManager; db = DatabaseManager('data/ssd_monitor.db'); print(db.verify_integrity())"
```

Expected output: `(True, 'ok')`.

### 3. Restore from Backup

1. **Stop all running SSD-Monitor processes**:
   ```powershell
   .\stop_ssd_monitor.ps1
   ```
2. **Preserve the current database file** (for post-incident inspection):
   ```powershell
   Copy-Item data\ssd_monitor.db data\ssd_monitor.db.corrupt.bak -Force
   ```
3. **Restore the latest verified backup** using Python `sqlite3` `.backup()` and verify integrity:
   ```powershell
   @'
   import sqlite3
   from pathlib import Path

   backups = sorted(Path("backups").glob("ssd_monitor_backup_*.db"))
   if not backups:
       raise SystemExit("No backups found in backups/")
   src = backups[-1]
   dst = Path("data/ssd_monitor.db")

   src_conn = sqlite3.connect(str(src))
   dst_conn = sqlite3.connect(str(dst))
   src_conn.backup(dst_conn)
   src_conn.close()

   result = dst_conn.execute("PRAGMA integrity_check;").fetchall()
   dst_conn.close()
   print(f"Restored from {src.name} -> integrity_check={result}")
   '@ | python -
   ```
4. **Restart SSD-Monitor and verify readiness**:
   ```powershell
   .\start_ssd_monitor.ps1
   Invoke-RestMethod http://127.0.0.1:8000/api/v1/system/ready
   ```

---

## Recorded Scratch Restore Drill Log

A live scratch restore drill was executed on `C:` using Python's `sqlite3` `.backup()` API against the latest backup snapshot in `backups/`, followed by `PRAGMA integrity_check`, table row-count verification, and temporary scratch cleanup.

| Field | Observed Value |
| :--- | :--- |
| **Source Snapshot** | `backups/ssd_monitor_backup_20261129T093236Z.db` (`1,142,784` bytes) |
| **Scratch Destination** | `C:\Users\Praveen\AppData\Local\Temp\ssd_monitor_restore_drill__t9virfu\restored_scratch.db` |
| **Measured Duration** | `26.79 ms` |
| **`PRAGMA integrity_check`** | `[('ok',)]` |
| **Scratch Cleanup** | `cleaned_up=True` (temporary directory removed) |

**Observed Table Row Counts:**

| Table | Row Count |
| :--- | ---: |
| `alerts` | 12 |
| `application_errors` | 224 |
| `config_history` | 2 |
| `devices` | 3 |
| `event_watermarks` | 5 |
| `monitoring_snapshots` | 2,670 |
| `schema_migrations` | 2 |
| `smart_snapshots` | 195 |
| `usb_history` | 18 |
| `volumes` | 3 |
| `windows_events` | 539 |

---

## Incident Playbooks

### Incident 1: Port 8000 Conflict on Startup

**Symptom:** `.\start_ssd_monitor.ps1` fails with `Port 8000 on 127.0.0.1 is already in use by PID <pid> (<name>)`.

1. Inspect the listening process and its command line:
   ```powershell
   Get-NetTCPConnection -LocalPort 8000 -State Listen | Select-Object LocalAddress, LocalPort, OwningProcess
   Get-CimInstance Win32_Process -Filter "ProcessId = <PID>" | Select-Object ProcessId, Name, CommandLine
   ```
2. If the process is an orphaned SSD-Monitor instance (`backend.app:app` or `main.py`), run `.\stop_ssd_monitor.ps1`.
3. If the process is an unrelated service, stop that service or launch SSD-Monitor on an alternate port:
   ```powershell
   python main.py --port 8001
   ```

### Incident 2: Elevated Stop Failure

**Symptom:** `.\stop_ssd_monitor.ps1` prints:
`ERROR: Process PID <pid> (python) is using port 8000 or appears to be Python, but its CommandLine is inaccessible (likely running elevated). Re-run stop_ssd_monitor.ps1 as Administrator.`

1. Open **Windows Terminal / PowerShell as Administrator**.
2. Navigate to the repository root and run:
   ```powershell
   .\stop_ssd_monitor.ps1
   ```
3. Confirm port `8000` is clear and `data/ssd_monitor.pid` is removed.

### Incident 3: Worker Degraded State (`/api/v1/system/ready` Returns HTTP 503)

**Symptom:** `GET /api/v1/system/ready` returns `503` with `"ready": false` and one or more entries in `stopped_workers`, or `GET /api/v1/system/workers` shows `ok: false` / `error_count > 0`.

1. Check worker telemetry:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/api/v1/system/workers | ConvertTo-Json -Depth 4
   ```
2. Inspect recent errors in `logs/errors.log` and `logs/monitoring.log`:
   ```powershell
   Get-Content logs\errors.log -Tail 50
   ```
3. Run read-only hardware and event provider discovery to confirm Windows WMI/CIM and Event Log access:
   ```powershell
   python main.py --verify-discovery
   ```
4. If a worker thread exited unexpectedly, restart the service cleanly:
   ```powershell
   .\stop_ssd_monitor.ps1
   .\start_ssd_monitor.ps1
   ```
