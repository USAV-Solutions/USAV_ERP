"""
UPS OAuth2 + Track v1 async client.

Uses ``POST /security/v1/oauth/token`` (client_credentials with HTTP Basic auth)
and ``GET /api/track/v1/details/{tracking_number}``.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import time
import uuid
from typing import Any

import httpx

from app.core.config import settings
from app.modules.tracking.scraper import (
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

UPS_SOURCE = "ups_api"

_PROD_BASE_URL = "https://onlinetools.ups.com"
_SANDBOX_BASE_URL = "https://wwwcie.ups.com"

_NOT_FOUND_CODES = {"TW0001", "151018", "150022", "154010"}
_PRE_TRANSIT_CODES = {"003", "MP"}
_PRE_TRANSIT_PHRASES = (
    "ready for ups",
    "shipper created a label",
    "label created",
    "billing information",
    "order processed",
)
_TRANSIT_TYPES = {"I", "P", "O", "X", "MV"}


def classify_ups_response(body: Any) -> ScrapeResult:
    """Map a UPS Track v1 JSON response body to a ``ScrapeResult``."""
    if not isinstance(body, dict):
        return ScrapeResult(UNKNOWN, "UPS · unexpected response", source=UPS_SOURCE)

    top_errors = (body.get("response") or {}).get("errors") or []
    if top_errors:
        err = top_errors[0] if isinstance(top_errors[0], dict) else {}
        code = str(err.get("code") or "").upper()
        msg = str(err.get("message") or "").strip()
        lower_msg = msg.lower()
        if code in _NOT_FOUND_CODES or "not found" in lower_msg or "tracking number" in lower_msg:
            return ScrapeResult(NOT_FOUND, f"UPS · {msg or code}"[:100], source=UPS_SOURCE)
        return ScrapeResult(ERROR, f"UPS · {msg or code}"[:100], source=UPS_SOURCE)

    shipments = (body.get("trackResponse") or {}).get("shipment") or []
    if not shipments:
        return ScrapeResult(NOT_FOUND, "UPS · no shipment data", source=UPS_SOURCE)

    shipment = shipments[0] if isinstance(shipments[0], dict) else {}
    warnings = shipment.get("warnings") or []
    packages = shipment.get("package") or []
    if not packages:
        if warnings:
            w = warnings[0] if isinstance(warnings[0], dict) else {}
            wcode = str(w.get("code") or "").upper()
            wmsg = str(w.get("message") or "").strip()
            if wcode in _NOT_FOUND_CODES or "not found" in wmsg.lower() or "tracking" in wmsg.lower():
                return ScrapeResult(NOT_FOUND, f"UPS · {wmsg or wcode}"[:100], source=UPS_SOURCE)
        return ScrapeResult(NOT_FOUND, "UPS · no package data", source=UPS_SOURCE)

    pkg = packages[0] if isinstance(packages[0], dict) else {}
    cur = pkg.get("currentStatus") or {}
    activities = pkg.get("activity") or []
    act0_status = (activities[0].get("status") or {}) if activities and isinstance(activities[0], dict) else {}

    # Live UPS responses can leave currentStatus.type blank while setting
    # currentStatus.code="003" and activity[0].status.type="M".
    status_type = str(cur.get("type") or act0_status.get("type") or "").strip().upper()
    status_code = str(cur.get("code") or act0_status.get("code") or "").strip().upper()
    desc = str(cur.get("description") or act0_status.get("description") or "").strip()
    desc_lower = desc.lower()
    detail = f"UPS · {desc[:90]}" if desc else f"UPS · {status_type or status_code or 'no status'}"

    if status_type == "D" or (
        "delivered" in desc_lower
        and "not delivered" not in desc_lower
        and "attempt" not in desc_lower
    ):
        return ScrapeResult(DELIVERED, detail, source=UPS_SOURCE)

    if status_type == "RS" or "returned to shipper" in desc_lower or "returned to sender" in desc_lower:
        return ScrapeResult(RETURNED, detail, source=UPS_SOURCE)

    if (
        status_type == "M"
        or status_code in _PRE_TRANSIT_CODES
        or any(p in desc_lower for p in _PRE_TRANSIT_PHRASES)
    ):
        return ScrapeResult(PENDING, detail, source=UPS_SOURCE)

    if status_type in _TRANSIT_TYPES or activities:
        return ScrapeResult(SHIPPING, detail, source=UPS_SOURCE)

    if warnings:
        w = warnings[0] if isinstance(warnings[0], dict) else {}
        wmsg = str(w.get("message") or "").strip()
        if "not found" in wmsg.lower() or "tracking" in wmsg.lower():
            return ScrapeResult(NOT_FOUND, f"UPS · {wmsg}"[:100], source=UPS_SOURCE)

    return ScrapeResult(UNKNOWN, detail, source=UPS_SOURCE)


class UpsTrackingClient:
    """Async UPS Track v1 client with cached OAuth2 client_credentials token."""

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        env: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.client_id = (client_id if client_id is not None else settings.ups_client_id).strip()
        self.client_secret = (
            client_secret if client_secret is not None else settings.ups_client_secret
        ).strip()
        effective_env = (env or settings.ups_env or "production").strip().lower()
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

            basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode("utf-8")).decode("ascii")
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/security/v1/oauth/token",
                    headers={
                        "Authorization": f"Basic {basic}",
                        "Content-Type": "application/x-www-form-urlencoded",
                        "x-merchant-id": "string",
                    },
                    data={"grant_type": "client_credentials"},
                )
                resp.raise_for_status()
                payload = resp.json()

            token = payload.get("access_token")
            if not token:
                raise RuntimeError("UPS OAuth response missing access_token")
            expires_in = int(payload.get("expires_in") or 3600)
            self._access_token = token
            self._token_expires_at = time.monotonic() + max(expires_in - 60, 60)
            return token

    async def track(self, tracking_number: str) -> ScrapeResult:
        tn = (tracking_number or "").strip()
        if not tn:
            return ScrapeResult(NOT_FOUND, "UPS · empty tracking number", source=UPS_SOURCE)
        if not self.is_configured:
            return ScrapeResult(ERROR, "UPS · credentials not configured", source=UPS_SOURCE)

        for attempt in range(2):
            try:
                token = await self._get_token(force_refresh=(attempt == 1))
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.get(
                        f"{self.base_url}/api/track/v1/details/{tn}",
                        params={"locale": "en_US", "returnSignature": "false"},
                        headers={
                            "Authorization": f"Bearer {token}",
                            "transId": uuid.uuid4().hex,
                            "transactionSrc": "usav_erp",
                        },
                    )
                if resp.status_code == 401 and attempt == 0:
                    continue
                if resp.status_code == 404:
                    return ScrapeResult(NOT_FOUND, "UPS · tracking number not found", source=UPS_SOURCE)
                if resp.status_code >= 400:
                    try:
                        body = resp.json()
                        classified = classify_ups_response(body)
                        if classified.status == NOT_FOUND:
                            return classified
                    except Exception:
                        pass
                    return ScrapeResult(ERROR, f"UPS · HTTP {resp.status_code}", source=UPS_SOURCE)
                return classify_ups_response(resp.json())
            except httpx.HTTPError as exc:
                logger.warning("UPS Track request failed for %s: %s", tn, exc)
                return ScrapeResult(ERROR, f"UPS · {exc.__class__.__name__}", source=UPS_SOURCE)
            except Exception as exc:  # noqa: BLE001
                logger.warning("UPS Track unexpected error for %s: %s", tn, exc)
                return ScrapeResult(ERROR, f"UPS · {str(exc)[:80]}", source=UPS_SOURCE)

        return ScrapeResult(ERROR, "UPS · authentication failed", source=UPS_SOURCE)
