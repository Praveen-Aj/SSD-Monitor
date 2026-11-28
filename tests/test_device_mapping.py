"""Tests for hardware UID resolution and disk-to-volume mapping."""

from __future__ import annotations

import unittest

from utils.device_mapping import (
    is_valid_serial,
    map_disk_to_volumes,
    normalize_drive_letter,
    resolve_hardware_uid,
)


class TestDeviceMapping(unittest.TestCase):
    def test_valid_and_invalid_serials(self) -> None:
        self.assertTrue(is_valid_serial("S64GNX0T123456A"))
        self.assertTrue(is_valid_serial("FX512PRO-998877"))
        self.assertFalse(is_valid_serial(None))
        self.assertFalse(is_valid_serial(""))
        self.assertFalse(is_valid_serial("0000000000000000"))
        self.assertFalse(is_valid_serial("0000_0000_0000_0000"))
        self.assertFalse(is_valid_serial("N/A"))
        self.assertFalse(is_valid_serial("Unknown"))
        self.assertFalse(is_valid_serial("To Be Filled By O.E.M."))

    def test_normalize_drive_letter(self) -> None:
        self.assertEqual(normalize_drive_letter("C:"), "C")
        self.assertEqual(normalize_drive_letter("e:\\"), "E")
        self.assertEqual(normalize_drive_letter("f"), "F")
        self.assertIsNone(normalize_drive_letter(None))
        self.assertIsNone(normalize_drive_letter(""))
        self.assertIsNone(normalize_drive_letter("CD"))

    def test_resolve_hardware_uid_hierarchy(self) -> None:
        # Scenario (2): Physical disk ID via valid serial -> HIGH
        uid, conf = resolve_hardware_uid(
            {
                "Model": "Samsung SSD 980 PRO 1TB",
                "SerialNumber": "S64GNX0T123456A",
                "PNPDeviceID": "SCSI\\DISK&VEN_NVME&PROD_SAMSUNG\\5&1234&0&000000",
                "BusType": "NVMe",
                "Size": 1000204886016,
            }
        )
        self.assertEqual(uid, "SERIAL:S64GNX0T123456A")
        self.assertEqual(conf, "HIGH")

        # Zeroed serial must fall back to USB PnP ID -> MEDIUM
        uid_usb, conf_usb = resolve_hardware_uid(
            {
                "Model": "External 1 TB USB Device",
                "SerialNumber": "0000000000000000",
                "usb_pnp_id": "USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "BusType": "USB",
                "Size": 1000204886016,
            }
        )
        self.assertEqual(uid_usb, "PNP:USB\\VID_0BDA&PID_9201\\MSFT30012345679017")
        self.assertEqual(conf_usb, "MEDIUM")

        # Missing serial and no valid PnP ID -> composite -> LOW
        uid_low, conf_low = resolve_hardware_uid(
            {
                "Model": "Generic SSD",
                "SerialNumber": "0000_0000_0000_0000",
                "BusType": "SATA",
                "Size": 512110190592,
            }
        )
        self.assertTrue(uid_low.startswith("COMP:"))
        self.assertEqual(conf_low, "LOW")

    def test_disk_number_change_preserves_hardware_uid(self) -> None:
        # Scenario (3): Same physical USB/SATA disk re-enumerated on a different disk number
        disk_before = {
            "DiskNumber": 1,
            "Model": "Foxin FX 512 Pro",
            "SerialNumber": "FX512-ABC-001",
            "BusType": "SATA",
            "Size": 512110190592,
        }
        disk_after = {
            "DiskNumber": 3,
            "Model": "Foxin FX 512 Pro",
            "SerialNumber": "FX512-ABC-001",
            "BusType": "SATA",
            "Size": 512110190592,
        }
        uid_before, _ = resolve_hardware_uid(disk_before)
        uid_after, _ = resolve_hardware_uid(disk_after)
        self.assertEqual(uid_before, uid_after)

    def test_map_c_e_f_and_drive_letter_change(self) -> None:
        # Scenario (1) & (4): C:/E:/F: detection and drive-letter remapping
        disks = [{"DiskNumber": 0}, {"DiskNumber": 1}, {"DiskNumber": 2}]
        partitions = [
            {"DiskNumber": 0, "DriveLetter": "C"},
            {"DiskNumber": 1, "DriveLetter": "E"},
            {"DiskNumber": 2, "AccessPaths": ["F:\\"]},
        ]
        volumes = [
            {"DriveLetter": "C", "FileSystem": "NTFS", "Size": 1000000000000},
            {"DriveLetter": "E", "FileSystem": "NTFS", "Size": 512000000000},
            {"DriveLetter": "F", "FileSystem": "NTFS", "Size": 1000000000000},
        ]
        mapped = map_disk_to_volumes(disks, partitions, volumes)
        self.assertEqual(mapped[0][0]["DriveLetter"], "C")
        self.assertEqual(mapped[1][0]["DriveLetter"], "E")
        self.assertEqual(mapped[2][0]["DriveLetter"], "F")

        # Simulate F: changing to G: while physical disk remains Disk 2
        partitions_reassigned = [
            {"DiskNumber": 0, "DriveLetter": "C"},
            {"DiskNumber": 1, "DriveLetter": "E"},
            {"DiskNumber": 2, "DriveLetter": "G"},
        ]
        volumes_reassigned = [
            {"DriveLetter": "C", "FileSystem": "NTFS"},
            {"DriveLetter": "E", "FileSystem": "NTFS"},
            {"DriveLetter": "G", "FileSystem": "NTFS"},
        ]
        remapped = map_disk_to_volumes(disks, partitions_reassigned, volumes_reassigned)
        self.assertEqual(remapped[2][0]["DriveLetter"], "G")


if __name__ == "__main__":
    unittest.main()

