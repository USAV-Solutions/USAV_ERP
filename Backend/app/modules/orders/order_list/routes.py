"""
FastAPI routes for the integrated Order List processor.

Endpoints (mounted under /api/v1):
    GET  /orders/order-list/status             - Daily sheet/folder defaults & credential readiness.
    POST /orders/order-list/upload             - Upload CSV/XLSX order export -> daily sheet + Drive folders.
    POST /orders/order-list/split-documents    - Split packing slips & labels PDFs, upload to Drive, fill tracking.
    POST /orders/order-list/refresh-manuals    - Refresh cached Google Drive manual catalog.
    POST /orders/order-list/transfer-fulfilled - Transfer tracked orders from today's sheet to archive sheet.
"""
import asyncio
import io
import os
from datetime import datetime
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from app.modules.orders.order_list.api.google_drive import (
    create_order_folders_for_dataframe,
    get_google_drive_service,
)
from app.modules.orders.order_list.api.google_sheets import (
    create_sheet,
    get_google_sheets_service,
    get_sheet_id_by_name,
)
from app.modules.orders.order_list.api.synology_nas import load_synology_config
from app.modules.orders.order_list.config import (
    CREDENTIALS_FILE,
    DAILY_SHEET_DATE_FORMAT,
    DRIVE_TOKEN_FILE,
    ORDER_LIST_TARGET_SPREADSHEET_ID,
)
from app.modules.orders.order_list.processing.fulfilled_orders import (
    process_and_transfer_fulfilled_orders,
)
from app.modules.orders.order_list.processing.manual_matcher import load_manual_catalog
from app.modules.orders.order_list.processing.order_list import (
    transform_order_list_data,
    write_order_list_data_to_sheet,
)
from app.modules.orders.order_list.processing.pdf_matcher import (
    process_and_upload_documents,
)

router = APIRouter(prefix="/orders/order-list", tags=["Orders - Order List"])


def _get_daily_date_folder_name() -> str:
    return datetime.now().strftime(DAILY_SHEET_DATE_FORMAT)


def _get_daily_sheet_name(date_str: Optional[str] = None) -> str:
    return f"Sheet_{date_str or _get_daily_date_folder_name()}"


@router.get("/status")
async def get_order_list_status():
    """Return today's default sheet/folder names and credential readiness."""
    date_folder_name = _get_daily_date_folder_name()
    return {
        "date_folder_name": date_folder_name,
        "daily_sheet_name": _get_daily_sheet_name(date_folder_name),
        "credentials_found": os.path.exists(CREDENTIALS_FILE),
        "drive_token_found": os.path.exists(DRIVE_TOKEN_FILE),
        "synology_configured": load_synology_config() is not None,
    }


def _run_upload_order_list(filename: str, raw_bytes: bytes) -> dict:
    date_folder_name = _get_daily_date_folder_name()
    daily_sheet_name = _get_daily_sheet_name(date_folder_name)

    lower = filename.lower()
    if lower.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(raw_bytes), engine="python")
    elif lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=0)
    else:
        raise ValueError("Invalid file type. Please upload a .csv or .xlsx/.xls file.")

    service = get_google_sheets_service()
    if not service:
        raise RuntimeError(
            "Failed to initialize Google Sheets service. Check credentials.json."
        )

    target_sheet_id = get_sheet_id_by_name(
        service, ORDER_LIST_TARGET_SPREADSHEET_ID, daily_sheet_name
    )
    if target_sheet_id is not None:
        return {
            "status": "warning",
            "message": f"Order List Sheet '{daily_sheet_name}' already exists. Processing aborted.",
            "daily_sheet_name": daily_sheet_name,
            "date_folder_name": date_folder_name,
            "orders_processed": 0,
            "errors": [],
        }

    target_sheet_id = create_sheet(
        service, ORDER_LIST_TARGET_SPREADSHEET_ID, daily_sheet_name
    )
    if target_sheet_id is None:
        raise RuntimeError(f"Failed to create Order List sheet '{daily_sheet_name}'.")

    transformed_df = transform_order_list_data(df.copy(), service)
    success = write_order_list_data_to_sheet(
        service,
        ORDER_LIST_TARGET_SPREADSHEET_ID,
        daily_sheet_name,
        target_sheet_id,
        transformed_df,
    )
    if not success:
        raise RuntimeError(
            f"Failed to write data to Order List sheet '{daily_sheet_name}'."
        )

    messages = [f"Successfully created Order List sheet '{daily_sheet_name}'."]
    result_status = "success"
    orders_processed = 0
    errors: list[str] = []

    drive_service = get_google_drive_service()
    if not drive_service:
        messages.append(
            "Warning: Google Drive service could not initialize; order folders were not created."
        )
        result_status = "warning"
    else:
        try:
            drive_summary = create_order_folders_for_dataframe(
                drive_service,
                transformed_df,
                date_folder_name=date_folder_name,
            )
            orders_processed = drive_summary["orders_processed"]
            errors = drive_summary.get("errors", [])
            messages.append(
                f"Prepared {orders_processed} order folder(s) in Google Drive ('{date_folder_name}')."
            )
            if errors:
                messages.append(f"{len(errors)} folder error(s) occurred.")
                result_status = "warning"
        except Exception as exc:
            messages.append(
                f"Warning: Order List succeeded, but Google Drive folder creation failed: {exc}"
            )
            result_status = "warning"

    return {
        "status": result_status,
        "message": " ".join(messages),
        "daily_sheet_name": daily_sheet_name,
        "date_folder_name": date_folder_name,
        "orders_processed": orders_processed,
        "errors": errors,
    }


