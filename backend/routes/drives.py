"""Drive inventory, volume mapping, and 5-dimension health routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from backend.deps import AppState, get_app_state
from backend.schemas import (
    DriveDetailResponse,
    DriveSummary,
    HealthReportModel,
    SmartSnapshotItem,
    UsbHistoryItem,
    VolumeItem,
)

router = APIRouter(prefix="/api/v1", tags=["drives"])


def _assemble_drive_context(state: AppState) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
    list[dict[str, Any]],
]:
    latest = state.service.get_latest_state()
    devices = latest.get("devices") or state.db.get_devices()
    volumes = latest.get("volumes") or state.db.get_volumes()
    smart_map = latest.get("smart") or {
        str(s.get("hardware_uid")): s for s in state.db.get_latest_smart() if s.get("hardware_uid")
    }
    health_reports = dict(latest.get("health_reports") or {})
    events = latest.get("events") or state.db.get_events(limit=300)

    for dev in devices:
        uid = str(dev.get("hardware_uid") or "")
        if uid and uid not in health_reports:
            dev_vols = [v for v in volumes if v.get("hardware_uid") == uid]
            dev_smart = smart_map.get(uid)
            dev_evts = [e for e in events if e.get("hardware_uid") == uid]
            rep = state.service.health_analyzer.analyze_drive(
                device=dev,
                volumes=dev_vols,
                smart=dev_smart,
                events=dev_evts,
            )
            health_reports[uid] = rep.to_dict()

    return devices, volumes, smart_map, health_reports, events


@router.get("/drives", response_model=list[DriveSummary])
def list_drives(state: AppState = Depends(get_app_state)) -> list[DriveSummary]:
    """List all tracked physical drives with merged volume, SMART, and health summary."""
    devices, volumes, smart_map, health_reports, events = _assemble_drive_context(state)
    summaries: list[DriveSummary] = []

    for dev in devices:
        uid = str(dev.get("hardware_uid") or "")
        if not uid:
            continue
        dev_vols = [v for v in volumes if v.get("hardware_uid") == uid]
        letters = [
            str(v.get("drive_letter")).upper().rstrip(":")
            for v in dev_vols
            if v.get("drive_letter")
        ]
        primary_vol = dev_vols[0] if dev_vols else {}
        primary_letter = letters[0] if letters else None
        smart = smart_map.get(uid, {})
        rep = health_reports.get(uid, {})
        is_conn = bool(dev.get("is_connected"))

        latest_err = None
        for evt in events:
            evt_letter = str(evt.get("drive_letter") or "").upper().rstrip(":")
            if evt.get("hardware_uid") == uid or (primary_letter and evt_letter == primary_letter):
                if str(evt.get("level") or "").upper() in ("ERROR", "CRITICAL", "WARNING"):
                    latest_err = f"{evt.get('provider')} {evt.get('event_id')}"
                    break

        summaries.append(
            DriveSummary(
                hardware_uid=uid,
                uid_confidence=dev.get("uid_confidence"),
                drive_letter=primary_letter,
                drive_letters=letters,
                friendly_name=dev.get("friendly_name"),
                model=dev.get("model"),
                serial_number=dev.get("serial_number"),
                bus_type=dev.get("bus_type"),
                media_type=dev.get("media_type"),
                size_bytes=dev.get("size_bytes"),
                disk_number=dev.get("disk_number"),
                pnp_device_id=dev.get("pnp_device_id"),
                usb_vid=dev.get("usb_vid"),
                usb_pid=dev.get("usb_pid"),
                usb_parent_id=dev.get("usb_parent_id"),
                driver_name=dev.get("driver_name"),
                driver_version=dev.get("driver_version"),
                is_connected=is_conn,
                is_target=bool(dev.get("is_target")),
                first_seen_utc=dev.get("first_seen_utc"),
                last_seen_utc=dev.get("last_seen_utc") or primary_vol.get("last_seen_utc"),
                overall_status=rep.get("overall_status") or "UNKNOWN",
                headline_reason=rep.get("headline_reason") or (
                    "Disconnected" if not is_conn else "Awaiting health evaluation"
                ),
                total_bytes=primary_vol.get("total_bytes"),
                free_bytes=primary_vol.get("free_bytes"),
                used_bytes=primary_vol.get("used_bytes"),
                used_pct=primary_vol.get("used_pct"),
                temperature_c=smart.get("temperature_c"),
                wear_pct=smart.get("wear_pct"),
                smart_status=smart.get("query_status"),
                latest_smart=SmartSnapshotItem(**smart) if smart else None,
                latest_error=latest_err,
            )
        )

    return summaries


@router.get("/drives/{hardware_uid}", response_model=DriveDetailResponse)
def get_drive_detail(
    hardware_uid: str = Path(..., max_length=256),
    state: AppState = Depends(get_app_state),
) -> DriveDetailResponse:
    """Return full diagnostic details for a single drive by hardware_uid."""
    devices, volumes, smart_map, health_reports, _events = _assemble_drive_context(state)
    dev = next((d for d in devices if str(d.get("hardware_uid")) == hardware_uid), None)
    if dev is None:
        raise HTTPException(status_code=404, detail=f"Drive '{hardware_uid}' not found")

    dev_vols = [
        VolumeItem(
            **{
                **v,
                "volume_uid": v.get("volume_uid") or f"VOL:{v.get('drive_letter') or hardware_uid}",
            }
        )
        for v in volumes
        if v.get("hardware_uid") == hardware_uid
    ]
    smart_row = smart_map.get(hardware_uid)
    rep_row = health_reports.get(hardware_uid)
    usb_rows = state.db.get_usb_history(hardware_uid=hardware_uid, limit=50)

    return DriveDetailResponse(
        device=dev,
        volumes=dev_vols,
        smart=SmartSnapshotItem(**smart_row) if smart_row else None,
        health_report=HealthReportModel(**rep_row) if rep_row else None,
        usb_history=[UsbHistoryItem(**u) for u in usb_rows],
    )


@router.get("/volumes", response_model=list[VolumeItem])
def list_volumes(
    drive_letter: str | None = Query(
        default=None, max_length=8, description="Optional drive letter filter (e.g. C)"
    ),
    state: AppState = Depends(get_app_state),
) -> list[VolumeItem]:
    """List tracked logical volumes."""
    vols = state.db.get_volumes(drive_letter=drive_letter)
    return [VolumeItem(**v) for v in vols]


@router.get("/health", response_model=dict[str, HealthReportModel])
def get_all_health_reports(state: AppState = Depends(get_app_state)) -> dict[str, HealthReportModel]:
    """Return 5-dimension explainable health reports keyed by hardware_uid."""
    _devices, _volumes, _smart, health_reports, _events = _assemble_drive_context(state)
    return {uid: HealthReportModel(**rep) for uid, rep in health_reports.items()}
