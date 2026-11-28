"""Configuration GET/PUT routes with strict validation and audit history."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.deps import AppState, get_app_state, save_config
from backend.schemas import SettingsModel, SettingsUpdateResponse
from utils.logger import setup_logging

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("", response_model=SettingsModel)
def get_settings(state: AppState = Depends(get_app_state)) -> SettingsModel:
    """Return current validated settings."""
    raw = dict(state.config)
    raw["essential_error_logging"] = True
    return SettingsModel(**raw)


@router.put("", response_model=SettingsUpdateResponse)
def update_settings(
    payload: SettingsModel,
    state: AppState = Depends(get_app_state),
) -> SettingsUpdateResponse:
    """Validate and persist settings to config.json and config_history."""
    # Never persist essential_error_logging=False; always enforce True
    dumped = payload.model_dump(exclude={"essential_error_logging"})
    save_config(dumped, state.config_path)
    state.config = dumped

    state.db.record_config_change(
        dumped,
        changed_by="api_user",
        summary="Updated via /api/v1/settings",
    )

    log_cfg = dumped.get("logging", {})
    log_dir = state.base_dir / dumped.get("paths", {}).get("logs", "logs")
    setup_logging(
        log_dir=log_dir,
        level=log_cfg.get("level", "INFO"),
        max_bytes=int(log_cfg.get("max_bytes", 5242880)),
        backup_count=int(log_cfg.get("backup_count", 5)),
        console=False,
    )
    state.service.update_intervals(dumped.get("intervals", {}))

    return SettingsUpdateResponse(
        ok=True,
        message="Settings saved to config.json and recorded in config_history.",
        settings=SettingsModel(**{**dumped, "essential_error_logging": True}),
    )
