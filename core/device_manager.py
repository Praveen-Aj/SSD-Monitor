"""Read-only Windows storage device, PnP, USB, and driver discovery."""

from __future__ import annotations

import logging
import re
from typing import Any

from core.database import DatabaseManager
from utils.device_mapping import resolve_hardware_uid
from utils.helpers import safe_int, utc_now_iso
from utils.powershell import run_powershell

logger = logging.getLogger("ssd_monitor.device_manager")

_VID_PID_RE = re.compile(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", re.IGNORECASE)

_DISCOVERY_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'

$disks = @(Get-Disk | Select-Object Number, FriendlyName, SerialNumber, OperationalStatus, HealthStatus, BusType, Size, IsOffline, IsReadOnly, Location, Path, PartitionStyle, UniqueId)
$phys = @(Get-PhysicalDisk | Select-Object DeviceId, FriendlyName, SerialNumber, MediaType, BusType, HealthStatus, OperationalStatus, Size, FirmwareVersion)
$parts = @(Get-Partition | Select-Object DiskNumber, PartitionNumber, DriveLetter, Size, Type, Offset, IsActive, IsBoot, IsSystem)
$vols = @(Get-Volume | Select-Object DriveLetter, FileSystemLabel, FileSystem, DriveType, HealthStatus, OperationalStatus, Size, SizeRemaining, Path)
$wmiDisks = @(Get-CimInstance Win32_DiskDrive | Select-Object Index, Model, SerialNumber, InterfaceType, PNPDeviceID, Size, Status, MediaType, SCSIBus, SCSILogicalUnit, SCSIPort, SCSITargetId)

$pnpDisks = @(Get-PnpDevice -Class DiskDrive -ErrorAction SilentlyContinue | ForEach-Object {
    $parent = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data
    [PSCustomObject]@{
        InstanceId = $_.InstanceId
        FriendlyName = $_.FriendlyName
        Status = $_.Status
        Class = $_.Class
        Present = $_.Present
        ParentId = $parent
    }
})

$pnpUsb = @(Get-PnpDevice -Class USB -ErrorAction SilentlyContinue | Where-Object {
    $_.InstanceId -match 'VID_' -or $_.FriendlyName -match 'Mass Storage|UAS|USB Attached SCSI|Bridge|Storage'
} | ForEach-Object {
    $parent = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data
    [PSCustomObject]@{
        InstanceId = $_.InstanceId
        FriendlyName = $_.FriendlyName
        Status = $_.Status
        Class = $_.Class
        Present = $_.Present
        ParentId = $parent
    }
})

$drivers = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object {
    $_.DeviceClass -in @('DiskDrive', 'SCSIAdapter', 'USB', 'HDC')
} | Select-Object DeviceID, DeviceName, FriendlyName, DeviceClass, DriverVersion, DriverDate, DriverProviderName, InfName)

