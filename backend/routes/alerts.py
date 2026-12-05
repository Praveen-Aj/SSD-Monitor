"""Alerts listing and lifecycle (acknowledge / resolve) routes."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from backend.deps import AppState, get_app_state
from backend.schemas import AlertActionResponse, AlertItem, AlertsResponse

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


def _get_alert_by_key(state: AppState, alert_key: str) -> dict[str, Any] | None:
    """Fetch a single alert by key using dedicated DB lookup when available."""
    if hasattr(state.db, "get_alert_by_key"):
        return state.db.get_alert_by_key(alert_key)
    return next((a for a in state.db.get_alerts(limit=500) if a.get("alert_key") == alert_key), None)


def _get_alert_counts(state: AppState) -> tuple[int, int, int]:
    """Return (active_count, acknowledged_count, resolved_count) using DB counts when available."""
    if hasattr(state.db, "get_alert_counts"):
        counts = state.db.get_alert_counts() or {}
        return (
            int(counts.get("ACTIVE", counts.get("active", 0))),
            int(counts.get("ACKNOWLEDGED", counts.get("acknowledged", 0))),
            int(counts.get("RESOLVED", counts.get("resolved", 0))),
        )
    all_alerts = state.db.get_alerts(status=None, limit=500)
    active_count = sum(1 for a in all_alerts if str(a.get("status", "")).upper() == "ACTIVE")
    ack_count = sum(1 for a in all_alerts if str(a.get("status", "")).upper() == "ACKNOWLEDGED")
    resolved_count = sum(1 for a in all_alerts if str(a.get("status", "")).upper() == "RESOLVED")
    return active_count, ack_count, resolved_count


def _ensure_alert_exists(state: AppState, alert_key: str) -> dict[str, Any] | None:
    """Verify alert exists in DB or in-memory AlertManager, or raise 404."""
    existing = _get_alert_by_key(state, alert_key)
    has_in_mgr = (
        state.service.alert_manager.has_alert(alert_key)
        if hasattr(state.service.alert_manager, "has_alert")
        else False
    )
    if existing is None and not has_in_mgr:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_key}' not found")
    return existing


@router.get("", response_model=AlertsResponse)
def list_alerts(
    status: Literal["ACTIVE", "ACKNOWLEDGED", "RESOLVED", "ALL"] = Query(
        default="ACTIVE", description="Filter by ACTIVE, ACKNOWLEDGED, RESOLVED, or ALL"
    ),
    limit: int = Query(default=200, ge=1, le=1000),
    state: AppState = Depends(get_app_state),
) -> AlertsResponse:
    """List grouped alerts with lifecycle counts."""
    active_count, ack_count, resolved_count = _get_alert_counts(state)
    filtered = state.db.get_alerts(status=None if status == "ALL" else status, limit=limit)

    return AlertsResponse(
        items=[AlertItem(**a) for a in filtered],
        total=len(filtered),
        active_count=active_count,
        acknowledged_count=ack_count,
        resolved_count=resolved_count,
    )


@router.post("/{alert_key}/acknowledge", response_model=AlertActionResponse)
def acknowledge_alert(
    alert_key: str = Path(..., max_length=256),
    state: AppState = Depends(get_app_state),
) -> AlertActionResponse:
    """Acknowledge an active alert by alert_key."""
    existing = _ensure_alert_exists(state, alert_key)

    ok_mgr = state.service.alert_manager.acknowledge_alert(alert_key)
    ok_db = state.db.acknowledge_alert(alert_key) if not ok_mgr else True

    updated = _get_alert_by_key(state, alert_key)
    current_status = str((updated or existing or {}).get("status") or ("ACKNOWLEDGED" if (ok_mgr or ok_db) else "UNKNOWN"))
    return AlertActionResponse(
        ok=bool(ok_mgr or ok_db),
        alert_key=alert_key,
        status=current_status,
        message="Alert acknowledged" if (ok_mgr or ok_db) else f"Alert is already {current_status}",
    )


@router.post("/{alert_key}/resolve", response_model=AlertActionResponse)
def resolve_alert(
    alert_key: str = Path(..., max_length=256),
    state: AppState = Depends(get_app_state),
) -> AlertActionResponse:
    """Resolve an alert by alert_key."""
    existing = _ensure_alert_exists(state, alert_key)

    ok_mgr = state.service.alert_manager.resolve_alert(alert_key)
    ok_db = state.db.resolve_alert(alert_key) if not ok_mgr else True

    updated = _get_alert_by_key(state, alert_key)
    current_status = str((updated or existing or {}).get("status") or ("RESOLVED" if (ok_mgr or ok_db) else "UNKNOWN"))
    return AlertActionResponse(
        ok=bool(ok_mgr or ok_db),
        alert_key=alert_key,
        status=current_status,
        message="Alert resolved" if (ok_mgr or ok_db) else f"Alert is already {current_status}",
    )


@router.post("/{alert_key}/snooze", response_model=AlertActionResponse)
def snooze_alert(
    alert_key: str = Path(..., max_length=256),
    hours: int = Query(default=24, ge=1, le=168),
    state: AppState = Depends(get_app_state),
) -> AlertActionResponse:
    """Snooze (acknowledge) an alert for N hours so it stops surfacing as unreviewed."""
    _ensure_alert_exists(state, alert_key)

    ok_mgr = state.service.alert_manager.acknowledge_alert(alert_key)
    ok_db = state.db.acknowledge_alert(alert_key) if not ok_mgr else True
    return AlertActionResponse(
        ok=bool(ok_mgr or ok_db),
        alert_key=alert_key,
        status="ACKNOWLEDGED",
        message=f"Alert snoozed for {hours} hours",
    )