@router.post("/upload")
async def upload_order_list(file: UploadFile = File(...)):
    """Upload CSV/XLSX order export to create daily Order List sheet & Drive folders."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file selected for upload.",
        )
    raw_bytes = await file.read()
    try:
        return await asyncio.to_thread(_run_upload_order_list, file.filename, raw_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


def _run_split_documents(
    date_folder_name: str,
    packing_slip_uploads: list[tuple[str, bytes]],
    label_uploads: list[tuple[str, bytes]],
) -> dict:
    daily_sheet_name = _get_daily_sheet_name(date_folder_name)

    drive_service = get_google_drive_service()
    if not drive_service:
        raise RuntimeError(
            "Failed to initialize Google Drive service. Check credentials and Drive API access."
        )
    sheets_service = get_google_sheets_service()

    report = process_and_upload_documents(
        sheets_service=sheets_service,
        drive_service=drive_service,
        spreadsheet_id=ORDER_LIST_TARGET_SPREADSHEET_ID,
        daily_sheet_name=daily_sheet_name,
        date_folder_name=date_folder_name,
        packing_slip_files=packing_slip_uploads,
        label_files=label_uploads,
    )

    summary_parts = [
        f"Uploaded {len(report['packing_slips_uploaded'])} packing slip(s)",
        f"{len(report['labels_uploaded'])} label(s)",
        f"updated {report['tracking_updated_rows']} tracking link(s) in '{daily_sheet_name}'",
    ]
    if report.get("synology_uploaded"):
        summary_parts.append(
            f"backed up {len(report['synology_uploaded'])} uncut PDF(s) to Synology"
        )
    if report.get("inserted_missing_orders"):
        summary_parts.append(
            f"auto-added {len(report['inserted_missing_orders'])} missing order(s) to '{daily_sheet_name}'"
        )
    if report["unmatched"]:
        summary_parts.append(
            f"{len(report['unmatched'])} unmatched page(s) saved to '_Unmatched'"
        )

    has_issues = bool(report["unmatched"] or report["errors"])
    return {
        "status": "warning" if has_issues else "success",
        "message": ", ".join(summary_parts) + ".",
        "daily_sheet_name": daily_sheet_name,
        "date_folder_name": date_folder_name,
        "report": report,
    }


@router.post("/split-documents")
async def split_documents(
    date_folder: Optional[str] = Form(default=None),
    packing_slips: List[UploadFile] = File(default=[]),
    labels: List[UploadFile] = File(default=[]),
):
    """Split packing slip & shipping label PDFs, upload to Drive, and update tracking links."""
    resolved_date = (date_folder or "").strip() or _get_daily_date_folder_name()

    slip_uploads: list[tuple[str, bytes]] = []
    for f in packing_slips:
        if f and f.filename and f.filename.lower().endswith(".pdf"):
            slip_uploads.append((f.filename, await f.read()))

    label_uploads: list[tuple[str, bytes]] = []
    for f in labels:
        if f and f.filename and f.filename.lower().endswith(".pdf"):
            label_uploads.append((f.filename, await f.read()))

    if not slip_uploads and not label_uploads:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select at least one Packing Slip PDF or Shipping Label PDF.",
        )

    try:
        return await asyncio.to_thread(
            _run_split_documents, resolved_date, slip_uploads, label_uploads
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


def _run_refresh_manuals() -> dict:
    drive_service = get_google_drive_service()
    if not drive_service:
        raise RuntimeError("Failed to initialize Google Drive service.")
    entries = load_manual_catalog(drive_service, force_refresh=True)
    return {
        "status": "success",
        "message": f"Refreshed manual catalog: loaded {len(entries)} customer manual entries.",
        "count": len(entries),
    }


@router.post("/refresh-manuals")
async def refresh_manuals():
    """Refresh the cached customer manual catalog from Google Drive."""
    try:
        return await asyncio.to_thread(_run_refresh_manuals)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


def _run_transfer_fulfilled() -> dict:
    service = get_google_sheets_service()
    if not service:
        raise RuntimeError("Failed to initialize Google Sheets service.")
    daily_sheet_name = _get_daily_sheet_name()
    message, message_type = process_and_transfer_fulfilled_orders(
        service, ORDER_LIST_TARGET_SPREADSHEET_ID, daily_sheet_name
    )
    return {
        "status": message_type,
        "message": message,
        "daily_sheet_name": daily_sheet_name,
    }


@router.post("/transfer-fulfilled")
async def transfer_fulfilled():
    """Transfer tracked orders from today's Order List sheet to the fulfilled archive sheet."""
    try:
        return await asyncio.to_thread(_run_transfer_fulfilled)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc
