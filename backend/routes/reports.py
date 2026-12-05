"""Report listing, generation, and safe download routes."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import threading

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from backend.deps import AppState, build_report_payload, get_app_state
from backend.schemas import (
    ReportFileItem,
    ReportGenerateRequest,
    ReportGenerateResponse,
    ReportsListResponse,
)
from utils.helpers import utc_now_iso

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
_report_gen_lock = threading.Lock()


def _safe_report_entry(path: Path, report_type: str) -> ReportFileItem:
    stat = path.stat()
    mtime_utc = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ReportFileItem(
        filename=path.name,
        report_type=report_type,  # type: ignore[arg-type]
        size_bytes=stat.st_size,
        modified_utc=mtime_utc,
        download_url=f"/api/v1/reports/download/{path.name}",
    )


@router.get("", response_model=ReportsListResponse)
def list_reports(state: AppState = Depends(get_app_state)) -> ReportsListResponse:
    """List generated daily CSV and HTML health reports."""
    items: list[ReportFileItem] = []
    daily_dir = state.report_gen.daily_dir
    health_dir = state.report_gen.health_dir

    if daily_dir.is_dir():
        for p in daily_dir.glob("*.csv"):
            if p.is_file():
                items.append(_safe_report_entry(p, "daily_csv"))
    if health_dir.is_dir():
        for p in health_dir.glob("*.html"):
            if p.is_file():
                items.append(_safe_report_entry(p, "health_html"))

    items.sort(key=lambda r: r.modified_utc, reverse=True)
    return ReportsListResponse(items=items, total=len(items))


@router.post("/generate", response_model=ReportGenerateResponse)
def generate_reports(
    body: ReportGenerateRequest | None = None,
    state: AppState = Depends(get_app_state),
) -> ReportGenerateResponse:
    """Generate CSV and/or HTML health reports immediately."""
    req = body or ReportGenerateRequest()
    with _report_gen_lock:
        payload = build_report_payload(state.db, state.service, state.config)

        csv_name: str | None = None
        html_name: str | None = None

        if req.format in ("both", "csv"):
            csv_path = state.report_gen.generate_daily_csv(payload["csv_rows"])
            csv_name = csv_path.name

        if req.format in ("both", "html"):
            html_path = state.report_gen.generate_health_html(
                drive_reports=payload["drive_reports"],
                inventory=payload["inventory"],
                availability_stats=payload["availability_stats"],
                error_reset_counts=payload["error_reset_counts"],
                filesystem_events=payload["filesystem_events"],
                smart_rows=payload["smart_rows"],
                capacity_trends=payload["capacity_trends"],
                active_alerts=payload["active_alerts"],
            )
            html_name = html_path.name

        return ReportGenerateResponse(
            ok=True,
            csv_filename=csv_name,
            html_filename=html_name,
            generated_at_utc=utc_now_iso(),
        )


@router.get("/download/{filename}")
def download_report(
    filename: str,
    state: AppState = Depends(get_app_state),
) -> FileResponse:
    """Download a generated CSV or HTML report safely by filename."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid report filename")

    if filename.endswith(".csv"):
        base_dir = state.report_gen.daily_dir.resolve()
        media_type = "text/csv"
    elif filename.endswith(".html"):
        base_dir = state.report_gen.health_dir.resolve()
        media_type = "text/html"
    else:
        raise HTTPException(status_code=400, detail="Unsupported report file type")

    target = (base_dir / filename).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="Report file not found")

    return FileResponse(path=str(target), filename=target.name, media_type=media_type)
