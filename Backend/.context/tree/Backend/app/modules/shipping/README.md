# Backend\app\modules\shipping

## What This Folder Does
ShipStation v2 shipping execution module mounted at `/api/v1/shipping`:
- `GET /shipping/status` — reports whether UPS, FedEx, and ShipStation credentials are configured (never returns secrets).
- `GET /shipping/carriers` — lists connected ShipStation v2 carriers and services.
- `POST /shipping/orders/{order_id}/rates` — live parcel rate quoting using the order's ship-to address plus optional overrides.
- `POST /shipping/orders/{order_id}/labels` — purchases a 4×6 label from a `rate_id`, checks tracking uniqueness, sets `tracking_number` / `carrier` / `shipping_status=PACKED` (when `PENDING`/`ON_HOLD`) / `zoho_sync_status=DIRTY`, and stores label metadata under `orders.packing_metadata["shipstation_label"]` without clobbering existing photo metadata.
- `POST /shipping/orders/{order_id}/labels/void` — voids the active label via ShipStation v2 and resets matching order tracking/status to `PENDING` (`zoho_sync_status=DIRTY`).

## Common Pitfalls
- **No `/v2/tracking` on this ShipStation plan:** `GET /v2/tracking` returns `401 Unauthorized`. Tracking status for ShipStation-purchased labels is read via `GET /v2/labels?tracking_number={tn}` instead.
- **JSONB dirty tracking:** Always assign a fresh dict copy to `order.packing_metadata` so SQLAlchemy persists updates to `shipstation_label`.
- **Warehouse default:** `SHIPSTATION_DEFAULT_WAREHOUSE_ID` defaults to `se-170548` (Shipping Department, 16161 Gothard St, Huntington Beach, CA 92647).
- **Double-buy guard:** Purchasing a label on an order that already has a non-voided `shipstation_label` returns `409 Conflict` unless `allow_replace=True`.
- **No DB migrations required:** All fields reuse existing `orders` columns (`tracking_number`, `carrier`, `shipping_status`, `zoho_sync_status`, `packing_metadata`).

## Typical Contents
- `routes.py` — FastAPI routes and role guard (`ADMIN`, `SALES_REP`, `WAREHOUSE_OP`, `PACKER`).
- `schemas.py` — Pydantic v2 request/response contracts.
- `__init__.py` — exports `router`.

## Child Folders
- (none)
