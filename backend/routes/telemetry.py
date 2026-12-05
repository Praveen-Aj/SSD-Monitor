"""Historical telemetry routes for SMART, capacity snapshots, and USB lifecycle."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query

from backend.deps import AppState, get_app_state
from backend.schemas import SmartSnapshotItem, SnapshotHistoryItem, UsbHistoryItem

router = APIRouter(prefix="/api/v1/telemetry", tags=["telemetry"])


@router.get("/smart/{hardware_uid}", response_model=list[SmartSnapshotItem])
def get_smart_telemetry(
    hardware_uid: str = Path(..., max_length=256),
    limit: int = Query(default=200, ge=1, le=2000),
    hours: int | None = Query(default=None, ge=1, le=8760),
    state: AppState = Depends(get_app_state),
) -> list[SmartSnapshotItem]:
    """Return historical SMART snapshots for a device (oldest-to-newest for charting)."""
    rows = state.db.get_smart_history(hardware_uid=hardware_uid, limit=limit, hours=hours)
    return [SmartSnapshotItem(**r) for r in rows]


@router.get("/capacity/{hardware_uid}", response_model=list[SnapshotHistoryItem])
def get_capacity_telemetry(
    hardware_uid: str = Path(..., max_length=256),
    limit: int = Query(default=200, ge=1, le=2000),
    hours: int | None = Query(default=None, ge=1, le=8760),
    state: AppState = Depends(get_app_state),
) -> list[SnapshotHistoryItem]:
    """Return historical capacity & availability snapshots for a device (oldest-to-newest)."""
    rows = state.db.get_snapshot_history(hardware_uid=hardware_uid, limit=limit, hours=hours)
    return [SnapshotHistoryItem(**r) for r in rows]


@router.get("/usb", response_model=list[UsbHistoryItem])
def get_usb_telemetry(
    hardware_uid: str | None = Query(default=None, max_length=256),
    drive_letter: str | None = Query(default=None, max_length=8),
    limit: int = Query(default=200, ge=1, le=1000),
    state: AppState = Depends(get_app_state),
) -> list[UsbHistoryItem]:
    """Return USB lifecycle history events, newest first."""
    rows = state.db.get_usb_history(hardware_uid=hardware_uid, drive_letter=drive_letter, limit=limit)
    return [UsbHistoryItem(**r) for r in rows]
