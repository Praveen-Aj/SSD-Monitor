"""Tests for core.event_monitor (EventCorrelationEngine and EventMonitor)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core.database import DatabaseManager
from core.event_monitor import EventCorrelationEngine, EventMonitor
from utils.powershell import PSResult


class TestEventMonitor(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(Path(self._tmpdir.name) / "events.db")
        self.devices = [
            {
                "hardware_uid": "SERIAL:C_NVME",
                "disk_number": 0,
                "bus_type": "NVMe",
                "pnp_device_id": "SCSI\\DISK&VEN_NVME&PROD_SAMSUNG\\5&1111&0&000000",
                "drive_letters": ["C"],
            },
            {
                "hardware_uid": "SERIAL:E_FOXIN",
                "disk_number": 1,
                "bus_type": "USB",
                "pnp_device_id": "USBSTOR\\DISK&VEN_FOXIN&PROD_FX512\\123456",
                "usb_parent_id": "USB\\VID_174C&PID_55AA\\FOXIN123",
                "drive_letters": ["E"],
            },
            {
                "hardware_uid": "PNP:USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "disk_number": 2,
                "bus_type": "USB",
                "pnp_device_id": "USBSTOR\\DISK&VEN_REALTEK&PROD_RTL9210\\000000",
                "usb_parent_id": "USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "drive_letters": ["F"],
            },
        ]
        for dev in self.devices:
            self.db.upsert_device(
                {
                    "hardware_uid": dev["hardware_uid"],
                    "uid_confidence": "HIGH",
                    "disk_number": dev["disk_number"],
                    "bus_type": dev["bus_type"],
                    "pnp_device_id": dev["pnp_device_id"],
                }
            )
        self.volumes = [
            {"drive_letter": "C", "hardware_uid": "SERIAL:C_NVME", "disk_number": 0},
            {"drive_letter": "E", "hardware_uid": "SERIAL:E_FOXIN", "disk_number": 1},
            {
                "drive_letter": "F",
                "hardware_uid": "PNP:USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "disk_number": 2,
            },
        ]
        self.engine = EventCorrelationEngine()

    def tearDown(self) -> None:
        self.db.close()
        self._tmpdir.cleanup()

    def test_uaspstor_129_unmapped_raidport_does_not_blame_e(self) -> None:
        # Scenario (8) & (12): UASPStor Event 129 with RaidPort4/RaidPort9 across multiple USB drives
        for port in ("RaidPort4", "RaidPort9"):
            corr = self.engine.correlate(
                {
                    "provider": "UASPStor",
                    "event_id": 129,
                    "message": f"Reset to device, \\Device\\{port}, was issued.",
                },
                self.devices,
                self.volumes,
            )
            self.assertIn(corr["correlation_status"], ("POSSIBLE DEVICE CORRELATION", "UNMAPPED STORAGE EVENT"))
            self.assertIsNone(corr["hardware_uid"])
            self.assertIsNone(corr["drive_letter"])

    def test_uaspstor_129_confirmed_with_usb_instance_or_verified_port(self) -> None:
        # Scenario (8): Confirmed via USB parent/instance token
        corr = self.engine.correlate(
            {
                "provider": "UASPStor",
                "event_id": 129,
                "message": "Reset to device USB\\VID_0BDA&PID_9201\\MSFT30012345679017 issued.",
            },
            self.devices,
            self.volumes,
        )
        self.assertEqual(corr["correlation_status"], "CONFIRMED")
        self.assertEqual(corr["drive_letter"], "F")

        # Verified RAID port mapping
        verified_engine = EventCorrelationEngine(verified_raid_ports={"RaidPort2": "SERIAL:E_FOXIN"})
        corr2 = verified_engine.correlate(
            {
                "provider": "UASPStor",
                "event_id": 129,
                "message": "Reset to device, \\Device\\RaidPort2, was issued.",
            },
            self.devices,
            self.volumes,
        )
        self.assertEqual(corr2["correlation_status"], "CONFIRMED")
        self.assertEqual(corr2["hardware_uid"], "SERIAL:E_FOXIN")

    def test_disk_51_and_153_parsing(self) -> None:
        # Scenario (9): Disk Event 51
        corr51 = self.engine.correlate(
            {
                "provider": "disk",
                "event_id": 51,
                "message": "An error was detected on device \\Device\\Harddisk1\\DR1 during a paging operation.",
            },
            self.devices,
            self.volumes,
        )
        self.assertEqual(corr51["correlation_status"], "CONFIRMED")
        self.assertEqual(corr51["disk_number"], 1)
        self.assertEqual(corr51["drive_letter"], "E")

        # Scenario (10): Disk Event 153
        corr153 = self.engine.correlate(
            {
                "provider": "disk",
                "event_id": 153,
                "message": "The IO operation at logical block address 0x1a2b for Disk 2 was retried.",
            },
            self.devices,
            self.volumes,
        )
        self.assertEqual(corr153["correlation_status"], "CONFIRMED")
        self.assertEqual(corr153["disk_number"], 2)
        self.assertEqual(corr153["drive_letter"], "F")

    def test_ntfs_50_and_140_parsing(self) -> None:
        # Scenario (11): NTFS Event 50 & 140
        corr50 = self.engine.correlate(
            {
                "provider": "Ntfs",
                "event_id": 50,
                "message": "{Delayed Write Failed} Windows was unable to save all the data for the file E:\\test.bin.",
            },
            self.devices,
            self.volumes,
        )
        self.assertEqual(corr50["correlation_status"], "CONFIRMED")
        self.assertEqual(corr50["drive_letter"], "E")

        corr140 = self.engine.correlate(
            {
                "provider": "Microsoft-Windows-Ntfs",
                "event_id": 140,
                "message": "The system failed to flush data to the transaction log. Corruption may occur in VolumeId: F:.",
            },
            self.devices,
            self.volumes,
        )
        self.assertEqual(corr140["correlation_status"], "CONFIRMED")
        self.assertEqual(corr140["drive_letter"], "F")

    def test_poll_skips_missing_providers_and_prevents_duplicates(self) -> None:
        # Scenario (13) + missing StorPort/Kernel-PnP handling
        monitor = EventMonitor(db=self.db, correlation_engine=self.engine)

        def fake_ps(script: str, timeout: int = 15, parse_json: bool = False) -> PSResult:
            if "Get-WinEvent -ListProvider" in script:
                # StorPort and Kernel-PnP are NOT registered on this Windows 11 host
                return PSResult(
                    ok=True,
                    stdout='["disk","UASPStor","Ntfs","Microsoft-Windows-Ntfs"]',
                    stderr="",
                    returncode=0,
                    data=["disk", "UASPStor", "Ntfs", "Microsoft-Windows-Ntfs"],
                )
            if "$specs = @(" in script:
                payload: dict[str, dict[str, object]] = {}
                if "Provider='disk'" in script:
                    payload["disk"] = {
                        "ok": True,
                        "events": [
                            {
                                "RecordId": 500,
                                "Id": 51,
                                "LevelDisplayName": "Warning",
                                "ProviderName": "disk",
                                "LogName": "System",
                                "TimeCreated": "2026-11-28T10:00:00Z",
                                "Message": "Error on \\Device\\Harddisk1\\DR1",
                            }
                        ],
                        "error": "",
                    }
                if "Provider='UASPStor'" in script:
                    payload["UASPStor"] = {
                        "ok": True,
                        "events": [
                            {
                                "RecordId": 900,
                                "Id": 129,
                                "LevelDisplayName": "Warning",
                                "ProviderName": "UASPStor",
                                "LogName": "System",
                                "TimeCreated": "2026-11-28T10:01:00Z",
                                "Message": "Reset to device, \\Device\\RaidPort4, was issued.",
                            }
                        ],
                        "error": "",
                    }
                for p in ("Ntfs", "Microsoft-Windows-Ntfs"):
                    if f"Provider='{p}'" in script:
                        payload[p] = {"ok": True, "events": [], "error": ""}
                return PSResult(ok=True, stdout="", stderr="", returncode=0, data=payload)
            return PSResult(ok=True, stdout="{}", stderr="", returncode=0, data={})

        with patch("core.event_monitor.run_powershell", side_effect=fake_ps):
            res1 = monitor.poll(devices=self.devices, volumes=self.volumes)
            self.assertTrue(res1["ok"])
            self.assertEqual(len(res1["events"]), 2)
            self.assertNotIn("StorPort", res1["providers_checked"])
            self.assertEqual(self.db.get_watermark("disk"), 500)
            self.assertEqual(self.db.get_watermark("UASPStor"), 900)

            # Second poll with same events must yield 0 new events (watermark + DB UNIQUE)
            res2 = monitor.poll(devices=self.devices, volumes=self.volumes)
            self.assertEqual(len(res2["events"]), 0)


if __name__ == "__main__":
    unittest.main()

