"""FastAPI application entry point for SSD-Monitor."""

from __future__ import annotations

import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.deps import BASE_DIR, CONFIG_PATH, AppState, build_report_payload, load_config
from backend.routes import alerts, drives, events, reports, settings, system, telemetry
from core.database import DatabaseManager
from core.report_generator import ReportGenerator
from services.monitoring_service import MonitoringService
from services.notification_service import NotificationService
from services.scheduler import SchedulerService
from utils.logger import get_logger, log_essential_error, request_id_var, setup_logging

_REQUEST_ID_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_-]")


class ImmutableStaticFiles(StaticFiles):
    """StaticFiles subclass that sets immutable cache headers for hashed frontend assets."""

    async def get_response(self, path: str, scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def create_app(
    config_path: Path | None = None,
    db_path: Path | str | None = None,
    base_dir: Path | None = None,
    start_services: bool | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_base = Path(base_dir) if base_dir is not None else BASE_DIR
    resolved_cfg_path = Path(config_path) if config_path is not None else (resolved_base / "config.json" if base_dir else CONFIG_PATH)
    if start_services is None:
        env_flag = os.environ.get("SSD_MONITOR_START_SERVICES", "1").strip().lower()
        should_start_services = env_flag not in ("0", "false", "no")
    else:
        should_start_services = start_services

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        cfg = load_config(resolved_cfg_path)
        log_cfg = cfg.get("logging", {})
        log_dir = resolved_base / cfg.get("paths", {}).get("logs", "logs")
        setup_logging(
            log_dir=log_dir,
            level=log_cfg.get("level", "INFO"),
            max_bytes=int(log_cfg.get("max_bytes", 5242880)),
            backup_count=int(log_cfg.get("backup_count", 5)),
            console=False,
        )
        api_logger = get_logger("api")

        resolved_db = (
            Path(db_path)
            if db_path is not None
            else (resolved_base / cfg.get("paths", {}).get("database", "data/ssd_monitor.db"))
        )
        db = DatabaseManager(resolved_db)
        resolved_ntfs98 = db.resolve_benign_ntfs98_alerts()
        if resolved_ntfs98:
            api_logger.info(
                "Auto-resolved %d historical benign NTFS Event 98 alert(s): %s",
                len(resolved_ntfs98),
                ", ".join(resolved_ntfs98),
            )
        notif_cfg = cfg.get("notifications", {})
        notifier = NotificationService(
            enabled=bool(notif_cfg.get("enabled", True)),
            logger=get_logger("notifications"),
        )
        service = MonitoringService(
            db=db,
            config=cfg,
            notification_service=notifier,
            logger=get_logger("monitoring"),
        )
        report_gen = ReportGenerator(base_dir=resolved_base)
        backup_dir = resolved_base / cfg.get("paths", {}).get("backups", "backups")
        report_hour = int(cfg.get("intervals", {}).get("report_hour", 0))
        scheduler = SchedulerService(
            db=db,
            report_generator=report_gen,
            report_data_provider=lambda: build_report_payload(db, service, cfg),
            backup_dir=backup_dir,
            report_hour_local=report_hour,
            logger=get_logger("scheduler"),
        )

        state = AppState(
            config=cfg,
            config_path=resolved_cfg_path,
            base_dir=resolved_base,
            db=db,
            notifier=notifier,
            service=service,
            report_gen=report_gen,
            scheduler=scheduler,
            start_services=should_start_services,
        )
        app_instance.state.monitor_state = state

        if should_start_services:
            service.start()
            scheduler.start()
            api_logger.info("SSD-Monitor FastAPI backend started with background monitoring and scheduler.")
        else:
            api_logger.info("SSD-Monitor FastAPI backend started (background services disabled).")

        try:
            yield
        finally:
            api_logger.info("Shutting down SSD-Monitor FastAPI backend...")
            try:
                service.stop(timeout=5.0)
            except Exception as exc:
                log_essential_error("Error stopping MonitoringService: %s", exc)
            try:
                scheduler.stop(timeout=5.0)
            except Exception as exc:
                log_essential_error("Error stopping SchedulerService: %s", exc)
            try:
                db.close()
            except Exception as exc:
                log_essential_error("Error closing DatabaseManager: %s", exc)

    app_instance = FastAPI(
        title="SSD-Monitor API",
        description="Read-only hardware storage reliability & telemetry backend for SSD-Monitor",
        version="2.0.0",
        lifespan=lifespan,
    )

    # CORS for local Vite / dev servers
    app_instance.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    _security_headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }

    @app_instance.middleware("http")
    async def request_and_error_logging_middleware(request: Request, call_next):
        started = time.perf_counter()
        api_logger = get_logger("api")
        raw_req_id = request.headers.get("X-Request-ID", "").strip()
        sanitized_req_id = _REQUEST_ID_SANITIZE_RE.sub("", raw_req_id)[:64]
        req_id = sanitized_req_id or uuid.uuid4().hex
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            for header, value in _security_headers.items():
                response.headers.setdefault(header, value)
            response.headers["X-Request-ID"] = req_id
            if request.url.path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "private, no-store")
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            api_logger.info(
                "%s %s -> %d (%.1fms)",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )
            return response
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            log_essential_error(
                "Unhandled API error on %s %s (%.1fms): %s",
                request.method,
                request.url.path,
                elapsed_ms,
                exc,
                exc_info=True,
            )
            state: AppState | None = getattr(request.app.state, "monitor_state", None)
            if state is not None and state.db is not None:
                try:
                    await anyio.to_thread.run_sync(
                        state.db.log_app_error,
                        "api",
                        f"{request.method} {request.url.path}: {exc}",
                    )
                except Exception as db_exc:
                    api_logger.warning("Failed to persist API error to database: %s", db_exc)
            err_response = JSONResponse(status_code=500, content={"detail": "Internal server error"})
            for header, value in _security_headers.items():
                err_response.headers.setdefault(header, value)
            err_response.headers["X-Request-ID"] = req_id
            if request.url.path.startswith("/api/"):
                err_response.headers.setdefault("Cache-Control", "private, no-store")
            return err_response
        finally:
            request_id_var.reset(token)

    # Register API v1 routes
    app_instance.include_router(system.router)
    app_instance.include_router(drives.router)
    app_instance.include_router(telemetry.router)
    app_instance.include_router(events.router)
    app_instance.include_router(alerts.router)
    app_instance.include_router(reports.router)
    app_instance.include_router(settings.router)

    # Serve built frontend/dist in production mode when present
    dist_dir = (resolved_base / "frontend" / "dist").resolve()
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app_instance.mount("/assets", ImmutableStaticFiles(directory=str(assets_dir)), name="frontend_assets")

        @app_instance.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "Not found"})
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir):
                return FileResponse(str(candidate))
            index_file = dist_dir / "index.html"
            if index_file.is_file():
                return FileResponse(str(index_file), headers={"Cache-Control": "no-cache"})
            return JSONResponse(status_code=404, content={"detail": "Frontend build not found"})

    return app_instance


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host="127.0.0.1", port=8000, reload=False)
