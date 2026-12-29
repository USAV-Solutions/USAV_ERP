"""Unit tests for UPS/FedEx/ShipStation carrier tracking classification and routing."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.integrations.carriers.fedex import FEDEX_SOURCE, classify_fedex_response
from app.integrations.carriers.router import (
    SHIPSTATION_LABEL_SOURCE,
    CarrierTrackingRouter,
    classify_shipstation_label,
    detect_tracking_carrier,
)
from app.integrations.carriers.ups import UPS_SOURCE, classify_ups_response
from app.modules.tracking.scraper import (
    CANCELLED,
    DELIVERED,
    ERROR,
    NOT_FOUND,
    PENDING,
    RETURNED,
    SHIPPING,
    ScrapeResult,
)


def test_detect_tracking_carrier():
    assert detect_tracking_carrier("1Z999AA10123456784") == "UPS"
    assert detect_tracking_carrier("1z 999 aa1 0123 4567 84") == "UPS"
    assert detect_tracking_carrier("9334620621700017819797") == "USPS"
    assert detect_tracking_carrier("9400111899223100000001") == "USPS"
    assert detect_tracking_carrier("420926479400111899223100000001") == "USPS"
    assert detect_tracking_carrier("123456789012") == "FEDEX"
    assert detect_tracking_carrier("123456789012345") == "FEDEX"
    assert detect_tracking_carrier("96120190000000000001") == "FEDEX"
    assert detect_tracking_carrier("TBA123456789012") == "UNKNOWN"
    assert detect_tracking_carrier("") == "UNKNOWN"


def test_classify_ups_response_variants():
    # Live shape: empty currentStatus.type, code="003", activity[0].status.type="M"
    pre_transit = {
        "trackResponse": {
            "shipment": [{
                "package": [{
                    "currentStatus": {"type": "", "code": "003", "description": "Shipment Ready for UPS"},
                    "activity": [{"status": {"type": "M", "description": "Shipper created a label"}}],
                }]
            }]
        }
    }
    res = classify_ups_response(pre_transit)
    assert res.status == PENDING
    assert res.source == UPS_SOURCE

    delivered = {
        "trackResponse": {
            "shipment": [{
                "package": [{
                    "currentStatus": {"type": "D", "code": "011", "description": "Delivered"},
                    "activity": [],
                }]
            }]
        }
    }
    assert classify_ups_response(delivered).status == DELIVERED

    in_transit = {
        "trackResponse": {
            "shipment": [{
                "package": [{
                    "currentStatus": {"type": "I", "code": "005", "description": "On the Way"},
                    "activity": [{"status": {"type": "I", "description": "Departed Facility"}}],
                }]
            }]
        }
    }
    assert classify_ups_response(in_transit).status == SHIPPING

    returned = {
        "trackResponse": {
            "shipment": [{
                "package": [{
                    "currentStatus": {"type": "RS", "code": "020", "description": "Returned to Shipper"},
                    "activity": [],
                }]
            }]
        }
    }
    assert classify_ups_response(returned).status == RETURNED

    not_found = {
        "response": {"errors": [{"code": "TW0001", "message": "Tracking information not found"}]}
    }
    assert classify_ups_response(not_found).status == NOT_FOUND


def test_classify_fedex_response_variants():
    def _wrap(tr):
        return {"output": {"completeTrackResults": [{"trackResults": [tr]}]}}

    dl = classify_fedex_response(_wrap({"latestStatusDetail": {"derivedCode": "DL", "description": "Delivered"}}))
    assert dl.status == DELIVERED
    assert dl.source == FEDEX_SOURCE

    oc = classify_fedex_response(_wrap({"latestStatusDetail": {"code": "OC", "description": "Label created"}}))
    assert oc.status == PENDING

    it = classify_fedex_response(_wrap({"latestStatusDetail": {"derivedCode": "IT", "description": "In transit"}}))
    assert it.status == SHIPPING

    rs = classify_fedex_response(_wrap({"latestStatusDetail": {"derivedCode": "RS", "description": "Return to shipper"}}))
    assert rs.status == RETURNED

    ca = classify_fedex_response(_wrap({"latestStatusDetail": {"derivedCode": "CA", "description": "Shipment cancelled"}}))
    assert ca.status == CANCELLED

    nf = classify_fedex_response(_wrap({"error": {"code": "TRACKING.TRACKINGNUMBER.NOTFOUND", "message": "Not found"}}))
    assert nf.status == NOT_FOUND


def test_classify_shipstation_label():
    assert classify_shipstation_label({"carrier_code": "usps", "tracking_status": "delivered"}).status == DELIVERED
    assert classify_shipstation_label({"carrier_code": "usps", "tracking_status": "delivered"}).source == SHIPSTATION_LABEL_SOURCE
    assert classify_shipstation_label({"carrier_code": "usps", "tracking_status": "in_transit"}).status == SHIPPING
    assert classify_shipstation_label({"carrier_code": "usps", "tracking_status": "pre_transit"}).status == PENDING
    assert classify_shipstation_label({"carrier_code": "usps", "tracking_status": "unknown"}) is None
    assert classify_shipstation_label({"carrier_code": "usps", "tracking_status": None}) is None


@pytest.mark.asyncio
async def test_router_uses_ups_without_starting_fallback():
    ups = MagicMock(is_configured=True)
    ups.track = AsyncMock(return_value=ScrapeResult(DELIVERED, "UPS · Delivered", source=UPS_SOURCE))
    fedex = MagicMock(is_configured=True)
    ss = MagicMock(is_configured=True)
    fb_factory = MagicMock()

    async with CarrierTrackingRouter(
        ups_client=ups, fedex_client=fedex, shipstation_client=ss, fallback_factory=fb_factory
    ) as router:
        res = await router.scrape("1Z999AA10123456784")

    assert res.status == DELIVERED
    assert res.source == UPS_SOURCE
    ups.track.assert_awaited_once_with("1Z999AA10123456784")
    ss.get_label_by_tracking.assert_not_called()
    fb_factory.assert_not_called()


@pytest.mark.asyncio
async def test_router_uses_fedex_without_starting_fallback():
    ups = MagicMock(is_configured=True)
    fedex = MagicMock(is_configured=True)
    fedex.track = AsyncMock(return_value=ScrapeResult(SHIPPING, "FedEx · In transit", source=FEDEX_SOURCE))
    ss = MagicMock(is_configured=True)
    fb_factory = MagicMock()

    async with CarrierTrackingRouter(
        ups_client=ups, fedex_client=fedex, shipstation_client=ss, fallback_factory=fb_factory
    ) as router:
        res = await router.scrape("123456789012")

    assert res.status == SHIPPING
    assert res.source == FEDEX_SOURCE
    fedex.track.assert_awaited_once_with("123456789012")
    fb_factory.assert_not_called()


@pytest.mark.asyncio
async def test_router_uses_shipstation_label_for_usps():
    ups = MagicMock(is_configured=True)
    fedex = MagicMock(is_configured=True)
    ss = MagicMock(is_configured=True)
    ss.get_label_by_tracking = AsyncMock(
        return_value={"carrier_code": "usps", "tracking_status": "in_transit"}
    )
    fb_factory = MagicMock()

    async with CarrierTrackingRouter(
        ups_client=ups, fedex_client=fedex, shipstation_client=ss, fallback_factory=fb_factory
    ) as router:
        res = await router.scrape("9334620621700017819797")

    assert res.status == SHIPPING
    assert res.source == SHIPSTATION_LABEL_SOURCE
    fb_factory.assert_not_called()


@pytest.mark.asyncio
async def test_router_falls_back_lazily_on_ups_error():
    ups = MagicMock(is_configured=True)
    ups.track = AsyncMock(return_value=ScrapeResult(ERROR, "UPS · HTTP 500", source=UPS_SOURCE))
    fedex = MagicMock(is_configured=False)
    ss = MagicMock(is_configured=True)
    ss.get_label_by_tracking = AsyncMock(return_value=None)

    fake_fb = MagicMock()
    fake_fb.start = AsyncMock()
    fake_fb.close = AsyncMock()
    fake_fb.scrape = AsyncMock(return_value=ScrapeResult(DELIVERED, "parcelsapp delivered", source="parcelsapp"))
    fb_factory = MagicMock(return_value=fake_fb)

    async with CarrierTrackingRouter(
        ups_client=ups, fedex_client=fedex, shipstation_client=ss, fallback_factory=fb_factory
    ) as router:
        res = await router.scrape("1Z999AA10123456784")

    assert res.status == DELIVERED
    assert res.source == "parcelsapp"
    fb_factory.assert_called_once()
    fake_fb.start.assert_awaited_once()
    fake_fb.close.assert_awaited_once()
