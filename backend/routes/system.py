"""System health, worker status, and hardware discovery routes."""

from __future__ import annotations

import sys
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from backend.deps import AppState, get_app_state
from backend.schemas import (
    DiscoveryResponse,
    RefreshResponse,
    SystemHealthResponse,
    WorkersResponse,
    WorkerStatusItem,
)
from core.device_manager import DeviceManager
from core.event_monitor import EventMonitor
from utils.helpers import utc_now_iso

router = APIRouter(prefix="/api/v1/system", tags=["system"])
_DISCOVERY_CACHE_TTL_SEC = 5.0
_discovery_lock = threading.Lock()
_discovery_cache: dict[tuple[int, tuple[str, ...]], tuple[float, DiscoveryResponse]] = {}


@router.get("/health", response_model=SystemHealthResponse)
def get_system_health(state: AppState = Depends(get_app_state)) -> SystemHealthResponse:
    """Return backend, database, worker, and target-drive health summary."""
    db_ok, db_detail = state.db.verify_integrity()
    migrations = state.db.get_schema_migrations()
    schema_version = max((int(m["version"]) for m in migrations), default=0)

    target_drives = [str(d).upper().rstrip(":") for d in state.config.get("target_drives", ["C", "E", "F"])]
    latest = state.service.get_latest_state()
    devices = latest.get("devices") or state.db.get_devices()
    volumes = latest.get("volumes") or state.db.get_volumes()
    alerts = latest.get("alerts") or state.db.get_alerts(status="ACTIVE", limit=500)
    active_alerts = sum(1 for a in alerts if str(a.get("status", "")).upper() == "ACTIVE")

    dev_by_uid = {str(d.get("hardware_uid")): d for d in devices if d.get("hardware_uid")}
    connected_targets = 0
    for letter in target_drives:
        matched_vol = next(
            (v for v in volumes if str(v.get("drive_letter") or "").upper().rstrip(":") == letter),
            None,
        )
        if matched_vol:
            uid = str(matched_vol.get("hardware_uid") or "")
            dev = dev_by_uid.get(uid)
            if (dev and dev.get("is_connected")) or matched_vol.get("is_mounted"):
                connected_targets += 1

    workers = state.service.get_worker_status()
    service_running = any(bool(w.get("running")) for w in workers.values())
    sched_thread = getattr(state.scheduler, "_thread", None)
    scheduler_running = bool(sched_thread is not None and sched_thread.is_alive())
    is_elevated = False
    if sys.platform == "win32":
        try:
            import ctypes

            is_elevated = bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            is_elevated = False

    return SystemHealthResponse(
        status="ok" if db_ok else "degraded",
        db_ok=db_ok,
        db_detail=db_detail,
        schema_version=schema_version,
        uptime_sec=round(time.monotonic() - state.started_at_monotonic, 2),
        service_running=service_running,
        scheduler_running=scheduler_running,
        is_elevated=is_elevated,
        active_alerts=active_alerts,
        connected_targets=connected_targets,
        total_targets=len(target_drives),
        target_drives=target_drives,
        timestamp_utc=utc_now_iso(),
    )


@router.get("/ready")
def get_system_readiness(state: AppState = Depends(get_app_state)):
    """Return HTTP 200 when database and critical monitoring workers are ready, else HTTP 503."""
    db_ok, db_detail = state.db.verify_integrity()
    workers = state.service.get_worker_status()
    stopped_workers = [name for name, info in sorted(workers.items()) if not bool(info.get("running"))]
    workers_ok = bool(workers) and not stopped_workers
    ready = bool(db_ok and workers_ok)
    payload = {
        "ready": ready,
        "status": "ready" if ready else "not_ready",
        "db_ok": db_ok,
        "db_detail": db_detail,
        "workers_ok": workers_ok,
        "stopped_workers": stopped_workers,
        "timestamp_utc": utc_now_iso(),
    }
    if not ready:
        return JSONResponse(status_code=503, content=payload)
    return payload


@router.get("/workers", response_model=WorkersResponse)
def get_system_workers(state: AppState = Depends(get_app_state)) -> WorkersResponse:
    """Return per-worker polling status, timestamps, intervals, and error counts."""
    raw = state.service.get_worker_status()
    by_name: dict[str, WorkerStatusItem] = {}
    items: list[WorkerStatusItem] = []
    for name, info in sorted(raw.items()):
        item = WorkerStatusItem(
            name=name,
            ok=bool(info.get("ok", True)),
            running=bool(info.get("running", False)),
            interval_sec=float(info.get("interval_sec", 0.0)),
            last_poll_utc=info.get("last_poll_utc"),
            last_success_utc=info.get("last_success_utc"),
            last_error=info.get("last_error"),
            error_count=int(info.get("error_count", 0)),
            duration_ms=info.get("duration_ms"),
        )
        by_name[name] = item
        items.append(item)

    return WorkersResponse(
        workers=items,
        by_name=by_name,
        timestamp_utc=utc_now_iso(),
    )


@router.get("/discovery", response_model=DiscoveryResponse)
def run_system_discovery(state: AppState = Depends(get_app_state)) -> DiscoveryResponse:
    """Run read-only Windows storage discovery and event provider verification."""
    target_drives = [str(d).upper().rstrip(":") for d in state.config.get("target_drives", ["C", "E", "F"])]
    cache_key = (id(state), tuple(target_drives))
    with _discovery_lock:
        cached = _discovery_cache.get(cache_key)
        now = time.monotonic()
        if cached is not None and (now - cached[0]) < _DISCOVERY_CACHE_TTL_SEC:
            return cached[1]

        dm = DeviceManager(db=None, target_drives=target_drives)
        inv: dict[str, Any] = dm.discover_all(persist=False)
        em = EventMonitor(db=None)
        providers = em.discover_valid_providers()

        devices = list(inv.get("devices", []))
        volumes = list(inv.get("volumes", []))
        response = DiscoveryResponse(
            ok=bool(inv.get("ok", False)),
            target_drives=target_drives,
            devices_found=len(devices),
            volumes_found=len(volumes),
            valid_event_providers=providers,
            devices=devices,
            volumes=volumes,
            timestamp_utc=utc_now_iso(),
        )
        _discovery_cache[cache_key] = (time.monotonic(), response)
        return response


@router.post("/refresh", response_model=RefreshResponse)
def trigger_manual_refresh(state: AppState = Depends(get_app_state)) -> RefreshResponse:
    """Trigger one synchronous telemetry pass across all monitors."""
    latest = state.service.run_once()
    return RefreshResponse(
        ok=True,
        timestamp_utc=utc_now_iso(),
        devices_count=len(latest.get("devices", [])),
        volumes_count=len(latest.get("volumes", [])),
    )
