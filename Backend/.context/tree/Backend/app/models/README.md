# Backend\app\models

## What This Folder Does
SQLAlchemy ORM entities and enums for inventory, orders, purchasing, users, and customer sync metadata, including listing-centric order matching links and editable platform listing detail fields (quantity/type/condition/upc).

## Typical Contents
- Python modules, schemas, or support assets scoped to this domain.
- Folder-specific logic that should remain cohesive inside this boundary.

## Common Pitfalls
- Adding enum values in Python without DB enum migration.
- `UserRole` includes `ACCOUNTANT` and `PACKER`; role-expansion requires database enum migration before assigning that role in persisted user records.
- Adding non-null columns without safe default/backfill.
- New purchase-order Zoho billing columns are intentionally deferred at ORM load time to keep legacy databases (without migration `0023`) from failing simple list/read queries.
- `Customer.source` is nullable and overwrite-oriented (latest source wins during ingestion); avoid adding uniqueness assumptions around this field.
- `Customer.amazon_buyer_id` is the stable Amazon FBA customer key used for import matching and Zoho contact naming. Keep local `Customer.name` human-readable; do not repurpose it as the canonical FBA identity.
- Changing constraints/index names without migration compatibility checks.
- `PlatformListing.variant_id` is nullable after migration `0024`; unresolved listings are valid and must not be treated as data corruption.
- `PlatformListing.external_ref_id` is now unique per platform only when non-null; do not repurpose `merchant_sku` as canonical listing identity.
- `PlatformListing.listing_condition` is a free-form string by design (platform-native values differ); do not coerce it into internal condition enums.
- `PurchaseOrderItem.unit_price` is high precision (`Numeric(12,6)`) while purchase totals remain currency precision (`Numeric(12,2)`); avoid forcing unit prices back to 2 decimals in write paths.
- `catalog_dedup.py` defines isolated staging, RAG, and cross-system crosswalk tables (`catalog_item_snapshot`, `canonical_cluster`, `dedup_proposal`, `product_alias_rag`, `system_crosswalk`) using standard `JSONB` (compatible with `postgres:16-alpine` without `pgvector`); never mutate core product tables directly from dedup jobs.
- `organization.py` defines `Organization`, `Department`, `Role`, `Permission`, `RolePermission`, and `ModuleConfig` (migration `0045`), and `user.py` adds nullable `organization_id`, `department_id`, and `custom_role_id` FKs while keeping legacy `users.role` intact for backwards compatibility.
- `orbit_core.py` defines Stage 1 Orbit workspace tables (`dashboard_layouts`, `workspace_tab_sessions`, `domain_events`, `integration_connectors`, `automation_rules`, `import_jobs`, `task_items`) created in migration `0045`, plus Orbit Mail tables (`email_accounts`, `email_messages`, `email_filter_rules`) created in migration `0046`, using standard `JSON` columns for portability.

## Child Folders
- (No child folders)

## Agent Navigation Hint
- Read this file first.
- Then open only the child folder docs needed for your current task.
