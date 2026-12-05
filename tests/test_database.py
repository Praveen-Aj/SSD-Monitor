"""Tests for core.database.DatabaseManager."""

from __future__ import annotations

import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from core.database import DatabaseManager


class TestDatabaseManager(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self.db_path = self.tmp_path / "test_ssd_monitor.db"
        self.db = DatabaseManager(self.db_path)

    def tearDown(self) -> None:
        self.db.close()
        self._tmpdir.cleanup()

    def test_wal_mode_and_integrity(self) -> None:
        ok, detail = self.db.verify_integrity()
        self.assertTrue(ok)
        self.assertEqual(detail.lower(), "ok")

    def test_device_and_volume_lifecycle(self) -> None:
        uid = self.db.upsert_device(
            {
                "hardware_uid": "SERIAL:FOXIN512",
                "uid_confidence": "HIGH",
                "friendly_name": "Foxin FX 512 Pro",
                "model": "Foxin FX 512 Pro",
                "serial_number": "FOXIN512",
                "bus_type": "SATA",
                "disk_number": 1,
                "is_connected": True,
                "is_target": True,
            }
        )
        self.assertEqual(uid, "SERIAL:FOXIN512")

        self.db.upsert_volume(
            {
                "volume_uid": "VOL:E",
                "hardware_uid": uid,
                "drive_letter": "E",
                "filesystem": "NTFS",
                "total_bytes": 512_000_000_000,
                "free_bytes": 256_000_000_000,
                "used_bytes": 256_000_000_000,
                "used_pct": 50.0,
                "is_mounted": True,
            }
        )
        devices = self.db.get_devices(connected_only=True)
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["disk_number"], 1)

        # Simulate disk-number change + disconnect
        self.db.upsert_device(
            {
                "hardware_uid": uid,
                "uid_confidence": "HIGH",
                "disk_number": None,
                "is_connected": False,
                "is_target": True,
            }
        )
        self.assertEqual(len(self.db.get_devices(connected_only=True)), 0)
        all_devices = self.db.get_devices(connected_only=False)
        self.assertEqual(len(all_devices), 1)
        self.assertEqual(all_devices[0]["is_connected"], 0)

    def test_duplicate_event_prevention_and_watermarks(self) -> None:
        # Scenario (13): Duplicate event prevention
        event = {
            "provider": "UASPStor",
            "record_id": 1001,
            "event_id": 129,
            "level": "Warning",
            "time_created_utc": "2026-11-28T10:00:00Z",
            "message": "Reset to device, \\Device\\RaidPort2, was issued.",
            "correlation_status": "UNMAPPED",
        }
        self.assertTrue(self.db.insert_event(event))
        self.assertFalse(self.db.insert_event(event))

        events = self.db.get_events(provider="UASPStor")
        self.assertEqual(len(events), 1)

        self.assertIsNone(self.db.get_watermark("UASPStor"))
        self.db.set_watermark("UASPStor", 1001)
        self.assertEqual(self.db.get_watermark("UASPStor"), 1001)

    def test_alert_deduplication_and_lifecycle(self) -> None:
        # Scenario (14): Alert deduplication
        alert_payload = {
            "alert_key": "EVENT_RESET:E",
            "category": "STORAGE_EVENT",
            "severity": "WARNING",
            "title": "Reset to device on E:",
            "message": "UASPStor Event 129 detected",
            "drive_letter": "E",
            "timestamp_utc": "2026-11-28T10:00:00Z",
        }
        id1 = self.db.upsert_alert(alert_payload)
        alert_payload["timestamp_utc"] = "2026-11-28T10:05:00Z"
        id2 = self.db.upsert_alert(alert_payload)
        self.assertEqual(id1, id2)

        active = self.db.get_alerts(status="ACTIVE")
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["occurrence_count"], 2)
        self.assertEqual(active[0]["first_seen_utc"], "2026-11-28T10:00:00Z")
        self.assertEqual(active[0]["last_seen_utc"], "2026-11-28T10:05:00Z")

        self.assertTrue(self.db.acknowledge_alert("EVENT_RESET:E"))
        self.assertEqual(len(self.db.get_alerts(status="ACKNOWLEDGED")), 1)
        self.assertTrue(self.db.resolve_alert("EVENT_RESET:E"))
        self.assertEqual(len(self.db.get_alerts(status="RESOLVED")), 1)

    def test_smart_null_vs_zero_preservation(self) -> None:
        # Scenario (15): SMART unavailable/NULL handling
        uid = self.db.upsert_device(
            {
                "hardware_uid": "PNP:USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "uid_confidence": "MEDIUM",
                "friendly_name": "External 1 TB",
                "is_target": True,
            }
        )
        self.db.insert_smart_snapshot(
            {
                "hardware_uid": uid,
                "query_status": "UNAVAILABLE",
                "temperature_c": None,
                "wear_pct": None,
                "read_errors_total": None,
                "read_errors_uncorrected": 0,
                "write_errors_total": None,
                "write_errors_uncorrected": None,
                "power_on_hours": None,
                "start_stop_cycles": None,
            }
        )
        latest = self.db.get_latest_smart(uid)
        self.assertEqual(len(latest), 1)
        self.assertIsNone(latest[0]["temperature_c"])
        self.assertIsNone(latest[0]["wear_pct"])
        self.assertIsNone(latest[0]["read_errors_total"])
        self.assertEqual(latest[0]["read_errors_uncorrected"], 0)

    def test_database_backup_and_recovery(self) -> None:
        # Scenario (16): Database backup & recovery
        self.db.upsert_device(
            {
                "hardware_uid": "SERIAL:C_NVME",
                "uid_confidence": "HIGH",
                "friendly_name": "Samsung NVMe",
                "is_target": True,
            }
        )
        backup_dir = self.tmp_path / "backups"
        backup_path = self.db.backup_database(backup_dir)
        self.assertTrue(backup_path.exists())
        self.db.close()

        # Corrupt primary DB file
        self.db_path.write_bytes(b"not-a-valid-sqlite-header-corrupted-bytes")
        with self.assertRaises(sqlite3.DatabaseError):
            DatabaseManager(self.db_path)

        # Recover from backup
        self.db_path.write_bytes(backup_path.read_bytes())
        self.db = DatabaseManager(self.db_path)
        ok, _ = self.db.verify_integrity()
        self.assertTrue(ok)
        self.assertEqual(len(self.db.get_devices()), 1)

    def test_concurrent_thread_writes(self) -> None:
        errors: list[Exception] = []

        def worker(idx: int) -> None:
            try:
                for i in range(10):
                    self.db.insert_event(
                        {
                            "provider": "disk",
                            "record_id": idx * 100 + i,
                            "event_id": 51,
                            "time_created_utc": "2026-11-28T10:00:00Z",
                            "message": f"Event {idx}-{i}",
                        }
                    )
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(t,)) for t in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        self.assertEqual(len(self.db.get_events(provider="disk", limit=100)), 40)


if __name__ == "__main__":
    unittest.main()

