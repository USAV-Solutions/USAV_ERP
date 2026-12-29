"""Pydantic schemas for the ShipStation v2 shipping module."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ShippingStatusOut(BaseModel):
    ups_configured: bool
    fedex_configured: bool
    shipstation_configured: bool
    shipstation_default_warehouse_id: str | None = None


class CarrierServiceOut(BaseModel):
    service_code: str
    name: str


class CarrierOut(BaseModel):
    carrier_id: str
    carrier_code: str
    friendly_name: str
    services: list[CarrierServiceOut] = []


class ShipToOverride(BaseModel):
    name: Optional[str] = None
    company_name: Optional[str] = None
    phone: Optional[str] = None
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    city_locality: Optional[str] = None
    state_province: Optional[str] = None
    postal_code: Optional[str] = None
    country_code: Optional[str] = None
    address_residential_indicator: Literal["yes", "no", "unknown"] = "unknown"


class RateQuoteRequest(BaseModel):
    weight_oz: float = Field(..., gt=0, description="Package weight in ounces.")
    length_in: Optional[float] = Field(default=None, gt=0)
    width_in: Optional[float] = Field(default=None, gt=0)
    height_in: Optional[float] = Field(default=None, gt=0)
    insured_value: Optional[float] = Field(default=None, ge=0)
    carrier_ids: Optional[list[str]] = None
    warehouse_id: Optional[str] = None
    ship_to: Optional[ShipToOverride] = None


class RateQuoteOut(BaseModel):
    rate_id: str
    carrier_id: Optional[str] = None
    carrier_code: Optional[str] = None
    carrier_friendly_name: Optional[str] = None
    service_code: Optional[str] = None
    service_type: Optional[str] = None
    shipping_amount: float
    insurance_amount: float = 0.0
    confirmation_amount: float = 0.0
    other_amount: float = 0.0
    total_amount: float
    currency: str = "USD"
    delivery_days: Optional[int] = None
    estimated_delivery_date: Optional[str] = None
    guaranteed_service: bool = False
    trackable: bool = False


class RateQuoteResponse(BaseModel):
    order_id: int
    warehouse_id: str
    rates: list[RateQuoteOut]
    warnings: list[str] = []


class PurchaseLabelRequest(BaseModel):
    rate_id: str = Field(..., min_length=1)
    label_format: Literal["pdf", "zpl", "png"] = "pdf"
    label_layout: Literal["4x6", "letter"] = "4x6"
    allow_replace: bool = False


class PurchasedLabelOut(BaseModel):
    order_id: int
    label_id: str
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    carrier_code: Optional[str] = None
    service_code: Optional[str] = None
    shipping_cost: Optional[float] = None
    currency: str = "USD"
    label_download: dict[str, Any] = {}
    shipping_status: str
    zoho_sync_status: str


class VoidLabelOut(BaseModel):
    order_id: int
    label_id: str
    voided: bool
    approved: Optional[bool] = None
    message: Optional[str] = None
    tracking_number: Optional[str] = None
    shipping_status: str
