"""Windows storage event log routes with server-side pagination, filtering, and sorting."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from backend.deps import AppState, get_app_state
from backend.schemas import PaginatedEventsResponse

router = APIRouter(prefix="/api/v1/events", tags=["events"])


@router.get("", response_model=PaginatedEventsResponse)
def list_events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    drive: str | None = Query(default=None, max_length=32, description="Drive letter filter (alias for drive_letter)"),
    drive_letter: str | None = Query(default=None, max_length=8, description="Drive letter filter (e.g. C, E, F)"),
    hardware_uid: str | None = Query(default=None, max_length=256),
    provider: str | None = Query(default=None, max_length=128),
    event_id: int | None = Query(default=None),
    severity: str | None = Query(default=None, max_length=32),
    date_from: str | None = Query(default=None, max_length=64),
    date_to: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=200),
    sort_by: Literal[
        "time_created_utc", "id", "event_id", "provider", "level", "record_id", "drive_letter"
    ] = Query(default="time_created_utc"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    state: AppState = Depends(get_app_state),
) -> PaginatedEventsResponse:
    """Return paginated, filtered, and sorted Windows storage events."""
    effective_drive = drive_letter or drive
    result = state.db.get_events_paginated(
        page=page,
        page_size=page_size,
        drive_letter=effective_drive,
        hardware_uid=hardware_uid,
        provider=provider,
        event_id=event_id,
        severity=severity,
        date_from=date_from,
        date_to=date_to,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return PaginatedEventsResponse(**result)
