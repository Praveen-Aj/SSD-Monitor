"""Hardware UID resolution and disk-to-volume mapping utilities."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from utils.helpers import safe_int

_INVALID_SERIAL_TOKENS = {
    "",
    "none",
    "null",
    "n/a",
    "na",
    "nan",
    "unknown",
    "default",
    "not specified",
    "to be filled by o.e.m.",
    "serialnumber",
}


def is_valid_serial(serial: Any) -> bool:
    """Return True if serial is a genuine non-zero, non-placeholder hardware serial."""
    if serial is None:
        return False
    text = str(serial).strip()
    if not text:
        return False
    lowered = text.lower()
    if lowered in _INVALID_SERIAL_TOKENS:
        return False
    # Reject all-zeros or separator-padded zeros like 0000000000000000 or 0000_0000_0000_0000
    stripped = re.sub(r"[\s_\-.]+", "", text)
    if not stripped or set(stripped) == {"0"}:
        return False
    return True


def normalize_drive_letter(value: Any) -> str | None:
    """Normalize a drive letter like 'C:', 'c:\\', or 'C' to 'C', or None if empty."""
    if value is None:
        return None
    text = str(value).strip().strip("\x00").rstrip("\\/:").upper()
    if len(text) == 1 and "A" <= text <= "Z":
        return text
    return None


def resolve_hardware_uid(disk_info: dict[str, Any]) -> tuple[str, str]:
    """Resolve a stable (hardware_uid, confidence) tuple for a physical disk.

    Confidence levels:
      - HIGH: Valid non-zero hardware serial number.
      - MEDIUM: USB/PnP device instance ID (e.g. USB\\VID_0BDA&PID_9201\\MSFT30012345679017).
      - LOW: Composite fingerprint from model + bus_type + size_bytes.
    """
    serial = _first_present(
        disk_info,
        ("serial_number", "SerialNumber", "serial", "Serial", "AdapterSerialNumber"),
    )
    if is_valid_serial(serial):
        clean_serial = re.sub(r"\s+", "", str(serial).strip()).upper()
        return f"SERIAL:{clean_serial}", "HIGH"

    pnp_id = _first_present(
        disk_info,
        ("usb_pnp_id", "pnp_device_id", "PNPDeviceID", "instance_id", "InstanceId", "usb_parent_id"),
    )
    if pnp_id is not None:
        clean_pnp = str(pnp_id).strip().upper()
        if clean_pnp and "\\" in clean_pnp:
            return f"PNP:{clean_pnp}", "MEDIUM"

    model = str(
        _first_present(disk_info, ("model", "Model", "friendly_name", "FriendlyName")) or "UNKNOWN_MODEL"
    ).strip().upper()
    bus = str(
        _first_present(disk_info, ("bus_type", "BusType", "interface_type", "InterfaceType")) or "UNKNOWN_BUS"
    ).strip().upper()
    size_val = safe_int(_first_present(disk_info, ("size_bytes", "Size", "size")), default=0) or 0

    composite_raw = f"{model}|{bus}|{size_val}"
    digest = hashlib.sha256(composite_raw.encode("utf-8")).hexdigest()[:16].upper()
    return f"COMP:{digest}", "LOW"


def map_disk_to_volumes(
    disks: list[dict[str, Any]],
    partitions: list[dict[str, Any]],
    volumes: list[dict[str, Any]],
) -> dict[int, list[dict[str, Any]]]:
    """Map each physical disk number to its associated volume dictionaries."""
    vol_by_letter: dict[str, dict[str, Any]] = {}
    vol_by_path: dict[str, dict[str, Any]] = {}

    for vol in volumes:
        letter = normalize_drive_letter(_first_present(vol, ("drive_letter", "DriveLetter")))
        if letter:
            vol_by_letter[letter] = vol
        for key in ("path", "Path", "unique_id", "UniqueId", "object_id", "ObjectId"):
            raw_path = vol.get(key)
            if raw_path:
                norm_path = str(raw_path).strip().rstrip("\\").lower()
                if norm_path:
                    vol_by_path[norm_path] = vol

    result: dict[int, list[dict[str, Any]]] = {}
    seen_per_disk: dict[int, set[str]] = {}

    for disk in disks:
        dnum = safe_int(_first_present(disk, ("disk_number", "DiskNumber", "Number", "Index")))
        if dnum is not None and dnum not in result:
            result[dnum] = []
            seen_per_disk[dnum] = set()

    for part in partitions:
        dnum = safe_int(_first_present(part, ("disk_number", "DiskNumber", "DiskIndex")))
        if dnum is None:
            continue
        if dnum not in result:
            result[dnum] = []
            seen_per_disk[dnum] = set()

        matched_vols: list[dict[str, Any]] = []
        letter = normalize_drive_letter(_first_present(part, ("drive_letter", "DriveLetter")))
        if letter and letter in vol_by_letter:
            matched_vols.append(vol_by_letter[letter])

        access_paths = _first_present(part, ("access_paths", "AccessPaths"))
        if isinstance(access_paths, (list, tuple)):
            for ap in access_paths:
                ap_str = str(ap).strip()
                ap_letter = normalize_drive_letter(ap_str)
                if ap_letter and ap_letter in vol_by_letter:
                    matched_vols.append(vol_by_letter[ap_letter])
                ap_norm = ap_str.rstrip("\\").lower()
                if ap_norm and ap_norm in vol_by_path:
                    matched_vols.append(vol_by_path[ap_norm])

        for vol in matched_vols:
            vol_key = (
                normalize_drive_letter(_first_present(vol, ("drive_letter", "DriveLetter")))
                or str(_first_present(vol, ("unique_id", "UniqueId", "path", "Path")) or id(vol))
            )
            if vol_key not in seen_per_disk[dnum]:
                seen_per_disk[dnum].add(vol_key)
                result[dnum].append(vol)

    return result


def _first_present(mapping: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None
