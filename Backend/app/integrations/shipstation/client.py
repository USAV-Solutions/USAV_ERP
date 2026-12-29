"""
ShipStation v2 async API client.

Uses the ``API-Key`` header against ``https://api.shipstation.com/v2``.
Note: ``GET /v2/tracking`` returns 401 Unauthorized on the current ShipStation
plan, so tracking lookups for ShipStation-purchased labels use
``GET /v2/labels?tracking_number={tn}`` instead.
"""
from __future__ import annotations

import logging
from typing import Any, Literal, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_LTL_CARRIER_CODES = {"seko_ltl_walleted"}


class ShipStationError(RuntimeError):
    """Raised when a ShipStation v2 request fails."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _extract_error_message(resp: httpx.Response) -> str:
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            errors = payload.get("errors")
            if isinstance(errors, list) and errors:
                first = errors[0]
                if isinstance(first, dict):
                    msg = first.get("message") or first.get("error_code")
                    if msg:
                        return str(msg)
            msg = payload.get("message") or payload.get("error")
            if msg:
                return str(msg)
    except Exception:
        pass
    text = (resp.text or "").strip()
    return text[:300] if text else f"ShipStation HTTP {resp.status_code}"


class ShipStationClient:
    """Thin async client for ShipStation v2 parcel rating, labels, and warehouses."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_warehouse_id: str | None = None,
        timeout: float = 25.0,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.shipstation_api_key).strip()
        self.base_url = (base_url or settings.shipstation_api_base_url).rstrip("/")
        self.default_warehouse_id = (
            default_warehouse_id
            if default_warehouse_id is not None
            else settings.shipstation_default_warehouse_id
        ).strip()
        self.timeout = timeout
        self._cached_default_warehouse_id: str | None = self.default_warehouse_id or None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        return {
            "API-Key": self.api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise ShipStationError(503, "ShipStation API key is not configured.")
        url = f"{self.base_url}{path}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.request(
                    method,
                    url,
                    headers=self._headers(),
                    params=params,
                    json=json_body,
                )
        except httpx.HTTPError as exc:
            logger.warning("ShipStation %s %s failed: %s", method, path, exc)
            raise ShipStationError(502, f"ShipStation connection error: {exc.__class__.__name__}") from exc

        if resp.status_code >= 400:
            msg = _extract_error_message(resp)
            logger.warning("ShipStation %s %s returned %s: %s", method, path, resp.status_code, msg)
            raise ShipStationError(resp.status_code, msg)

        if not resp.content:
            return {}
        return resp.json()

    async def list_carriers(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/carriers")
        carriers = data.get("carriers")
        return carriers if isinstance(carriers, list) else []

    async def list_warehouses(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/warehouses")
        warehouses = data.get("warehouses")
        return warehouses if isinstance(warehouses, list) else []

    async def get_default_warehouse_id(self) -> str:
        if self._cached_default_warehouse_id:
            return self._cached_default_warehouse_id
        warehouses = await self.list_warehouses()
        for wh in warehouses:
            if wh.get("is_default") and wh.get("warehouse_id"):
                self._cached_default_warehouse_id = str(wh["warehouse_id"])
                return self._cached_default_warehouse_id
        if warehouses and warehouses[0].get("warehouse_id"):
            self._cached_default_warehouse_id = str(warehouses[0]["warehouse_id"])
            return self._cached_default_warehouse_id
        raise ShipStationError(400, "No ShipStation warehouses found.")

    async def get_rates(
        self,
        *,
        ship_to: dict[str, Any],
        weight_oz: float,
        length_in: float | None = None,
        width_in: float | None = None,
        height_in: float | None = None,
        carrier_ids: list[str] | None = None,
        warehouse_id: str | None = None,
        insured_value: float | None = None,
    ) -> dict[str, Any]:
        resolved_warehouse_id = (warehouse_id or "").strip() or await self.get_default_warehouse_id()

        resolved_carrier_ids = carrier_ids
        if not resolved_carrier_ids:
            carriers = await self.list_carriers()
            resolved_carrier_ids = [
                str(c["carrier_id"])
                for c in carriers
                if c.get("carrier_id") and str(c.get("carrier_code") or "").lower() not in _LTL_CARRIER_CODES
            ]
        if not resolved_carrier_ids:
            raise ShipStationError(400, "No eligible ShipStation parcel carriers configured.")

        package: dict[str, Any] = {
            "weight": {"value": round(float(weight_oz), 2), "unit": "ounce"},
        }
        if length_in and width_in and height_in:
            package["dimensions"] = {
                "unit": "inch",
                "length": round(float(length_in), 2),
                "width": round(float(width_in), 2),
                "height": round(float(height_in), 2),
            }
        if insured_value and insured_value > 0:
            package["insured_value"] = {
                "currency": "usd",
                "amount": round(float(insured_value), 2),
            }

        payload = {
            "rate_options": {"carrier_ids": resolved_carrier_ids},
            "shipment": {
                "validate_address": "no_validation",
                "warehouse_id": resolved_warehouse_id,
                "ship_to": ship_to,
                "packages": [package],
            },
        }
        raw = await self._request("POST", "/rates", json_body=payload)
        rate_response = raw.get("rate_response") or {}
        rates = rate_response.get("rates") or []
        warnings = rate_response.get("errors") or []

        def _money(obj: Any) -> float:
            if isinstance(obj, dict):
                try:
                    return float(obj.get("amount") or 0.0)
                except (TypeError, ValueError):
                    return 0.0
            return 0.0

        normalized: list[dict[str, Any]] = []
        for r in rates:
            if not isinstance(r, dict) or not r.get("rate_id"):
                continue
            shipping_amt = _money(r.get("shipping_amount"))
            insurance_amt = _money(r.get("insurance_amount"))
            confirmation_amt = _money(r.get("confirmation_amount"))
            other_amt = _money(r.get("other_amount"))
            total_amt = round(shipping_amt + insurance_amt + confirmation_amt + other_amt, 2)
            normalized.append(
                {
                    "rate_id": str(r["rate_id"]),
                    "carrier_id": r.get("carrier_id"),
                    "carrier_code": r.get("carrier_code"),
                    "carrier_friendly_name": r.get("carrier_friendly_name") or r.get("carrier_code"),
                    "service_code": r.get("service_code"),
                    "service_type": r.get("service_type") or r.get("service_code"),
                    "shipping_amount": round(shipping_amt, 2),
                    "insurance_amount": round(insurance_amt, 2),
                    "confirmation_amount": round(confirmation_amt, 2),
                    "other_amount": round(other_amt, 2),
                    "total_amount": total_amt,
                    "currency": str((r.get("shipping_amount") or {}).get("currency") or "USD").upper(),
                    "delivery_days": r.get("delivery_days"),
                    "estimated_delivery_date": r.get("estimated_delivery_date"),
                    "guaranteed_service": bool(r.get("guaranteed_service")),
                    "trackable": bool(r.get("trackable")),
                }
            )

        normalized.sort(key=lambda item: (item["total_amount"], item["delivery_days"] or 999))
        warning_messages = [
            str(w.get("message") or w) if isinstance(w, dict) else str(w)
            for w in warnings
        ]
        return {
            "warehouse_id": resolved_warehouse_id,
            "rates": normalized,
            "warnings": warning_messages,
        }

    async def purchase_label_from_rate(
        self,
        rate_id: str,
        *,
        label_format: Literal["pdf", "zpl", "png"] = "pdf",
        label_layout: Literal["4x6", "letter"] = "4x6",
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/labels/rates/{rate_id}",
            json_body={
                "label_format": label_format,
                "label_layout": label_layout,
                "label_download_type": "url",
            },
        )

    async def void_label(self, label_id: str) -> dict[str, Any]:
        return await self._request("PUT", f"/labels/{label_id}/void")

    async def get_label_by_tracking(self, tracking_number: str) -> Optional[dict[str, Any]]:
        tn = (tracking_number or "").strip()
        if not tn or not self.is_configured:
            return None
        data = await self._request("GET", "/labels", params={"tracking_number": tn})
        labels = data.get("labels") or []
        return labels[0] if labels and isinstance(labels[0], dict) else None

    async def list_shipments(
        self,
        *,
        created_at_start: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if created_at_start:
            params["created_at_start"] = created_at_start
        return await self._request("GET", "/shipments", params=params)
