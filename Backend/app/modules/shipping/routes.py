"""
Shipping module routes backed by ShipStation v2 and direct carrier config.

Endpoints:
    GET  /api/v1/shipping/status
    GET  /api/v1/shipping/carriers
    POST /api/v1/shipping/orders/{order_id}/rates
    POST /api/v1/shipping/orders/{order_id}/labels
    POST /api/v1/shipping/orders/{order_id}/labels/void
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles
from app.core.config import settings
from app.core.database import get_db
from app.integrations.shipstation.client import ShipStationClient, ShipStationError
from app.models import UserRole
from app.models.entities import ZohoSyncStatus
from app.modules.orders.models import Order, ShippingStatus
from app.modules.shipping.schemas import (
    CarrierOut,
    CarrierServiceOut,
    PurchaseLabelRequest,
    PurchasedLabelOut,
    RateQuoteRequest,
    RateQuoteOut,
    RateQuoteResponse,
    ShippingStatusOut,
    VoidLabelOut,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/shipping",
    tags=["Shipping"],
    dependencies=[
        Depends(
            require_roles(
                UserRole.ADMIN,
                UserRole.SALES_REP,
                UserRole.WAREHOUSE_OP,
                UserRole.PACKER,
            )
        )
    ],
)

_CARRIER_CODE_LABELS: dict[str, str] = {
    "ups": "UPS",
    "ups_walleted": "UPS",
    "fedex": "FedEx",
    "fedex_walleted": "FedEx",
    "usps": "USPS",
    "stamps_com": "USPS",
    "dhl_express_worldwide": "DHL",
    "dhl_express": "DHL",
    "globalpost": "GlobalPost",
}


def get_shipstation_client() -> ShipStationClient:
    """FastAPI dependency seam for tests."""
    return ShipStationClient()


def _normalize_carrier_name(carrier_code: str | None) -> str:
    code = (carrier_code or "").strip().lower()
    if code in _CARRIER_CODE_LABELS:
        return _CARRIER_CODE_LABELS[code]
    if "ups" in code:
        return "UPS"
    if "fedex" in code:
        return "FedEx"
    if "usps" in code or "stamps" in code:
        return "USPS"
    if "dhl" in code:
        return "DHL"
    return (carrier_code or "Unknown").strip()


def _build_ship_to(order: Order, override: Any = None) -> dict[str, Any]:
    customer = getattr(order, "customer", None)

    def _pick(override_val: Any, fallback: Any) -> str:
        if override_val is not None and str(override_val).strip():
            return str(override_val).strip()
        return str(fallback or "").strip()

    name = _pick(getattr(override, "name", None), order.customer_name)
    company = _pick(getattr(override, "company_name", None), getattr(customer, "company_name", None))
    phone = _pick(getattr(override, "phone", None), getattr(customer, "phone", None)) or "714-555-0100"
    line1 = _pick(getattr(override, "address_line1", None), order.shipping_address_line1)
    line2 = _pick(getattr(override, "address_line2", None), order.shipping_address_line2)
    city = _pick(getattr(override, "city_locality", None), order.shipping_city)
    state = _pick(getattr(override, "state_province", None), order.shipping_state)
    postal = _pick(getattr(override, "postal_code", None), order.shipping_postal_code)
    country = _pick(getattr(override, "country_code", None), order.shipping_country) or "US"
    if len(country) > 2:
        country = "US" if country.upper() in {"USA", "UNITED STATES", "UNITED STATES OF AMERICA"} else country[:2].upper()
    else:
        country = country.upper()

    missing = [
        label
        for label, val in (
            ("name", name),
            ("address_line1", line1),
            ("city_locality", city),
            ("state_province", state),
            ("postal_code", postal),
        )
        if not val
    ]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required ship-to fields: {', '.join(missing)}",
        )

    ship_to: dict[str, Any] = {
        "name": name,
        "phone": phone,
        "address_line1": line1,
        "city_locality": city,
        "state_province": state,
        "postal_code": postal,
        "country_code": country,
        "address_residential_indicator": getattr(override, "address_residential_indicator", "unknown") or "unknown",
    }
    if company:
        ship_to["company_name"] = company
    if line2:
        ship_to["address_line2"] = line2
    return ship_to


def _translate_shipstation_error(exc: ShipStationError) -> HTTPException:
    if 400 <= exc.status_code < 500:
        return HTTPException(status_code=exc.status_code, detail=exc.message)
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=exc.message)


@router.get("/status", response_model=ShippingStatusOut)
async def shipping_status():
    return ShippingStatusOut(
        ups_configured=bool(settings.ups_client_id and settings.ups_client_secret),
        fedex_configured=bool(settings.fedex_client_id and settings.fedex_client_secret),
        shipstation_configured=bool(settings.shipstation_api_key),
        shipstation_default_warehouse_id=settings.shipstation_default_warehouse_id or None,
    )


@router.get("/carriers", response_model=list[CarrierOut])
async def list_carriers(
    ss_client: ShipStationClient = Depends(get_shipstation_client),
):
    try:
        carriers = await ss_client.list_carriers()
    except ShipStationError as exc:
        raise _translate_shipstation_error(exc) from exc

    out: list[CarrierOut] = []
    for c in carriers:
        if not isinstance(c, dict) or not c.get("carrier_id"):
            continue
        services = [
            CarrierServiceOut(
                service_code=str(s.get("service_code") or ""),
                name=str(s.get("name") or s.get("service_code") or ""),
            )
            for s in (c.get("services") or [])
            if isinstance(s, dict) and s.get("service_code")
        ]
        out.append(
            CarrierOut(
                carrier_id=str(c["carrier_id"]),
                carrier_code=str(c.get("carrier_code") or ""),
                friendly_name=str(c.get("friendly_name") or c.get("carrier_code") or ""),
                services=services,
            )
        )
    return out


@router.post("/orders/{order_id}/rates", response_model=RateQuoteResponse)
async def get_order_rates(
    order_id: int,
    body: RateQuoteRequest,
    db: AsyncSession = Depends(get_db),
    ss_client: ShipStationClient = Depends(get_shipstation_client),
):
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Order {order_id} not found.")

    ship_to = _build_ship_to(order, body.ship_to)
    try:
        result = await ss_client.get_rates(
            ship_to=ship_to,
            weight_oz=body.weight_oz,
            length_in=body.length_in,
            width_in=body.width_in,
            height_in=body.height_in,
            carrier_ids=body.carrier_ids,
            warehouse_id=body.warehouse_id,
            insured_value=body.insured_value,
        )
    except ShipStationError as exc:
        raise _translate_shipstation_error(exc) from exc

    return RateQuoteResponse(
        order_id=order.id,
        warehouse_id=result["warehouse_id"],
        rates=[RateQuoteOut(**r) for r in result["rates"]],
        warnings=result["warnings"],
    )


@router.post("/orders/{order_id}/labels", response_model=PurchasedLabelOut)
async def purchase_order_label(
    order_id: int,
    body: PurchaseLabelRequest,
    db: AsyncSession = Depends(get_db),
    ss_client: ShipStationClient = Depends(get_shipstation_client),
):
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Order {order_id} not found.")

    existing_meta = dict(order.packing_metadata or {})
    existing_label = existing_meta.get("shipstation_label")
    if (
        isinstance(existing_label, dict)
        and existing_label.get("label_id")
        and not existing_label.get("voided")
        and not body.allow_replace
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Order {order.id} already has an active ShipStation label "
                f"({existing_label.get('label_id')}). Void it first before buying a new label."
            ),
        )

    try:
        label = await ss_client.purchase_label_from_rate(
            body.rate_id,
            label_format=body.label_format,
            label_layout=body.label_layout,
        )
    except ShipStationError as exc:
        raise _translate_shipstation_error(exc) from exc

    label_id = str(label.get("label_id") or "")
    tracking_number = str(label.get("tracking_number") or "").strip() or None
    carrier_code = str(label.get("carrier_code") or "").strip() or None
    service_code = str(label.get("service_code") or "").strip() or None
    normalized_carrier = _normalize_carrier_name(carrier_code) if carrier_code else None
    cost_obj = label.get("shipment_cost") or {}
    shipping_cost = float(cost_obj.get("amount")) if isinstance(cost_obj, dict) and cost_obj.get("amount") is not None else None
    currency = str(cost_obj.get("currency") or "USD").upper() if isinstance(cost_obj, dict) else "USD"
    label_download = label.get("label_download") if isinstance(label.get("label_download"), dict) else {}

    if tracking_number:
        dup = (
            await db.execute(
                select(Order.id).where(
                    func.lower(Order.tracking_number) == tracking_number.lower(),
                    Order.id != order.id,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Label {label_id} was purchased, but tracking number {tracking_number} "
                    f"is already assigned to order {dup}."
                ),
            )
        order.tracking_number = tracking_number

    if normalized_carrier:
        order.carrier = normalized_carrier

    if order.shipping_status in (ShippingStatus.PENDING, ShippingStatus.ON_HOLD):
        order.shipping_status = ShippingStatus.PACKED

    order.zoho_sync_status = ZohoSyncStatus.DIRTY
    # Assign a fresh dict so SQLAlchemy tracks JSONB changes while preserving photo metadata.
    existing_meta["shipstation_label"] = {
        "label_id": label_id,
        "tracking_number": tracking_number,
        "carrier": normalized_carrier,
        "carrier_code": carrier_code,
        "service_code": service_code,
        "shipping_cost": shipping_cost,
        "currency": currency,
        "label_format": body.label_format,
        "label_layout": body.label_layout,
        "label_download": label_download,
        "purchased_at": datetime.now(timezone.utc).isoformat(),
        "voided": False,
    }
    order.packing_metadata = existing_meta

    await db.commit()
    await db.refresh(order)

    return PurchasedLabelOut(
        order_id=order.id,
        label_id=label_id,
        tracking_number=tracking_number,
        carrier=normalized_carrier,
        carrier_code=carrier_code,
        service_code=service_code,
        shipping_cost=shipping_cost,
        currency=currency,
        label_download=label_download,
        shipping_status=order.shipping_status.value,
        zoho_sync_status=order.zoho_sync_status.value,
    )


@router.post("/orders/{order_id}/labels/void", response_model=VoidLabelOut)
async def void_order_label(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    ss_client: ShipStationClient = Depends(get_shipstation_client),
):
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Order {order_id} not found.")

    existing_meta = dict(order.packing_metadata or {})
    label_meta = existing_meta.get("shipstation_label")
    if not isinstance(label_meta, dict) or not label_meta.get("label_id"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order {order.id} has no ShipStation label to void.",
        )
    if label_meta.get("voided"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"ShipStation label {label_meta['label_id']} is already voided.",
        )

    label_id = str(label_meta["label_id"])
    try:
        res = await ss_client.void_label(label_id)
    except ShipStationError as exc:
        raise _translate_shipstation_error(exc) from exc

    approved = res.get("approved")
    message = res.get("message")
    if approved is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(message or "ShipStation declined to void this label."),
        )

    label_tracking = str(label_meta.get("tracking_number") or "").strip()
    updated_label_meta = dict(label_meta)
    updated_label_meta["voided"] = True
    updated_label_meta["voided_at"] = datetime.now(timezone.utc).isoformat()
    existing_meta["shipstation_label"] = updated_label_meta
    order.packing_metadata = existing_meta

    if label_tracking and (order.tracking_number or "").strip() == label_tracking:
        order.tracking_number = None
        order.shipping_status = ShippingStatus.PENDING
        order.zoho_sync_status = ZohoSyncStatus.DIRTY

    await db.commit()
    await db.refresh(order)

    return VoidLabelOut(
        order_id=order.id,
        label_id=label_id,
        voided=True,
        approved=bool(approved) if approved is not None else True,
        message=str(message) if message is not None else None,
        tracking_number=order.tracking_number,
        shipping_status=order.shipping_status.value,
    )
