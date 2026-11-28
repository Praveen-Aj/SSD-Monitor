"""Integration tests covering disconnection/reconnection, worker isolation, UI queue, reports, and restart recovery."""

from __future__ import annotations

import csv
from pathlib import Path
import queue
import tempfile
import time
import unittest
from unittest.mock import MagicMock

from core.database import DatabaseManager
from core.report_generator import ReportGenerator
from services.monitoring_service import MonitoringService


class TestIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self.db_path = self.tmp_path / "integration.db"
        self.db = DatabaseManager(self.db_path)

    def tearDown(self) -> None:
        self.db.close()
        self._tmpdir.cleanup()

    def test_e_and_f_disconnection_and_reconnection_state_flow(self) -> None:
        # Scenarios (5), (6), (7): E: disconnection, F: disconnection, reconnection
        e_uid = self.db.upsert_device(
            {
                "hardware_uid": "SERIAL:FOXIN512",
                "uid_confidence": "HIGH",
                "model": "Foxin FX 512 Pro",
                "bus_type": "USB",
                "disk_number": 1,
                "is_connected": True,
                "is_target": True,
            }
        )
        f_uid = self.db.upsert_device(
            {
                "hardware_uid": "PNP:USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "uid_confidence": "MEDIUM",
                "model": "External 1 TB",
                "bus_type": "USB",
                "disk_number": 2,
                "is_connected": True,
                "is_target": True,
            }
        )

        # Disconnect E: and F:
        self.db.upsert_device({"hardware_uid": e_uid, "uid_confidence": "HIGH", "disk_number": None, "is_connected": False, "is_target": True})
        self.db.upsert_device({"hardware_uid": f_uid, "uid_confidence": "MEDIUM", "disk_number": None, "is_connected": False, "is_target": True})
        self.db.insert_usb_event({"event_type": "UNEXPECTED_DISAPPEARANCE", "hardware_uid": e_uid, "drive_letter": "E", "unexpected_removal": True})
        self.db.insert_usb_event({"event_type": "UNEXPECTED_DISAPPEARANCE", "hardware_uid": f_uid, "drive_letter": "F", "unexpected_removal": True})

        self.assertEqual(len(self.db.get_devices(connected_only=True)), 0)

        # Reconnect E: and F: on swapped disk numbers
        self.db.upsert_device({"hardware_uid": e_uid, "uid_confidence": "HIGH", "disk_number": 2, "is_connected": True, "is_target": True})
        self.db.upsert_device({"hardware_uid": f_uid, "uid_confidence": "MEDIUM", "disk_number": 1, "is_connected": True, "is_target": True})
        connected = {d["hardware_uid"]: d for d in self.db.get_devices(connected_only=True)}
        self.assertEqual(len(connected), 2)
        self.assertEqual(connected[e_uid]["disk_number"], 2)
        self.assertEqual(connected[f_uid]["disk_number"], 1)

    def test_worker_failure_isolation_and_ui_queue_responsiveness(self) -> None:
        # Scenarios (17) & (18): Monitoring worker failure isolation & queue-based UI updates
        ui_queue: queue.Queue[dict] = queue.Queue()

        device_mgr = MagicMock()
        device_mgr.discover_all.return_value = {
            "ok": True,
            "devices": [
                {
                    "hardware_uid": "SERIAL:C_NVME",
                    "uid_confidence": "HIGH",
                    "model": "Samsung NVMe",
                    "serial_number": "C_NVME",
                    "health_status": "Healthy",
                    "is_connected": True,
                }
            ],
            "volumes": [
                {
                    "hardware_uid": "SERIAL:C_NVME",
                    "drive_letter": "C",
                    "filesystem": "NTFS",
                    "health_status": "Healthy",
                    "total_bytes": 1_000_000_000_000,
                    "free_bytes": 500_000_000_000,
                }
            ],
        }

        disk_mon = MagicMock()
        disk_mon.poll.return_value = {"ok": True, "target_status": {"C": {"status": "ONLINE"}}}

        # Failing event monitor must NOT crash other workers
        event_mon = MagicMock()
        event_mon.poll.side_effect = RuntimeError("Simulated Get-WinEvent failure")

        fs_mon = MagicMock()
        fs_mon.poll.return_value = {"ok": True, "volumes": device_mgr.discover_all.return_value["volumes"]}

        smart_mon = MagicMock()
        smart_mon.poll.return_value = {"ok": True, "smart": {}}

        usb_mon = MagicMock()
        usb_mon.poll.return_value = {"ok": True, "usb_events": []}

        svc = MonitoringService(
            db=self.db,
            config={
                "target_drives": ["C", "E", "F"],
                "intervals": {
                    "availability": 0.5,
                    "disk": 0.5,
                    "events": 0.5,
                    "filesystem": 0.5,
                    "smart": 0.5,
                    "usb": 0.5,
                    "health_eval": 0.5,
                },
            },
            ui_queue=ui_queue,
            device_manager=device_mgr,
            disk_monitor=disk_mon,
            event_monitor=event_mon,
            filesystem_monitor=fs_mon,
            smart_monitor=smart_mon,
            usb_monitor=usb_mon,
        )

        svc.start()
        try:
            deadline = time.monotonic() + 3.0
            seen_types: set[str] = set()
            while time.monotonic() < deadline and not {"worker_error", "availability_update", "health_update"}.issubset(seen_types):
                try:
                    msg = ui_queue.get(timeout=0.2)
                    seen_types.add(msg["type"])
                except queue.Empty:
                    pass
        finally:
            svc.stop(timeout=2.0)

        self.assertIn("worker_error", seen_types)
        self.assertIn("availability_update", seen_types)
        self.assertIn("health_update", seen_types)
        state = svc.get_latest_state()
        self.assertFalse(state["worker_status"]["events"]["ok"])
        self.assertTrue(state["worker_status"]["disk"]["ok"])

    def test_report_generation_csv_and_html_and_protected_drives(self) -> None:
        # Scenario (19): Report generation (CSV & HTML) and E:/F: write protection
        gen = ReportGenerator(base_dir=self.tmp_path)
        rows = [
            {
                "hardware_uid": "SERIAL:C_NVME",
                "drive_letter": "C",
                "drive_label": "C: (Samsung NVMe)",
                "model": "Samsung NVMe",
                "bus_type": "NVMe",
                "is_connected": True,
                "availability_pct": 100.0,
                "overall_status": "HEALTHY",
                "headline_reason": "HEALTHY - ALL DIMENSIONS NOMINAL",
                "temperature_c": 38.0,
                "smart_status": "OK",
                "total_bytes": 1_000_000_000_000,
                "free_bytes": 600_000_000_000,
                "free_pct": 60.0,
            }
        ]
        csv_path = gen.generate_daily_csv(rows)
        self.assertTrue(csv_path.exists())
        with csv_path.open("r", encoding="utf-8") as f:
            parsed = list(csv.DictReader(f))
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["hardware_uid"], "SERIAL:C_NVME")

        html_path = gen.generate_health_html(
            drive_reports=[
                {
                    "hardware_uid": "SERIAL:C_NVME",
                    "drive_label": "C: (Samsung NVMe)",
                    "overall_status": "HEALTHY",
                    "headline_reason": "HEALTHY - ALL DIMENSIONS NOMINAL",
                    "confirmed_facts": ["All telemetry nominal."],
                    "possible_causes": [],
                    "recommendations": ["Continue passive monitoring."],
                }
            ],
            inventory=rows,
        )
        self.assertTrue(html_path.exists())
        content = html_path.read_text(encoding="utf-8")
        self.assertIn("Samsung NVMe", content)
        self.assertIn("HEALTHY", content)

        # Must refuse writing to E: or F:
        with self.assertRaises(ValueError):
            gen.generate_daily_csv(rows, output_path="E:\\forbidden_report.csv")
        with self.assertRaises(ValueError):
            gen.generate_health_html([], output_path="F:\\forbidden_report.html")

    def test_application_restart_and_state_recovery(self) -> None:
        # Scenario (20): Application restart and state recovery
        self.db.upsert_device(
            {
                "hardware_uid": "SERIAL:E_FOXIN",
                "uid_confidence": "HIGH",
                "model": "Foxin FX 512 Pro",
                "disk_number": 1,
                "is_connected": True,
                "is_target": True,
            }
        )
        self.db.set_watermark("UASPStor", 4321)
        self.db.insert_event(
            {
                "provider": "UASPStor",
                "record_id": 4321,
                "event_id": 129,
                "time_created_utc": "2026-11-28T10:00:00Z",
                "message": "Reset to device, \\Device\\RaidPort2, was issued.",
            }
        )
        self.db.upsert_alert(
            {
                "alert_key": "UNMAPPED:EVENT:UASPStor:129",
                "category": "EVENT",
                "severity": "WARNING",
                "title": "UASPStor Event 129",
                "message": "Reset detected",
            }
        )
        self.db.close()

        # Reopen fresh DatabaseManager on same SQLite file
        self.db = DatabaseManager(self.db_path)
        self.assertEqual(self.db.get_watermark("UASPStor"), 4321)
        self.assertEqual(len(self.db.get_devices()), 1)
        self.assertEqual(len(self.db.get_events(provider="UASPStor")), 1)
        self.assertEqual(len(self.db.get_alerts(status="ACTIVE")), 1)
        # Re-inserting same event after restart must be ignored
        self.assertFalse(
            self.db.insert_event(
                {
                    "provider": "UASPStor",
                    "record_id": 4321,
                    "event_id": 129,
                    "time_created_utc": "2026-11-28T10:00:00Z",
                    "message": "Reset to device, \\Device\\RaidPort2, was issued.",
                }
            )
        )


if __name__ == "__main__":
    unittest.main()

