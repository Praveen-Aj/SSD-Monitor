"""Tests for core.health_analyzer.HealthAnalyzer."""

from __future__ import annotations

import unittest

from core.health_analyzer import (
    STATUS_CRITICAL,
    STATUS_DEGRADED,
    STATUS_GOOD_WITH_WARNINGS,
    STATUS_HEALTHY,
    STATUS_UNKNOWN,
    HealthAnalyzer,
)


class TestHealthAnalyzer(unittest.TestCase):
    def setUp(self) -> None:
        self.analyzer = HealthAnalyzer(
            {
                "thresholds": {
                    "capacity": {"warning_pct": 20, "critical_pct": 10},
                    "temperature": {"warning_c": 55, "critical_c": 70},
                    "event_alert_thresholds": {"reset_storm_count": 3},
                }
            }
        )

    def test_healthy_nvme_drive(self) -> None:
        report = self.analyzer.analyze_drive(
            device={
                "hardware_uid": "SERIAL:S64GNX0T123456A",
                "model": "Samsung SSD 980 PRO 1TB",
                "serial_number": "S64GNX0T123456A",
                "uid_confidence": "HIGH",
                "health_status": "Healthy",
                "is_connected": True,
            },
            volumes=[
                {
                    "drive_letter": "C",
                    "filesystem": "NTFS",
                    "health_status": "Healthy",
                    "total_bytes": 1_000_000_000_000,
                    "free_bytes": 600_000_000_000,
                }
            ],
            smart={
                "status": "OK",
                "temperature_c": 38.0,
                "wear": 4.0,
                "read_errors_total": 0,
                "write_errors_total": 0,
            },
            events=[],
            usb_events=[],
            snapshot={"availability_status": "AVAILABLE"},
        )
        self.assertEqual(report.overall_status, STATUS_HEALTHY)
        self.assertEqual(len(report.dimensions), 5)
        self.assertEqual(report.dimensions["hardware_health"].status, STATUS_HEALTHY)
        self.assertEqual(report.dimensions["capacity"].status, STATUS_HEALTHY)

    def test_smart_unavailable_null_handling(self) -> None:
        # Scenario (15): SMART unavailable / NULL must never be treated as 0
        report = self.analyzer.analyze_drive(
            device={
                "hardware_uid": "PNP:USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
                "model": "External 1 TB",
                "health_status": "Healthy",
                "is_connected": True,
            },
            volumes=[
                {
                    "drive_letter": "F",
                    "filesystem": "NTFS",
                    "health_status": "Healthy",
                    "total_bytes": 1_000_000_000_000,
                    "free_bytes": 700_000_000_000,
                }
            ],
            smart={
                "status": "NOT_AVAILABLE",
                "temperature_c": None,
                "wear": None,
                "read_errors_total": None,
                "write_errors_total": None,
            },
        )
        hw_dim = report.dimensions["hardware_health"]
        self.assertIsNone(hw_dim.metrics["temperature_c"])
        self.assertIsNone(hw_dim.metrics["wear_pct"])
        self.assertIsNone(hw_dim.metrics["read_errors_total"])
        self.assertTrue(any("NOT_AVAILABLE" in f or "NOT AVAILABLE" in f for f in hw_dim.confirmed_facts))

    def test_disconnected_drive_status(self) -> None:
        # Scenario (5) & (6): Disconnected E: or F:
        report = self.analyzer.analyze_drive(
            device={
                "hardware_uid": "SERIAL:FOXIN512",
                "model": "Foxin FX 512 Pro",
                "is_connected": False,
            },
            volumes=[],
            smart={},
        )
        self.assertEqual(report.dimensions["hardware_health"].status, STATUS_UNKNOWN)
        self.assertIn("disconnected", report.dimensions["hardware_health"].summary.lower())

    def test_uaspstor_129_confirmed_vs_unmapped(self) -> None:
        # Scenario (8) & (12): Confirmed vs unmapped UASPStor Event 129
        events = [
            {
                "provider": "UASPStor",
                "event_id": 129,
                "correlation_confidence": "CONFIRMED",
                "message": "Reset to device, \\Device\\RaidPort1, was issued.",
            },
            {
                "provider": "UASPStor",
                "event_id": 129,
                "correlation_confidence": "CONFIRMED",
                "message": "Reset to device, \\Device\\RaidPort1, was issued.",
            },
            {
                "provider": "UASPStor",
                "event_id": 129,
                "correlation_confidence": "CONFIRMED",
                "message": "Reset to device, \\Device\\RaidPort1, was issued.",
            },
        ]
        report = self.analyzer.analyze_drive(
            device={
                "hardware_uid": "SERIAL:FOXIN512",
                "model": "Foxin FX 512 Pro",
                "health_status": "Healthy",
                "is_connected": True,
            },
            volumes=[{"drive_letter": "E", "total_bytes": 500_000_000_000, "free_bytes": 300_000_000_000}],
            events=events,
        )
        self.assertEqual(report.dimensions["communication_reliability"].status, STATUS_DEGRADED)
        self.assertTrue(any("Confirmed 3 bus/device reset" in f for f in report.confirmed_facts))
        self.assertTrue(len(report.possible_causes) > 0)

        # Unmapped RaidPort4/RaidPort9 must NOT be attributed as confirmed
        unmapped_report = self.analyzer.analyze_drive(
            device={
                "hardware_uid": "SERIAL:FOXIN512",
                "model": "Foxin FX 512 Pro",
                "health_status": "Healthy",
                "is_connected": True,
            },
            volumes=[{"drive_letter": "E", "total_bytes": 500_000_000_000, "free_bytes": 300_000_000_000}],
            events=[
                {
                    "provider": "UASPStor",
                    "event_id": 129,
                    "correlation_confidence": "UNMAPPED",
                    "message": "Reset to device, \\Device\\RaidPort9, was issued.",
                }
            ],
        )
        self.assertEqual(
            unmapped_report.dimensions["communication_reliability"].status,
            STATUS_GOOD_WITH_WARNINGS,
        )
        self.assertTrue(any("NOT conclusively attributed" in f for f in unmapped_report.confirmed_facts))

    def test_critical_disk_event_7_and_capacity(self) -> None:
        report = self.analyzer.analyze_drive(
            device={
                "hardware_uid": "SERIAL:C_NVME",
                "model": "Samsung NVMe",
                "health_status": "Healthy",
                "is_connected": True,
            },
            volumes=[{"drive_letter": "C", "total_bytes": 1000, "free_bytes": 50}],  # 5% free
            smart={"status": "OK", "temperature_c": 72.0},
            events=[{"provider": "disk", "event_id": 7, "correlation_confidence": "CONFIRMED"}],
        )
        self.assertEqual(report.overall_status, STATUS_CRITICAL)
        self.assertEqual(report.dimensions["hardware_health"].status, STATUS_CRITICAL)
        self.assertEqual(report.dimensions["capacity"].status, STATUS_CRITICAL)


if __name__ == "__main__":
    unittest.main()
