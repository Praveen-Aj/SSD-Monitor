"""Read-only filesystem, volume health, and capacity monitoring (no chkdsk, no writes)."""

from __future__ import annotations

import logging
from typing import Any

from core.database import DatabaseManager
from utils.helpers import safe_int, utc_now_iso
from utils.powershell import run_powershell

logger = logging.getLogger("ssd_monitor.filesystem_monitor")

_FS_POLL_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$vols = @(Get-Volume | Select-Object DriveLetter, FileSystemLabel, FileSystem, DriveType, HealthStatus, OperationalStatus, Size, SizeRemaining, Path)
$vols | ConvertTo-Json -Depth 3 -Compress
"""


def _as_list(val: Any) -> list[dict[str, Any]]:
    if val is None:
        return []
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


class FilesystemMonitor:
    """Monitors volume filesystem type, health, operational status, and capacity."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        target_drives: list[str] | None = None,
    ) -> None:
        self.db = db
        self.target_drives = [d.upper().rstrip(":") for d in (target_drives or ["C", "E", "F"])]

    def poll(self) -> dict[str, Any]:
        """Poll Get-Volume (read-only) and return normalized volume metrics."""
        now = utc_now_iso()
        res = run_powershell(_FS_POLL_PS, timeout=15, parse_json=True)
        if not res.ok:
            err = res.error or res.stderr or "Filesystem volume query failed"
            logger.error("FilesystemMonitor poll failed: %s", err)
            if self.db is not None:
                self.db.log_app_error("FilesystemMonitor", err)
            return {"ok": False, "timestamp_utc": now, "error": err, "volumes": []}

        volumes: list[dict[str, Any]] = []
        seen_letters: set[str] = set()

        for v in _as_list(res.data):
            raw_dl = v.get("DriveLetter")
            dl: str | None = None
            if raw_dl is not None:
                s = str(raw_dl).strip().rstrip(":").upper()
                if len(s) == 1 and s.isalpha():
                    dl = s
                    seen_letters.add(dl)

            total_bytes = safe_int(v.get("Size"))
            free_bytes = safe_int(v.get("SizeRemaining"))
            used_bytes = (
                total_bytes - free_bytes
                if (total_bytes is not None and free_bytes is not None)
                else None
            )
            used_pct = (
                round((used_bytes / total_bytes) * 100.0, 2)
                if (used_bytes is not None and total_bytes and total_bytes > 0)
                else None
            )
            free_pct = round(100.0 - used_pct, 2) if used_pct is not None else None

            vol_entry = {
                "timestamp_utc": now,
                "drive_letter": dl,
                "label": v.get("FileSystemLabel") or "",
                "filesystem": v.get("FileSystem") or "Unknown",
                "drive_type": v.get("DriveType") or "Unknown",
                "health_status": v.get("HealthStatus") or "Unknown",
                "operational_status": v.get("OperationalStatus") or "Unknown",
                "total_bytes": total_bytes,
                "used_bytes": used_bytes,
                "free_bytes": free_bytes,
                "used_pct": used_pct,
                "free_pct": free_pct,
                "path": v.get("Path") or "",
                "present": True,
                "is_mounted": True,
                "last_seen_utc": now,
            }
            volumes.append(vol_entry)

            if self.db is not None and dl:
                try:
                    self.db.upsert_volume(vol_entry)
                except Exception as exc:
                    logger.error("Failed to persist volume %s: %s", dl, exc)

        for target in self.target_drives:
            if target not in seen_letters:
                disconnected = {
                    "timestamp_utc": now,
                    "drive_letter": target,
                    "label": "",
                    "filesystem": "Unknown",
                    "drive_type": "Unknown",
                    "health_status": "Unknown",
                    "operational_status": "Disconnected",
                    "total_bytes": None,
                    "used_bytes": None,
                    "free_bytes": None,
                    "used_pct": None,
                    "free_pct": None,
                    "path": "",
                    "present": False,
                    "is_mounted": False,
                    "last_seen_utc": now,
                }
                volumes.append(disconnected)

        return {"ok": True, "timestamp_utc": now, "volumes": volumes}
