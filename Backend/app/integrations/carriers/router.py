"""
Direct carrier tracking router with lazy ``parcelsapp.com`` fallback.

Routing order:
1. UPS Track v1 API (for ``1Z...`` tracking numbers when configured)
2. FedEx Track v1 API (for FedEx tracking numbers when configured)
3. ShipStation v2 ``GET /labels?tracking_number={tn}`` (for labels purchased
   through ShipStation — especially USPS — when configured; ``/v2/tracking``
   returns 401 on the current ShipStation plan)
4. Lazy fallback to Playwright ``TrackingScraper`` (``parcelsapp.com``), which
   is never started unless an order actually falls through.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Callable, Literal

from app.integrations.carriers.fedex import FedExTrackingClient
from app.integrations.carriers.ups import UpsTrackingClient
from app.integrations.shipstation.client import ShipStationClient, ShipStationError
from app.modules.tracking.scraper import (
    DELIVERED,
    ERROR,
    PENDING,
    SHIPPING,
    ScrapeResult,
    ScraperProtocol,
    TrackingScraper,
)

logger = logging.getLogger(__name__)

DetectedCarrier = Literal["UPS", "FEDEX", "USPS", "UNKNOWN"]

SHIPSTATION_LABEL_SOURCE = "shipstation_label"

_USPS_PREFIXES_22 = ("91", "92", "93", "94", "95")
_USPS_PREFIXES_20_26 = ("94", "92", "93")
_FEDEX_PREFIXES_20_22 = ("96", "02", "61", "74")


def detect_tracking_carrier(tracking_number: str) -> DetectedCarrier:
    """Detect UPS / FEDEX / USPS / UNKNOWN from a cleaned tracking number."""
    t = re.sub(r"\s+", "", (tracking_number or "")).upper()
    if not t:
        return "UNKNOWN"

    if len(t) == 18 and t.startswith("1Z") and t.isalnum():
        return "UPS"

    if t.isdigit():
        if len(t) == 22 and t.startswith(_USPS_PREFIXES_22):
            return "USPS"
        if len(t) in (20, 26) and t.startswith(_USPS_PREFIXES_20_26):
            return "USPS"
        if len(t) == 30 and t.startswith("420"):
            return "USPS"
        if len(t) in (12, 15):
            return "FEDEX"
        if len(t) in (20, 22) and t.startswith(_FEDEX_PREFIXES_20_22):
            return "FEDEX"

    return "UNKNOWN"


def classify_shipstation_label(label: dict[str, Any]) -> ScrapeResult | None:
    """Classify ``tracking_status`` from a ShipStation v2 label object."""
    if not isinstance(label, dict):
        return None
    raw_status = str(label.get("tracking_status") or "").strip().lower()
    if not raw_status or raw_status == "unknown":
        return None

    carrier = str(label.get("carrier_code") or "carrier").upper()
    detail = f"ShipStation ({carrier}) · {raw_status}"
    if raw_status == "delivered":
        return ScrapeResult(DELIVERED, detail, source=SHIPSTATION_LABEL_SOURCE)
    if raw_status == "pre_transit":
        return ScrapeResult(PENDING, detail, source=SHIPSTATION_LABEL_SOURCE)
    if raw_status in {"in_transit", "accepted", "attempt_fail", "exception"}:
        return ScrapeResult(SHIPPING, detail, source=SHIPSTATION_LABEL_SOURCE)
    return None


class CarrierTrackingRouter:
    """
    Implements ``ScraperProtocol`` so ``tracking.runner`` can use direct carrier
    APIs first and lazily spawn ``TrackingScraper`` only when needed.
    """

    def __init__(
        self,
        *,
        headless: bool = False,
        ups_client: UpsTrackingClient | None = None,
        fedex_client: FedExTrackingClient | None = None,
        shipstation_client: ShipStationClient | None = None,
        fallback_factory: Callable[..., ScraperProtocol] = TrackingScraper,
    ) -> None:
        self._headless = headless
        self._ups = ups_client if ups_client is not None else UpsTrackingClient()
        self._fedex = fedex_client if fedex_client is not None else FedExTrackingClient()
        self._shipstation = (
            shipstation_client if shipstation_client is not None else ShipStationClient()
        )
        self._fallback_factory = fallback_factory
        self._fallback: ScraperProtocol | None = None

    async def __aenter__(self) -> "CarrierTrackingRouter":
        await self.start()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    async def start(self) -> None:
        # Deliberately lazy: do NOT start Playwright/Xvfb until fallback is needed.
        return None

    async def close(self) -> None:
        if self._fallback is not None:
            try:
                await self._fallback.close()
            finally:
                self._fallback = None

    async def _ensure_fallback(self) -> ScraperProtocol:
        if self._fallback is None:
            fb = self._fallback_factory(headless=self._headless)
            await fb.start()
            self._fallback = fb
        return self._fallback

    async def scrape(self, tracking_number: str) -> ScrapeResult:
        tn = re.sub(r"\s+", "", (tracking_number or ""))
        carrier = detect_tracking_carrier(tn)

        # 1. Direct UPS Track v1
        if carrier == "UPS" and self._ups.is_configured:
            res = await self._ups.track(tn)
            if res.status != ERROR:
                return res
            logger.info("UPS API error for %s (%s); falling back", tn, res.detail)

        # 2. Direct FedEx Track v1
        if carrier == "FEDEX" and self._fedex.is_configured:
            res = await self._fedex.track(tn)
            if res.status != ERROR:
                return res
            logger.info("FedEx API error for %s (%s); falling back", tn, res.detail)

        # 3. ShipStation v2 label lookup (especially USPS ShipStation labels)
        if self._shipstation.is_configured:
            try:
                label = await self._shipstation.get_label_by_tracking(tn)
                classified = classify_shipstation_label(label) if label else None
                if classified is not None:
                    return classified
            except ShipStationError as exc:
                logger.info("ShipStation label lookup error for %s (%s); falling back", tn, exc.message)

        # 4. Lazy fallback to parcelsapp.com Playwright scraper
        fallback = await self._ensure_fallback()
        return await fallback.scrape(tn)