[PSCustomObject]@{
    disks = $disks
    physical_disks = $phys
    partitions = $parts
    volumes = $vols
    wmi_disks = $wmiDisks
    pnp_disks = $pnpDisks
    pnp_usb = $pnpUsb
    drivers = $drivers
} | ConvertTo-Json -Depth 5 -Compress
"""


def _as_list(val: Any) -> list[dict[str, Any]]:
    """Normalize PowerShell ConvertTo-Json single-object or null output into a list."""
    if val is None:
        return []
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


def extract_vid_pid(identifier: str | None) -> tuple[str | None, str | None]:
    """Extract USB VID and PID from a PnP instance ID or path string."""
    if not identifier:
        return None, None
    match = _VID_PID_RE.search(identifier)
    if not match:
        return None, None
    return match.group(1).upper(), match.group(2).upper()


def _normalize_drive_letter(letter: Any) -> str | None:
    """Normalize drive letter (e.g. 'E', 'E:', 69) to single uppercase letter or None."""
    if letter is None:
        return None
    if isinstance(letter, int) and 65 <= letter <= 90:
        return chr(letter)
    s = str(letter).strip().rstrip(":\\").upper()
    if len(s) == 1 and s.isalpha():
        return s
    return None


class DeviceManager:
    """Discovers physical disks, partitions, volumes, PnP/USB topology, and storage drivers."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        target_drives: list[str] | None = None,
    ) -> None:
        self.db = db
        self.target_drives = [d.upper().rstrip(":") for d in (target_drives or ["C", "E", "F"])]
        self._last_inventory: dict[str, Any] = {}

    def discover_all(self, persist: bool = True) -> dict[str, Any]:
        """Run read-only Windows queries to build full storage device inventory."""
        now = utc_now_iso()
        res = run_powershell(_DISCOVERY_PS, timeout=25, parse_json=True)
        if not res.ok or not isinstance(res.data, dict):
            err_msg = res.error or res.stderr or "Failed to query Windows storage inventory"
            logger.error("Device discovery failed: %s", err_msg)
            if self.db is not None:
                self.db.log_app_error("DeviceManager", err_msg)
            return {
                "ok": False,
                "timestamp_utc": now,
                "error": err_msg,
                "devices": [],
                "volumes": [],
                "usb_devices": [],
                "drivers": [],
                "missing_target_drives": list(self.target_drives),
            }

        raw = res.data
        disks = _as_list(raw.get("disks"))
        phys_disks = _as_list(raw.get("physical_disks"))
        partitions = _as_list(raw.get("partitions"))
        volumes = _as_list(raw.get("volumes"))
        wmi_disks = _as_list(raw.get("wmi_disks"))
        pnp_disks = _as_list(raw.get("pnp_disks"))
        pnp_usb = _as_list(raw.get("pnp_usb"))
        drivers = _as_list(raw.get("drivers"))

        phys_by_id = {str(p.get("DeviceId", "")): p for p in phys_disks}
        wmi_by_index = {safe_int(w.get("Index")): w for w in wmi_disks if safe_int(w.get("Index")) is not None}
        pnp_disk_by_id = {str(p.get("InstanceId", "")).upper(): p for p in pnp_disks if p.get("InstanceId")}
        pnp_usb_by_id = {str(p.get("InstanceId", "")).upper(): p for p in pnp_usb if p.get("InstanceId")}
        driver_by_dev_id = {str(d.get("DeviceID", "")).upper(): d for d in drivers if d.get("DeviceID")}

        vol_by_letter: dict[str, dict[str, Any]] = {}
        normalized_volumes: list[dict[str, Any]] = []
        for v in volumes:
            dl = _normalize_drive_letter(v.get("DriveLetter"))
            size_bytes = safe_int(v.get("Size"))
            free_bytes = safe_int(v.get("SizeRemaining"))
            used_bytes = (size_bytes - free_bytes) if (size_bytes is not None and free_bytes is not None) else None
            used_pct = round((used_bytes / size_bytes) * 100.0, 2) if (used_bytes is not None and size_bytes and size_bytes > 0) else None
            vol_entry = {
                "drive_letter": dl,
                "label": v.get("FileSystemLabel") or "",
                "filesystem": v.get("FileSystem") or "",
                "drive_type": v.get("DriveType") or "",
                "health_status": v.get("HealthStatus") or "Unknown",
                "operational_status": v.get("OperationalStatus") or "Unknown",
                "total_bytes": size_bytes,
                "free_bytes": free_bytes,
                "used_bytes": used_bytes,
                "used_pct": used_pct,
                "path": v.get("Path") or "",
                "present": True,
                "is_mounted": True,
                "last_seen_utc": now,
            }
            normalized_volumes.append(vol_entry)
            if dl:
                vol_by_letter[dl] = vol_entry

        parts_by_disk: dict[int, list[dict[str, Any]]] = {}
        for p in partitions:
            dnum = safe_int(p.get("DiskNumber"))
            if dnum is None:
                continue
            dl = _normalize_drive_letter(p.get("DriveLetter"))
            parts_by_disk.setdefault(dnum, []).append(
                {
                    "disk_number": dnum,
                    "partition_number": safe_int(p.get("PartitionNumber")),
                    "drive_letter": dl,
                    "size_bytes": safe_int(p.get("Size")),
                    "type": p.get("Type") or "",
                    "offset": safe_int(p.get("Offset")),
                    "is_boot": bool(p.get("IsBoot")),
                    "is_system": bool(p.get("IsSystem")),
                }
            )

        devices: list[dict[str, Any]] = []
        for d in disks:
            disk_num = safe_int(d.get("Number"))
            if disk_num is None:
                continue
            phys = phys_by_id.get(str(disk_num), {})
            wmi = wmi_by_index.get(disk_num, {})
            pnp_id = wmi.get("PNPDeviceID") or ""
            pnp_node = pnp_disk_by_id.get(pnp_id.upper(), {})
            parent_id = pnp_node.get("ParentId")
            usb_parent_node = pnp_usb_by_id.get(str(parent_id).upper(), {}) if parent_id else {}

            vid, pid = extract_vid_pid(parent_id or pnp_id)
            if not vid and usb_parent_node:
                vid, pid = extract_vid_pid(usb_parent_node.get("InstanceId"))

            drv = driver_by_dev_id.get(pnp_id.upper(), {})
            parent_drv = driver_by_dev_id.get(str(parent_id).upper(), {}) if parent_id else {}

            disk_parts = parts_by_disk.get(disk_num, [])
            drive_letters = [p["drive_letter"] for p in disk_parts if p.get("drive_letter")]
            for dl in drive_letters:
                if dl in vol_by_letter:
                    vol_by_letter[dl]["disk_number"] = disk_num

            serial = (d.get("SerialNumber") or phys.get("SerialNumber") or wmi.get("SerialNumber") or "").strip()
            model = (d.get("FriendlyName") or phys.get("FriendlyName") or wmi.get("Model") or "").strip()
            bus_type = d.get("BusType") or phys.get("BusType") or wmi.get("InterfaceType") or "Unknown"
            size_bytes = safe_int(d.get("Size")) or safe_int(phys.get("Size")) or safe_int(wmi.get("Size"))

            uid_input = {
                "serial_number": serial,
                "pnp_device_id": pnp_id,
                "usb_parent_id": parent_id,
                "model": model,
                "bus_type": bus_type,
                "size_bytes": size_bytes,
                "disk_number": disk_num,
            }
            hardware_uid, uid_confidence = resolve_hardware_uid(uid_input)

            for dl in drive_letters:
                if dl in vol_by_letter:
                    vol_by_letter[dl]["hardware_uid"] = hardware_uid

            device_entry = {
                "hardware_uid": hardware_uid,
                "uid_confidence": uid_confidence,
                "disk_number": disk_num,
                "friendly_name": model,
                "serial_number": serial,
                "bus_type": bus_type,
                "media_type": phys.get("MediaType") or wmi.get("MediaType") or "Unspecified",
                "size_bytes": size_bytes,
                "operational_status": d.get("OperationalStatus") or phys.get("OperationalStatus") or "Unknown",
                "health_status": d.get("HealthStatus") or phys.get("HealthStatus") or "Unknown",
                "is_offline": bool(d.get("IsOffline")),
                "is_read_only": bool(d.get("IsReadOnly")),
                "partition_style": d.get("PartitionStyle") or "",
                "location": d.get("Location") or "",
                "device_path": d.get("Path") or "",
                "pnp_device_id": pnp_id,
                "usb_parent_id": parent_id or "",
                "usb_vid": vid,
                "usb_pid": pid,
                "driver_name": drv.get("InfName") or parent_drv.get("InfName") or "",
                "driver_version": drv.get("DriverVersion") or parent_drv.get("DriverVersion") or "",
                "driver_provider": drv.get("DriverProviderName") or parent_drv.get("DriverProviderName") or "",
                "firmware_version": phys.get("FirmwareVersion") or "",
                "drive_letters": drive_letters,
                "partitions": disk_parts,
                "model": model,
                "present": True,
                "is_connected": True,
                "is_target": any(dl in self.target_drives for dl in drive_letters),
                "last_seen_utc": now,
            }
            devices.append(device_entry)

            if persist and self.db is not None:
                try:
                    self.db.upsert_device(device_entry)
                except Exception as exc:
                    logger.error("Failed to persist device %s: %s", hardware_uid, exc)

        if persist and self.db is not None:
            for vol in normalized_volumes:
                if vol.get("drive_letter"):
                    try:
                        self.db.upsert_volume(vol)
                    except Exception as exc:
                        logger.error("Failed to persist volume %s: %s", vol.get("drive_letter"), exc)

        present_letters = {dl for dl in vol_by_letter}
        missing_targets = [d for d in self.target_drives if d not in present_letters]
        if missing_targets:
            logger.warning("Target drive(s) currently disconnected: %s", ", ".join(missing_targets))

        inventory = {
            "ok": True,
            "timestamp_utc": now,
            "devices": devices,
            "volumes": normalized_volumes,
            "usb_devices": pnp_usb,
            "drivers": drivers,
            "missing_target_drives": missing_targets,
        }
        self._last_inventory = inventory
        return inventory

    def get_last_inventory(self) -> dict[str, Any]:
        """Return the most recent discovery result without re-querying."""
        return self._last_inventory

    def get_disk_by_drive(self, drive_letter: str) -> dict[str, Any] | None:
        """Find a discovered device matching the given drive letter."""
        dl = drive_letter.upper().rstrip(":")
        for dev in self._last_inventory.get("devices", []):
            if dl in dev.get("drive_letters", []):
                return dev
        return None
