"""Pytest suite for FastAPI backend, database query helpers, and worker status."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from core.database import DatabaseManager
from services.monitoring_service import MonitoringService


def _seed_db(db: DatabaseManager) -> None:
    db.upsert_device(
        {
            "hardware_uid": "UID-NVME-C",
            "uid_confidence": "HIGH",
            "friendly_name": "Samsung SSD 980",
            "model": "Samsung SSD 980",
            "serial_number": "S649NX0T123456",
            "bus_type": "NVMe",
            "media_type": "SSD",
            "size_bytes": 512110190592,
            "disk_number": 0,
            "is_connected": True,
            "is_target": True,
        }
    )
    db.upsert_device(
        {
            "hardware_uid": "UID-USB-E",
            "uid_confidence": "HIGH",
            "friendly_name": "Foxin FX 512 Pro",
            "model": "Foxin FX 512 Pro",
            "serial_number": "FX5120001",
            "bus_type": "USB",
            "media_type": "SSD",
            "size_bytes": 512110190592,
            "disk_number": 1,
            "usb_vid": "0BDA",
            "usb_pid": "9201",
            "is_connected": True,
            "is_target": True,
        }
    )
    db.upsert_volume(
        {
            "volume_uid": "VOL-C",
            "hardware_uid": "UID-NVME-C",
            "drive_letter": "C",
            "label": "OS",
            "filesystem": "NTFS",
            "total_bytes": 500_000_000_000,
            "free_bytes": 250_000_000_000,
            "used_bytes": 250_000_000_000,
            "used_pct": 50.0,
            "health_status": "Healthy",
            "operational_status": "OK",
            "is_mounted": True,
        }
    )
    db.upsert_volume(
        {
            "volume_uid": "VOL-E",
            "hardware_uid": "UID-USB-E",
            "drive_letter": "E",
            "label": "Foxin",
            "filesystem": "NTFS",
            "total_bytes": 500_000_000_000,
            "free_bytes": 400_000_000_000,
            "used_bytes": 100_000_000_000,
            "used_pct": 20.0,
            "health_status": "Healthy",
            "operational_status": "OK",
            "is_mounted": True,
        }
    )
    db.insert_smart_snapshot(
        {
            "timestamp_utc": "2026-11-28T10:00:00Z",
            "hardware_uid": "UID-NVME-C",
            "query_status": "OK",
            "temperature_c": 38.0,
            "wear_pct": 2.0,
            "power_on_hours": 1200,
        }
    )
    db.insert_smart_snapshot(
        {
            "timestamp_utc": "2026-11-28T11:00:00Z",
            "hardware_uid": "UID-NVME-C",
            "query_status": "OK",
            "temperature_c": 41.0,
            "wear_pct": 2.0,
            "power_on_hours": 1201,
        }
    )
    db.insert_snapshot(
        {
            "timestamp_utc": "2026-11-28T10:00:00Z",
            "hardware_uid": "UID-NVME-C",
            "drive_letter": "C",
            "disk_number": 0,
            "total_bytes": 500_000_000_000,
            "free_bytes": 250_000_000_000,
            "used_bytes": 250_000_000_000,
            "used_pct": 50.0,
            "is_connected": True,
        }
    )
    db.insert_usb_event(
        {
            "timestamp_utc": "2026-11-28T10:05:00Z",
            "event_type": "ARRIVAL",
            "hardware_uid": "UID-USB-E",
            "vid": "0BDA",
            "pid": "9201",
            "drive_letter": "E",
            "description": "USB SSD attached",
            "unexpected_removal": False,
        }
    )
    db.insert_event(
        {
            "provider": "UASPStor",
            "record_id": 1001,
            "event_id": 129,
            "level": "WARNING",
            "time_created_utc": "2026-11-28T10:10:00Z",
            "message": "Reset to device, \\Device\\RaidPort1, was issued.",
            "correlation_status": "CONFIRMED",
            "hardware_uid": "UID-USB-E",
            "drive_letter": "E",
        }
    )
    db.insert_event(
        {
            "provider": "disk",
            "record_id": 1002,
            "event_id": 51,
            "level": "ERROR",
            "time_created_utc": "2026-11-28T10:20:00Z",
            "message": "An error was detected on device \\Device\\Harddisk0\\DR0 during a paging operation.",
            "correlation_status": "CONFIRMED",
            "hardware_uid": "UID-NVME-C",
            "drive_letter": "C",
        }
    )
    db.upsert_alert(
        {
            "alert_key": "uasp_reset_UID-USB-E",
            "category": "COMMUNICATION",
            "severity": "WARNING",
            "title": "UASPStor Reset",
            "message": "Reset detected on E:",
            "hardware_uid": "UID-USB-E",
            "drive_letter": "E",
            "status": "ACTIVE",
        }
    )


@pytest.fixture()
def api_client(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    cfg = json.loads(Path("config.json").read_text(encoding="utf-8"))
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    db_path = tmp_path / "data" / "test_ssd.db"

    seed_db = DatabaseManager(db_path)
    _seed_db(seed_db)
    seed_db.close()

    app = create_app(
        config_path=cfg_path,
        db_path=db_path,
        base_dir=tmp_path,
        start_services=False,
    )
    with TestClient(app) as client:
        yield client, tmp_path


def test_schema_migrations_and_query_helpers(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "helpers.db")
    try:
        migrations = db.get_schema_migrations()
        assert [m["version"] for m in migrations] == [1, 2]
        _seed_db(db)

        smart_hist = db.get_smart_history("UID-NVME-C", limit=10)
        assert len(smart_hist) == 2
        assert smart_hist[0]["temperature_c"] == 38.0
        assert smart_hist[1]["temperature_c"] == 41.0

        snap_hist = db.get_snapshot_history("UID-NVME-C", limit=10)
        assert len(snap_hist) == 1

        usb_hist = db.get_usb_history(drive_letter="E", limit=10)
        assert len(usb_hist) == 1
        assert usb_hist[0]["event_type"] == "ARRIVAL"

        paged = db.get_events_paginated(page=1, page_size=1, drive_letter="E", sort_by="record_id", sort_dir="asc")
        assert paged["total"] == 1
        assert len(paged["items"]) == 1
        assert paged["items"][0]["provider"] == "UASPStor"
    finally:
        db.close()


def test_worker_status_and_error_deduplication(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "worker.db")
    mock_logger = MagicMock(spec=logging.Logger)
    svc = MonitoringService(db=db, config={"intervals": {"events": 1}}, logger=mock_logger)
    try:
        status = svc.get_worker_status()
        assert "events" in status
        assert status["events"]["interval_sec"] == 1.0
        assert status["events"]["running"] is False
        assert status["events"]["error_count"] == 0

        # Simulate two identical errors on _poll_events via _worker_loop body
        svc._poll_events = MagicMock(side_effect=RuntimeError("boom"))  # type: ignore[method-assign]
        svc._stop_event.set()
        # Run two iterations manually by temporarily clearing stop_event and setting on wait
        calls = 0

        def fake_wait(timeout: float = 0.5) -> bool:
            nonlocal calls
            calls += 1
            if calls >= 2:
                svc._stop_event.set()
            return svc._stop_event.is_set()

        svc._stop_event.clear()
        svc._stop_event.wait = fake_wait  # type: ignore[method-assign]
        svc._worker_loop("events", svc._poll_events, 1.0)

        w = svc.get_worker_status()["events"]
        assert w["error_count"] == 2
        assert w["last_error"] == "boom"
        assert w["last_poll_utc"] is not None
        # Only logged at ERROR once for identical consecutive error
        assert mock_logger.error.call_count == 1
        assert mock_logger.debug.call_count == 1
    finally:
        db.close()


def test_system_drives_telemetry_events_alerts_reports_settings(api_client) -> None:
    client, tmp_path = api_client

    # System health & workers
    r_health = client.get("/api/v1/system/health")
    assert r_health.status_code == 200
    h = r_health.json()
    assert h["db_ok"] is True
    assert h["schema_version"] >= 2
    assert h["active_alerts"] == 1

    r_workers = client.get("/api/v1/system/workers")
    assert r_workers.status_code == 200
    w = r_workers.json()
    assert "disk" in w["by_name"]
    assert "interval_sec" in w["by_name"]["disk"]

    # Drives, volumes, health
    r_drives = client.get("/api/v1/drives")
    assert r_drives.status_code == 200
    drives = r_drives.json()
    assert len(drives) == 2

    r_detail = client.get("/api/v1/drives/UID-NVME-C")
    assert r_detail.status_code == 200
    assert r_detail.json()["device"]["model"] == "Samsung SSD 980"

    assert client.get("/api/v1/drives/DOES-NOT-EXIST").status_code == 404
    assert len(client.get("/api/v1/volumes?drive_letter=C").json()) == 1
    assert "UID-NVME-C" in client.get("/api/v1/health").json()

    # Telemetry
    assert len(client.get("/api/v1/telemetry/smart/UID-NVME-C").json()) == 2
    assert len(client.get("/api/v1/telemetry/capacity/UID-NVME-C").json()) == 1
    assert len(client.get("/api/v1/telemetry/usb?drive_letter=E").json()) == 1

    # Events pagination & filtering
    r_evts = client.get("/api/v1/events?page=1&page_size=10&severity=ERROR")
    assert r_evts.status_code == 200
    assert r_evts.json()["total"] == 1
    assert r_evts.json()["items"][0]["event_id"] == 51

    # Alerts lifecycle
    r_alerts = client.get("/api/v1/alerts?status=ACTIVE")
    assert r_alerts.status_code == 200
    assert r_alerts.json()["active_count"] == 1

    r_ack = client.post("/api/v1/alerts/uasp_reset_UID-USB-E/acknowledge")
    assert r_ack.status_code == 200
    assert r_ack.json()["status"] == "ACKNOWLEDGED"

    r_res = client.post("/api/v1/alerts/uasp_reset_UID-USB-E/resolve")
    assert r_res.status_code == 200
    assert r_res.json()["status"] == "RESOLVED"

    # Reports generate, list, download, and path traversal guard
    r_gen = client.post("/api/v1/reports/generate", json={"format": "both"})
    assert r_gen.status_code == 200
    gen_data = r_gen.json()
    assert gen_data["csv_filename"].endswith(".csv")
    assert gen_data["html_filename"].endswith(".html")

    r_rep_list = client.get("/api/v1/reports")
    assert r_rep_list.status_code == 200
    assert r_rep_list.json()["total"] == 2

    r_dl = client.get(f"/api/v1/reports/download/{gen_data['csv_filename']}")
    assert r_dl.status_code == 200
    assert "UID-NVME-C" in r_dl.text

    assert client.get("/api/v1/reports/download/..%2Fconfig.json").status_code in (400, 404)

    # Settings GET/PUT & strict validation
    r_set = client.get("/api/v1/settings")
    assert r_set.status_code == 200
    cur_settings = r_set.json()
    assert cur_settings["essential_error_logging"] is True

    # Reject disabling essential error logging
    bad_logging = dict(cur_settings)
    bad_logging["essential_error_logging"] = False
    assert client.put("/api/v1/settings", json=bad_logging).status_code == 422

    # Reject E: drive path
    bad_path = json.loads(json.dumps(cur_settings))
    bad_path["paths"]["reports"] = "E:\\reports"
    assert client.put("/api/v1/settings", json=bad_path).status_code == 422

    # Valid update
    good = json.loads(json.dumps(cur_settings))
    good["retention_days"] = 120
    r_put = client.put("/api/v1/settings", json=good)
    assert r_put.status_code == 200
    assert r_put.json()["settings"]["retention_days"] == 120
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["retention_days"] == 120

    # Reject F: drive path as well
    bad_f_path = json.loads(json.dumps(cur_settings))
    bad_f_path["paths"]["database"] = "F:\\ssd_monitor.db"
    assert client.put("/api/v1/settings", json=bad_f_path).status_code == 422


def test_events_filtering_sorting_and_alert_404(api_client) -> None:
    client, _ = api_client

    # Filter by provider & drive_letter
    r_uasp = client.get("/api/v1/events?provider=UASPStor&drive_letter=E")
    assert r_uasp.status_code == 200
    assert r_uasp.json()["total"] == 1
    assert r_uasp.json()["items"][0]["event_id"] == 129

    # Filter by event_id and date window
    r_eid = client.get("/api/v1/events?event_id=51&date_from=2026-11-28T00:00:00Z&date_to=2026-11-29T00:00:00Z")
    assert r_eid.status_code == 200
    assert r_eid.json()["total"] == 1
    assert r_eid.json()["items"][0]["provider"] == "disk"

    # Unknown alert ack/resolve -> 404
    assert client.post("/api/v1/alerts/nonexistent_key/acknowledge").status_code == 404
    assert client.post("/api/v1/alerts/nonexistent_key/resolve").status_code == 404


def test_system_discovery_and_static_frontend_dist_serving(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(Path("config.json").read_text(encoding="utf-8"), encoding="utf-8")
    db_path = tmp_path / "data" / "spa_test.db"

    dist_dir = tmp_path / "frontend" / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (dist_dir / "index.html").write_text("<!doctype html><html><body><div id='root'>SSD_SPA</div></body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ssd-monitor');", encoding="utf-8")

    app = create_app(
        config_path=cfg_path,
        db_path=db_path,
        base_dir=tmp_path,
        start_services=False,
    )
    with TestClient(app) as client:
        # Root & SPA fallback routes serve index.html
        r_root = client.get("/")
        assert r_root.status_code == 200
        assert "SSD_SPA" in r_root.text

        r_spa = client.get("/alerts")
        assert r_spa.status_code == 200
        assert "SSD_SPA" in r_spa.text

        r_asset = client.get("/assets/app.js")
        assert r_asset.status_code == 200
        assert "ssd-monitor" in r_asset.text

        # Unknown /api/* route must return 404 JSON, not SPA HTML
        r_api_404 = client.get("/api/v1/does-not-exist")
        assert r_api_404.status_code == 404
        assert r_api_404.json()["detail"] == "Not found"

        # /api/v1/system/discovery with patched DeviceManager & EventMonitor
        with patch("backend.routes.system.DeviceManager") as mock_dm_cls, patch(
            "backend.routes.system.EventMonitor"
        ) as mock_em_cls:
            mock_dm_cls.return_value.discover_all.return_value = {
                "ok": True,
                "devices": [{"hardware_uid": "UID-1"}],
                "volumes": [{"drive_letter": "C"}],
            }
            mock_em_cls.return_value.discover_valid_providers.return_value = ["disk", "UASPStor"]
            r_disc = client.get("/api/v1/system/discovery")
        assert r_disc.status_code == 200
        disc_json = r_disc.json()
        assert disc_json["ok"] is True
        assert disc_json["devices_found"] == 1
        assert disc_json["volumes_found"] == 1
        assert disc_json["valid_event_providers"] == ["disk", "UASPStor"]


def test_monitoring_worker_continuity_on_lifespan_start(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg = json.loads(Path("config.json").read_text(encoding="utf-8"))
    cfg["intervals"] = {
        "availability": 1,
        "disk": 1,
        "events": 1,
        "filesystem": 1,
        "smart": 1,
        "report_hour": 0,
    }
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    db_path = tmp_path / "data" / "lifespan.db"

    app = create_app(
        config_path=cfg_path,
        db_path=db_path,
        base_dir=tmp_path,
        start_services=True,
    )
    with TestClient(app) as client:
        r_workers = client.get("/api/v1/system/workers")
        assert r_workers.status_code == 200
        workers = r_workers.json()["workers"]
        assert len(workers) >= 6
        assert any(w["running"] for w in workers)
