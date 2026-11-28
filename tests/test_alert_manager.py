"""Tests for core.alert_manager.AlertManager."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from core.alert_manager import (
    ALERT_ACKNOWLEDGED,
    ALERT_ACTIVE,
    ALERT_RESOLVED,
    SEVERITY_CRITICAL,
    SEVERITY_DEGRADED,
    SEVERITY_WARNING,
    AlertManager,
)
from core.database import DatabaseManager


class TestAlertManager(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(Path(self._tmpdir.name) / "alerts.db")
        self.notified: list[str] = []
        self.manager = AlertManager(
            db=self.db,
            config={
                "thresholds": {
                    "capacity": {"warning_pct": 20, "critical_pct": 10},
                    "temperature": {"warning_c": 55, "critical_c": 70},
                }
            },
            notify_callback=lambda alert: self.notified.append(alert.alert_key),
        )

    def tearDown(self) -> None:
        self.db.close()
        self._tmpdir.cleanup()

    def test_alert_deduplication_and_notification_once(self) -> None:
        # Scenario (14): Alert deduplication
        a1 = self.manager.record_alert(
            alert_key="SERIAL:E:EVENT:UASPStor:129",
            hardware_uid="SERIAL:E",
            drive_label="E: (Foxin FX 512 Pro)",
            severity=SEVERITY_DEGRADED,
            category="EVENT",
            title="UASPStor Event 129",
            message="Reset to device",
            timestamp_utc="2026-11-28T10:00:00Z",
        )
        a2 = self.manager.record_alert(
            alert_key="SERIAL:E:EVENT:UASPStor:129",
            hardware_uid="SERIAL:E",
            drive_label="E: (Foxin FX 512 Pro)",
            severity=SEVERITY_DEGRADED,
            category="EVENT",
            title="UASPStor Event 129",
            message="Reset to device again",
            timestamp_utc="2026-11-28T10:02:30Z",
        )
        self.assertEqual(a1.alert_key, a2.alert_key)
        self.assertEqual(a2.total_count, 2)
        self.assertEqual(a2.time_window, "2m 30s")
        # Notification fires only once on initial creation
        self.assertEqual(self.notified, ["SERIAL:E:EVENT:UASPStor:129"])

        # Acknowledge and resolve
        self.assertTrue(self.manager.acknowledge_alert("SERIAL:E:EVENT:UASPStor:129"))
        self.assertEqual(self.manager._alerts["SERIAL:E:EVENT:UASPStor:129"].status, ALERT_ACKNOWLEDGED)
        self.assertTrue(self.manager.resolve_alert("SERIAL:E:EVENT:UASPStor:129"))
        self.assertEqual(self.manager._alerts["SERIAL:E:EVENT:UASPStor:129"].status, ALERT_RESOLVED)

        # Re-occurring after resolve reopens and notifies again
        a3 = self.manager.record_alert(
            alert_key="SERIAL:E:EVENT:UASPStor:129",
            hardware_uid="SERIAL:E",
            drive_label="E: (Foxin FX 512 Pro)",
            severity=SEVERITY_DEGRADED,
            category="EVENT",
            title="UASPStor Event 129",
            message="Reset recurred",
            timestamp_utc="2026-11-28T10:10:00Z",
        )
        self.assertEqual(a3.status, ALERT_ACTIVE)
        self.assertEqual(a3.total_count, 3)
        self.assertEqual(len(self.notified), 2)

    def test_evaluate_drive_events_and_thresholds(self) -> None:
        device = {"hardware_uid": "SERIAL:F", "model": "External 1 TB"}
        volumes = [{"drive_letter": "F", "size_bytes": 1000, "free_bytes": 80}]  # 8% free -> CRITICAL
        smart = {"temperature_c": 58.0}  # >= 55 -> WARNING
        events = [
            {"provider": "disk", "event_id": 51, "correlation_confidence": "CONFIRMED", "message": "Paging error"},
            {"provider": "disk", "event_id": 153, "correlation_confidence": "CONFIRMED", "message": "IO retried"},
            {"provider": "Ntfs", "event_id": 50, "correlation_confidence": "CONFIRMED", "message": "Delayed write failed"},
            {"provider": "Microsoft-Windows-Ntfs", "event_id": 140, "correlation_confidence": "CONFIRMED", "message": "Flush failed"},
        ]
        triggered = self.manager.evaluate_drive(device, volumes=volumes, smart=smart, events=events)
        keys = {a.alert_key: a for a in triggered}
        self.assertEqual(keys["SERIAL:F:CAPACITY:F:CRITICAL"].severity, SEVERITY_CRITICAL)
        self.assertEqual(keys["SERIAL:F:THERMAL:WARNING"].severity, SEVERITY_WARNING)
        self.assertEqual(keys["SERIAL:F:EVENT:disk:51"].severity, SEVERITY_WARNING)
        self.assertEqual(keys["SERIAL:F:EVENT:disk:153"].severity, SEVERITY_WARNING)
        self.assertEqual(keys["SERIAL:F:EVENT:Ntfs:50"].severity, SEVERITY_DEGRADED)
        self.assertEqual(keys["SERIAL:F:EVENT:Microsoft-Windows-Ntfs:140"].severity, SEVERITY_DEGRADED)


if __name__ == "__main__":
    unittest.main()

