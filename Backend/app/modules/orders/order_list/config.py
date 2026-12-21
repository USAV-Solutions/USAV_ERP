"""
Configuration bridge for the integrated Order List module.

Reads all settings from ``app.core.config.settings`` (populated via ``.env``)
so that Order List shares the ERP's unified configuration while preserving
defaults and local-dev fallback paths.
"""
from pathlib import Path

from app.core.config import settings

# Backend/ directory (4 levels up from Backend/app/modules/orders/order_list/config.py)
_BACKEND_DIR = Path(__file__).resolve().parents[4]
_LOCAL_SECRETS_DIR = _BACKEND_DIR / "secrets" / "order_list"


def _resolve_secret_path(configured_path: str, fallback_filename: str) -> str:
    """Return configured_path if it exists, else local Backend/secrets/order_list fallback if present."""
    if configured_path and Path(configured_path).exists():
        return configured_path
    local_candidate = _LOCAL_SECRETS_DIR / fallback_filename
    if local_candidate.exists():
        return str(local_candidate)
    return configured_path


# --- Google Sheets / Drive / Synology credential file paths ---
CREDENTIALS_FILE: str = _resolve_secret_path(
    settings.order_list_credentials_file, "credentials.json"
)
DRIVE_TOKEN_FILE: str = _resolve_secret_path(
    settings.order_list_drive_token_file, "drive_token.json"
)
SYNOLOGY_CONFIG_FILE: str = _resolve_secret_path(
    settings.order_list_synology_config_file, "synology_config.json"
)

# --- Fulfilled Orders ---
FULFILLED_SHEET_ID: str = settings.order_list_fulfilled_sheet_id
FULFILLED_GID: int = settings.order_list_fulfilled_gid

# --- Order List ---
ORDER_LIST_TARGET_SPREADSHEET_ID: str = settings.order_list_target_spreadsheet_id
LOOKUP_SPREADSHEET_ID: str = settings.order_list_lookup_spreadsheet_id
LOOKUP_GID: int = settings.order_list_lookup_gid
MANUAL_OVERRIDES_SHEET_NAME: str = settings.order_list_manual_overrides_sheet_name

# --- Main App ---
DAILY_SHEET_DATE_FORMAT: str = settings.order_list_daily_sheet_date_format

# --- Google Drive Order Folders ---
ORDER_DRIVE_FOLDER_ID: str = settings.order_list_drive_folder_id
MANUALS_DRIVE_FOLDER_ID: str = settings.order_list_manuals_drive_folder_id
UNMATCHED_FOLDER_NAME: str = settings.order_list_unmatched_folder_name
