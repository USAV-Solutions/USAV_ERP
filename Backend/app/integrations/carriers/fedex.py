"""
FedEx OAuth2 + Track v1 async client.

Uses ``POST /oauth/token`` (client_credentials) and
``POST /track/v1/trackingnumbers``.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.core.config import settings
from app.modules.tracking.scraper import (
    CANCELLED,
    DELIVERED,
    ERROR,
    NOT_FOUND,
    PENDING,
    RETURNED,
    SHIPPING,
    UNKNOWN,
    ScrapeResult,
)

logger = logging.getLogger(__name__)

FEDEX_SOURCE = "fedex_api"

_PROD_BASE_URL = "https://apis.fedex.com"
_SANDBOX_BASE_URL = "https://apis-sandbox.fedex.com"

_RETURN_CODES = {"RS", "RR", "RT", "RTO"}
_PRE_TRANSIT_PHRASES = (
    "label created",
    "shipment information sent",
    "order created",
)


def classify_fedex_response(body: Any) -> ScrapeResult:
    """Map a FedEx Track v1 JSON response body to a ``ScrapeResult``."""
    if not isinstance(body, dict):
        return ScrapeResult(UNKNOWN, "FedEx · unexpected response", source=FEDEX_SOURCE)

    complete = (body.get("output") or {}).get("completeTrackResults") or []
    if not complete:
        errors = body.get("errors") or []
        if errors and isinstance(errors[0], dict):
            code = str(errors[0].get("code") or "").upper()
            msg = str(errors[0].get("message") or "").strip()
            if "NOTFOUND" in code or "NOT FOUND" in msg.lower():
                return ScrapeResult(NOT_FOUND, f"FedEx · {msg or code}"[:100], source=FEDEX_SOURCE)
            return ScrapeResult(ERROR, f"FedEx · {msg or code}"[:100], source=FEDEX_SOURCE)
        return ScrapeResult(NOT_FOUND, "FedEx · no tracking results", source=FEDEX_SOURCE)

    track_results = (complete[0] or {}).get("trackResults") or []
    if not track_results or not isinstance(track_results[0], dict):
        return ScrapeResult(NOT_FOUND, "FedEx · no track result entry", source=FEDEX_SOURCE)

    tr = track_results[0]
    err = tr.get("error")
    if isinstance(err, dict):
        code = str(err.get("code") or "").upper()
        msg = str(err.get("message") or "").strip()
        if "NOTFOUND" in code or "NOT FOUND" in msg.upper():
            return ScrapeResult(NOT_FOUND, f"FedEx · {msg or code}"[:100], source=FEDEX_SOURCE)
        return ScrapeResult(ERROR, f"FedEx · {msg or code}"[:100], source=FEDEX_SOURCE)

    latest = tr.get("latestStatusDetail") or {}
    code = str(latest.get("derivedCode") or latest.get("code") or "").strip().upper()
    desc = str(latest.get("description") or latest.get("statusByLocale") or "").strip()
    desc_lower = desc.lower()
    scan_events = tr.get("scanEvents") or []
    detail = f"FedEx · {desc[:90]}" if desc else f"FedEx · {code or 'no status'}"

    if code == "DL" or (
        "delivered" in desc_lower
        and "not delivered" not in desc_lower
        and "attempt" not in desc_lower
    ):
        return ScrapeResult(DELIVERED, detail, source=FEDEX_SOURCE)

    if code == "CA" or "cancelled" in desc_lower or "canceled" in desc_lower:
        return ScrapeResult(CANCELLED, detail, source=FEDEX_SOURCE)

    if code in _RETURN_CODES or "return" in desc_lower:
        return ScrapeResult(RETURNED, detail, source=FEDEX_SOURCE)

    if code == "OC" or any(p in desc_lower for p in _PRE_TRANSIT_PHRASES):
        return ScrapeResult(PENDING, detail, source=FEDEX_SOURCE)

    if code or scan_events:
        return ScrapeResult(SHIPPING, detail, source=FEDEX_SOURCE)

    return ScrapeResult(NOT_FOUND, "FedEx · no status events", source=FEDEX_SOURCE)


class FedExTrackingClient:
    """Async FedEx Track v1 client with cached OAuth2 client_credentials token."""

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        env: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.client_id = (client_id if client_id is not None else settings.fedex_client_id).strip()
        self.client_secret = (
            client_secret if client_secret is not None else settings.fedex_client_secret
        ).strip()
        effective_env = (env or settings.fedex_env or "production").strip().lower()
        self.base_url = _SANDBOX_BASE_URL if effective_env == "sandbox" else _PROD_BASE_URL
        self.timeout = timeout
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0
        self._token_lock = asyncio.Lock()

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    async def _get_token(self, *, force_refresh: bool = False) -> str:
        async with self._token_lock:
            now = time.monotonic()
            if not force_refresh and self._access_token and now < self._token_expires_at:
                return self._access_token

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/oauth/token",
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    data={
                        "grant_type": "client_credentials",
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                    },
                )
                resp.raise_for_status()
                payload = resp.json()

            token = payload.get("access_token")
            if not token:
                raise RuntimeError("FedEx OAuth response missing access_token")
            expires_in = int(payload.get("expires_in") or 3600)
            self._access_token = token
            self._token_expires_at = time.monotonic() + max(expires_in - 60, 60)
            return token

    async def track(self, tracking_number: str) -> ScrapeResult:
        tn = (tracking_number or "").strip()
        if not tn:
            return ScrapeResult(NOT_FOUND, "FedEx · empty tracking number", source=FEDEX_SOURCE)
        if not self.is_configured:
            return ScrapeResult(ERROR, "FedEx · credentials not configured", source=FEDEX_SOURCE)

        body_payload = {
            "includeDetailedScans": True,
            "trackingInfo": [{"trackingNumberInfo": {"trackingNumber": tn}}],
        }

        for attempt in range(2):
            try:
                token = await self._get_token(force_refresh=(attempt == 1))
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(
                        f"{self.base_url}/track/v1/trackingnumbers",
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                        },
                        json=body_payload,
                    )
                if resp.status_code == 401 and attempt == 0:
                    continue
                if resp.status_code >= 400:
                    return ScrapeResult(ERROR, f"FedEx · HTTP {resp.status_code}", source=FEDEX_SOURCE)
                return classify_fedex_response(resp.json())
            except httpx.HTTPError as exc:
                logger.warning("FedEx Track request failed for %s: %s", tn, exc)
                return ScrapeResult(ERROR, f"FedEx · {exc.__class__.__name__}", source=FEDEX_SOURCE)
            except Exception as exc:  # noqa: BLE001
                logger.warning("FedEx Track unexpected error for %s: %s", tn, exc)
                return ScrapeResult(ERROR, f"FedEx · {str(exc)[:80]}", source=FEDEX_SOURCE)

        return ScrapeResult(ERROR, "FedEx · authentication failed", source=FEDEX_SOURCE)
