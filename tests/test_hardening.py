"""Milestone 2 hardening tests: startup/shutdown safety, security, pagination, and continuity."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import create_app
from utils.helpers import SingleInstanceLock


class TestMilestone2Hardening(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = Path(self.tmp.name)
        (self.base / "data").mkdir(parents=True, exist_ok=True)
        (self.base / "logs").mkdir(parents=True, exist_ok=True)
        (self.base / "reports" / "daily").mkdir(parents=True, exist_ok=True)
        (self.base / "reports" / "health").mkdir(parents=True, exist_ok=True)
        (self.base / "backups").mkdir(parents=True, exist_ok=True)

        cfg = {
            "target_drives": ["C", "E", "F"],
            "intervals": {
                "availability": 15,
                "disk": 30,
                "events": 10,
                "filesystem": 60,
                "smart": 300,
                "report_hour": 0,
            },
            "thresholds": {
                "capacity": {"warning_pct": 20, "critical_pct": 10},
                "temperature": {"warning_c": 55, "critical_c": 70},
                "event_alert_thresholds": {
                    "window_minutes": 15,
                    "warning_count": 3,
                    "critical_count": 10,
                    "reset_storm_count": 3,
                    "critical_event_ids": [7, 15, 55, 98, 153, 157],
                },
            },
            "notifications": {"enabled": False},
            "retention_days": 90,
            "theme": "dark_cockpit",
            "paths": {
                "database": "data/test_hardening.db",
                "logs": "logs",
                "backups": "backups",
                "reports": "reports",
            },
            "logging": {"level": "INFO", "max_bytes": 1048576, "backup_count": 2},
        }
        self.cfg_path = self.base / "config.json"
        self.cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        self.db_path = self.base / "data" / "test_hardening.db"

    def tearDown(self) -> None:
        import logging
        logger = logging.getLogger("ssd_monitor")
        for h in list(logger.handlers):
            try:
                h.close()
                logger.removeHandler(h)
            except Exception:
                pass
        self.tmp.cleanup()

    def test_duplicate_startup_blocked_by_single_instance_lock(self) -> None:
        lock1 = SingleInstanceLock(name="Local\\SSDMonitorTestLock1", port=47391)
        lock2 = SingleInstanceLock(name="Local\\SSDMonitorTestLock1", port=47391)
        self.assertTrue(lock1.acquire())
        try:
            self.assertFalse(lock2.acquire())
        finally:
            lock1.release()

    def test_unmapped_events_filter_sorting_and_search(self) -> None:
        app = create_app(
            config_path=self.cfg_path,
            db_path=self.db_path,
            base_dir=self.base,
            start_services=False,
        )
        with TestClient(app) as client:
            db = app.state.monitor_state.db
            db.insert_event(
                {
                    "provider": "UASPStor",
                    "record_id": 1001,
                    "event_id": 129,
                    "level": "Warning",
                    "time_created_utc": "2026-11-28T10:00:00Z",
                    "message": "Reset to device, \\Device\\RaidPort4, was issued.",
                    "correlation_status": "UNMAPPED STORAGE EVENT",
                    "drive_letter": None,
                }
            )
            db.insert_event(
                {
                    "provider": "disk",
                    "record_id": 1002,
                    "event_id": 51,
                    "level": "Warning",
                    "time_created_utc": "2026-11-28T11:00:00Z",
                    "message": "An error was detected on device \\Device\\Harddisk0\\DR0 during a paging operation.",
                    "correlation_status": "CONFIRMED",
                    "drive_letter": "C",
                }
            )

            # Filter UNMAPPED
            res_unmapped = client.get("/api/v1/events?drive=UNMAPPED")
            self.assertEqual(res_unmapped.status_code, 200)
            body = res_unmapped.json()
            self.assertEqual(body["total"], 1)
            self.assertEqual(body["items"][0]["record_id"], 1001)

            # Search + sort_by + sort_dir
            res_search = client.get("/api/v1/events?search=RaidPort4&sort_by=event_id&sort_dir=asc")
            self.assertEqual(res_search.status_code, 200)
            self.assertEqual(res_search.json()["total"], 1)

    def test_settings_validation_rejects_invalid_thresholds_and_protected_paths(self) -> None:
        app = create_app(
            config_path=self.cfg_path,
            db_path=self.db_path,
            base_dir=self.base,
            start_services=False,
        )
        with TestClient(app) as client:
            current = client.get("/api/v1/settings").json()

            # Invalid capacity order
            bad_cap = json.loads(json.dumps(current))
            bad_cap["thresholds"]["capacity"]["warning_pct"] = 10
            bad_cap["thresholds"]["capacity"]["critical_pct"] = 20
            self.assertEqual(client.put("/api/v1/settings", json=bad_cap).status_code, 422)

            # Invalid temperature order
            bad_temp = json.loads(json.dumps(current))
            bad_temp["thresholds"]["temperature"]["warning_c"] = 75
            bad_temp["thresholds"]["temperature"]["critical_c"] = 70
            self.assertEqual(client.put("/api/v1/settings", json=bad_temp).status_code, 422)

            # Cannot disable essential error logging
            bad_log = json.loads(json.dumps(current))
            bad_log["essential_error_logging"] = False
            self.assertEqual(client.put("/api/v1/settings", json=bad_log).status_code, 422)

            # Cannot redirect DB or reports to E: or F:
            bad_path = json.loads(json.dumps(current))
            bad_path["paths"]["database"] = "E:\\ssd_monitor.db"
            self.assertEqual(client.put("/api/v1/settings", json=bad_path).status_code, 422)

    def test_graceful_shutdown_stops_workers_and_scheduler(self) -> None:
        app = create_app(
            config_path=self.cfg_path,
            db_path=self.db_path,
            base_dir=self.base,
            start_services=True,
        )
        with TestClient(app) as client:
            h1 = client.get("/api/v1/system/health")
            self.assertEqual(h1.status_code, 200)
            self.assertTrue(h1.json()["service_running"])
            # Simulate browser refresh polling
            h2 = client.get("/api/v1/system/health")
            self.assertEqual(h2.status_code, 200)
            self.assertTrue(h2.json()["service_running"])
            state = app.state.monitor_state

        # After lifespan exit, workers & scheduler must be stopped
        workers = state.service.get_worker_status()
        self.assertTrue(all(not w["running"] for w in workers.values()))
        sched_thread = getattr(state.scheduler, "_thread", None)
        self.assertTrue(sched_thread is None or not sched_thread.is_alive())

    def test_stop_script_ignores_unrelated_python_process(self) -> None:
        """Verify stop_ssd_monitor.ps1 checks CommandLine and never kills unrelated Python processes."""
        unrelated = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(15)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            # Create a temporary workspace copy with only data/ssd_monitor.pid and stop_ssd_monitor.ps1
            (self.base / "data" / "ssd_monitor.pid").write_text(
                json.dumps({"backend_pid": unrelated.pid, "frontend_pid": None}),
                encoding="utf-8",
            )
            stop_script = Path(__file__).resolve().parent.parent / "stop_ssd_monitor.ps1"
            copied_stop = self.base / "stop_ssd_monitor.ps1"
            copied_stop.write_text(stop_script.read_text(encoding="utf-8"), encoding="utf-8")

            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copied_stop)],
                cwd=str(self.base),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0)
            # Unrelated python process MUST still be alive!
            self.assertIsNone(unrelated.poll())
            # Stale PID file should be cleaned up
            self.assertFalse((self.base / "data" / "ssd_monitor.pid").exists())
        finally:
            unrelated.terminate()
            unrelated.wait(timeout=5)

    def test_drive_detail_synthesizes_missing_volume_uid_and_ignores_benign_ntfs_98(self) -> None:
        from core.alert_manager import AlertManager

        app = create_app(
            config_path=self.cfg_path,
            db_path=self.db_path,
            base_dir=self.base,
            start_services=False,
        )
        with TestClient(app) as client:
            state = app.state.monitor_state
            uid = "SERIAL:FD2025072800BD"
            state.db.upsert_device(
                {
                    "hardware_uid": uid,
                    "uid_confidence": "HIGH",
                    "model": "cablet USB 3.0",
                    "bus_type": "USB",
                    "disk_number": 2,
                    "is_connected": True,
                }
            )
            # Simulate live state volume dict without volume_uid
            with state.service._state_lock:
                state.service._devices = state.db.get_devices()
                state.service._volumes = [
                    {
                        "drive_letter": "F",
                        "label": "Movies",
                        "filesystem": "NTFS",
                        "total_bytes": 1000201977856,
                        "free_bytes": 165118820352,
                        "used_bytes": 835083157504,
                        "used_pct": 83.5,
                        "hardware_uid": uid,
                    }
                ]

            res = client.get(f"/api/v1/drives/{uid}")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body["device"]["disk_number"], 2)
            self.assertEqual(len(body["volumes"]), 1)
            self.assertEqual(body["volumes"][0]["drive_letter"], "F")

            am = AlertManager(db=state.db, config=state.config)
            sev_healthy = am._classify_event_severity(
                "Microsoft-Windows-Ntfs",
                98,
                "CONFIRMED",
                "Volume C: (\\Device\\HarddiskVolume3) is healthy.  No action is needed.",
            )
            self.assertIsNone(sev_healthy)

    def test_overview_temperature_consistency_and_auditable_ntfs98_resolution(self) -> None:
        app = create_app(
            config_path=self.cfg_path,
            db_path=self.db_path,
            base_dir=self.base,
            start_services=False,
        )
        with TestClient(app) as client:
            state = app.state.monitor_state
            uid_e = "PNP:FOXIN-E"
            uid_f = "SERIAL:F-NO-TEMP"
            state.db.upsert_device(
                {"hardware_uid": uid_e, "uid_confidence": "MEDIUM", "model": "Cablet USB 3.1", "is_connected": True}
            )
            state.db.upsert_device(
                {"hardware_uid": uid_f, "uid_confidence": "HIGH", "model": "cablet USB 3.0", "is_connected": True}
            )
            state.db.insert_smart_snapshot(
                {
                    "timestamp_utc": "2026-11-29T00:00:00Z",
                    "hardware_uid": uid_e,
                    "query_status": "AVAILABLE",
                    "temperature_c": 41.0,
                    "wear_pct": 0.0,
                }
            )
            state.db.insert_smart_snapshot(
                {
                    "timestamp_utc": "2026-11-29T00:00:00Z",
                    "hardware_uid": uid_f,
                    "query_status": "NOT AVAILABLE",
                    "temperature_c": None,
                    "wear_pct": None,
                }
            )

            drives_res = client.get("/api/v1/drives")
            self.assertEqual(drives_res.status_code, 200)
            by_uid = {d["hardware_uid"]: d for d in drives_res.json()}
            self.assertEqual(by_uid[uid_e]["temperature_c"], 41.0)
            self.assertEqual(by_uid[uid_e]["latest_smart"]["temperature_c"], 41.0)
            self.assertIsNone(by_uid[uid_f]["temperature_c"])
            self.assertIsNone(by_uid[uid_f]["latest_smart"]["temperature_c"])

            # Verify detail endpoint matches Overview temperature
            detail_e = client.get(f"/api/v1/drives/{uid_e}").json()
            self.assertEqual(detail_e["smart"]["temperature_c"], by_uid[uid_e]["temperature_c"])

            # Verify auditable historical NTFS 98 resolution preserves genuine alerts & events
            state.db.upsert_alert(
                {
                    "alert_key": f"{uid_e}:EVENT:Microsoft-Windows-Ntfs:98",
                    "category": "EVENT",
                    "severity": "CRITICAL",
                    "title": "Microsoft-Windows-Ntfs Event 98",
                    "message": "Microsoft-Windows-Ntfs Event ID 98 (CONFIRMED): Volume E: is healthy.  No action is needed.",
                    "hardware_uid": uid_e,
                    "drive_letter": "E",
                }
            )
            state.db.upsert_alert(
                {
                    "alert_key": f"{uid_e}:EVENT:UASPStor:129",
                    "category": "EVENT",
                    "severity": "DEGRADED",
                    "title": "UASPStor Event 129",
                    "message": "Reset to device was issued.",
                    "hardware_uid": uid_e,
                    "drive_letter": "E",
                }
            )

            resolved = state.db.resolve_benign_ntfs98_alerts()
            self.assertEqual(resolved, [f"{uid_e}:EVENT:Microsoft-Windows-Ntfs:98"])
            # Idempotent on second call
            self.assertEqual(state.db.resolve_benign_ntfs98_alerts(), [])

            alerts = {a["alert_key"]: a for a in state.db.get_alerts()}
            self.assertEqual(alerts[f"{uid_e}:EVENT:Microsoft-Windows-Ntfs:98"]["status"], "RESOLVED")
            self.assertIn("AUTO-RESOLVED", alerts[f"{uid_e}:EVENT:Microsoft-Windows-Ntfs:98"]["message"])
            self.assertEqual(alerts[f"{uid_e}:EVENT:UASPStor:129"]["status"], "ACTIVE")

    def test_api_contract_headers_error_paths_and_latency_budget(self) -> None:
        import time

        app = create_app(
            config_path=self.cfg_path,
            db_path=self.db_path,
            base_dir=self.base,
            start_services=False,
        )
        with TestClient(app) as client:
            t0 = time.perf_counter()
            health = client.get("/api/v1/system/health")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(health.status_code, 200)
            self.assertLess(elapsed_ms, 500.0)
            self.assertIn("application/json", health.headers.get("content-type", ""))
            self.assertEqual(health.headers.get("cache-control"), "private, no-store")
            self.assertEqual(health.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(health.headers.get("x-frame-options"), "DENY")
            self.assertEqual(health.headers.get("referrer-policy"), "strict-origin-when-cross-origin")
            self.assertEqual(
                health.headers.get("permissions-policy"),
                "camera=(), microphone=(), geolocation=()",
            )
            self.assertTrue(health.headers.get("x-request-id"))

            # 404 on unknown drive
            self.assertEqual(client.get("/api/v1/drives/UNKNOWN_UID_404").status_code, 404)
            # 400 on unsafe report filename / unsupported extension
            self.assertEqual(client.get("/api/v1/reports/download/config.json").status_code, 400)
            self.assertEqual(client.get("/api/v1/reports/download/..secret.csv").status_code, 400)
            # 422 on out-of-bounds pagination / invalid sort_by
            self.assertEqual(client.get("/api/v1/events?page=0").status_code, 422)
            self.assertEqual(client.get("/api/v1/events?page_size=9999").status_code, 422)
            self.assertEqual(client.get("/api/v1/events?sort_by=invalid_col").status_code, 422)

            # Snooze 404 on unknown key, 200 on valid key
            self.assertEqual(client.post("/api/v1/alerts/MISSING_KEY/snooze").status_code, 404)
            state = app.state.monitor_state
            state.db.upsert_alert(
                {
                    "alert_key": "TEST:SNOOZE:1",
                    "category": "EVENT",
                    "severity": "WARNING",
                    "title": "disk Event 51",
                    "message": "Paging error",
                    "drive_letter": "E",
                }
            )
            snz = client.post("/api/v1/alerts/TEST:SNOOZE:1/snooze?hours=24")
            self.assertEqual(snz.status_code, 200)
            self.assertEqual(snz.json()["status"], "ACKNOWLEDGED")


if __name__ == "__main__":
    unittest.main()
