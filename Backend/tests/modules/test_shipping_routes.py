"""Unit tests for the ShipStation v2 shipping module routes."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

import app.models  # noqa: F401
from app.models.entities import ZohoSyncStatus
from app.modules.orders.models import Order, ShippingStatus
from app.modules.shipping.routes import (
    get_order_rates,
    purchase_order_label,
    shipping_status,
    void_order_label,
)
from app.modules.shipping.schemas import PurchaseLabelRequest, RateQuoteRequest


def _make_order(
    *,
    order_id: int = 10,
    tracking_number: str | None = None,
    shipping_status_val: ShippingStatus = ShippingStatus.PENDING,
    packing_metadata: dict | None = None,
) -> MagicMock:
    customer = MagicMock()
    customer.company_name = None
    customer.phone = "714-555-0199"

    order = MagicMock(spec=Order)
    order.id = order_id
    order.customer = customer
    order.customer_name = "Jane Doe"
    order.shipping_address_line1 = "123 Main St"
    order.shipping_address_line2 = "Apt 4"
    order.shipping_city = "Huntington Beach"
    order.shipping_state = "CA"
    order.shipping_postal_code = "92647"
    order.shipping_country = "US"
    order.tracking_number = tracking_number
    order.carrier = None
    order.shipping_status = shipping_status_val
    order.zoho_sync_status = ZohoSyncStatus.SYNCED
    order.packing_metadata = packing_metadata
    return order


def _make_db(order: Order | None, dup_order_id: int | None = None):
    db = MagicMock()
    calls = {"n": 0}

    async def _execute(_stmt):
        calls["n"] += 1
        result = MagicMock()
        if calls["n"] == 1:
            result.scalar_one_or_none.return_value = order
        else:
            result.scalar_one_or_none.return_value = dup_order_id
        return result

    db.execute = _execute
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    return db


@pytest.mark.asyncio
async def test_shipping_status_hides_secrets(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "ups_client_id", "id")
    monkeypatch.setattr(settings, "ups_client_secret", "sec")
    monkeypatch.setattr(settings, "fedex_client_id", "")
    monkeypatch.setattr(settings, "fedex_client_secret", "")
    monkeypatch.setattr(settings, "shipstation_api_key", "key")
    monkeypatch.setattr(settings, "shipstation_default_warehouse_id", "se-170548")

    out = await shipping_status()
    assert out.ups_configured is True
    assert out.fedex_configured is False
    assert out.shipstation_configured is True
    assert out.shipstation_default_warehouse_id == "se-170548"


@pytest.mark.asyncio
async def test_get_order_rates_returns_normalized_quotes():
    order = _make_order()
    db = _make_db(order)
    ss = MagicMock()
    ss.get_rates = AsyncMock(
        return_value={
            "warehouse_id": "se-170548",
            "rates": [
                {
                    "rate_id": "se-rate-1",
                    "carrier_id": "se-336598",
                    "carrier_code": "usps",
                    "carrier_friendly_name": "USPS",
                    "service_code": "usps_ground_advantage",
                    "service_type": "USPS Ground Advantage",
                    "shipping_amount": 6.83,
                    "insurance_amount": 0.0,
                    "confirmation_amount": 0.0,
                    "other_amount": 0.0,
                    "total_amount": 6.83,
                    "currency": "USD",
                    "delivery_days": 3,
                    "estimated_delivery_date": None,
                    "guaranteed_service": False,
                    "trackable": True,
                }
            ],
            "warnings": [],
        }
    )

    out = await get_order_rates(
        order_id=10,
        body=RateQuoteRequest(weight_oz=16, length_in=10, width_in=8, height_in=6),
        db=db,
        ss_client=ss,
    )
    assert out.order_id == 10
    assert out.warehouse_id == "se-170548"
    assert len(out.rates) == 1
    assert out.rates[0].total_amount == 6.83
    ss.get_rates.assert_awaited_once()


@pytest.mark.asyncio
async def test_purchase_label_preserves_photos_and_marks_dirty():
    order = _make_order(packing_metadata={"slip_photo": "/nas/slip.jpg", "box_photo": "/nas/box.jpg"})
    db = _make_db(order, dup_order_id=None)
    ss = MagicMock()
    ss.purchase_label_from_rate = AsyncMock(
        return_value={
            "label_id": "se-lbl-123",
            "tracking_number": "9334620621700017819999",
            "carrier_code": "usps",
            "service_code": "usps_ground_advantage",
            "shipment_cost": {"amount": 7.45, "currency": "usd"},
            "label_download": {"pdf": "https://example.com/label.pdf"},
        }
    )

    out = await purchase_order_label(
        order_id=10,
        body=PurchaseLabelRequest(rate_id="se-rate-1"),
        db=db,
        ss_client=ss,
    )
    assert out.label_id == "se-lbl-123"
    assert out.carrier == "USPS"
    assert out.shipping_status == "PACKED"
    assert out.zoho_sync_status == "DIRTY"
    assert order.tracking_number == "9334620621700017819999"
    # Existing NAS photos must be preserved
    assert order.packing_metadata["slip_photo"] == "/nas/slip.jpg"
    assert order.packing_metadata["box_photo"] == "/nas/box.jpg"
    assert order.packing_metadata["shipstation_label"]["voided"] is False
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_purchase_label_blocks_when_active_label_exists():
    order = _make_order(
        packing_metadata={"shipstation_label": {"label_id": "se-lbl-existing", "voided": False}}
    )
    db = _make_db(order)
    ss = MagicMock()
    ss.purchase_label_from_rate = AsyncMock()

    with pytest.raises(HTTPException) as exc:
        await purchase_order_label(
            order_id=10,
            body=PurchaseLabelRequest(rate_id="se-rate-1"),
            db=db,
            ss_client=ss,
        )
    assert exc.value.status_code == 409
    ss.purchase_label_from_rate.assert_not_called()


@pytest.mark.asyncio
async def test_purchase_label_detects_duplicate_tracking():
    order = _make_order()
    db = _make_db(order, dup_order_id=99)
    ss = MagicMock()
    ss.purchase_label_from_rate = AsyncMock(
        return_value={
            "label_id": "se-lbl-dup",
            "tracking_number": "1Z999AA10123456784",
            "carrier_code": "ups",
            "service_code": "ups_ground",
            "shipment_cost": {"amount": 12.0, "currency": "usd"},
            "label_download": {},
        }
    )

    with pytest.raises(HTTPException) as exc:
        await purchase_order_label(
            order_id=10,
            body=PurchaseLabelRequest(rate_id="se-rate-1"),
            db=db,
            ss_client=ss,
        )
    assert exc.value.status_code == 409
    db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_void_label_clears_matching_tracking_and_resets_status():
    order = _make_order(
        tracking_number="9334620621700017819999",
        shipping_status_val=ShippingStatus.PACKED,
        packing_metadata={
            "slip_photo": "/nas/slip.jpg",
            "shipstation_label": {
                "label_id": "se-lbl-123",
                "tracking_number": "9334620621700017819999",
                "voided": False,
            },
        },
    )
    db = _make_db(order)
    ss = MagicMock()
    ss.void_label = AsyncMock(return_value={"approved": True, "message": "Request approved"})

    out = await void_order_label(order_id=10, db=db, ss_client=ss)
    assert out.voided is True
    assert out.shipping_status == "PENDING"
    assert order.tracking_number is None
    assert order.shipping_status == ShippingStatus.PENDING
    assert order.zoho_sync_status == ZohoSyncStatus.DIRTY
    assert order.packing_metadata["slip_photo"] == "/nas/slip.jpg"
    assert order.packing_metadata["shipstation_label"]["voided"] is True
    db.commit.assert_awaited_once()
