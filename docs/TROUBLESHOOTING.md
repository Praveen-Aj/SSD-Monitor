# Troubleshooting Guide

## Windows Event Log Provider Errors (Exit Code 1)

### Symptom
Querying Windows Event Logs with `Get-WinEvent -FilterHashtable @{ProviderName='StorPort'}` or `ProviderName='Kernel-PnP'` fails with exit code `1` because those provider names are **not registered** on this Windows 11 host.

### Resolution in SSD-Monitor
`core/event_monitor.py` probes `Get-WinEvent -ListProvider` for each candidate provider (`disk`, `UASPStor`, `Microsoft-Windows-StorPort`, `Ntfs`, `Microsoft-Windows-Ntfs`, `storahci`, `stornvme`, `Microsoft-Windows-Kernel-PnP`) and skips unregistered providers gracefully.

---

## Windows Application Control Blocking Native `.node` Addons in `frontend/`

### Symptom
Running `vite build` or `vitest run` on Windows 11 fails with `ERR_DLOPEN_FAILED` / `An Application Control policy has blocked this file` for `rollup.win32-x64-msvc.node` or `@tailwindcss/oxide`.

### Resolution
`frontend/package.json` uses pure-JS `tailwindcss@^3.4.17` (`postcss` + `autoprefixer`) and overrides `rollup` -> `@rollup/wasm-node` and `esbuild` -> `esbuild-wasm`, allowing `npm run typecheck`, `npm test`, and `npm run build` to run without unsigned native `.node`/`.exe` binaries.

---

## External Drive Disconnection & Re-enumeration

`E:` (`Cablet USB 3.1`) or `F:` (`cablet USB 3.0`) may change Windows `DiskNumber` or drive letter across reconnects. SSD-Monitor tracks drives by persistent `hardware_uid` (`SERIAL:<serial>`, `PNP:<pnp_id>`, or `COMP:<hash>`) so history and alerts remain intact.

---

## SMART Telemetry Shows `N/A`

Many USB-to-SATA/NVMe bridges do not pass through `MSStorageDriver_FailurePredictData` or `Get-StorageReliabilityCounter` counters. SSD-Monitor preserves SQL `NULL` and renders `N/A` (never `0`).

---

## SQLite Database Lock or Corruption

1. Stop all running instances using `.\stop_ssd_monitor.ps1`.
2. Verify integrity:
   ```powershell
   python -c "from core.database import DatabaseManager; db = DatabaseManager('data/ssd_monitor.db'); print(db.verify_integrity())"
   ```
3. If needed, restore the latest consistent backup from `backups/ssd_monitor_backup_*.db`.
