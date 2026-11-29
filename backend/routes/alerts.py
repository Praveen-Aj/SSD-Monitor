"""Alerts listing and lifecycle (acknowledge / resolve) routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import AppState, get_app_state
from backend.schemas import AlertActionResponse, AlertItem, AlertsResponse

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


@router.get("", response_model=AlertsResponse)
def list_alerts(
    status: str | None = Query(default=None, description="Filter by ACTIVE, ACKNOWLEDGED, RESOLVED, or ALL"),
    limit: int = Query(default=200, ge=1, le=1000),
    state: AppState = Depends(get_app_state),
) -> AlertsResponse:
    """List grouped alerts with lifecycle counts."""
    all_alerts = state.db.get_alerts(status=None, limit=max(limit, 500))
    active_count = sum(1 for a in all_alerts if str(a.get("status", "")).upper() == "ACTIVE")
    ack_count = sum(1 for a in all_alerts if str(a.get("status", "")).upper() == "ACKNOWLEDGED")
    resolved_count = sum(1 for a in all_alerts if str(a.get("status", "")).upper() == "RESOLVED")

    if status and status.upper() != "ALL":
        target = status.upper()
        filtered = [a for a in all_alerts if str(a.get("status", "")).upper() == target][:limit]
    else:
        filtered = all_alerts[:limit]

    return AlertsResponse(
        items=[AlertItem(**a) for a in filtered],
        total=len(filtered),
        active_count=active_count,
        acknowledged_count=ack_count,
        resolved_count=resolved_count,
    )


@router.post("/{alert_key}/acknowledge", response_model=AlertActionResponse)
def acknowledge_alert(
    alert_key: str,
    state: AppState = Depends(get_app_state),
) -> AlertActionResponse:
    """Acknowledge an active alert by alert_key."""
    existing = next((a for a in state.db.get_alerts(limit=500) if a.get("alert_key") == alert_key), None)
    if existing is None and alert_key not in getattr(state.service.alert_manager, "_alerts", {}):
        raise HTTPException(status_code=404, detail=f"Alert '{alert_key}' not found")

    ok_mgr = state.service.alert_manager.acknowledge_alert(alert_key)
    ok_db = state.db.acknowledge_alert(alert_key) if not ok_mgr else True

    updated = next((a for a in state.db.get_alerts(limit=500) if a.get("alert_key") == alert_key), None)
    current_status = str((updated or existing or {}).get("status") or ("ACKNOWLEDGED" if (ok_mgr or ok_db) else "UNKNOWN"))
    return AlertActionResponse(
        ok=bool(ok_mgr or ok_db),
        alert_key=alert_key,
        status=current_status,
        message="Alert acknowledged" if (ok_mgr or ok_db) else f"Alert is already {current_status}",
    )


@router.post("/{alert_key}/resolve", response_model=AlertActionResponse)
def resolve_alert(
    alert_key: str,
    state: AppState = Depends(get_app_state),
) -> AlertActionResponse:
    """Resolve an alert by alert_key."""
    existing = next((a for a in state.db.get_alerts(limit=500) if a.get("alert_key") == alert_key), None)
    if existing is None and alert_key not in getattr(state.service.alert_manager, "_alerts", {}):
        raise HTTPException(status_code=404, detail=f"Alert '{alert_key}' not found")

    ok_mgr = state.service.alert_manager.resolve_alert(alert_key)
    ok_db = state.db.resolve_alert(alert_key) if not ok_mgr else True

    updated = next((a for a in state.db.get_alerts(limit=500) if a.get("alert_key") == alert_key), None)
    current_status = str((updated or existing or {}).get("status") or ("RESOLVED" if (ok_mgr or ok_db) else "UNKNOWN"))
    return AlertActionResponse(
        ok=bool(ok_mgr or ok_db),
        alert_key=alert_key,
        status=current_status,
        message="Alert resolved" if (ok_mgr or ok_db) else f"Alert is already {current_status}",
    )


@router.post("/{alert_key}/snooze", response_model=AlertActionResponse)
def snooze_alert(
    alert_key: str,
    hours: int = Query(default=24, ge=1, le=168),
    state: AppState = Depends(get_app_state),
) -> AlertActionResponse:
    """Snooze (acknowledge) an alert for N hours so it stops surfacing as unreviewed."""
    existing = next((a for a in state.db.get_alerts(limit=500) if a.get("alert_key") == alert_key), None)
    if existing is None and alert_key not in getattr(state.service.alert_manager, "_alerts", {}):
        raise HTTPException(status_code=404, detail=f"Alert '{alert_key}' not found")

    ok_mgr = state.service.alert_manager.acknowledge_alert(alert_key)
    ok_db = state.db.acknowledge_alert(alert_key) if not ok_mgr else True
    return AlertActionResponse(
        ok=bool(ok_mgr or ok_db),
        alert_key=alert_key,
        status="ACKNOWLEDGED",
        message=f"Alert snoozed for {hours} hours",
    )
