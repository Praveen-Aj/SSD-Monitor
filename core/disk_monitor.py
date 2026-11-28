"""Read-only per-disk operational, health, and availability polling."""

from __future__ import annotations

import logging
from typing import Any

from core.database import DatabaseManager
from utils.device_mapping import resolve_hardware_uid
from utils.helpers import safe_int, utc_now_iso
from utils.powershell import run_powershell

logger = logging.getLogger("ssd_monitor.disk_monitor")

_DISK_POLL_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$disks = @(Get-Disk | Select-Object Number, FriendlyName, SerialNumber, OperationalStatus, HealthStatus, BusType, Size, IsOffline, IsReadOnly, Path)
$phys = @(Get-PhysicalDisk | Select-Object DeviceId, FriendlyName, SerialNumber, MediaType, BusType, HealthStatus, OperationalStatus, Size)
$parts = @(Get-Partition | Where-Object { $_.DriveLetter } | Select-Object DiskNumber, DriveLetter)
$wmi = @(Get-CimInstance Win32_DiskDrive | Select-Object Index, PNPDeviceID, Model, SerialNumber)

[PSCustomObject]@{
    disks = $disks
    physical_disks = $phys
    partitions = $parts
    wmi_disks = $wmi
} | ConvertTo-Json -Depth 4 -Compress
"""


def _as_list(val: Any) -> list[dict[str, Any]]:
    if val is None:
        return []
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


class DiskMonitor:
    """Polls disk operational status, health status, availability, bus type, and volume mapping."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        target_drives: list[str] | None = None,
    ) -> None:
        self.db = db
        self.target_drives = [d.upper().rstrip(":") for d in (target_drives or ["C", "E", "F"])]

    def poll(self) -> dict[str, Any]:
        """Poll all disks and target drive availability with per-disk error isolation."""
        now = utc_now_iso()
        res = run_powershell(_DISK_POLL_PS, timeout=15, parse_json=True)
        if not res.ok or not isinstance(res.data, dict):
            err = res.error or res.stderr or "Disk poll PowerShell query failed"
            logger.error("DiskMonitor poll failed: %s", err)
            if self.db is not None:
                self.db.log_app_error("DiskMonitor", err)
            return {"ok": False, "timestamp_utc": now, "error": err, "disks": [], "target_status": {}}

        raw = res.data
        disks = _as_list(raw.get("disks"))
        phys_by_id = {str(p.get("DeviceId", "")): p for p in _as_list(raw.get("physical_disks"))}
        wmi_by_idx = {
            safe_int(w.get("Index")): w
            for w in _as_list(raw.get("wmi_disks"))
            if safe_int(w.get("Index")) is not None
        }

        letters_by_disk: dict[int, list[str]] = {}
        for p in _as_list(raw.get("partitions")):
            dnum = safe_int(p.get("DiskNumber"))
            dl = p.get("DriveLetter")
            if dnum is not None and dl:
                s = str(dl).strip().rstrip(":").upper()
                if len(s) == 1 and s.isalpha():
                    letters_by_disk.setdefault(dnum, []).append(s)

        results: list[dict[str, Any]] = []
        seen_drives: set[str] = set()

        for d in disks:
            try:
                disk_num = safe_int(d.get("Number"))
                if disk_num is None:
                    continue
                phys = phys_by_id.get(str(disk_num), {})
                wmi = wmi_by_idx.get(disk_num, {})
                drive_letters = sorted(set(letters_by_disk.get(disk_num, [])))
                seen_drives.update(drive_letters)

                serial = (d.get("SerialNumber") or phys.get("SerialNumber") or wmi.get("SerialNumber") or "").strip()
                model = (d.get("FriendlyName") or phys.get("FriendlyName") or wmi.get("Model") or "").strip()
                bus_type = d.get("BusType") or phys.get("BusType") or "Unknown"
                size_bytes = safe_int(d.get("Size")) or safe_int(phys.get("Size"))

                hardware_uid, uid_confidence = resolve_hardware_uid(
                    {
                        "serial_number": serial,
                        "pnp_device_id": wmi.get("PNPDeviceID") or "",
                        "model": model,
                        "bus_type": bus_type,
                        "size_bytes": size_bytes,
                        "disk_number": disk_num,
                    }
                )

                op_status = str(d.get("OperationalStatus") or phys.get("OperationalStatus") or "Unknown")
                health_status = str(d.get("HealthStatus") or phys.get("HealthStatus") or "Unknown")
                is_offline = bool(d.get("IsOffline"))
                is_read_only = bool(d.get("IsReadOnly"))

                if is_offline or op_status.lower() == "offline":
                    availability = "OFFLINE"
                elif op_status.lower() in ("online", "ok"):
                    availability = "ONLINE"
                else:
                    availability = op_status.upper()

                entry = {
                    "timestamp_utc": now,
                    "hardware_uid": hardware_uid,
                    "uid_confidence": uid_confidence,
                    "disk_number": disk_num,
                    "friendly_name": model,
                    "bus_type": bus_type,
                    "media_type": phys.get("MediaType") or "Unspecified",
                    "operational_status": op_status,
                    "health_status": health_status,
                    "availability": availability,
                    "is_offline": is_offline,
                    "is_read_only": is_read_only,
                    "drive_letters": drive_letters,
                    "size_bytes": size_bytes,
                    "error": None,
                }
                results.append(entry)

                if self.db is not None:
                    self.db.insert_snapshot(
                        {
                            "timestamp_utc": now,
                            "hardware_uid": hardware_uid,
                            "drive_letter": ",".join(drive_letters) if drive_letters else None,
                            "snapshot_type": "disk",
                            "availability": availability,
                            "operational_status": op_status,
                            "health_status": health_status,
                            "bus_type": bus_type,
                            "disk_number": disk_num,
                            "is_connected": availability != "OFFLINE",
                        }
                    )
            except Exception as exc:
                logger.exception("Error processing disk entry %s: %s", d.get("Number"), exc)
                results.append(
                    {
                        "timestamp_utc": now,
                        "disk_number": safe_int(d.get("Number")),
                        "availability": "ERROR",
                        "error": str(exc),
                    }
                )

        target_status: dict[str, str] = {}
        for target in self.target_drives:
            if target in seen_drives:
                matched = [r for r in results if target in r.get("drive_letters", [])]
                target_status[target] = matched[0]["availability"] if matched else "ONLINE"
            else:
                target_status[target] = "DISCONNECTED"
                if self.db is not None:
                    try:
                        self.db.insert_snapshot(
                            {
                                "timestamp_utc": now,
                                "hardware_uid": f"MISSING_DRIVE_{target}",
                                "drive_letter": target,
                                "snapshot_type": "disk",
                                "availability": "DISCONNECTED",
                                "operational_status": "Disconnected",
                                "health_status": "Unknown",
                                "bus_type": "Unknown",
                                "disk_number": None,
                                "is_connected": False,
                            }
                        )
                    except Exception as exc:
                        logger.error("Failed to log disconnected snapshot for %s: %s", target, exc)

        return {
            "ok": True,
            "timestamp_utc": now,
            "disks": results,
            "target_status": target_status,
        }
